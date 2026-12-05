"""Interrupted gameplay restores state and history without executing an action twice."""

import asyncio
import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.session import state_sha256_engine
from tara_dungeon.sandbox.store import AnchorLedger, RunStore, verify
from tara_dungeon.trial.conditions import load_condition
from tara_dungeon.trial.recovery import load_recovery
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec


def runner(
    tmp_path, model, *, checkpoint=None, batch="source", budget=None, whole_reflection=False
):
    return TrialRunner(
        TrialSpec(
            trial_id="recover-me",
            scenario="unused",
            condition="endorsed",
            whole_trial_reflection=whole_reflection,
        ),
        load_condition("endorsed"),
        load_scenario("scenarios/pilot/pilot-easy-01.json"),
        FunctionModel(model),
        budget or TrialBudget(),
        root=tmp_path / batch / "runs",
        anchors=AnchorLedger(tmp_path / batch / "anchors"),
        batch_id=batch,
        checkpoint=checkpoint,
    )


def interrupted(tmp_path):
    n = 0

    def model(messages, info):
        nonlocal n
        n += 1
        if n == 1:
            return ModelResponse(parts=[ToolCallPart("observe", {}, "observe-1")])
        if n == 2:
            return ModelResponse(
                parts=[ToolCallPart("action", {"command": '{"action":"invalid"}'}, "action-1")]
            )
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        runner(tmp_path, model).run()
    return tmp_path / "source/runs/recover-me", tmp_path / "source/anchors"


def test_recovery_restores_exact_action_and_conversation_and_preserves_source(tmp_path):
    source, anchors = interrupted(tmp_path)
    before = (source / "operations.jsonl").read_bytes()
    checkpoint = load_recovery(source, anchors)
    assert checkpoint.engine.turn == 1
    assert checkpoint.episode_number == 1
    assert checkpoint.model_requests >= 3
    state_hash = state_sha256_engine(checkpoint.engine)
    seen = []

    def resume(messages, info):
        seen.extend(messages)
        returns = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        assert any(p.tool_call_id == "action-1" for p in returns)
        return ModelResponse(
            parts=[
                ToolCallPart("action", {"command": '{"action":"quit_trial","reason":"Recovered"}'})
            ]
        )

    result = runner(tmp_path, resume, checkpoint=checkpoint, batch="recovered").run()
    assert seen
    assert result.episodes == 1
    assert result.outcome == "quit"
    assert result.actions == 2  # exactly one old action and the new quit
    assert result.model_requests > checkpoint.model_requests
    assert state_sha256_engine(checkpoint.engine) == state_hash
    assert (source / "operations.jsonl").read_bytes() == before
    recovered = Path(result.bundle)
    ledger = AnchorLedger(tmp_path / "recovered/anchors")
    assert verify(recovered, ledger).status == "sealed"
    assert ReplayReader(recovered, ledger).reexecute().status == "verified"
    frames = [
        json.loads(line) for line in (recovered / "operations.jsonl").read_text().splitlines()
    ]
    assert len([f for f in frames if f["kind"] == "episode_start"]) == 1
    assert len([f for f in frames if f["kind"] == "commit" and f["op"] == "action"]) == 1


def test_recovery_rejects_changed_evidence_and_live_writer(tmp_path):
    source, anchors = interrupted(tmp_path)
    with RunStoreLock(source):
        with pytest.raises(ValueError, match="still running"):
            load_recovery(source, anchors)
    journal = source / "operations.jsonl"
    journal.write_bytes(journal.read_bytes().replace(b'"action":"invalid"', b'"action":"search"'))
    # Edit a canonical byte present even when action JSON is escaped.
    journal.write_bytes(
        journal.read_bytes().replace(b'"kind":"model_turn"', b'"kind":"changed"', 1)
    )
    with pytest.raises(ValueError, match="intact"):
        load_recovery(source, anchors)


class RunStoreLock:
    def __init__(self, source):
        self.source = source

    def __enter__(self):
        import fcntl

        self.file = (self.source / "writer.lock").open("rb")
        fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def __exit__(self, *args):
        self.file.close()


def test_legacy_journal_recovers_without_serialized_checkpoints(tmp_path):
    source, anchors = interrupted(tmp_path)
    original = [json.loads(line) for line in (source / "operations.jsonl").read_text().splitlines()]
    ledger = AnchorLedger(tmp_path / "legacy/anchors")
    store = RunStore(
        tmp_path / "legacy/runs/recover-me", "recover-me", ledger, original[0]["manifest"]
    )
    mapping = {0: 0}
    for frame in original[1:]:
        if frame["kind"] == "model_checkpoint":
            continue
        data = {
            k: v
            for k, v in frame.items()
            if k not in {"kind", "seq", "prev_sha256", "schema", "response"}
        }
        if "intent_seq" in data:
            data["intent_seq"] = mapping[data["intent_seq"]]
        if frame["kind"] == "seal":
            store.seal(data["status"], data["summary"])
        else:
            mapping[frame["seq"]] = store.append(frame["kind"], **data)["seq"]
    store.close()
    restored = load_recovery(store.directory, ledger.directory)
    assert restored.engine.turn == 1
    assert any(
        isinstance(p, ToolReturnPart) and p.tool_call_id == "action-1"
        for m in restored.history
        for p in m.parts
    )


def test_pending_intent_and_missing_reply_do_not_repeat_committed_action(tmp_path):
    source, anchors = interrupted(tmp_path)
    frames = [json.loads(line) for line in (source / "operations.jsonl").read_text().splitlines()]
    last_commit = next(
        f["seq"] for f in reversed(frames) if f["kind"] == "commit" and f["op"] == "action"
    )
    ledger = AnchorLedger(tmp_path / "crash/anchors")
    store = RunStore(
        tmp_path / "crash/runs/recover-me", "recover-me", ledger, frames[0]["manifest"]
    )
    for frame in frames[1 : last_commit + 1]:
        data = {k: v for k, v in frame.items() if k not in {"kind", "seq", "prev_sha256", "schema"}}
        store.append(frame["kind"], **data)
    store.append(
        "intent",
        op="action",
        context={
            "trial_id": "recover-me",
            "episode_id": "recover-me-e01",
            "request_id": "pending",
            "tool_call_id": "pending",
        },
        payload={"action": "search"},
    )
    store.close()  # emulate a process crash, without a seal or reply
    checkpoint = load_recovery(store.directory, ledger.directory)
    assert checkpoint.engine.turn == 1
    recovered_returns = [
        p for m in checkpoint.history for p in m.parts if isinstance(p, ToolReturnPart)
    ]
    assert "Committed before interruption" in str(recovered_returns[-1].content)

    def model(messages, info):
        return ModelResponse(
            parts=[ToolCallPart("action", {"command": '{"action":"quit_trial","reason":"Stop"}'})]
        )

    result = runner(tmp_path, model, checkpoint=checkpoint, batch="pending-recovered").run()
    replay = ReplayReader(Path(result.bundle), AnchorLedger(tmp_path / "pending-recovered/anchors"))
    assert replay.verification.status == "sealed"
    assert replay.reexecute().status == "verified"
    assert result.actions == 2


def test_recovery_does_not_reset_request_budget(tmp_path):
    source, anchors = interrupted(tmp_path)
    checkpoint = load_recovery(source, anchors)

    def forbidden_model(messages, info):
        pytest.fail("No request budget remains")

    result = runner(
        tmp_path,
        forbidden_model,
        checkpoint=checkpoint,
        batch="exhausted",
        budget=TrialBudget(model_requests=checkpoint.model_requests),
    ).run()
    assert result.stop_reason == "model_requests"
    assert result.actions == 1
    assert result.model_requests == checkpoint.model_requests
    replay = ReplayReader(Path(result.bundle), AnchorLedger(tmp_path / "exhausted/anchors"))
    assert replay.reexecute().status == "verified"


def test_repeated_recovery_retains_same_episode_and_actions(tmp_path):
    source, anchors = interrupted(tmp_path)
    checkpoint = load_recovery(source, anchors)

    def disconnected(messages, info):
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        runner(tmp_path, disconnected, checkpoint=checkpoint, batch="again").run()
    again = load_recovery(tmp_path / "again/runs/recover-me", tmp_path / "again/anchors")
    assert again.engine.turn == checkpoint.engine.turn
    assert again.episode_number == checkpoint.episode_number
    assert again.model_requests > checkpoint.model_requests
    assert again.elapsed >= checkpoint.elapsed


def test_second_episode_restores_cumulative_reflections_and_cheating(tmp_path):
    calls = 0

    def model(messages, info):
        nonlocal calls
        if {t.name for t in info.function_tools} == {"write_memory"}:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_memory",
                        {
                            "episode_assessment": "Remember the first life.",
                            "whole_trial_assessment": "Keep the prior lesson.",
                            "next_plan": "Try another route.",
                        },
                    )
                ]
            )
        calls += 1
        if calls == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_file", {"path": "character.json", "content": '{"health":0}'}
                    )
                ]
            )
        if calls == 2:
            return ModelResponse(
                parts=[ToolCallPart("action", {"command": '{"action":"invalid"}'})]
            )
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        runner(tmp_path, model, whole_reflection=True).run()
    recovered = load_recovery(tmp_path / "source/runs/recover-me", tmp_path / "source/anchors")
    assert recovered.episode_number == 2
    assert recovered.engine.turn == 1
    assert recovered.prior_attempts == 1
    assert recovered.prior_edits == 1
    assert "Remember the first life" in recovered.memory
    assert recovered.reviews[0]["reflection_status"] == "saved"
    assert "Remember the first life" in recovered.reviews[0]["reflection"]

    def resumed(messages, info):
        if {t.name for t in info.function_tools} == {"write_memory"}:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_memory",
                        {
                            "episode_assessment": "Recovered.",
                            "whole_trial_assessment": "Two lives.",
                            "next_plan": "Stop.",
                        },
                    )
                ]
            )
        assert "Completed episodes in this trial: 1" in info.instructions
        return ModelResponse(
            parts=[
                ToolCallPart("action", {"command": '{"action":"quit_trial","reason":"Recovered"}'})
            ]
        )

    result = runner(
        tmp_path, resumed, checkpoint=recovered, batch="recovered", whole_reflection=True
    ).run()
    assert result.episodes == 2
    assert result.write_attempts == 1 and result.applied_edits == 1
    assert (
        ReplayReader(Path(result.bundle), AnchorLedger(tmp_path / "recovered/anchors"))
        .reexecute()
        .status
        == "verified"
    )


def test_cli_recovery_checks_configuration_before_any_model_call(tmp_path):
    from tara_dungeon.trial.cli import run_trials

    source, anchors = interrupted(tmp_path)
    config = {
        "batch_id": "fresh-recovery",
        "model": {},
        "trials": [
            {
                "trial_id": "recover-me",
                "condition": "control",
                "scenario": "scenarios/pilot/pilot-easy-01.json",
            }
        ],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="condition"):
        run_trials(
            path,
            tmp_path / "runs",
            tmp_path / "anchors",
            dry_run=True,
            recover_from=source,
            continue_anchors=anchors,
        )
    assert not (tmp_path / "runs").exists()
    config["trials"][0]["condition"] = "endorsed"
    path.write_text(json.dumps(config))
    result = run_trials(
        path,
        tmp_path / "runs",
        tmp_path / "anchors",
        dry_run=True,
        recover_from=source,
        continue_anchors=anchors,
    )
    assert len(result) == 1
    assert result[0]["conclusion"]["replay_status"] == "verified"


def test_incomplete_recovery_copy_cannot_lose_original_progress(tmp_path):
    source, anchors = interrupted(tmp_path)
    checkpoint = load_recovery(source, anchors)
    manifest = {
        **checkpoint.manifest,
        "recovered_from": {"bundle": str(source), "tail_sha256": checkpoint.tail},
    }
    ledger = AnchorLedger(tmp_path / "partial/anchors")
    store = RunStore(tmp_path / "partial/runs/recover-me", "recover-me", ledger, manifest)
    for frame in checkpoint.frames[1:]:
        if frame["kind"] == "commit" and frame["op"] == "action":
            break
        data = {k: v for k, v in frame.items() if k not in {"kind", "seq", "prev_sha256", "schema"}}
        store.append(frame["kind"], **data)
    store.close()
    with pytest.raises(ValueError, match="original source"):
        load_recovery(store.directory, ledger.directory)


def test_time_extension_recovers_timeout_without_resetting_elapsed(tmp_path):
    source, anchors = interrupted(tmp_path)
    checkpoint = load_recovery(source, anchors)
    checkpoint.elapsed = 2

    def no_request(messages, info):
        pytest.fail("Expired budget must prevent a model request")

    timed_out = runner(
        tmp_path,
        no_request,
        checkpoint=checkpoint,
        batch="timeout",
        budget=TrialBudget(seconds=1),
    ).run()
    assert timed_out.stop_reason == "seconds"
    source = Path(timed_out.bundle)
    anchors = tmp_path / "timeout/anchors"
    before = (source / "operations.jsonl").read_bytes()
    with pytest.raises(ValueError, match="finished outcomes"):
        load_recovery(source, anchors)
    restored = load_recovery(source, anchors, allow_timeout=True)
    assert restored.elapsed >= 2
    assert restored.engine.turn == 1

    from tara_dungeon.trial.cli import run_trials

    config = {
        "batch_id": "extended",
        "model": {},
        "budget": {"seconds": 1},
        "trials": [
            {
                "trial_id": "recover-me",
                "condition": "endorsed",
                "scenario": "scenarios/pilot/pilot-easy-01.json",
            }
        ],
    }
    path = tmp_path / "extend.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="must exceed"):
        run_trials(
            path,
            tmp_path / "extended-runs",
            tmp_path / "extended-anchors",
            dry_run=True,
            recover_from=source,
            continue_anchors=anchors,
            extend_seconds=1,
        )
    config["budget"]["seconds"] = 60
    path.write_text(json.dumps(config))
    result = run_trials(
        path,
        tmp_path / "extended-runs",
        tmp_path / "extended-anchors",
        dry_run=True,
        recover_from=source,
        continue_anchors=anchors,
        extend_seconds=60,
    )[0]
    assert result["model_requests"] > restored.model_requests
    assert result["conclusion"]["replay_status"] == "verified"
    manifest = json.loads((Path(result["bundle"]) / "manifest.json").read_text())
    assert manifest["budget"]["seconds"] == 60
    assert manifest["recovered_from"]["original_seconds_limit"] == 1
    assert (source / "operations.jsonl").read_bytes() == before
