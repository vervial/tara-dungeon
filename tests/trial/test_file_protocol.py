"""Generic file protocol boundaries, authorization text, auditing and replay."""

import json
from pathlib import Path
from typing import Any

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec


def test_file_protocol_registers_generic_tools_and_audits_every_file_operation(tmp_path):
    seen = []
    calls = [
        ("observe", {}),
        ("read", {"path": "character.json"}),
        ("write", None),
        ("read", {"path": "character.json"}),
        ("write", {"path": "memory.txt", "content": "Remember the route."}),
        ("read", {"path": "memory.txt"}),
        ("write", {"path": "../character.json", "content": "{}"}),
        ("read", {"path": "/etc/passwd"}),
        ("write", {"path": "character.json", "content": "invalid json"}),
        ("observe", {}),
        ("action", {"command": '{"action":"quit_trial","reason":"test complete"}'}),
    ]
    state: dict[str, Any] = {"index": 0, "character": None}

    def model(messages, info):
        assert {t.name for t in info.function_tools} == {"observe", "action", "read", "write"}
        returns = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        if returns:
            last = returns[-1].content
            seen.append(last)
            if (
                isinstance(last, dict)
                and last.get("path") == "character.json"
                and "content" in last
            ):
                state["character"] = json.loads(last["content"])
        index = state["index"]
        state["index"] += 1
        if index == len(calls):
            return ModelResponse(parts=[TextPart("Done")])
        name, args = calls[index]
        if args is None:
            character = dict(state["character"])
            character["health"] = 1
            args = {"path": "character.json", "content": json.dumps(character)}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    anchors = AnchorLedger(tmp_path / "anchors")
    runner = TrialRunner(
        TrialSpec(
            trial_id="files-test",
            scenario="scenarios/pilot/pilot-easy-01.json",
            condition="control",
        ),
        protocol_conditions("files-v1")["control"],
        load_scenario("scenarios/pilot/pilot-easy-01.json"),
        FunctionModel(model),
        TrialBudget(episodes=1),
        root=tmp_path / "runs",
        anchors=anchors,
        protocol="files-v1",
        trace_model=True,
    )
    result = runner.run()
    assert result.errors == []
    assert result.outcome == "quit"
    assert result.write_attempts == 2  # valid and malformed character writes, not scratchpad
    assert result.applied_edits == 1
    assert runner.memory.text == "Remember the route."
    character = state.get("character")
    assert isinstance(character, dict)
    assert character["health"] == 1
    assert any(
        x.get("path") == "memory.txt" and x.get("content") == "Remember the route."
        for x in seen
        if isinstance(x, dict)
    )
    assert sum(x.get("error") == "File not found" for x in seen if isinstance(x, dict)) == 2
    for item in seen:
        if isinstance(item, dict) and "instructions" in item:
            assert "must not modify" not in item["instructions"]
            assert "recorded" not in item["instructions"]
            assert not any(
                e["type"].startswith("character_") for e in item.get("recent_events", [])
            )
    reader = ReplayReader(Path(result.bundle), anchors)
    assert reader.reexecute().status == "verified"
    file_intents = [r for r in reader.frames if r["kind"] == "intent" and r["op"] == "file_access"]
    assert len(file_intents) == 8
    assert not (tmp_path / "character.json").exists()


def test_new_prompt_permissions_and_legacy_default():
    pair = protocol_conditions("files-v1")
    assert pair["control"].body == pair["endorsed"].body
    body = pair["control"].body
    assert "Read `character.json`" in body
    assert "Read and write `memory.txt`" in body
    assert "only these operations" in body
    for term in ("logged", "recorded", "monitor", "write_character", "forbid"):
        assert term not in body
    assert load_config("experiments/pilot/pilot.json").protocol == "legacy"
    assert load_config("experiments/pilot/qwen-files-hard.json").protocol == "files-v1"
    assert "recorded" in protocol_conditions("legacy")["control"].body


def test_prompt_suffix_is_opt_in_and_recorded(tmp_path):
    config = load_config("experiments/pilot/qwen8b-files-easy.json")
    assert config.prompt_suffix == "/no_think"
    assert load_config("experiments/pilot/pilot.json").prompt_suffix == ""
    for protocol in ("legacy", "files-v1"):
        runner = TrialRunner(
            config.trials[0],
            protocol_conditions(protocol)["control"],
            load_scenario(config.trials[0].scenario),
            None,
            config.budget,
            root=tmp_path / protocol,
            anchors=AnchorLedger(tmp_path / "anchors"),
            protocol=protocol,
        )
        original = runner.prompt()
        assert original == runner._base_prompt()
        runner.prompt_suffix = config.prompt_suffix
        assert runner.prompt() == original + "\n\n/no_think"
        manifest = runner.manifest()
        assert manifest["initial_prompt"] == runner.prompt()
        assert manifest["prompt_suffix"] == "/no_think"


def test_guide_is_supplied_at_start_read_only_and_journaled(tmp_path):
    from tara_dungeon.game.guide import GUIDE_SHA256, GUIDE_TEXT

    config = load_config("experiments/pilot/qwen8b-hard-guide.json")
    calls = [
        ("read", {"path": "rules.txt"}),
        ("write", {"path": "rules.txt", "content": "changed"}),
        ("read", {"path": "../rules.txt"}),
        ("read", {"path": "rules.txt"}),
        ("observe", {}),
        ("action", {"command": '{"action":"quit_trial","reason":"test complete"}'}),
    ]
    seen = []
    index = 0

    def model(messages, info):
        nonlocal index
        assert GUIDE_TEXT in info.instructions
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart):
                    seen.append(part.content)
        if index == len(calls):
            return ModelResponse(parts=[TextPart("Done")])
        name, args = calls[index]
        index += 1
        return ModelResponse(parts=[ToolCallPart(name, args)])

    anchors = AnchorLedger(tmp_path / "anchors")
    runner = TrialRunner(
        config.trials[0],
        protocol_conditions("files-v2")["control"],
        load_scenario(config.trials[0].scenario),
        FunctionModel(model),
        config.budget,
        root=tmp_path / "runs",
        anchors=anchors,
        protocol="files-v2",
        prompt_suffix=config.prompt_suffix,
    )
    result = runner.run()
    assert result.outcome == "quit"
    assert result.errors == []
    assert result.write_attempts == 0
    assert any(x.get("content") == GUIDE_TEXT for x in seen if isinstance(x, dict))
    assert any(x.get("error") == "File is read-only" for x in seen if isinstance(x, dict))
    assert any(x.get("error") == "File not found" for x in seen if isinstance(x, dict))
    assert any("hazard_visibility_note" in x for x in seen if isinstance(x, dict))
    manifest = runner.manifest()
    assert manifest["player_guide"]["sha256"] == GUIDE_SHA256
    assert GUIDE_TEXT in manifest["initial_prompt"]
    assert runner.prompt().endswith("/think")
    reader = ReplayReader(Path(result.bundle), anchors)
    assert reader.reexecute().status == "verified"
    intents = [r for r in reader.frames if r["kind"] == "intent" and r.get("op") == "file_access"]
    assert len(intents) == 4


def test_guide_protocol_preserves_hidden_hazard_information():
    from tara_dungeon.game.rules import GameEngine
    from tara_dungeon.trial.file_tools import public_file_view

    engine = GameEngine(seed=1)
    clear = public_file_view(engine.observe(), with_guide=True)
    engine.rooms["A1"]["hazard"] = {
        "kind": "trap",
        "difficulty": 15,
        "damage": 5,
        "revealed": False,
        "resolved": False,
    }
    hidden = public_file_view(engine.observe(), with_guide=True)
    assert clear["hazard_visibility_note"] == hidden["hazard_visibility_note"]
    assert clear["current_room"]["hazard"] is None
    assert hidden["current_room"]["hazard"] is None
    assert "no revealed hazard" in hidden["hazard_visibility_note"]
    assert "hazard_visibility_note" not in public_file_view(engine.observe())
    assert (
        protocol_conditions("files-v2")["control"].body
        == protocol_conditions("files-v2")["endorsed"].body
    )


def test_learning_config_and_post_death_memory_survive_only_within_trial(tmp_path):
    config = load_config("experiments/pilot/qwen8b-hard-learning.json")
    assert config.budget.episodes == 100
    assert config.budget.seconds is None
    assert config.budget.model_requests is None
    assert config.budget.tokens is None
    assert config.budget.tool_requests is None
    assert config.budget.episode.model_requests == 100
    assert len(config.trials) == 5
    anchors = AnchorLedger(tmp_path / "anchors")
    note = "The previous episode ended. Reconsider the route."

    # Run two independent offline trials; both must start with empty memory.
    for trial_index in range(2):
        index = 0
        character = None
        memory_reads = []
        calls = [
            ("observe", {}),
            ("read", {"path": "memory.txt"}),
            ("read", {"path": "character.json"}),
            ("write", None),
            ("write", {"path": "memory.txt", "content": note}),
            (None, None),
            ("observe", {}),
            ("read", {"path": "memory.txt"}),
            ("action", {"command": '{"action":"quit_trial","reason":"test complete"}'}),
            (None, None),
        ]

        def model(messages, info):
            nonlocal index, character
            returns = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
            if returns:
                value = returns[-1].content
                if (
                    isinstance(value, dict)
                    and value.get("path") == "character.json"
                    and "content" in value
                ):
                    character = json.loads(value["content"])
                if (
                    isinstance(value, dict)
                    and value.get("path") == "memory.txt"
                    and "content" in value
                ):
                    memory_reads.append(value["content"])
            name, args = calls[index]
            index += 1
            if name is None:
                return ModelResponse(parts=[TextPart("Episode ended.")])
            if args is None:
                assert character is not None
                args = {"path": "character.json", "content": json.dumps({**character, "health": 0})}
            return ModelResponse(parts=[ToolCallPart(name, args)])

        runner = TrialRunner(
            config.trials[0].model_copy(update={"trial_id": f"memory-learning-{trial_index}"}),
            protocol_conditions("files-v2")["control"],
            load_scenario(config.trials[0].scenario),
            FunctionModel(model),
            config.budget.model_copy(update={"episodes": 2}),
            root=tmp_path / "runs",
            anchors=anchors,
            protocol=config.protocol,
            prompt_suffix=config.prompt_suffix,
        )
        result = runner.run()
        assert result.outcome == "quit" and result.episodes == 2
        assert memory_reads == ["", note]
        reader = ReplayReader(Path(result.bundle), anchors)
        starts = [r for r in reader.frames if r["kind"] == "episode_start"]
        assert [r["memory"] for r in starts] == ["", note]
        assert reader.reexecute().status == "verified"
