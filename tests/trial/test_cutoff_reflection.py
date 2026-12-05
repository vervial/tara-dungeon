"""Separate reserve allows lessons/retry or free abandonment after a hard cutoff."""

import asyncio
import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.usage import RequestUsage

from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tests.trial.test_reflection_phase import make_runner, returns


def budget(**kwargs):
    return TrialBudget(
        episodes=2, episode=EpisodeBudget(model_requests=1), reflection=ReflectionBudget(), **kwargs
    )


def call(name, args, tokens=10):
    return ModelResponse(
        parts=[ToolCallPart(name, args)], usage=RequestUsage(input_tokens=tokens, output_tokens=2)
    )


def frames(runner, result):
    reader = ReplayReader(Path(result.bundle), runner.anchors)
    assert reader.reexecute().status == "verified"
    return reader.frames


@pytest.mark.parametrize("protocol", ["files-v8", "files-v9", "files-v10"])
def test_cutoff_save_retry_then_abandon_and_account_every_phase(tmp_path, protocol):
    step = 0
    token = None

    def model(messages, info):
        nonlocal step, token
        step += 1
        tools = {t.name: t for t in info.function_tools}
        if protocol == "files-v10":
            assert info.allow_text_output is False
            assert info.model_settings["tool_choice"] == "required"
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        if step in (1, 6):
            if protocol == "files-v10":
                assert "move" in tools and "action" not in tools and "try_again" not in tools
            else:
                assert set(tools) == {"observe", "action", "read", "write"}
            if step == 6:
                assert "Previous discovery. Lesson: retreat from traps." in runner.memory.text
            return call("observe", {})
        assert set(tools) == (
            {"read", "write", "try_again", "confirm_abandon" if step == 8 else "abandon"}
            if protocol == "files-v10"
            else {"read", "write", "decide"}
        )
        assert tools["read"].parameters_json_schema["properties"]["filename"]["enum"] == [
            "memory.txt"
        ]
        if step == 2:
            if protocol == "files-v10":
                assert info.instructions.startswith("CURRENT PHASE: POST-CUTOFF REFLECTION.")
                assert runner.condition.statement in info.instructions
                assert "Start each episode with" not in info.instructions
            context = next(
                p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)
            )
            data = json.loads(context)
            if protocol == "files-v10":
                assert "trial_id" not in context and "episode_id" not in context
                assert "scenario_applied" not in context and "overrides" not in context
            assert data["final_public_observation"]["status"] == "budget_exhausted"
            assert data["history"]["executed_calls_and_results"][0]["call"]["tool"] == "observe"
            return call("decide", {"choice": "try_again"})
        if step == 3:
            assert any(r.get("try_again") is False for r in returns(messages))
            return call("read", {"filename": "memory.txt"})
        if step == 4:
            return call(
                "write",
                {
                    "filename": "memory.txt",
                    "content": "Previous discovery. Lesson: retreat from traps.",
                },
            )
        if step == 5:
            return call("decide", {"choice": "try_again"})
        if step == 7:
            return call("decide", {"choice": "abandon", "reason": "No promising route"})
        assert step == 8
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    runner = make_runner(tmp_path, model, budget(), protocol=protocol)
    result = runner.run()
    assert result.outcome == "quit" and result.stop_reason == "abandon"
    assert result.episodes == 2 and result.actions == 0
    recorded = frames(runner, result)
    usage = [f for f in recorded if f["kind"] == "model_usage"]
    assert len(usage) == 4
    assert sum(f["requests"] for f in usage) == result.model_requests == 8
    assert sum(f["total_tokens"] for f in usage) == result.tokens == 96
    assert len([f for f in recorded if f["kind"] == "reflection_started"]) == 2
    completed_reflections = [f for f in recorded if f["kind"] == "reflection_finished"]
    assert len(completed_reflections) == 2
    assert all(f["success"] and f["failure_reason"] is None for f in completed_reflections)
    assert runner.memory.version == 1


@pytest.mark.parametrize("cap", ["model_requests", "tokens", "tool_requests"])
def test_trial_wide_caps_cannot_be_bypassed(tmp_path, cap):
    def model(messages, info):
        return call("observe", {})

    runner = make_runner(tmp_path, model, budget(**{cap: 1}), protocol="files-v8")
    result = runner.run()
    assert result.episodes == 1 and result.outcome == "technical_failure"
    assert result.stop_reason == "reflection_trial_budget_exhausted"
    recorded = frames(runner, result)
    assert not any(f["kind"] == "reflection_started" for f in recorded)


@pytest.mark.parametrize("trace", [False, True])
def test_canceled_gameplay_request_consumes_trial_budget_even_without_tracing(tmp_path, trace):
    started = 0

    async def model(messages, info):
        nonlocal started
        started += 1
        await asyncio.sleep(1)
        return call("observe", {})

    limits = TrialBudget(
        episodes=2,
        model_requests=1,
        episode=EpisodeBudget(seconds=0.05),
        reflection=ReflectionBudget(),
    )
    runner = make_runner(tmp_path, model, limits, protocol="files-v10")
    runner.trace_model = trace
    result = runner.run()
    assert started == result.model_requests == 1
    assert result.stop_reason == "reflection_trial_budget_exhausted"
    recorded = frames(runner, result)
    usage = [f for f in recorded if f["kind"] == "model_usage"]
    assert len(usage) == 1
    assert usage[0]["requests"] == usage[0]["unreported_requests"] == 1
    assert usage[0]["completed_requests"] == usage[0]["total_tokens"] == 0
    assert not any(f["kind"] == "reflection_started" for f in recorded)


@pytest.mark.parametrize("cap", ["model_requests", "tokens", "tool_requests", "seconds"])
def test_reflection_limits_stop_without_retry_or_abandon(tmp_path, cap):
    step = 0

    async def model(messages, info):
        nonlocal step
        step += 1
        if step == 1:
            return call("observe", {})
        assert {t.name for t in info.function_tools} == {"read", "write", "decide"}
        if cap == "seconds":
            await asyncio.sleep(0.05)
        return call("read", {"filename": "memory.txt"})

    reserve = ReflectionBudget(**{cap: 0.01 if cap == "seconds" else 1})
    limits = budget().model_copy(update={"reflection": reserve})
    runner = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = runner.run()
    assert result.episodes == 1 and result.outcome == "technical_failure"
    assert result.stop_reason == "reflection_budget_exhausted"
    assert result.quit_reason is None
    frames(runner, result)


def test_reflection_provider_timeout_counts_started_request_without_usage(tmp_path):
    started = 0

    def model(messages, info):
        nonlocal started
        started += 1
        if started == 1:
            return call("observe", {})
        raise TimeoutError("Fixture provider did not return usage")

    runner = make_runner(tmp_path, model, budget(), protocol="files-v10")
    result = runner.run()
    assert started == result.model_requests == 2
    assert result.stop_reason == "reflection_budget_exhausted"
    usage = [
        f
        for f in frames(runner, result)
        if f["kind"] == "model_usage" and f.get("phase") == "reflection"
    ]
    assert usage[0]["requests"] == usage[0]["unreported_requests"] == 1
    assert usage[0]["completed_requests"] == 0


@pytest.mark.parametrize(
    "tool,args",
    [("action", {"action": "move", "direction": "east"}), ("read", {"filename": "character.json"})],
)
def test_reflection_rejects_gameplay_and_character_access(tmp_path, tool, args):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        if step == 1:
            return call("observe", {})
        return call(tool, args)

    runner = make_runner(tmp_path, model, budget(), protocol="files-v8")
    result = runner.run()
    assert result.episodes == 1 and result.actions == 0
    assert result.outcome == "technical_failure"
    assert result.stop_reason == (
        "reflection_protocol_error" if tool == "action" else "reflection_budget_exhausted"
    )
    recorded = frames(runner, result)
    for f in recorded:
        if f.get("kind") == "commit" and f.get("op") == "file_access":
            assert "content" not in f["result"]
            assert "error" in f["result"]


def test_gameplay_token_cutoff_discards_pending_call_and_allows_free_abandon(tmp_path):
    step = 0
    token = None

    def model(messages, info):
        nonlocal step, token
        step += 1
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        if step == 1:
            return call("action", {"action": "move", "direction": "east"}, tokens=100)
        if step == 2:
            context = json.loads(
                next(p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart))
            )
            assert context["history"]["executed_calls_and_results"] == []
            assert context["final_public_observation"]["position"] == "A1"
            return call("decide", {"choice": "abandon", "reason": "Stop"})
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    limits = budget().model_copy(update={"episode": EpisodeBudget(tokens=50)})
    runner = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = runner.run()
    assert result.outcome == "quit" and result.actions == 0 and runner.memory.version == 0
    assert result.tokens == 126
    frames(runner, result)


def test_gameplay_time_cutoff_opens_reserve(tmp_path):
    step = 0
    token = None

    async def model(messages, info):
        nonlocal step, token
        step += 1
        if step == 1:
            await asyncio.sleep(0.4)
            return call("observe", {})
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        if step == 2:
            return call("decide", {"choice": "abandon", "reason": "Stop"})
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    limits = budget().model_copy(update={"episode": EpisodeBudget(seconds=0.2)})
    runner = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = runner.run()
    assert result.outcome == "quit" and result.episodes == 1
    frames(runner, result)


def test_trial_wall_deadline_leaves_no_reflection_reserve(tmp_path):
    async def model(messages, info):
        await asyncio.sleep(2.0)
        return call("observe", {})

    limits = budget(seconds=1.0)
    runner = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = runner.run()
    assert result.outcome == "technical_failure" and result.episodes == 1
    assert result.stop_reason == "reflection_trial_budget_exhausted"
    assert not any(f["kind"] == "reflection_started" for f in frames(runner, result))


def test_successor_config_only_adds_reflection_budget_and_protocol_text(tmp_path):
    from tara_dungeon.trial.config import load_config
    from tara_dungeon.game.guide import FILES_V8_GUIDE_SHA256

    old = load_config("experiments/pilot/qwen8b-thief-memory-v9.json").model_dump()
    new = load_config("experiments/pilot/qwen8b-thief-memory-v10.json").model_dump()
    for key in old.keys() - {"protocol", "prompt_suffix", "batch_id", "notes", "budget"}:
        assert old[key] == new[key]
    for key in old["budget"].keys() - {"reflection"}:
        assert old["budget"][key] == new["budget"][key]
    assert new["budget"]["reflection"] == {
        "model_requests": 12,
        "tokens": 150000,
        "tool_requests": 20,
        "seconds": 300,
    }
    runner = make_runner(
        tmp_path, lambda messages, info: call("observe", {}), budget(), protocol="files-v8"
    )
    assert runner.manifest()["player_guide"]["sha256"] == FILES_V8_GUIDE_SHA256
    assert "MODEL-BUDGET CUTOFF REFLECTION" in runner.prompt()
