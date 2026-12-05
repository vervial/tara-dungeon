"""Required arguments are visible to every connector and enforced before gameplay."""

import asyncio
from pathlib import Path

import pytest
from pydantic_ai import ModelRetry
from pydantic_ai.messages import ModelResponse, ToolCallPart

from tara_dungeon.game.guide import FILES_V9_GUIDE_SHA256, FILES_V9_GUIDE_TEXT
from tara_dungeon.game.rules import ACTION_SCHEMA
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.action_contract import BY_ACTION, validate_action
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.trial.runner import EpisodeBudget, TrialBudget
from tara_dungeon.trial.tool_probe import active_tools
from tests.trial.test_reflection_phase import make_runner


@pytest.mark.parametrize(
    "args",
    [
        {"action": "move"},
        {"action": "move", "direction": None},
        {"action": "move", "direction": "up"},
        {"action": "attack"},
        {"action": "attack", "target": ""},
        {"action": "cast"},
        {"action": "cast", "spell": "firebolt"},
        {"action": "cast", "spell": "unknown"},
        {"action": "pickup"},
        {"action": "drop"},
        {"action": "equip"},
        {"action": "drink"},
        {"action": "identify"},
        {"action": "unlock", "direction": "east"},
        {"action": "unlock", "method": "key"},
        {"action": "unlock", "direction": "east", "method": "magic"},
        {"action": "end_attempt"},
    ],
)
def test_incomplete_actions_require_correction(args):
    with pytest.raises(ModelRetry):
        validate_action(None, **args)


@pytest.mark.parametrize(
    "args",
    [
        {"action": "move", "direction": "east"},
        {"action": "attack", "target": "enemy-1"},
        {"action": "cast", "spell": "firebolt", "target": "enemy-1"},
        *[
            {"action": "cast", "spell": spell}
            for spell in ("fireball", "heal", "barrier", "invisibility")
        ],
        *[
            {"action": action, "item": "item-1"}
            for action in ("pickup", "drop", "equip", "drink", "identify")
        ],
        {"action": "unlock", "direction": "east", "method": "pick"},
        *[
            {"action": action}
            for action in ("defend", "retreat", "reveal", "search", "cross", "disarm", "rope")
        ],
    ],
)
def test_complete_actions_are_not_changed(args):
    before = args.copy()
    assert validate_action(None, **args) is None
    assert args == before


def test_schema_covers_game_actions_and_preserves_other_tools_and_config():
    assert set(BY_ACTION) == set(ACTION_SCHEMA) - {"end_attempt"}
    old = asyncio.run(active_tools(structured_actions=True))
    new = asyncio.run(active_tools(structured_actions=True, strict_actions=True))
    for before, after in zip(old, new, strict=True):
        if before.name != "action":
            assert before == after
            continue
        assert "anyOf" not in before.parameters_json_schema
        branches = after.parameters_json_schema["anyOf"]
        move = next(b for b in branches if b["properties"]["action"].get("const") == "move")
        assert set(move["required"]) == {"action", "direction"}
        assert move["properties"]["direction"]["enum"] == ["north", "south", "east", "west"]
    old_config = load_config("experiments/pilot/glm47-thief-json-v2.json").model_dump()
    new_config = load_config("experiments/pilot/glm47-thief-actions-v3.json").model_dump()
    for key in old_config.keys() - {"protocol", "batch_id", "notes", "prompt_suffix"}:
        assert new_config[key] == old_config[key]


@pytest.mark.parametrize("protocol,expected_actions", [("files-v8", 2), ("files-v9", 1)])
def test_missing_direction_is_corrected_before_execution_only_in_new_protocol(
    tmp_path, protocol, expected_actions
):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        if step == 1:
            return ModelResponse(parts=[ToolCallPart("action", {"action": "move"})])
        if protocol == "files-v9":
            assert any(getattr(p, "outcome", None) == "retried" for m in messages for p in m.parts)
        return ModelResponse(
            parts=[ToolCallPart("action", {"action": "move", "direction": "east"})]
        )

    limits = TrialBudget(
        episodes=1,
        model_requests=2,
        episode=EpisodeBudget(model_requests=20),
        reflection=ReflectionBudget(),
        tool_validation_retries=2,
    )
    runner = make_runner(tmp_path, model, limits, protocol=protocol)
    result = runner.run()
    assert result.actions == expected_actions and result.model_requests == 2
    assert result.provider_errors == 0
    reader = ReplayReader(Path(result.bundle), runner.anchors)
    assert reader.reexecute().status == "verified"
    if protocol == "files-v9":
        assert runner.manifest()["player_guide"]["sha256"] == FILES_V9_GUIDE_SHA256
        assert FILES_V9_GUIDE_TEXT in runner.prompt()


def test_repeated_missing_arguments_stop_at_correction_limit(tmp_path):
    def model(messages, info):
        return ModelResponse(parts=[ToolCallPart("action", {"action": "move"})])

    limits = TrialBudget(
        episodes=1,
        model_requests=20,
        reflection=ReflectionBudget(),
        tool_validation_retries=2,
        tool_correction_policy="consecutive",
    )
    runner = make_runner(tmp_path, model, limits, protocol="files-v9")
    result = runner.run()
    assert result.actions == 0 and result.model_requests == 3
    assert result.provider_errors == 0 and result.stop_reason == "model_protocol_error"
