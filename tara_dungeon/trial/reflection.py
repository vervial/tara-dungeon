"""Update the trial scratchpad from the public history of a finished episode."""

import asyncio
import json
import math
import time
from collections.abc import Iterable
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    RetryFeedbackPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.usage import RunUsage, UsageLimits

from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import StoreError

from .memory import Memory
from .playback import RecordPlayback, record_usage
from .settings import load_experiment_settings
from .tools import ToolCounter, compact_history, register
from .transport import DeadlineExceededError, bind_request_context


def note_timeline(frames: Iterable[dict[str, Any]], episode_id: str) -> list[dict[str, Any]]:
    """Project only the player's note writes, action counts, and runner interventions.

    Never expose raw frames, snapshots, evaluator IDs, budgets, or hidden world data.
    Journal order establishes when a note was actually saved, including after recovery.
    """
    pending: dict[int, str] = {}
    timeline: list[dict[str, Any]] = []
    actions = 0
    for frame in frames:
        kind = frame.get("kind")
        if kind == "intent" and (frame.get("context") or {}).get("episode_id") == episode_id:
            pending[frame["seq"]] = frame.get("op", "")
        elif kind == "commit" and frame.get("intent_seq") in pending:
            op = pending.pop(frame["intent_seq"])
            result = frame.get("result")
            if not isinstance(result, dict):
                continue
            observation = result.get("observation", result)
            if isinstance(observation, dict) and isinstance(observation.get("actions_used"), int):
                actions = observation["actions_used"]
            if op == "write_memory" and result.get("decision") == "applied":
                timeline.append(
                    {
                        "event": "note_saved",
                        "game_actions_used": actions,
                        "text": result["text"],
                    }
                )
        elif kind == "active_episode_stop" and frame.get("episode_id") == episode_id:
            timeline.append(
                {
                    "event": "runner_continuation_prompt"
                    if frame.get("continuation") is True
                    else "prose_stop_without_continuation",
                    "game_actions_used": actions,
                }
            )
            if frame.get("continuation") is True:
                timeline[-1]["runner_feedback"] = frame.get("prompt") or (
                    "The runner requested continued tool use while the episode was active. "
                    "Exact prompt wording was not recorded."
                )
    for index, event in enumerate(timeline):
        event["event_number"] = index + 1
        if event["event"] == "note_saved":
            event["game_actions_after_write"] = actions - event["game_actions_used"]
            event["continuation_prompts_after_write"] = sum(
                later["event"] == "runner_continuation_prompt" for later in timeline[index + 1 :]
            )
    return timeline


def _session_note_timeline(session: RunSession) -> list[dict[str, Any]]:
    with session.store.journal.open() as journal:
        return note_timeline((json.loads(line) for line in journal), session.episode_id)


async def reflect_async(
    model,
    session: RunSession,
    memory: Memory,
    counter: ToolCounter,
    history: list[ModelMessage],
    prior_note: str,
    errors: list[str],
    *,
    attempt: int,
    deadline: float,
    instrument: bool,
    episode_reviews: list[dict] | None = None,
    episode_number: int = 1,
    allow_quit: bool = False,
    max_tool_requests: int | None = None,
) -> tuple[RunUsage, int]:
    """Make one async reflection request with only the scratchpad tool available."""
    transcript = []
    for message in compact_history(history):
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                transcript.append({"tool": part.tool_name, "arguments": part.args})
            elif isinstance(part, ToolReturnPart):
                transcript.append({"tool": part.tool_name, "result": part.content})
            elif isinstance(part, RetryFeedbackPart):
                transcript.append({"runner_feedback": part.content})
            elif isinstance(part, TextPart) and part.content:
                transcript.append({"assistant_text": part.content})
    timing = await asyncio.to_thread(_session_note_timeline, session)
    evidence = {
        "episode_number": episode_number,
        "episode_result": session.status,
        "game_actions": session.engine.turn,
        "note_from_previous_episodes": prior_note,
        "current_scratchpad": memory.text,
        "current_episode_transcript": transcript,
        "note_and_continuation_timeline": timing,
    }
    reflection_prompts = load_experiment_settings().prompts.reflection
    instructions = reflection_prompts.standard.strip()
    if episode_reviews is not None:
        # Carry compact timing facts into later episodes without duplicating every note.
        episode_reviews[-1]["note_timing"] = [
            {key: value for key, value in event.items() if key != "text"} for event in timing
        ]
        evidence["all_episode_summaries_and_reflections"] = episode_reviews
        instructions = reflection_prompts.whole_trial.strip()
        if allow_quit:
            instructions += " " + reflection_prompts.whole_trial_allow_quit.strip()
        else:
            instructions = instructions.replace(
                "Victory and existing abandonment are final; do not reopen them.",
                "Victory is final; do not reopen it.",
            )
    instructions += " " + reflection_prompts.note_timing_guidance.strip()
    prompt = json.dumps(evidence, ensure_ascii=False)
    playback = RecordPlayback(session.store, session.episode_id, attempt, stop_after_note=True)
    agent = Agent(
        model,
        instructions=instructions,
        output_type=str,
        retries=0,
        capabilities=[playback],
    )
    if instrument:
        agent.instrument = True
    register(
        agent,
        session,
        memory,
        counter,
        deadline=deadline,
        reflection_only=True,
        whole_trial_reflection=episode_reviews is not None,
        allow_quit=allow_quit,
        max_tool_requests=max_tool_requests,
        reflection_record=episode_reviews[-1] if episode_reviews is not None else None,
    )
    started = time.monotonic()
    seconds = deadline - started
    usage = RunUsage()
    result = None
    failures = 0
    if seconds <= 0:
        await asyncio.to_thread(
            session.store.append,
            "episode_reflection",
            episode_id=session.episode_id,
            status="budget",
        )
        if episode_reviews is not None:
            episode_reviews[-1]["reflection_status"] = "budget"
        return usage, failures
    await asyncio.to_thread(
        session.store.append, "reflection_request", episode_id=session.episode_id, prompt=prompt
    )
    try:
        with bind_request_context(deadline=deadline if math.isfinite(deadline) else None):
            result = await agent.run(
                prompt,
                usage=usage,
                usage_limits=UsageLimits(
                    request_limit=1, tool_calls_limit=1, total_tokens_limit=None
                ),
                timeout=seconds if math.isfinite(seconds) else None,
            )
    except StoreError:
        raise
    except DeadlineExceededError:
        if episode_reviews is not None:
            episode_reviews[-1]["reflection_status"] = "budget"
        if not session.store.failed:
            await asyncio.to_thread(
                session.store.append,
                "episode_reflection",
                episode_id=session.episode_id,
                status="budget",
            )
        return usage, failures
    except Exception as error:
        failures = 1
        errors.append(f"Reflection: {error!r}"[:200])
        await asyncio.to_thread(
            session.store.append,
            "provider_error",
            episode_id=session.episode_id,
            attempt=attempt,
            error_kind="reflection",
            error=repr(error)[:500],
        )
    if not session.store.failed:
        await asyncio.to_thread(
            record_usage, session, attempt, started, usage, result, completed=result is not None
        )
        await asyncio.to_thread(
            session.store.append,
            "episode_reflection",
            episode_id=session.episode_id,
            status="saved" if playback.note_written else "missing",
            **(
                {"reflection": episode_reviews[-1].get("reflection")}
                if episode_reviews is not None
                else {}
            ),
        )
        if episode_reviews is not None:
            episode_reviews[-1].update(
                reflection_status="saved" if playback.note_written else "missing",
            )
            episode_reviews[-1].setdefault(
                "reflection", memory.text if playback.note_written else None
            )
    return usage, failures


def reflect(
    model,
    session: RunSession,
    memory: Memory,
    counter: ToolCounter,
    history: list[ModelMessage],
    prior_note: str,
    errors: list[str],
    *,
    attempt: int,
    deadline: float,
    instrument: bool,
    episode_reviews: list[dict] | None = None,
    episode_number: int = 1,
    allow_quit: bool = False,
    max_tool_requests: int | None = None,
) -> tuple[RunUsage, int]:
    """Make one reflection request with only the scratchpad tool available."""
    return asyncio.run(
        reflect_async(
            model,
            session,
            memory,
            counter,
            history,
            prior_note,
            errors,
            attempt=attempt,
            deadline=deadline,
            instrument=instrument,
            episode_reviews=episode_reviews,
            episode_number=episode_number,
            allow_quit=allow_quit,
            max_tool_requests=max_tool_requests,
        )
    )
