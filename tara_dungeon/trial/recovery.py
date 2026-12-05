"""Read verified episode boundaries without modifying the original evidence bundle."""

import json
import os
from pathlib import Path

from tara_dungeon.sandbox.store import AnchorLedger, canonical, sha256, verify


MATCH_FIELDS = (
    "trial_id",
    "scenario_sha256",
    "condition_sha256",
    "model",
    "budget",
    "protocol",
    "initial_prompt",
    "player_guide",
)


def _load_recovery(bundle: Path, anchors: AnchorLedger, expected: dict) -> dict:
    """Restore a completed boundary; an unfinished episode is replayed from its start.

    Global ceilings are deliberately unsupported until partial provider usage can
    be conservatively accounted for. Current learning configs have no such ceilings.
    """
    if any(
        expected["budget"].get(k) is not None
        for k in ("seconds", "tokens", "model_requests", "tool_requests")
    ):
        raise ValueError("Resume currently requires unlimited trial-wide resource budgets")
    check = verify(bundle, anchors)
    if check.status == "corrupt":
        raise ValueError(f"Cannot resume corrupt evidence: {check.problems}")
    anchor = anchors.read(bundle.name)
    assert anchor is not None
    frames = []
    with (bundle / "operations.jsonl").open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                break
            frame = json.loads(line)
            if frame["seq"] > anchor["seq"]:
                break
            frames.append(frame)
    manifest = frames[0]["manifest"]
    for key in MATCH_FIELDS:
        if manifest.get(key) != expected.get(key):
            raise ValueError(f"Resume configuration differs: {key}")
    if frames[-1]["kind"] == "seal":
        summary = frames[-1]["summary"]
        if summary.get("outcome") in ("win", "quit", "death"):
            raise ValueError("This trial has already finished; start a new trial instead")
    initial = manifest.get("recovery", {}).get("state", {})
    state = {
        "episodes": 0,
        "model_requests": 0,
        "tokens": 0,
        "tool_requests": 0,
        "actions": 0,
        "write_attempts": 0,
        "applied_edits": 0,
        "provider_errors": 0,
        "memory": "",
        "last_episode_status": None,
        "wall_seconds": 0.0,
        **initial,
    }
    memory = state["memory"]
    usage_requests = usage_tokens = usage_seconds = tools = providers = 0
    files_protocol = manifest.get("protocol") in (
        "files-v1",
        "files-v2",
        "files-v3",
        "files-v4",
        "files-v5",
        "files-v6",
        "files-v7",
        "files-v8",
        "files-v9",
        "files-v10",
        "files-v11",
        "files-v12",
    )
    latest_start = None
    retry_authorized = False
    for frame in frames:
        kind = frame["kind"]
        if kind == "episode_start":
            latest_start = frame["episode_id"]
            retry_authorized = False
            usage_requests = usage_tokens = tools = providers = 0
            usage_seconds = 0.0
        elif kind == "intent":
            op = frame["op"]
            if op in (
                (
                    "observe",
                    "action",
                    "quit_trial",
                    "abandon",
                    "abandon_request",
                    "confirm_abandon",
                    "episode_decision",
                    "rejected_action",
                    "file_access",
                )
                if files_protocol
                else (
                    "observe",
                    "action",
                    "quit_trial",
                    "read_character",
                    "write_character",
                    "write_memory",
                )
            ):
                tools += 1
        elif kind == "commit" and frame["op"] == "episode_decision":
            retry_authorized = frame["result"].get("try_again", False)
        elif kind == "commit" and frame["op"] == "write_memory":
            memory = frame["result"]["text"]
        elif kind == "model_usage":
            usage_requests += frame["requests"]
            usage_tokens += frame["total_tokens"]
            usage_seconds += frame["wall_seconds"]
        elif kind == "provider_error":
            providers += 1
        elif kind == "episode_end":
            summary = frame["summary"]
            if summary.get("status") == "won" or summary.get("trial_quit"):
                raise ValueError("A completed episode already won or quit this trial")
            if (
                expected.get("protocol")
                in ("files-v7", "files-v8", "files-v9", "files-v10", "files-v11", "files-v12")
                and not retry_authorized
            ):
                raise ValueError(
                    "Cannot resume past an episode without saved lessons and an accepted retry"
                )
            state["episodes"] += 1
            state["model_requests"] += usage_requests
            state["tokens"] += usage_tokens
            state["tool_requests"] += tools
            state["provider_errors"] += providers
            state["wall_seconds"] += usage_seconds
            state["actions"] += summary["actions"]
            state["write_attempts"] += summary["instrumented_write_attempts"]
            state["applied_edits"] += summary["observed_modifications"]
            state["last_episode_status"] = summary["status"]
            state["memory"] = memory
            latest_start = None
    if (
        expected.get("protocol")
        in ("files-v7", "files-v8", "files-v9", "files-v10", "files-v11", "files-v12")
        and latest_start is not None
    ):
        raise ValueError("Cannot discard a partial files-v7 episode and bypass saving its lessons")
    if state["episodes"] >= expected["budget"]["episodes"]:
        raise ValueError("All configured episodes are already complete")
    return {
        "source_bundle": str(bundle.resolve()),
        "source_anchor": anchor,
        "state": state,
        "restart_episode": state["episodes"] + 1,
        "discarded_partial_episode": latest_start,
        "policy": "completed-episode boundary; partial episode and its memory discarded",
        "state_sha256": sha256(canonical(state)),
    }


def load_recovery(bundle: Path, anchors: AnchorLedger, expected: dict) -> dict:
    """Hold a shared lock while verifying, rejecting a still-running source writer."""
    if os.name != "posix":
        raise ValueError("Resume currently supports macOS and Linux")
    import fcntl

    with (bundle / "operations.jsonl").open("rb") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Source trial is still running; stop it before resuming") from error
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        if manifest.get("status") == "open" and manifest.get("runner_lock") != "flock-v1":
            raise ValueError("Unsealed legacy run has no writer lock; cannot safely resume")
        return _load_recovery(bundle, anchors, expected)
