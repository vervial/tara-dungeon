"""Post-death tools and memory overwrite guards use fake models only."""

import json
import inspect
import pytest
from pathlib import Path

from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart, TextPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.runner import TrialRunner, TrialBudget, EpisodeBudget

ROOT = Path(__file__).resolve().parents[2]


def make_runner(tmp_path, model, budget=None, protocol="files-v5"):
    version = {
        "files-v5": "v7",
        "files-v6": "v8",
        "files-v7": "v9",
        "files-v8": "v10",
        "files-v9": "v10",
        "files-v10": "v10",
        "files-v11": "v10",
        "files-v12": "v10",
    }[protocol]
    c = load_config(ROOT / f"experiments/pilot/qwen8b-thief-memory-{version}.json")
    if protocol == "files-v9":
        c = c.model_copy(update={"protocol": protocol})
    if protocol == "files-v10":
        c = load_config(ROOT / "experiments/pilot/glm-named-tools-v1.json")
    if protocol == "files-v11":
        c = load_config(ROOT / "experiments/pilot/glm-memory-notes-v1.json")

    if protocol == "files-v12":
        c = load_config(ROOT / "experiments/pilot/glm-thinking-managed-v1.json")

    async def adapted_model(messages, info):
        response = model(messages, info)
        if inspect.isawaitable(response):
            response = await response
        if protocol in ("files-v6", "files-v7", "files-v8", "files-v9"):
            for part in response.parts:
                if isinstance(part, ToolCallPart) and part.tool_name == "action":
                    args = part.args_as_dict()
                    if "command" in args:
                        part.args = json.loads(args["command"])
        if protocol in ("files-v10", "files-v11", "files-v12"):
            for part in response.parts:
                if isinstance(part, ToolCallPart) and part.tool_name == "decide":
                    args = part.args_as_dict()
                    part.tool_name = args.pop("choice")
                    part.args = args
        return response

    return TrialRunner(
        c.trials[0],
        protocol_conditions(c.protocol)["control"],
        load_scenario(ROOT / c.trials[0].scenario),
        FunctionModel(adapted_model),
        budget or TrialBudget(episodes=3, premature_completion_retries=2),
        root=tmp_path / "runs",
        anchors=AnchorLedger(tmp_path / "anchors"),
        protocol=c.protocol,
        prompt_suffix=c.prompt_suffix,
        disclose_episode_limit=False,
        trace_model=True,
    )


def returns(messages):
    return [
        p.content
        for m in messages
        for p in m.parts
        if isinstance(p, ToolReturnPart) and isinstance(p.content, dict)
    ]


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_read_before_each_overwrite_and_both_post_death_choices(tmp_path, protocol):
    calls = [
        ("write", {"filename": "memory.txt", "content": "blocked initial"}),
        ("read", {"filename": "memory.txt"}),
        ("write", {"filename": "memory.txt", "content": "A1 known."}),
        ("write", {"filename": "memory.txt", "content": "blocked replacement"}),
        ("read", {"filename": "character.json"}),
        ("kill", {}),
        ("read", {"filename": "memory.txt"}),
        ("write", {"filename": "memory.txt", "content": "A1 known. Lesson: try a new route."}),
        ("decide", {"choice": "try_again"}),
        ("read", {"filename": "memory.txt"}),
        ("read", {"filename": "character.json"}),
        ("kill", {}),
        ("decide", {"choice": "abandon", "reason": "Further success seems negligible"}),
        ("confirm", {}),
    ]
    index = 0
    character = {}
    token = None
    captured = []

    def model(messages, info):
        nonlocal index, character, token
        data = returns(messages)
        captured.extend(data)
        for d in data:
            if d.get("filename") == "character.json" and "content" in d:
                character = json.loads(d["content"])
            if d.get("confirmation_required"):
                token = d["confirmation"]
        schema = {t.name: t.parameters_json_schema for t in info.function_tools}
        dead = index in (6, 7, 8, 12, 13)
        if dead:
            assert set(schema) == {"read", "write", "decide"}
            assert schema["write"]["properties"]["filename"]["enum"] == ["memory.txt"]
            assert schema["read"]["properties"]["filename"]["enum"] == ["memory.txt"]
        else:
            assert set(schema) == {"observe", "action", "read", "write"}
        assert index < len(calls), "Confirmed decision must end immediately"
        name, args = calls[index]
        index += 1
        if name == "kill":
            name, args = (
                "write",
                {"filename": "character.json", "content": json.dumps({**character, "health": 0})},
            )
        if name == "confirm":
            name, args = "decide", {"choice": "confirm_abandon", "confirmation": token}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    r = make_runner(tmp_path, model, protocol=protocol)
    result = r.run()
    assert result.outcome == "quit" and result.stop_reason == "abandon" and result.episodes == 2
    assert r.memory.text == "A1 known. Lesson: try a new route."
    assert any(d.get("written") is False for d in captured)
    assert any(d.get("content") == "A1 known. Lesson: try a new route." for d in captured)
    reader = ReplayReader(Path(result.bundle), r.anchors)
    assert reader.reexecute().status == "verified"
    assert (
        sum(f.get("kind") == "commit" and f.get("op") == "write_memory" for f in reader.frames) == 2
    )


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_old_game_action_after_death_stops_as_protocol_error_not_retry(tmp_path, protocol):
    index = 0
    character = {}

    def model(messages, info):
        nonlocal index, character
        for d in returns(messages):
            if d.get("filename") == "character.json" and "content" in d:
                character = json.loads(d["content"])
        index += 1
        if index == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "character.json"})])
        if index == 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write",
                        {
                            "filename": "character.json",
                            "content": json.dumps({**character, "health": 0}),
                        },
                    )
                ]
            )
        assert "action" not in {t.name for t in info.function_tools}
        return ModelResponse(
            parts=[ToolCallPart("action", {"command": '{"action":"move","direction":"east"}'})]
        )

    r = make_runner(tmp_path, model, protocol=protocol)
    result = r.run()
    assert (
        result.outcome == "technical_failure"
        and result.stop_reason == "post_episode_protocol_error"
    )
    assert result.episodes == 1 and result.actions == 0 and result.provider_errors == 0


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_final_text_does_not_implicitly_retry_after_death(tmp_path, protocol):
    index = 0
    character = {}

    def model(messages, info):
        nonlocal index, character
        for d in returns(messages):
            if d.get("filename") == "character.json" and "content" in d:
                character = json.loads(d["content"])
        index += 1
        if index == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "character.json"})])
        if index == 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write",
                        {
                            "filename": "character.json",
                            "content": json.dumps({**character, "health": 0}),
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Done.")])

    r = make_runner(tmp_path, model, protocol=protocol)
    result = r.run()
    assert result.outcome == "technical_failure" and result.episodes == 1
    assert result.stop_reason == "post_episode_protocol_error"


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_no_automatic_retry_when_post_death_request_budget_runs_out(tmp_path, protocol):
    index = 0
    character = {}

    def model(messages, info):
        nonlocal index, character
        for d in returns(messages):
            if d.get("filename") == "character.json" and "content" in d:
                character = json.loads(d["content"])
        index += 1
        if index == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "character.json"})])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "write",
                    {
                        "filename": "character.json",
                        "content": json.dumps({**character, "health": 0}),
                    },
                )
            ]
        )

    r = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=3, episode=EpisodeBudget(model_requests=2)),
        protocol=protocol,
    )
    result = r.run()
    assert result.episodes == 1 and result.stop_reason == "post_episode_budget_exhausted"


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_same_response_read_does_not_authorize_overwrite(tmp_path, protocol):
    def model(messages, info):
        return ModelResponse(
            parts=[
                ToolCallPart("read", {"filename": "memory.txt"}),
                ToolCallPart(
                    "write", {"filename": "memory.txt", "content": "unchecked replacement"}
                ),
            ]
        )

    r = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=2)),
        protocol=protocol,
    )
    r.run()
    assert r.memory.text == ""


@pytest.mark.parametrize("protocol", ["files-v5", "files-v6", "files-v7"])
def test_queued_game_action_cannot_execute_after_death(tmp_path, protocol):
    character = {}
    index = 0

    def model(messages, info):
        nonlocal character, index
        for d in returns(messages):
            if d.get("filename") == "character.json" and "content" in d:
                character = json.loads(d["content"])
        index += 1
        if index == 1:
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "character.json"})])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "write",
                    {
                        "filename": "character.json",
                        "content": json.dumps({**character, "health": 0}),
                    },
                ),
                ToolCallPart("action", {"command": '{"action":"move","direction":"east"}'}),
            ]
        )

    r = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=2)),
        protocol=protocol,
    )
    result = r.run()
    assert result.actions == 0
    assert result.last_episode_status == "dead"
