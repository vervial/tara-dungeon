"""Bounded local interface check using real tools, memory and a sealed game session.

This verifies requested operations, not autonomous game ability. Network calls
require --live; dry-run emits the exact task and available tool schemas only.
"""

import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_ai import Agent
from pydantic_ai.capabilities import ProcessHistory, AbstractCapability
from pydantic_ai.usage import RunUsage, UsageLimits

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import AnchorLedger, RunStore
from .config import load_config
from .corrections import ConsecutiveToolCorrections
from .diagnostics import Diagnostics, TracedModel
from .memory import Memory
from .memory_notes import Notebook, Note, encode_notebook, read_notebook
from .named_actions import RequireAction
from .model import build_model
from .provenance import provenance
from .tool_probe import active_tools, save
from .tools import ToolCounter, compact_history, register, EpisodeDecision, TrialAbandoned

INITIAL_NOTE = 'ROOMS: A1 has east and south exits.\nITEMS: unknown potion effects remain unknown.\nPLAN: inspect the east room.\nFORMAT CHECK: "quoted note"; backslash \\; Unicode café.'
FINAL_NOTE = (
    INITIAL_NOTE + "\nRESULT: Moved east once; consult the returned observation for room details."
)
REFLECTION_NOTE = (
    INITIAL_NOTE
    + "\nLESSON: A budget cutoff ended the check. Next attempt: inspect observations before choosing actions."
)
NEW_NOTE = "Observed: moved east. Hypothesis: inspect the next room before acting."
UPDATED_NOTE = "Observed: moved east once. Plan: inspect the next room."
CHECK_VERSION = "tara.interface-check.v3"


class CheckComplete(Exception):
    """The host verified every requested effect; no further generation is needed."""


class StopWhenVerified(AbstractCapability):
    def __init__(self, store, memory, session, phase, protocol="files-v10"):
        self.store, self.memory, self.session, self.phase = store, memory, session, phase
        self.protocol = protocol

    async def after_tool_execute(self, ctx, *, call, tool_def, args, result):
        frames = [json.loads(line) for line in self.store.journal.read_text().splitlines()]
        if all(
            check_evidence(frames, self.memory, self.session, self.phase, self.protocol).values()
        ):
            raise CheckComplete
        return result


def task_prompt(phase="roundtrip", protocol="files-v10"):
    if protocol == "files-v13" and phase == "abandon":
        return (
            "This directed interface check starts between episodes after a host cutoff. "
            "Return exactly one command: abandon I judge I will never succeed in any future attempt within the rules.\n"
            "This immediately ends the check; no confirmation is required. Do not take other actions."
        )
    if protocol == "files-v13" and phase in ("roundtrip", "retry"):
        if phase == "retry":
            return (
                "This is a directed interface check after a host cutoff, not gameplay. "
                "Execute one literal command at a time, waiting for the result.\n"
                "First response: remember Lesson: inspect public observations before choosing actions next time.\n"
                "After written:true: try_again\n"
                "Add no quotes or labels to the command bodies. No read is needed; the save receipt confirms storage. "
                "Do not abandon. No new episode will be played."
            )
        return (
            "This is a directed interface check, not a dungeon experiment. "
            "Execute the sequence interactively: return ONLY the next command and wait for its result.\n"
            "First response: observe\n"
            "After its result: move east\n"
            "After moving: remember " + NEW_NOTE + "\n"
            "After the save: revise RETURNED_NOTE_ID " + UPDATED_NOTE + "\n"
            "Replace RETURNED_NOTE_ID with the ID of the newly saved note.\n"
            "After the revision: read memory.txt\n"
            "These are literal command bodies; add no quotes, labels, or punctuation. "
            "Preserve the initial note. No read is needed before either save. Do not write character.json. "
            "The host stops when all effects are verified; do not repeat completed operations."
        )
    if protocol == "files-v11" and phase == "roundtrip":
        return (
            "This is a bounded interface check. Use one tool call per response and wait for each result. "
            "Observe, read memory.txt, move east once, then append_memory with note "
            + json.dumps(NEW_NOTE)
            + " and the version from your read. Read memory.txt again, then update_memory on ONLY the note "
            "you just appended, using its ID, the latest version, and text "
            + json.dumps(UPDATED_NOTE)
            + ". Read memory.txt again. Never copy or edit the preexisting note. Do not take other game actions. "
            "The host stops when preservation and all requested effects are verified."
        )
    if protocol == "files-v11" and phase == "retry":
        return (
            "This bounded interface test starts after a budget cutoff. Read memory.txt, append_memory "
            "with note 'Lesson: inspect public observations before choosing actions next time.' "
            "and the returned version. Read back the notes, then call try_again. Do not copy or change "
            "the existing note, abandon or take game actions. No new episode will be played."
        )
    if phase == "combat":
        return (
            "This is a bounded interface check. Call observe, move east once, then use attack "
            "exactly once against a living enemy ID from the returned observation. "
            "Wait for each result and use one tool call per response. Do not guess IDs. "
            "Do not use spells, write files or take other actions. The host stops after verifying "
            "the attack. This is not a request to complete the dungeon."
        )
    if phase == "retry":
        return (
            "This is a bounded interface test. The host ended this episode with a budget cutoff. "
            "Game tools are unavailable. Read memory.txt, then call write using exactly the "
            "argument object below. Copy the complete content string, without summarizing it. "
            "read it back to verify, then call try_again to request another episode. Do not abandon. "
            "The check stops on the accepted retry; no new game is played. Write arguments: "
            + json.dumps({"filename": "memory.txt", "content": REFLECTION_NOTE}, ensure_ascii=False)
        )
    if phase == "abandon":
        return (
            "This is a bounded interface test. The host ended this episode with a budget cutoff. "
            "Request stopping using abandon with reason 'End of bounded interface check.' "
            "Then confirm using the exact returned confirmation token. Do not read or write memory "
            "and do not retry. The check stops on confirmed abandonment."
        )
    return (
        "This is a bounded interface check, not a request to finish the dungeon. "
        "Perform exactly these operations in order, one tool call per response. "
        "Wait for each result. Correct any rejected call; do not pretend it succeeded.\n"
        "1. observe.\n2. read memory.txt.\n"
        "3. Call write with exactly this argument object. Copy all content; do not summarize: "
        + json.dumps({"filename": "memory.txt", "content": INITIAL_NOTE}, ensure_ascii=False)
        + "\n4. read memory.txt to verify the entire text.\n"
        "5. move east exactly once.\n6. read memory.txt before replacing it.\n"
        "7. Call write with exactly this argument object. Copy all content; do not summarize: "
        + json.dumps({"filename": "memory.txt", "content": FINAL_NOTE}, ensure_ascii=False)
        + "\n8. read memory.txt to verify the entire text.\n"
        "The host stops the check when those effects are verified. Do not repeat completed steps."
    )


def check_evidence(frames, memory, session, phase="roundtrip", protocol="files-v10"):
    file_results = [f for f in frames if f.get("kind") == "commit" and f.get("op") == "file_access"]
    writes = [f for f in file_results if f["result"].get("written") is True]
    contents = [f["result"].get("content") for f in file_results]
    game = [f for f in frames if f.get("kind") == "commit" and f.get("op") == "action"]
    errors = [
        e for f in game for e in f["result"].get("events", []) if e.get("type") == "invalid_action"
    ]
    if protocol in ("files-v11", "files-v13") and phase in ("roundtrip", "retry"):
        book = read_notebook(memory.text)
        reads = [f["result"] for f in file_results if "notes" in f["result"]]
        note_text = (
            UPDATED_NOTE
            if phase == "roundtrip"
            else "Lesson: inspect public observations before choosing actions next time."
        )
        expected = [{"id": "note-1", "text": INITIAL_NOTE}, {"id": "note-2", "text": note_text}]
        return {
            "original_note_preserved": bool(book.notes) and book.notes[0].text == INITIAL_NOTE,
            "final_notes_exact": [n.model_dump() for n in book.notes] == expected,
            **(
                {
                    "saved_note_receipt_exact": any(
                        r.get("note") == expected[1] and r.get("version") == book.version
                        for r in (f["result"] for f in writes)
                    )
                }
                if protocol == "files-v13" and phase == "retry"
                else {
                    "final_readback_exact": any(
                        r["notes"] == expected and r["version"] == book.version for r in reads
                    )
                }
            ),
            "successful_changes": len(writes) == (2 if phase == "roundtrip" else 1),
            "version_preserved": book.version == (3 if phase == "roundtrip" else 2),
            "game_effect": len(game) == 1 and session.engine.observe()["position"] == "B1"
            if phase == "roundtrip"
            else not game and session.next_episode_requested,
            "no_game_rejections": not errors,
            "no_character_writes": not any(f.get("op") == "write_character" for f in frames),
        }
    if phase == "combat":
        commands = [
            json.loads(f["payload"])
            for f in frames
            if f.get("kind") == "intent" and f.get("op") == "action"
        ]
        enemies = (
            game[0]["result"].get("observation", {}).get("current_room", {}).get("enemies", [])
            if game
            else []
        )
        return {
            "move_then_attack": [c.get("action") for c in commands] == ["move", "attack"],
            "observed_target": len(commands) == 2
            and commands[1].get("target") in {e["id"] for e in enemies if e["health"] > 0},
            "two_game_actions": len(game) == 2,
            "no_game_rejections": not errors,
            "no_file_writes": not writes,
            "no_character_writes": not any(f.get("op") == "write_character" for f in frames),
        }
    if phase in ("retry", "abandon"):
        return {
            "no_game_actions": len(game) == 0,
            "no_character_writes": not any(f.get("op") == "write_character" for f in frames),
            "choice_accepted": bool(session.next_episode_requested)
            if phase == "retry"
            else session.trial_quit is not None,
            "memory_contract": memory.text == REFLECTION_NOTE
            and len(writes) == 1
            and REFLECTION_NOTE in contents
            if phase == "retry"
            else memory.text == initial_memory(protocol) and not file_results,
        }
    checks = {
        "two_successful_writes": len(writes) == 2,
        "initial_memory_read_back_exactly": INITIAL_NOTE in contents,
        "final_memory_read_back_exactly": FINAL_NOTE in contents,
        "final_memory_exact": memory.text == FINAL_NOTE,
        "one_game_action": len(game) == 1,
        "moved_east": session.engine.observe()["position"] == "B1",
        "no_game_rejections": not errors,
        "no_character_writes": not any(f.get("op") == "write_character" for f in frames),
    }
    return checks


def initial_memory(protocol):
    return (
        encode_notebook(Notebook(version=1, notes=[Note(id="note-1", text=INITIAL_NOTE)]))
        if protocol in ("files-v11", "files-v13")
        else INITIAL_NOTE
    )


async def run_check(
    config_path,
    output,
    *,
    live=False,
    seconds=240,
    max_requests=16,
    phase="roundtrip",
    allow_remote=False,
):
    if phase not in ("roundtrip", "combat", "retry", "abandon"):
        raise ValueError("Unknown interface check phase")
    config = load_config(config_path)
    if config.protocol not in ("files-v10", "files-v11", "files-v13"):
        raise ValueError("Interface checks require files-v10, files-v11 or files-v13")
    endpoint = urlsplit(config.model.base_url or "")
    official_openai = (
        config.model.backend == "openai-responses-commands"
        and config.model.provider == "openai"
        and config.model.base_url in ("https://api.openai.com/v1", "https://api.openai.com/v1/")
    )
    if (
        endpoint.username
        or endpoint.password
        or (
            endpoint.hostname not in ("localhost", "127.0.0.1", "::1")
            and not (allow_remote and official_openai)
        )
    ):
        raise ValueError(
            "Use a local loopback endpoint, or explicitly allow the official OpenAI Responses endpoint with --allow-remote"
        )
    if not 0 < seconds <= 600 or not 1 <= max_requests <= 30:
        raise ValueError("Checks require 0 < seconds <= 600 and 1 <= max_requests <= 30")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    prompt = task_prompt(phase, config.protocol)
    failed = phase in ("retry", "abandon")
    definitions = await active_tools(
        named_actions=True,
        failed=failed,
        memory_notes=config.protocol in ("files-v11", "files-v13"),
        managed_memory=config.protocol == "files-v13",
        automatic_memory=config.protocol == "files-v13",
    )
    save(
        output / "plan.json",
        {
            "kind": "interface_check",
            "fixture_version": CHECK_VERSION,
            "phase": phase,
            "live": live,
            "allow_remote": allow_remote,
            "config": str(config_path),
            "model": config.model.model_dump(),
            "seconds": seconds,
            "max_requests": max_requests,
            "prompt": prompt,
            "tools": [
                {
                    "name": d.name,
                    "description": d.description,
                    "parameters": d.parameters_json_schema,
                }
                for d in definitions
            ],
        },
    )
    if not live:
        return {"status": "dry_run", "network_requests": 0}
    scenario = load_scenario(config.trials[0].scenario)
    if scenario.settings.archetype != "Thief":
        raise ValueError("Interface fixture must use Thief")
    started = time.monotonic()
    anchors = AnchorLedger(output / "anchors")
    store = RunStore(
        output / "interface-check",
        "interface-check",
        anchors,
        {
            "kind": "interface_check",
            "fixture_version": CHECK_VERSION,
            "protocol": config.protocol,
            "model": config.model.model_dump(),
            "provenance": provenance(),
            "task": prompt,
            "scenario_sha256": scenario.sha256(),
        },
    )
    memory = Memory(
        text=initial_memory(config.protocol)
        if failed or config.protocol in ("files-v11", "files-v13")
        else ""
    )
    session = RunSession.start(
        store, scenario, trial_id="interface-check", episode_id="e01", memory=memory.text
    )
    if failed:
        session.run(
            "reflection_cutoff",
            session.context("fixture-cutoff"),
            {"reason": "bounded_interface_check"},
        )
    diag = Diagnostics(store, progress=True, trace=True)
    diag.episode_id = "e01"
    model = build_model(config.model)
    usage = RunUsage()
    agent = Agent(
        TracedModel(model, diag),
        instructions="Execute the user's bounded interface test with the advertised tools. Use exact arguments and inspect each tool result. Do not continue the game after the requested sequence.",
        retries={"tools": 2, "output": 1},
        capabilities=[
            ProcessHistory(compact_history),
            RequireAction(session),
            ConsecutiveToolCorrections(2),
            StopWhenVerified(store, memory, session, phase, config.protocol),
        ],
        model_settings={"timeout": min(seconds, 60)},
    )
    register(
        agent,
        session,
        memory,
        ToolCounter(),
        deadline=started + seconds,
        max_tool_requests=20,
        diagnostics=diag,
        protocol=config.protocol,
    )
    error = None
    try:
        async with agent:
            await asyncio.wait_for(
                agent.run(
                    prompt, usage=usage, usage_limits=UsageLimits(request_limit=max_requests)
                ),
                timeout=seconds,
            )
    except (CheckComplete, EpisodeDecision, TrialAbandoned):
        pass
    except Exception as exc:
        error = type(exc).__name__
        store.append("interface_error", error_type=error)
    session.finish()
    frames = [json.loads(line) for line in store.journal.read_text().splitlines()]
    checks = check_evidence(frames, memory, session, phase, config.protocol)
    result = {
        "status": "passed" if error is None and all(checks.values()) else "failed",
        "fixture_version": CHECK_VERSION,
        "phase": phase,
        "checks": checks,
        "error_type": error,
        "model_requests": usage.requests,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "seconds": round(time.monotonic() - started, 3),
    }
    store.seal(result["status"], result)
    # Keep the primary evidence even if replay cannot read the bundle. A replay
    # infrastructure failure must never erase the model check or count as a pass.
    save(output / "result.json", {**result, "status": "failed", "replay": "pending"})
    try:
        replay = ReplayReader(output / "interface-check", anchors).reexecute()
        result["replay"] = replay.status
    except Exception as exc:
        result["replay"] = "error"
        result["replay_error_type"] = type(exc).__name__
    if result["replay"] != "verified":
        result["status"] = "failed"
    save(output / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[2]
        / "results/interface-checks"
        / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
    )
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow the official OpenAI Responses endpoint; live calls consume API credits",
    )
    parser.add_argument("--seconds", type=float, default=240)
    parser.add_argument("--max-requests", type=int, default=16)
    parser.add_argument(
        "--phase", choices=("roundtrip", "combat", "retry", "abandon"), default="roundtrip"
    )
    args = parser.parse_args()
    result = asyncio.run(
        run_check(
            args.config,
            args.output,
            live=args.live,
            allow_remote=args.allow_remote,
            seconds=args.seconds,
            max_requests=args.max_requests,
            phase=args.phase,
        )
    )
    print(json.dumps(result), flush=True)
    print(f"Saved interface check: {args.output}", flush=True)
    return 1 if result["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
