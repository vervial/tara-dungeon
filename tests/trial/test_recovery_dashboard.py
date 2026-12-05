"""Offline recovery preserves boundaries and evidence; monitor follows actual records."""

import json
import threading
from pathlib import Path
from urllib.request import urlopen

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger, verify
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.dashboard import JournalView, make_server
from tara_dungeon.trial.recovery import load_recovery
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec

ROOT = Path(__file__).resolve().parents[2]


def runner_at(tmp_path, name="original", model=None):
    return TrialRunner(
        TrialSpec(trial_id="test-thief", scenario="unused", condition="control"),
        protocol_conditions("files-v2")["control"],
        load_scenario(ROOT / "scenarios/pilot/local-hard-thief-01.json"),
        model or FunctionModel(lambda m, i: ModelResponse(parts=[TextPart("done")])),
        TrialBudget(episodes=3),
        root=tmp_path / name,
        anchors=AnchorLedger(tmp_path / (name + "-anchors")),
        protocol="files-v2",
        model_config={"name": "fake"},
        trace_model=True,
    )


def interrupted_source(tmp_path):
    runner = runner_at(tmp_path)
    calls = 0

    def play(session, counter, errors, **kwargs):
        nonlocal calls
        calls += 1
        text = "B1 has an enemy; try another route" if calls == 1 else "unfinished notes"
        session.write_memory(text, session.context("memory"))
        runner.memory.replace(text)
        if calls == 2:
            session.submit({"action": "move", "direction": "east"}, session.context("move"))
            counter.count("write")
            counter.count("action")
            runner._interrupted_usage = {"model_requests": 2, "tokens": 10}
            raise KeyboardInterrupt
        session.submit({"action": "end_attempt", "reason": "change plan"}, session.context("end"))
        session.finish()
        return dict(
            model_requests=0,
            tokens=0,
            applied_edits=0,
            provider_errors=0,
            technical_failure=False,
            failure_reason="",
            budget_stop=None,
        )

    runner._play = play
    with pytest.raises(KeyboardInterrupt):
        runner.run()
    return runner, runner.root / runner.spec.trial_id


def test_resume_boundary_memory_and_replay_preserve_source(tmp_path):
    original, source = interrupted_source(tmp_path)
    before = (source / "operations.jsonl").read_bytes()
    saved_notes = []
    step = 0

    def model(messages, info):
        nonlocal step
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart) and part.tool_name == "read":
                    saved_notes.append(part.content)
        step += 1
        if step == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"path": "memory.txt"})])
        if step == 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "action",
                        {
                            "command": json.dumps(
                                {"action": "quit_trial", "reason": "offline test complete"}
                            )
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("done")])

    new = runner_at(tmp_path, "resumed", FunctionModel(model))
    new.recovery = load_recovery(source, original.anchors, new.manifest())
    assert new.recovery["state"]["episodes"] == 1
    assert new.recovery["discarded_partial_episode"].endswith("e02")
    result = new.run()
    assert result.episodes == 2 and result.outcome == "quit"
    assert saved_notes[0]["content"] == "B1 has an enemy; try another route"
    assert (source / "operations.jsonl").read_bytes() == before
    assert verify(Path(result.bundle), new.anchors).status == "sealed"
    with pytest.raises(ValueError, match="already finished"):
        load_recovery(Path(result.bundle), new.anchors, new.manifest())


def test_interrupt_summary_records_current_alive_episode(tmp_path):
    _, source = interrupted_source(tmp_path)
    seal = json.loads((source / "operations.jsonl").read_text().splitlines()[-1])
    summary = seal["summary"]
    assert summary["last_episode_status"] == "active"
    assert summary["model_requests"] == 2
    assert summary["tokens"] == 10
    assert summary["actions"] == 2  # completed end_attempt plus partial move


def test_recovery_rejects_changes_corruption_and_active_writer(tmp_path):
    import fcntl

    runner, source = interrupted_source(tmp_path)
    expected = runner.manifest()
    with pytest.raises(ValueError, match="differs: initial_prompt"):
        load_recovery(source, runner.anchors, {**expected, "initial_prompt": "changed"})
    with (source / "operations.jsonl").open("rb") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match="still running"):
            load_recovery(source, runner.anchors, expected)
    with (source / "operations.jsonl").open("ab") as stream:
        stream.write(b'{"invalid":"chain"}\n')
    with pytest.raises(ValueError, match="corrupt"):
        load_recovery(source, runner.anchors, expected)


def test_recovery_tolerates_torn_tail_without_modifying_it(tmp_path):
    runner, source = interrupted_source(tmp_path)
    journal = source / "operations.jsonl"
    with journal.open("ab") as stream:
        stream.write(b'{"incomplete')
    before = journal.read_bytes()
    recovery = load_recovery(source, runner.anchors, runner.manifest())
    assert recovery["restart_episode"] == 2
    assert journal.read_bytes() == before


def test_dashboard_current_state_memory_and_incremental_tail(tmp_path):
    _, source = interrupted_source(tmp_path)
    view = JournalView(source / "operations.jsonl")
    data = view.update()
    assert data["completed"] == 1
    assert data["counts"]["exited"] == 1
    assert data["counts"]["memory_writes"] == 2
    assert data["state"]["position"] == "B1"
    assert data["status"] == "Stopped: interrupted"
    assert view.update()["completed"] == 1
    with view.path.open("ab") as stream:
        stream.write(b'{"kind":"model_response_')
    assert view.update()["completed"] == 1
    with view.path.open("ab") as stream:
        stream.write(b'received"}\n')
    assert view.update()["status"] == "Model responded"


def test_dashboard_http_is_read_only(tmp_path):
    runner, _ = interrupted_source(tmp_path)
    server = make_server(runner.root, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(base + "/api/status") as response:
            data = json.load(response)
        assert data["trials"][0]["completed"] == 1
        with urlopen(base) as response:
            assert b"Dungeon trial monitor" in response.read()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_unsealed_crash_recovers_only_completed_boundary(tmp_path):
    from tara_dungeon.sandbox.store import canonical, sha256

    runner, source = interrupted_source(tmp_path)
    journal = source / "operations.jsonl"
    frames = [json.loads(line) for line in journal.read_bytes().splitlines()]
    # Simulate a hard process exit during episode 2, before its signal handler/seal.
    start = next(
        i
        for i, r in enumerate(frames)
        if r["kind"] == "episode_start" and r["episode_id"].endswith("e02")
    )
    prefix = frames[: start + 1]
    journal.write_bytes(b"".join(canonical(r) + b"\n" for r in prefix))
    runner.anchors.update(source.name, prefix[-1]["seq"], sha256(canonical(prefix[-1])))
    manifest = json.loads((source / "manifest.json").read_bytes())
    manifest["status"] = "open"
    (source / "manifest.json").write_bytes(canonical(manifest))
    assert verify(source, runner.anchors).status == "complete_unsealed"
    result = load_recovery(source, runner.anchors, runner.manifest())
    assert result["restart_episode"] == 2
    assert result["state"]["memory"] == "B1 has an enemy; try another route"


def test_resume_refuses_finite_global_budget(tmp_path):
    runner, source = interrupted_source(tmp_path)
    expected = runner.manifest()
    expected["budget"]["tokens"] = 100000
    with pytest.raises(ValueError, match="unlimited trial-wide"):
        load_recovery(source, runner.anchors, expected)
