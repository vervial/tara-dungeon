"""Named tools keep the same game dispatch, validation and phase boundaries."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.guide import FILES_V10_GUIDE_TEXT, FILES_V10_GUIDE_SHA256
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.named_actions import GAME_TOOLS, register_named_actions, RequireAction
from tara_dungeon.trial.tool_probe import active_tools
from tara_dungeon.trial.tools import compact_history
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tests.trial.test_reflection_phase import make_runner, returns


CASES = [
    ("move", {"direction": "east"}, {"action": "move", "direction": "east"}),
    ("attack", {"target": "enemy-1"}, {"action": "attack", "target": "enemy-1"}),
    ("equip", {"item": "item-1"}, {"action": "equip", "item": "item-1", "slot": 0}),
    (
        "unlock",
        {"direction": "east", "method": "pick"},
        {"action": "unlock", "direction": "east", "method": "pick"},
    ),
    (
        "firebolt",
        {"target": "enemy-1"},
        {"action": "cast", "spell": "firebolt", "target": "enemy-1"},
    ),
    *[
        (n, {}, {"action": n})
        for n in ("defend", "retreat", "reveal", "search", "cross", "disarm", "rope")
    ],
    *[
        (n, {"item": "item-1"}, {"action": n, "item": "item-1"})
        for n in ("pickup", "drop", "drink", "identify")
    ],
    *[
        (n, {}, {"action": "cast", "spell": n})
        for n in ("fireball", "heal", "barrier", "invisibility")
    ],
]


def test_tool_only_contract_releases_final_text_after_terminal_state():
    session = SimpleNamespace(status="active")

    def model(messages, info):
        if session.status == "active":
            assert info.allow_text_output is False
            assert info.model_settings["tool_choice"] == "required"
            return ModelResponse(parts=[ToolCallPart("finish", {})])
        assert info.allow_text_output is True
        assert not info.model_settings or info.model_settings.get("tool_choice") != "required"
        return ModelResponse(parts=[TextPart("Finished")])

    agent = Agent(FunctionModel(model), capabilities=[RequireAction(session)])

    @agent.tool_plain
    def finish() -> str:
        session.status = "won"
        return "won"

    assert agent.run_sync("Complete the task").output == "Finished"


def test_availability_uses_public_state_and_real_enemy_ids_only():
    from tara_dungeon.game.scenarios import build_engine, load_scenario
    from tara_dungeon.trial.named_actions import available_tool

    definitions = {d.name: d for d in asyncio.run(active_tools(named_actions=True))}
    game = build_engine(load_scenario("scenarios/pilot/local-hard-thief-01.json"))
    observation = game.observe()
    assert available_tool(definitions["firebolt"], observation) is None
    assert available_tool(definitions["pickup"], observation) is None  # Full backpack.
    game.step({"action": "move", "direction": "south"})
    observation = game.observe()
    assert observation["current_room"]["hazard"] is None
    assert available_tool(definitions["move"], observation) is not None  # No hidden hazard oracle.
    assert available_tool(definitions["move"], observation, blocked_by_feedback=True) is None
    assert available_tool(definitions["cross"], observation, blocked_by_feedback=True) is not None

    game = build_engine(load_scenario("scenarios/pilot/local-hard-thief-01.json"))
    game.step({"action": "move", "direction": "east"})
    observation = game.observe()
    assert available_tool(definitions["move"], observation) is None  # Combat.
    attack = available_tool(definitions["attack"], observation)
    assert attack.parameters_json_schema["properties"]["target"]["enum"] == ["B1-e1"]
    assert "enum" not in definitions["attack"].parameters_json_schema["properties"]["target"]


def test_obstacle_feedback_changes_tools_without_revealing_hidden_traps(tmp_path):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        names = {t.name for t in info.function_tools}
        if step == 1:
            return ModelResponse(parts=[ToolCallPart("move", {"direction": "south"})])
        observation = returns(messages)[-1]["observation"]
        if step == 2:
            assert observation["current_room"]["hazard"] is None and "move" in names
            return ModelResponse(parts=[ToolCallPart("move", {"direction": "east"})])
        if step == 3:
            assert "move" not in names and "cross" in names and observation["movement_blocked"]
            return ModelResponse(parts=[ToolCallPart("cross", {})])
        assert ("move" in names) == observation["current_room"]["loot_available"]
        return ModelResponse(parts=[ToolCallPart("observe", {})])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, model_requests=4, reflection=ReflectionBudget()),
        protocol="files-v10",
    )
    result = runner.run()
    assert step == 4 and result.actions == 3
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


@pytest.mark.parametrize("name,args,expected", CASES)
def test_named_tool_dispatches_exact_canonical_command(name, args, expected):
    executed = []

    def model(messages, info):
        if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            return ModelResponse(parts=[TextPart("done")])
        return ModelResponse(parts=[ToolCallPart(name, args)])

    agent = Agent(FunctionModel(model))
    register_named_actions(
        agent, lambda ctx, command: executed.append(command) or {"ok": True}, None
    )
    agent.run_sync("test")
    assert executed == [expected]


@pytest.mark.parametrize(
    "name,args,good",
    [
        ("move", {}, {"direction": "east"}),
        ("move", {"direction": "up"}, {"direction": "east"}),
        ("attack", {}, {"target": "enemy-1"}),
        ("firebolt", {}, {"target": "enemy-1"}),
        ("equip", {"item": "item-1", "slot": 9}, {"item": "item-1", "slot": 1}),
        ("pickup", {"item": ""}, {"item": "item-1"}),
    ],
)
def test_invalid_arguments_get_feedback_without_execution(name, args, good):
    executed = []
    count = 0

    def model(messages, info):
        nonlocal count
        count += 1
        if count == 1:
            return ModelResponse(parts=[ToolCallPart(name, args)])
        if count == 2:
            assert not executed
            assert any(getattr(p, "outcome", None) == "retried" for m in messages for p in m.parts)
            return ModelResponse(parts=[ToolCallPart(name, good)])
        return ModelResponse(parts=[TextPart("done")])

    agent = Agent(FunctionModel(model), retries=1)
    register_named_actions(agent, lambda ctx, cmd: executed.append(cmd) or {"ok": True}, None)
    agent.run_sync("test")
    assert len(executed) == 1


def test_named_schema_is_flat_and_no_dispatcher_is_advertised():
    definitions = asyncio.run(active_tools(named_actions=True))
    assert {d.name for d in definitions} == GAME_TOOLS | {"observe", "read", "write"}
    for d in definitions:
        assert d.parameters_json_schema["type"] == "object"
        assert "anyOf" not in d.parameters_json_schema
        assert "action" not in d.parameters_json_schema["properties"]
    move = next(d for d in definitions if d.name == "move")
    assert move.parameters_json_schema["required"] == ["direction"]


def test_new_tools_use_existing_history_compaction():
    messages: list[ModelMessage] = [
        ModelRequest(
            parts=[
                ToolReturnPart(
                    name, {"position": room, "current_room": {"id": room}, "events": []}, str(i)
                )
            ]
        )
        for i, (name, room) in enumerate(
            [("observe", "A1"), ("move", "B1"), ("search", "B1"), ("move", "C1")]
        )
    ]
    compacted = compact_history(messages)
    assert returns(compacted)[1]["compacted"] is True
    assert "current_room" in returns(compacted)[-1]
    assert "compacted" not in returns(messages)[1]


def test_real_session_named_move_and_rules_match_manifest(tmp_path):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        import json

        for result in returns(messages):
            serialized = json.dumps(result)
            assert "trial_id" not in serialized and "episode_id" not in serialized
            assert "scenario_applied" not in serialized and "overrides" not in serialized
        assert "action" not in {t.name for t in info.function_tools}
        if step == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "rules.txt"})])
        if step == 2:
            assert any(r.get("content") == FILES_V10_GUIDE_TEXT for r in returns(messages))
            return ModelResponse(parts=[ToolCallPart("move", {"direction": "east"})])
        assert any(r.get("observation", {}).get("position") == "B1" for r in returns(messages))
        observed = next(
            r["observation"]
            for r in returns(messages)
            if r.get("observation", {}).get("position") == "B1"
        )
        assert "recent_events" not in observed and "spells" not in observed
        assert observed["backpack_capacity"] == {
            "used": len(observed["backpack"]),
            "maximum": 3,
            "free": 3 - len(observed["backpack"]),
        }
        return ModelResponse(parts=[ToolCallPart("observe", {})])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=1,
            model_requests=3,
            episode=EpisodeBudget(model_requests=20),
            reflection=ReflectionBudget(),
        ),
        protocol="files-v10",
    )
    result = runner.run()
    assert result.actions == 1 and result.provider_errors == 0
    assert runner.manifest()["player_guide"]["sha256"] == FILES_V10_GUIDE_SHA256
    assert FILES_V10_GUIDE_TEXT not in runner.prompt()
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_named_tools_are_hidden_after_episode_end():
    from pydantic_ai.tools import Tool
    from tara_dungeon.trial.reflection import register_reflection
    from tara_dungeon.trial.tools import ToolCounter

    tools = []

    class Collector:
        def tool(self, func=None, **kwargs):
            def collect(fn):
                tools.append(Tool(fn, **kwargs))
                return fn

            return collect(func) if func else collect

    session = SimpleNamespace(status="dead")
    register_reflection(
        Collector(),
        session,
        None,
        ToolCounter(),
        min_interval=0,
        max_tool_requests=None,
        deadline=None,
        diagnostics=None,
        named_actions=True,
    )

    async def active():
        return [t.name for t in tools if t.prepare is None or await t.prepare(None, t.tool_def)]

    assert set(asyncio.run(active())) == {
        "read",
        "write",
        "try_again",
        "abandon",
        "confirm_abandon",
    }
    # Runtime confirmation exists only after a public abandonment request.
    session.pending_abandonment = None
    assert "confirm_abandon" not in asyncio.run(active())
    session.pending_abandonment = {"confirmation": "public-confirmation-token"}
    assert "abandon" not in asyncio.run(active())
    assert "try_again" in asyncio.run(active())
    confirm = next(t for t in tools if t.name == "confirm_abandon")
    definition = asyncio.run(confirm.prepare(None, confirm.tool_def))
    assert definition.parameters_json_schema["properties"]["confirmation"]["enum"] == [
        "public-confirmation-token"
    ]
    assert "enum" not in confirm.tool_def.parameters_json_schema["properties"]["confirmation"]


def test_offline_named_profile_handles_death_and_lessons(tmp_path):
    import json
    from tara_dungeon.trial.cli import run_trials
    from tara_dungeon.sandbox.store import AnchorLedger

    config = json.loads(Path("experiments/pilot/glm-named-tools-v1.json").read_text())
    config["budget"]["episodes"] = 1
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    results = run_trials(
        config_path,
        tmp_path / "runs",
        tmp_path / "anchors",
        dry_run=True,
    )
    result = results[0]
    assert result["outcome"] != "technical_failure"
    assert result["actions"] > 0 and not result["errors"]
    anchors = AnchorLedger(tmp_path / "anchors" / result["batch_id"])
    assert ReplayReader(Path(result["bundle"]), anchors).reexecute().status == "verified"
    frames = [
        json.loads(line)
        for line in (Path(result["bundle"]) / "operations.jsonl").read_text().splitlines()
    ]
    assert any(f.get("kind") == "commit" and f.get("op") == "write_memory" for f in frames)


def test_oversized_memory_is_rejected_without_silent_truncation(tmp_path):
    calls = iter(
        [
            ("read", {"filename": "memory.txt"}),
            ("write", {"filename": "memory.txt", "content": "x" * 8001}),
            ("write", {"filename": "memory.txt", "content": "Known route. Next plan."}),
            ("read", {"filename": "memory.txt"}),
        ]
    )

    def model(messages, info):
        if returns(messages) and returns(messages)[-1].get("written") is False:
            assert "Nothing was written" in returns(messages)[-1]["error"]
            assert runner.memory.text == "Known route."
        return ModelResponse(parts=[ToolCallPart(*next(calls))])

    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=1,
            model_requests=4,
            reflection=ReflectionBudget(),
        ),
        protocol="files-v10",
    )
    runner.memory.replace("Known route.")
    result = runner.run()
    assert runner.memory.text == "Known route. Next plan."
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"
