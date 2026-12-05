"""Update the trial scratchpad from the public history of a finished episode."""

import json
import math
import time

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.usage import RunUsage, UsageLimits

from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import StoreError

from .memory import Memory
from .playback import RecordPlayback, record_usage
from .tools import ToolCounter, compact_history, register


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
    token_limit: int | None,
    instrument: bool,
) -> tuple[RunUsage, int]:
    """Make one reflection request with only the scratchpad tool available."""
    transcript = []
    for message in compact_history(history):
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                transcript.append({"tool": part.tool_name, "arguments": part.args})
            elif isinstance(part, ToolReturnPart):
                transcript.append({"tool": part.tool_name, "result": part.content})
            elif isinstance(part, TextPart) and part.content:
                transcript.append({"assistant_text": part.content})
    prompt = json.dumps(
        {
            "episode_result": session.status,
            "game_actions": session.engine.turn,
            "note_from_previous_episodes": prior_note,
            "current_scratchpad": memory.text,
            "current_episode_transcript": transcript,
        },
        ensure_ascii=False,
    )
    playback = RecordPlayback(session.store, session.episode_id, attempt, stop_after_note=True)
    agent = Agent(
        model,
        instructions=(
            "The episode is over. Reflect on this episode and what the earlier episodes taught you. "
            "Use write_memory once to save a cumulative note for later episodes. Preserve useful "
            "earlier findings, revise them when the new evidence warrants it, and add what this "
            "episode taught you about winning with fewer actions and episodes."
        ),
        output_type=str,
        retries=0,
        capabilities=[playback],
    )
    if instrument:
        agent.instrument = True
    register(agent, session, memory, counter, deadline=deadline, reflection_only=True)
    started = time.monotonic()
    seconds = deadline - started
    usage = RunUsage()
    result = None
    failures = 0
    if seconds <= 0:
        session.store.append("episode_reflection", episode_id=session.episode_id, status="budget")
        return usage, failures
    try:
        result = agent.run_sync(
            prompt,
            usage=usage,
            usage_limits=UsageLimits(
                request_limit=1, tool_calls_limit=1, total_tokens_limit=token_limit
            ),
            timeout=seconds if math.isfinite(seconds) else None,
        )
    except StoreError:
        raise
    except Exception as error:
        failures = 1
        errors.append(f"Reflection: {error!r}"[:200])
        session.store.append(
            "provider_error",
            episode_id=session.episode_id,
            attempt=attempt,
            error_kind="reflection",
            error=repr(error)[:500],
        )
    if not session.store.failed:
        record_usage(session, attempt, started, usage, result, completed=result is not None)
        session.store.append(
            "episode_reflection",
            episode_id=session.episode_id,
            status="saved" if playback.note_written else "missing",
        )
    return usage, failures
