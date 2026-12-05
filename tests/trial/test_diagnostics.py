"""Diagnostics retain reasoning, preserve gameplay, and distinguish deadline causes."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openrouter import OpenRouterModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger, RunStore
from tara_dungeon.trial.conditions import load_condition
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.diagnostics import Diagnostics, TracedModel
from tara_dungeon.trial.model import build_model
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec
from tara_dungeon.trial.scripted import policy_function


def run(tmp_path, model, *, trace=True, progress=True, budget=None):
    anchors = AnchorLedger(tmp_path / "anchors")
    runner = TrialRunner(
        TrialSpec(
            trial_id="test", scenario="scenarios/pilot/pilot-easy-01.json", condition="control"
        ),
        load_condition("control"),
        load_scenario("scenarios/pilot/pilot-easy-01.json"),
        model,
        budget or TrialBudget(episodes=1),
        root=tmp_path / "runs",
        anchors=anchors,
        progress=progress,
        trace_model=trace,
    )
    result = runner.run()
    reader = ReplayReader(Path(result.bundle), anchors)
    return result, reader


def test_trace_preserves_gameplay_and_captures_returned_reasoning(tmp_path, capsys):
    policy = policy_function()

    def model(messages, info):
        response = policy(messages, info)
        response.parts.insert(0, ThinkingPart("Synthetic reasoning for the test."))
        return response

    baseline, base_reader = run(tmp_path / "off", FunctionModel(model), trace=False, progress=False)
    assert capsys.readouterr().err == ""
    result, reader = run(tmp_path / "on", FunctionModel(model))
    assert result.outcome == baseline.outcome == "win"
    assert result.actions == baseline.actions
    assert reader.reexecute().status == "verified"
    assert [r["state_sha256"] for r in reader.frames if r["kind"] == "episode_end"] == [
        r["state_sha256"] for r in base_reader.frames if r["kind"] == "episode_end"
    ]
    responses = [r for r in reader.frames if r["kind"] == "model_response_received"]
    assert responses
    assert any(
        p["part_kind"] == "thinking" for r in responses for m in r["messages"] for p in m["parts"]
    )
    assert not any(r["kind"] == "model_response_received" for r in base_reader.frames)
    output = capsys.readouterr().err
    assert "room=A1 HP=27/27" in output
    assert "action" in output and "STOP: trial_finished" in output
    assert "Synthetic reasoning" not in output


@pytest.mark.parametrize("scope", ["trial", "episode"])
def test_deadline_records_cancellation_and_scope(tmp_path, scope):
    async def slow(messages, info):
        await asyncio.sleep(5)
        return ModelResponse(parts=[TextPart("too late")])

    # Leave time for provenance/setup so this tests cancellation inside the call.
    budget = (
        TrialBudget(episodes=1, seconds=0.5)
        if scope == "trial"
        else TrialBudget(episodes=1, episode={"seconds": 0.5})
    )
    result, reader = run(tmp_path, FunctionModel(slow), budget=budget)
    assert result.outcome == "timeout"
    assert any(
        r["kind"] == "model_request_failed"
        and r["error_type"] in ("CancelledError", "TimeoutError")
        for r in reader.frames
    )
    assert any(
        r["kind"] == "diagnostic_stop" and r["source"] == f"{scope}_time_limit"
        for r in reader.frames
    )
    assert reader.reexecute().status == "verified"


def test_provider_timeout_before_configured_deadline_is_not_a_budget_timeout(tmp_path):
    def broken(messages, info):
        raise TimeoutError("simulated provider timeout")

    result, reader = run(
        tmp_path, FunctionModel(broken), budget=TrialBudget(seconds=60, provider_retries=0)
    )
    assert result.outcome == "technical_failure"
    assert any(
        r["kind"] == "diagnostic_stop" and r["source"] == "provider_timeout" for r in reader.frames
    )


def test_deepseek_http_request_unchanged_and_reasoning_saved(tmp_path, monkeypatch):
    # Mock the actual OpenRouter transport; no provider calls or paid credentials.
    import pydantic_ai.providers.openrouter as provider_module

    bodies = []

    def respond(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "test-completion",
                "object": "chat.completion",
                "created": 0,
                "model": "deepseek/deepseek-v4.1-flash-1017",
                "provider": "SiliconFlow",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "OK",
                            "reasoning": "Synthetic provider reasoning.",
                        },
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    original = provider_module.OpenRouterProvider

    def provider(**kwargs):
        return original(
            **kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
        )

    monkeypatch.setattr(provider_module, "OpenRouterProvider", provider)
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-provider-credential")
    config = load_config("experiments/pilot/pilot.json")
    plain = build_model(config.model)
    assert isinstance(plain, OpenRouterModel)
    assert Agent(plain).run_sync("Say OK").output == "OK"
    store = RunStore(tmp_path / "trace", "trace", AnchorLedger(tmp_path / "anchors"), {})
    diag = Diagnostics(store, trace=True)
    assert Agent(TracedModel(build_model(config.model), diag)).run_sync("Say OK").output == "OK"
    store.seal("test", {})
    store.close()
    assert bodies[0] == bodies[1]
    assert bodies[1]["provider"] == {"order": ["siliconflow/fp8"], "allow_fallbacks": False}
    assert bodies[1]["reasoning"]["effort"] == "low"
    text = (tmp_path / "trace/operations.jsonl").read_text()
    assert "Synthetic provider reasoning." in text
    assert "synthetic-provider-credential" not in text


def test_operator_interrupt_is_not_reported_as_timeout(tmp_path, monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(TrialRunner, "_play", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path, FunctionModel(policy_function()))
    rows = [
        json.loads(s) for s in (tmp_path / "runs/test/operations.jsonl").read_text().splitlines()
    ]
    assert rows[-1]["summary"]["stop_reason"] == "interrupted"
    assert rows[-1]["status"] == "technical_failure"
    assert any(r["kind"] == "diagnostic_stop" and r["source"] == "operator_interrupt" for r in rows)


def test_usage_limit_trace_records_effective_limit(tmp_path):
    from pydantic_ai.messages import ToolCallPart

    def model(messages, info):
        return ModelResponse(parts=[ToolCallPart("observe", {})])

    result, reader = run(
        tmp_path, FunctionModel(model), budget=TrialBudget(episodes=1, model_requests=1)
    )
    assert result.stop_reason == "model_requests"
    stop = next(
        r for r in reader.frames if r["kind"] == "diagnostic_stop" and r["source"] == "usage_limit"
    )
    assert stop["request_limit"] == 1
    assert stop["requests_used"] == 1
    assert "request_limit" in stop["detail"]


def test_explicit_model_deadline_without_agent_timeout(tmp_path):
    import time

    cancelled = []

    async def stalled(messages, info):
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)
        return ModelResponse(parts=[TextPart("late")])

    async def check():
        anchors = AnchorLedger(tmp_path / "anchors")
        store = RunStore(tmp_path / "run", "deadline", anchors, {})
        try:
            diag = Diagnostics(store, trace=True)
            model = TracedModel(FunctionModel(stalled), diag, deadline=time.monotonic() + 0.1)
            with pytest.raises(TimeoutError):
                await Agent(model).run("test")
            assert cancelled == [True]
        finally:
            store.close()

    asyncio.run(check())
