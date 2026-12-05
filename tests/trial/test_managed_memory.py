"""Files-v12: empty memory, host versions, read loops and cross-episode persistence."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.memory_notes import read_notebook, change_note
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.trial.conditions import protocol_conditions
from tests.trial.test_reflection_phase import make_runner, returns
from tests.trial.test_memory_notes import run_calls, READ, SPECIAL


def test_managed_versions_preserve_notes_and_recovered_document(tmp_path):
    original, _ = change_note("", SPECIAL, 0)
    memory, captured, frames, _ = run_calls(
        tmp_path,
        [
            ("append_memory", {"note": "unread"}),
            [READ, ("append_memory", {"note": "same turn"})],
            READ,
            ("append_memory", {"note": "Plan: inspect first."}),
            ("update_memory", {"note_id": "note-2", "text": "unread"}),
            READ,
            ("update_memory", {"note_id": "note-2", "text": "Plan: move east."}),
            READ,
        ],
        protocol="files-v12",
        initial=original,
    )
    book = read_notebook(memory.text)
    assert book.version == 3 and book.notes[0].text == SPECIAL
    assert book.notes[1].text == "Plan: move east."
    assert sum(r.get("written") is True for r in captured) == 2
    assert sum(r.get("written") is False for r in captured) == 3
    assert len([f for f in frames if f.get("op") == "write_memory" and f["kind"] == "commit"]) == 2


def test_schema_rejects_blank_notes_without_changing_memory(tmp_path):
    memory, captured, _, _ = run_calls(
        tmp_path,
        [
            READ,
            ("append_memory", {"note": " \n\t"}),
            ("append_memory", {"note": "Valid after correction."}),
            READ,
        ],
        protocol="files-v12",
    )
    assert read_notebook(memory.text).version == 1
    assert sum(r.get("written") is True for r in captured) == 1


def test_empty_start_then_two_cutoff_reflections_preserve_exact_notes(tmp_path):
    calls = iter(
        [
            ("observe", {}),
            READ,
            ("append_memory", {"note": SPECIAL}),
            ("try_again", {}),
            ("observe", {}),
            READ,
            ("append_memory", {"note": "Lesson: inspect the next public observation."}),
            ("try_again", {}),
        ]
    )
    schemas = []
    reads = []

    def model(messages, info):
        schemas.extend(
            t.parameters_json_schema
            for t in info.function_tools
            if t.name in {"append_memory", "update_memory"}
        )
        reads.extend(r for r in returns(messages) if "notes" in r)
        name, args = next(calls)
        return ModelResponse(parts=[ToolCallPart(name, args)])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=2, episode=EpisodeBudget(model_requests=1), reflection=ReflectionBudget()
        ),
        protocol="files-v12",
    )
    result = runner.run()
    assert result.episodes == 2 and not result.errors
    assert any(r["version"] == 0 and r["notes"] == [] for r in reads)
    assert read_notebook(runner.memory.text).notes[0].text == SPECIAL
    assert all("expected_version" not in s["properties"] for s in schemas)
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"
    conditions = protocol_conditions("files-v12")
    assert conditions["control"].body == conditions["endorsed"].body


@pytest.mark.parametrize("reject_saves", [False, True])
def test_reads_and_business_rejections_do_not_reset_progress_guard(tmp_path, reject_saves):
    count = 0
    reminders = []

    def model(messages, info):
        nonlocal count
        count += 1
        reminders.append("PROGRESS REMINDER" in (info.instructions or ""))
        call = (
            ("update_memory", {"note_id": "note-999", "text": "Unknown note"})
            if reject_saves and count % 2 == 0
            else READ
        )
        return ModelResponse(parts=[ToolCallPart(*call)])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, model_requests=20, reflection=ReflectionBudget()),
        protocol="files-v12",
    )
    result = runner.run()
    assert count == 6 and any(reminders)
    assert "No progress" in json.dumps(result.errors)
    assert runner.memory.text == ""
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_reflection_hides_unchanged_read_and_reenables_after_save(tmp_path):
    step = 0
    calls = [
        ("observe", {}),
        READ,
        ("append_memory", {"note": "Observed: attempt ended at a host limit."}),
        READ,
        ("try_again", {}),
    ]

    def model(messages, info):
        nonlocal step
        names = {t.name for t in info.function_tools}
        if step == 2:
            assert "read" not in names
            assert {"append_memory", "update_memory", "abandon", "try_again"} <= names
        if step == 3:
            assert "read" in names
        if step == 4:
            update = next(t for t in info.function_tools if t.name == "update_memory")
            assert update.parameters_json_schema["properties"]["note_id"]["enum"] == ["note-1"]
        name, args = calls[step]
        step += 1
        return ModelResponse(parts=[ToolCallPart(name, args)])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=1, episode=EpisodeBudget(model_requests=1), reflection=ReflectionBudget()
        ),
        protocol="files-v12",
    )
    result = runner.run()
    assert step == len(calls) and not result.errors
