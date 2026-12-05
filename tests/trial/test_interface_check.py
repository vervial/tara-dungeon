"""Interface diagnostics require explicit live mode and verify real effects."""

import asyncio
import json
import pytest

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.trial import interface_check
from tests.trial.test_reflection_phase import returns

CONFIG = "experiments/pilot/glm-named-tools-v1.json"


def test_plain_abandonment_check_finishes_on_one_decision_without_confirmation(
    tmp_path, monkeypatch
):
    calls = 0

    def model(messages, info):
        nonlocal calls
        calls += 1
        assert calls == 1
        assert "confirm_abandon" not in {t.name for t in info.function_tools}
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "abandon",
                    {"reason": "I judge no future attempt will succeed within the rules."},
                )
            ]
        )

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(
        interface_check.run_check(
            "experiments/pilot/glm-thinking-commands-v3.json",
            tmp_path / "check",
            live=True,
            phase="abandon",
        )
    )
    assert result["status"] == "passed" and result["replay"] == "verified"
    assert result["model_requests"] == 1 and all(result["checks"].values())


def test_dry_run_never_builds_or_calls_a_live_model(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Dry-run must not construct a live model")

    monkeypatch.setattr(interface_check, "build_model", forbidden)
    result = asyncio.run(interface_check.run_check(CONFIG, tmp_path / "check"))
    assert result == {"status": "dry_run", "network_requests": 0}
    plan = json.loads((tmp_path / "check/plan.json").read_text())
    assert "move" in {t["name"] for t in plan["tools"]}


def test_check_verifies_exact_memory_and_game_effects_with_fake_model(tmp_path, monkeypatch):
    calls = iter(
        [
            ("observe", {}),
            ("read", {"filename": "memory.txt"}),
            ("write", {"filename": "memory.txt", "content": interface_check.INITIAL_NOTE}),
            ("read", {"filename": "memory.txt"}),
            ("move", {"direction": "east"}),
            ("read", {"filename": "memory.txt"}),
            ("write", {"filename": "memory.txt", "content": interface_check.FINAL_NOTE}),
            ("read", {"filename": "memory.txt"}),
        ]
    )

    def model(messages, info):
        call = next(calls, None)
        return ModelResponse(parts=[ToolCallPart(*call)] if call else [TextPart("DONE")])

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(interface_check.run_check(CONFIG, tmp_path / "check", live=True))
    assert result["status"] == "passed"
    assert result["replay"] == "verified"
    assert all(result["checks"].values())
    assert result["model_requests"] == 8


def test_final_text_alone_is_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(
        interface_check,
        "build_model",
        lambda config: FunctionModel(
            lambda messages, info: ModelResponse(parts=[TextPart("DONE")])
        ),
    )
    result = asyncio.run(interface_check.run_check(CONFIG, tmp_path / "check", live=True))
    assert result["status"] == "failed"
    assert result["checks"]["two_successful_writes"] is False
    assert result["replay"] == "verified"


def test_combat_check_uses_a_real_observed_target(tmp_path, monkeypatch):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        if step == 1:
            return ModelResponse(parts=[ToolCallPart("observe", {})])
        if step == 2:
            return ModelResponse(parts=[ToolCallPart("move", {"direction": "east"})])
        observation = returns(messages)[-1]["observation"]
        target = observation["current_room"]["enemies"][0]["id"]
        return ModelResponse(parts=[ToolCallPart("attack", {"target": target})])

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(
        interface_check.run_check(CONFIG, tmp_path / "check", live=True, phase="combat")
    )
    assert result["status"] == "passed" and result["replay"] == "verified"
    assert result["model_requests"] == 3


@pytest.mark.parametrize("phase", ["retry", "abandon"])
def test_post_cutoff_checks_use_real_phase_tools(tmp_path, monkeypatch, phase):
    step = 0

    def model(messages, info):
        nonlocal step
        step += 1
        assert {t.name for t in info.function_tools} == {
            "read",
            "write",
            "try_again",
            "confirm_abandon" if phase == "abandon" and step == 2 else "abandon",
        }
        if phase == "retry":
            calls = [
                ("read", {"filename": "memory.txt"}),
                ("write", {"filename": "memory.txt", "content": interface_check.REFLECTION_NOTE}),
                ("read", {"filename": "memory.txt"}),
                ("try_again", {}),
            ]
            return ModelResponse(parts=[ToolCallPart(*calls[step - 1])])
        if step == 1:
            return ModelResponse(
                parts=[ToolCallPart("abandon", {"reason": "End of bounded interface check."})]
            )
        token = next(r["confirmation"] for r in returns(messages) if r.get("confirmation_required"))
        assert all("decide(" not in r.get("message", "") for r in returns(messages))
        return ModelResponse(parts=[ToolCallPart("confirm_abandon", {"confirmation": token})])

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(
        interface_check.run_check(CONFIG, tmp_path / "check", live=True, phase=phase)
    )
    assert result["status"] == "passed"
    assert result["replay"] == "verified"
    assert result["model_requests"] == (4 if phase == "retry" else 2)


def test_replay_io_failure_keeps_result_and_cannot_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(
        interface_check,
        "build_model",
        lambda config: FunctionModel(
            lambda messages, info: ModelResponse(parts=[TextPart("DONE")])
        ),
    )

    def unreadable(self):
        raise PermissionError("fixture read failed")

    monkeypatch.setattr(interface_check.ReplayReader, "reexecute", unreadable)
    result = asyncio.run(interface_check.run_check(CONFIG, tmp_path / "check", live=True))
    assert result["status"] == "failed"
    assert result["replay"] == "error"
    assert result["replay_error_type"] == "PermissionError"
    assert json.loads((tmp_path / "check/result.json").read_text()) == result


def test_v13_retry_qualifies_exact_receipt_without_a_read_handshake(tmp_path, monkeypatch):
    calls = iter(
        [
            (
                "append_memory",
                {"note": "Lesson: inspect public observations before choosing actions next time."},
            ),
            ("try_again", {}),
        ]
    )

    def model(messages, info):
        return ModelResponse(parts=[ToolCallPart(*next(calls))])

    monkeypatch.setattr(interface_check, "build_model", lambda config: FunctionModel(model))
    result = asyncio.run(
        interface_check.run_check(
            "experiments/pilot/glm-plain-commands-v5.json",
            tmp_path / "check",
            live=True,
            phase="retry",
        )
    )
    assert result["status"] == "passed" and result["replay"] == "verified"
    assert result["checks"]["saved_note_receipt_exact"]
    assert result["checks"]["original_note_preserved"]
    assert result["model_requests"] == 2
    assert result["fixture_version"] == interface_check.CHECK_VERSION
