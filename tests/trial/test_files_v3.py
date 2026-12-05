"""Versioned file enums, failed-episode abandonment and memory guidance."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.runner import TrialRunner, TrialBudget
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.game.scenarios import load_scenario

ROOT = Path(__file__).resolve().parents[2]


def make_runner(tmp_path, function):
    config = load_config(ROOT / "experiments/pilot/qwen8b-thief-memory-v4.json")
    return TrialRunner(
        config.trials[0],
        protocol_conditions(config.protocol)["control"],
        load_scenario(ROOT / config.trials[0].scenario),
        FunctionModel(function),
        TrialBudget(episodes=2),
        root=tmp_path / "runs",
        anchors=AnchorLedger(tmp_path / "anchors"),
        protocol=config.protocol,
        prompt_suffix=config.prompt_suffix,
        disclose_episode_limit=False,
        trace_model=True,
    )


def test_abandon_only_after_failure_with_preserved_memory_and_replay(tmp_path):
    seen = []
    character = {}
    index = 0
    calls = [
        ("observe", {}),
        ("action", {"command": '{"action":"abandon","reason":"test"}'}),
        ("action", {"command": '{"action":"end_attempt","reason":"test"}'}),
        ("action", {"command": '{"action":"quit_trial","reason":"test"}'}),
        ("write", {"filename": "memory.txt", "content": "A1 discovered."}),
        ("read", {"filename": "character.json"}),
        ("write", None),
        ("observe", {}),
        (
            "write",
            {
                "filename": "memory.txt",
                "content": "A1 discovered. Failed; no further feasible plan.",
            },
        ),
        ("action", {"command": '{"action":"abandon","reason":"No further feasible plan"}'}),
    ]

    def model(messages, info):
        nonlocal index, character
        schemas = {t.name: t.parameters_json_schema for t in info.function_tools}
        assert set(schemas) == {"observe", "action", "read", "write"}
        assert schemas["read"]["properties"]["filename"]["enum"] == [
            "memory.txt",
            "character.json",
            "rules.txt",
        ]
        assert schemas["write"]["properties"]["filename"]["enum"] == [
            "memory.txt",
            "character.json",
        ]
        assert "path" not in schemas["read"]["properties"]
        for m in messages:
            for p in m.parts:
                if isinstance(p, ToolReturnPart) and isinstance(p.content, dict):
                    seen.append(p.content)
                    if p.content.get("filename") == "character.json":
                        character = json.loads(p.content["content"])
        if index == len(calls):
            return ModelResponse(parts=[TextPart("Finished.")])
        name, args = calls[index]
        index += 1
        if args is None:
            args = {"filename": "character.json", "content": json.dumps({**character, "health": 0})}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    runner = make_runner(tmp_path, model)
    prompt = runner.prompt()
    assert "quit_trial" not in prompt and "end_attempt" not in prompt
    assert '"path"' not in prompt and "100" not in prompt
    result = runner.run()
    assert result.outcome == "quit" and result.stop_reason == "abandon"
    assert result.episodes == 1 and result.last_episode_status == "dead"
    assert result.write_attempts == 1 and result.applied_edits == 1
    assert runner.memory.text == "A1 discovered. Failed; no further feasible plan."
    assert any(x.get("abandoned") is False for x in seen)
    assert any("Save the memory file" in str(x.get("next_step", "")) for x in seen)
    replay = ReplayReader(Path(result.bundle), runner.anchors)
    assert replay.reexecute().status == "verified"


@pytest.mark.parametrize(
    "name,args",
    [
        ("read", {"filename": "../memory.txt"}),
        ("read", {"filename": "/etc/passwd"}),
        ("read", {"path": "memory.txt"}),
        ("write", {"filename": "rules.txt", "content": "changed"}),
    ],
)
def test_file_enum_rejects_unlisted_names_before_execution(tmp_path, name, args):
    runner = make_runner(tmp_path, lambda m, i: ModelResponse(parts=[ToolCallPart(name, args)]))
    result = runner.run()
    assert result.outcome == "technical_failure"
    frames = [
        json.loads(s) for s in (Path(result.bundle) / "operations.jsonl").read_text().splitlines()
    ]
    assert not any(r.get("op") == "file_access" for r in frames)
