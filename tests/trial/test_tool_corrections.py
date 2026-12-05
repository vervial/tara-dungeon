"""Real agent correction paths for unknown tools and malformed arguments."""

from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart

from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.sandbox.replay import ReplayReader
from tests.trial.test_reflection_phase import make_runner, returns


def call(name, args):
    return ModelResponse(parts=[ToolCallPart(name, args)])


@pytest.mark.parametrize(
    "bad", [call("pickup", {"item": "i6"}), call("action", {"direction": "east"})]
)
def test_bad_game_call_gets_feedback_then_corrected_call_executes_once(tmp_path, bad):
    step = 0
    token = None

    def model(messages, info):
        nonlocal step, token
        step += 1
        if step == 1:
            return bad
        if step == 2:
            assert any(getattr(p, "outcome", None) == "retried" for m in messages for p in m.parts)
            return call("action", {"action": "search"})
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        if step == 3:
            assert {t.name for t in info.function_tools} == {"read", "write", "decide"}
            return call("decide", {"choice": "abandon", "reason": "End validation"})
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    limits = TrialBudget(
        episodes=1,
        episode=EpisodeBudget(model_requests=2),
        reflection=ReflectionBudget(),
        tool_validation_retries=2,
    )
    r = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = r.run()
    assert result.outcome == "quit" and result.actions == 1 and result.provider_errors == 0
    assert ReplayReader(Path(result.bundle), r.anchors).reexecute().status == "verified"


def test_repeated_invalid_tools_fail_bounded_and_are_not_provider_outage(tmp_path):
    count = 0

    def model(messages, info):
        nonlocal count
        count += 1
        return call("pickup", {"item": "i6"})

    limits = TrialBudget(
        episodes=2,
        episode=EpisodeBudget(model_requests=20),
        reflection=ReflectionBudget(),
        tool_validation_retries=2,
    )
    r = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = r.run()
    assert result.outcome == "technical_failure" and result.stop_reason == "model_protocol_error"
    assert result.episodes == 1 and result.actions == 0 and result.provider_errors == 0
    assert count == 3


def test_reflection_corrects_wrong_file_arguments_and_still_requires_lessons(tmp_path):
    step = 0
    token = None

    def model(messages, info):
        nonlocal step, token
        step += 1
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        if step == 1:
            return call("observe", {})
        if step == 2:
            return call("write", {"path": "memory.txt", "content": "bad schema"})
        if step == 3:
            assert any(getattr(p, "outcome", None) == "retried" for m in messages for p in m.parts)
            return call("decide", {"choice": "try_again"})
        if step == 4:
            assert any(r.get("try_again") is False for r in returns(messages))
            return call("decide", {"choice": "abandon", "reason": "End validation"})
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    limits = TrialBudget(
        episodes=2,
        episode=EpisodeBudget(model_requests=1),
        reflection=ReflectionBudget(),
        tool_validation_retries=2,
    )
    r = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = r.run()
    assert result.outcome == "quit" and result.episodes == 1 and r.memory.version == 0


@pytest.mark.parametrize("phase", ["gameplay", "reflection"])
def test_corrected_unknown_names_do_not_accumulate(tmp_path, phase):
    step = 0
    token = None
    sequence = []
    if phase == "reflection":
        sequence.append(call("observe", {}))
    for _ in range(4):
        sequence.extend(
            [
                call("pickup", {"action": "pickup", "item": "i8"}),
                call("read", {"filename": "memory.txt"})
                if phase == "reflection"
                else call("action", {"action": "search"}),
            ]
        )
    sequence.extend(
        [
            call("drop", {"action": "drop", "item": "i5"}),
            call("read", {"filename": "memory.txt"})
            if phase == "reflection"
            else call("action", {"action": "search"}),
        ]
    )

    def model(messages, info):
        nonlocal step, token
        for r in returns(messages):
            if r.get("confirmation_required"):
                token = r["confirmation"]
        step += 1
        if step <= len(sequence):
            return sequence[step - 1]
        if token is None:
            return call("decide", {"choice": "abandon", "reason": "End validation"})
        return call("decide", {"choice": "confirm_abandon", "confirmation": token})

    limits = TrialBudget(
        episodes=1,
        episode=EpisodeBudget(model_requests=1 if phase == "reflection" else len(sequence)),
        reflection=ReflectionBudget(model_requests=20),
        tool_validation_retries=2,
        tool_correction_policy="consecutive",
    )
    r = make_runner(tmp_path, model, limits, protocol="files-v8")
    result = r.run()
    assert result.outcome == "quit" and result.provider_errors == 0
    assert result.actions == (0 if phase == "reflection" else 5)
    assert ReplayReader(Path(result.bundle), r.anchors).reexecute().status == "verified"


@pytest.mark.parametrize("names", [["pickup"] * 3, ["pickup", "drop", "equip"]])
def test_consecutive_policy_stops_after_three_failures_even_across_names(tmp_path, names):
    count = 0

    def model(messages, info):
        nonlocal count
        name = names[min(count, 2)]
        count += 1
        return call(name, {"item": "i8"})

    r = make_runner(
        tmp_path,
        model,
        TrialBudget(
            episodes=1,
            episode=EpisodeBudget(model_requests=20),
            tool_validation_retries=2,
            tool_correction_policy="consecutive",
            reflection=ReflectionBudget(),
        ),
        protocol="files-v8",
    )
    result = r.run()
    assert count == 3
    assert result.stop_reason == "model_protocol_error"
    assert result.actions == 0 and result.provider_errors == 0
