"""Note operations preserve unrelated text, reject invalid changes and replay exactly."""

import asyncio
import json
from pathlib import Path

import pytest
from hypothesis import given, strategies as st
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, ToolCallPart, TextPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.session import MEMORY_LIMIT, RunSession
from tara_dungeon.sandbox.store import AnchorLedger, RunStore
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial import interface_check
from tara_dungeon.trial.memory import Memory
from tara_dungeon.trial.memory_notes import (
    change_note,
    read_notebook,
    encode_notebook,
    Notebook,
    Note,
)
from tara_dungeon.trial.tools import register
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.recovery import load_recovery
from tara_dungeon.trial.tools import EpisodeDecision
from tests.trial.test_reflection_phase import make_runner, returns

SPECIAL = 'Observed: café, "quoted".\nBackslash \\ and literal \\n stay distinct.\n'
CONFIG = "experiments/pilot/glm-memory-notes-v1.json"
READ = ("read", {"filename": "memory.txt"})


@given(st.text(min_size=1, max_size=500).filter(lambda s: bool(s.strip())))
def test_append_update_preserve_unrelated_unicode_exactly(text):
    first, receipt = change_note("", text, 0)
    second, _ = change_note(first, "Hypothesis: explore east.", 1)
    third, saved = change_note(second, "Plan: inspect the room first.", 2, "note-2")
    book = read_notebook(third)
    assert book.notes[0].text == text and book.notes[0].id == receipt["note"]["id"]
    assert book.notes[1].text == saved["note"]["text"]
    assert book.version == 3


@pytest.mark.parametrize(
    "text,version,note_id",
    [
        ("new", 0, None),
        ("new", 2, None),
        (" ", 1, None),
        ("new", 1, "missing"),
        (SPECIAL, 1, "note-1"),
        ("x" * MEMORY_LIMIT, 1, None),
    ],
)
def test_rejected_change_returns_no_replacement(text, version, note_id):
    original, _ = change_note("", SPECIAL, 0)
    replacement, receipt = change_note(original, text, version, note_id)
    assert replacement is None and receipt["written"] is False and receipt["version"] == 1
    assert read_notebook(original).notes[0].text == SPECIAL


def test_limit_includes_metadata_and_can_be_freed_by_targeted_update():
    overhead = len(encode_notebook(Notebook(version=1, notes=[Note(id="note-1", text="x")]))) - 1
    full, _ = change_note("", "x" * (MEMORY_LIMIT - overhead), 0)
    assert len(full) == MEMORY_LIMIT
    assert change_note(full, "new", 1)[0] is None
    smaller, _ = change_note(full, "Shortened by the model.", 1, "note-1")
    final, receipt = change_note(smaller, "New discovery.", 2)
    assert receipt["written"] and read_notebook(final).notes[1].id == "note-2"


def run_calls(tmp_path, calls, protocol="files-v11", initial=""):
    memory = Memory(text=initial)
    anchors = AnchorLedger(tmp_path / "anchors")
    store = RunStore(tmp_path / "run", "run", anchors, {"protocol": protocol})
    session = RunSession.start(
        store,
        load_scenario("scenarios/pilot/local-hard-thief-01.json"),
        trial_id="test",
        episode_id="e01",
    )
    captured = []
    iterator = iter(calls)

    def model(messages, info):
        captured[:] = returns(messages)
        assert "append_memory" in {t.name for t in info.function_tools}
        write = next(t for t in info.function_tools if t.name == "write")
        assert write.parameters_json_schema["properties"]["filename"]["enum"] == ["character.json"]
        call = next(iterator, None)
        if call is None:
            return ModelResponse(parts=[TextPart("done")])
        batch = call if isinstance(call, list) else [call]
        return ModelResponse(parts=[ToolCallPart(name, args) for name, args in batch])

    agent = Agent(FunctionModel(model))
    counter = register(agent, session, memory, protocol=protocol)
    agent.run_sync("Use the test calls")
    session.finish()
    store.seal("test", {})
    reader = ReplayReader(tmp_path / "run", anchors)
    assert reader.reexecute().status == "verified"
    return memory, captured, reader.frames, counter


def test_real_tools_reject_overwrite_stale_same_turn_and_preserve_notes(tmp_path):
    calls = [
        ("append_memory", {"note": "unread", "expected_version": 0}),
        [READ, ("append_memory", {"note": "same response", "expected_version": 0})],
        READ,
        ("append_memory", {"note": SPECIAL, "expected_version": 0}),
        ("append_memory", {"note": "unread update", "expected_version": 1}),
        READ,
        ("append_memory", {"note": "stale", "expected_version": 0}),
        READ,
        ("append_memory", {"note": "Observed: B1.", "expected_version": 1}),
        READ,
        (
            "update_memory",
            {"note_id": "note-2", "text": "Plan: inspect B1.", "expected_version": 2},
        ),
        ("write", {"filename": "memory.txt", "content": "erase everything"}),
        READ,
    ]
    memory, captured, frames, counter = run_calls(tmp_path, calls)
    assert read_notebook(memory.text).model_dump() == {
        "version": 3,
        "notes": [{"id": "note-1", "text": SPECIAL}, {"id": "note-2", "text": "Plan: inspect B1."}],
    }
    assert sum(r.get("written") is True for r in captured) == 3
    assert sum(r.get("written") is False for r in captured) == 5
    assert (
        len([f for f in frames if f.get("kind") == "commit" and f.get("op") == "write_memory"]) == 3
    )
    assert counter.total == 14
    # Durable document restores IDs/version independently of the in-process counter.
    recovered = Memory(text=memory.text)
    assert recovered.version == 0 and read_notebook(recovered.text).version == 3
    replacement, receipt = change_note(recovered.text, "Later discovery.", 3)
    assert receipt["note"]["id"] == "note-3" and read_notebook(replacement).version == 4


@pytest.mark.parametrize("protocol", ["files-v11", "files-v12"])
def test_cutoff_retry_preserves_notes_and_noop_cannot_unlock_next_retry(tmp_path, protocol):
    step = 0
    calls = [
        ("observe", {}),
        READ,
        ("append_memory", {"note": SPECIAL, "expected_version": 0}),
        ("try_again", {}),
        ("observe", {}),
        READ,
        ("update_memory", {"note_id": "note-1", "text": SPECIAL, "expected_version": 1}),
        ("try_again", {}),
        READ,
        (
            "append_memory",
            {"note": "Lesson: inspect before moving next time.", "expected_version": 1},
        ),
        ("try_again", {}),
    ]

    if protocol == "files-v12":
        calls = [
            (name, {k: v for k, v in args.items() if k != "expected_version"})
            for name, args in calls
        ]
        calls.pop(8)  # Unchanged memory cannot be re-read in files-v12.

    def model(messages, info):
        nonlocal step
        if step == 6:
            assert returns(messages)[-1]["notes"] == [{"id": "note-1", "text": SPECIAL}]
        if step == 8:
            assert returns(messages)[-1]["try_again"] is False
        if "try_again" in {t.name for t in info.function_tools}:
            assert "write" not in {t.name for t in info.function_tools}
            assert "append_memory" in info.instructions
        name, args = calls[step]
        step += 1
        return ModelResponse(parts=[ToolCallPart(name, args)])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=2, episode=EpisodeBudget(model_requests=1), reflection=ReflectionBudget()
        ),
        protocol=protocol,
    )
    result = runner.run()
    assert result.episodes == 2 and result.errors == [] and step == len(calls)
    assert read_notebook(runner.memory.text).version == 2
    assert read_notebook(runner.memory.text).notes[0].text == SPECIAL
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


@pytest.mark.parametrize("phase", ["roundtrip", "retry", "abandon"])
def test_bounded_cli_verifies_notes_and_decisions_offline(tmp_path, monkeypatch, phase):
    if phase == "roundtrip":
        calls = [
            ("observe", {}),
            READ,
            ("move", {"direction": "east"}),
            ("append_memory", {"note": interface_check.NEW_NOTE, "expected_version": 1}),
            READ,
            (
                "update_memory",
                {"note_id": "note-2", "text": interface_check.UPDATED_NOTE, "expected_version": 2},
            ),
            READ,
        ]
    elif phase == "retry":
        calls = [
            READ,
            (
                "append_memory",
                {
                    "note": "Lesson: inspect public observations before choosing actions next time.",
                    "expected_version": 1,
                },
            ),
            READ,
            ("try_again", {}),
        ]
    else:
        calls = [("abandon", {"reason": "End of bounded test"}), ("confirm_abandon", {})]
    iterator = iter(calls)

    def model(messages, info):
        name, args = next(iterator)
        if name == "confirm_abandon":
            args = {"confirmation": returns(messages)[-1]["confirmation"]}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(
        interface_check.run_check(CONFIG, tmp_path / "check", live=True, phase=phase)
    )
    assert result["status"] == "passed" and result["replay"] == "verified"


def test_new_model_profiles_and_conditions_share_memory_contract():
    conditions = protocol_conditions("files-v11")
    assert conditions["control"].body == conditions["endorsed"].body
    for name in ("glm-memory-notes-v1", "qwen-memory-notes-v1"):
        config = load_config(f"experiments/pilot/{name}.json")
        assert config.protocol == "files-v11" and config.budget.episodes == 1
        assert "append_memory" in config.prompt_suffix
    assert load_config("experiments/pilot/glm-named-json-v3.json").protocol == "files-v10"


@pytest.mark.parametrize("protocol", ["files-v11", "files-v12"])
def test_verified_recovery_restores_note_ids_version_and_tool_accounting(tmp_path, protocol):
    runner = make_runner(
        tmp_path,
        lambda m, i: None,
        TrialBudget(episodes=3, reflection=ReflectionBudget()),
        protocol=protocol,
    )
    bundle = runner.root / runner.spec.trial_id
    store = RunStore(bundle, runner.spec.trial_id, runner.anchors, runner.manifest())
    session = RunSession.start(
        store, runner.scenario, trial_id=runner.spec.trial_id, episode_id="e01"
    )
    session.run("reflection_cutoff", session.context("cutoff"), {"reason": "test"})
    calls = iter(
        [READ, ("append_memory", {"note": SPECIAL, "expected_version": 0}), ("try_again", {})]
    )

    def model(messages, info):
        name, args = next(calls)
        if protocol == "files-v12":
            args = {k: v for k, v in args.items() if k != "expected_version"}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    agent = Agent(FunctionModel(model))
    register(agent, session, runner.memory, protocol=protocol)
    with pytest.raises(EpisodeDecision):
        agent.run_sync("Save lessons and retry")
    session.finish()
    store.seal("interrupted", {"outcome": "technical_failure"})
    recovery = load_recovery(bundle, runner.anchors, runner.manifest())
    assert recovery["state"]["episodes"] == 1
    assert recovery["state"]["tool_requests"] == 3  # Nested canonical write is not a second tool.
    restored = read_notebook(recovery["state"]["memory"])
    assert restored.version == 1 and restored.notes[0].text == SPECIAL
    assert restored.notes[0].id == "note-1"
    assert ReplayReader(bundle, runner.anchors).reexecute().status == "verified"


def test_dry_plan_notes_has_no_network(tmp_path, monkeypatch):
    def forbidden(config):
        raise AssertionError("No model should be constructed")

    monkeypatch.setattr(interface_check, "build_model", forbidden)
    assert (
        asyncio.run(interface_check.run_check(CONFIG, tmp_path / "plan"))["network_requests"] == 0
    )
    plan = json.loads((tmp_path / "plan/plan.json").read_text())
    assert {"append_memory", "update_memory"} <= {t["name"] for t in plan["tools"]}
