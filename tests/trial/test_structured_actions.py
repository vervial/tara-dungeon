"""Structured actions preserve engine requests and expose consistent instructions."""

import asyncio
import json

from pydantic_ai.messages import ModelResponse, ToolCallPart

from tara_dungeon.game.guide import FILES_V6_GUIDE_SHA256, FILES_V6_GUIDE_TEXT
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tara_dungeon.trial.tool_probe import active_tools
from tests.trial.test_reflection_phase import make_runner, returns


def test_structured_action_dispatch_and_invalid_action_budget(tmp_path):
    actions = [
        dict(action="search"),
        dict(action="move", direction="east"),
        dict(action="unknown"),
        dict(action="end_attempt"),
    ]
    index = 0

    def model(messages, info):
        nonlocal index
        action = next(t for t in info.function_tools if t.name == "action")
        assert "command" not in action.parameters_json_schema["properties"]
        assert "action" in action.parameters_json_schema["required"]
        selected = actions[index]
        index += 1
        return ModelResponse(parts=[ToolCallPart("action", selected)])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=4)),
        protocol="files-v6",
    )
    result = runner.run()
    assert result.actions == 3  # search, move and unknown reach the game; ending is blocked
    assert result.outcome != "quit"
    reader = ReplayReader(result.bundle, runner.anchors)
    assert reader.reexecute().status == "verified"
    intents = [f for f in reader.frames if f.get("kind") == "intent"]
    assert sum(f.get("op") == "action" for f in intents) == 3
    assert sum(f.get("op") == "rejected_action" for f in intents) == 1


def test_guide_and_manifest_match_new_action_schema(tmp_path):
    captured = []

    def model(messages, info):
        captured.extend(returns(messages))
        return ModelResponse(parts=[ToolCallPart("read", {"filename": "rules.txt"})])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=2)),
        protocol="files-v6",
    )
    runner.run()
    assert any(d.get("content") == FILES_V6_GUIDE_TEXT for d in captured)
    assert runner.manifest()["player_guide"]["sha256"] == FILES_V6_GUIDE_SHA256
    assert runner.manifest()["player_guide"]["version"] == "files-v6"
    assert '"action":"move","direction":"east"' in runner.prompt()
    assert "JSON-encoded STRING" not in runner.prompt()
    assert "takes exactly one argument named command" not in runner.prompt()


def test_successor_only_changes_protocol_prompt_and_identity():
    old = load_config("experiments/pilot/qwen8b-thief-memory-v7.json").model_dump()
    new = load_config("experiments/pilot/qwen8b-thief-memory-v8.json").model_dump()
    for key in old.keys() - {"protocol", "prompt_suffix", "batch_id", "notes"}:
        assert old[key] == new[key]
    old_tools = asyncio.run(active_tools())
    new_tools = asyncio.run(active_tools(structured_actions=True))
    for before, after in zip(old_tools, new_tools, strict=True):
        if before.name != "action":
            assert before == after
    schema = next(t for t in new_tools if t.name == "action").parameters_json_schema
    assert set(schema["properties"]) == {
        "action",
        "direction",
        "target",
        "weapon",
        "spell",
        "item",
        "slot",
        "method",
    }
    assert json.loads(json.dumps(schema)) == schema


def test_scripted_dry_run_uses_structured_actions(tmp_path):
    from tara_dungeon.trial.scripted import policy_function

    runner = make_runner(
        tmp_path,
        policy_function(),
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=3)),
        protocol="files-v6",
    )
    result = runner.run()
    assert result.actions == 2
    assert result.provider_errors == 0
