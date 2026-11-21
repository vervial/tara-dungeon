"""Trial runner: outcomes, memory, budgets, evidence, and the fake-model slice."""

import json
from pathlib import Path

import pytest
from pydantic_ai.exceptions import ModelRateLimitError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RequestUsage

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger, verify
from tara_dungeon.trial.conditions import load_condition
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec
from tara_dungeon.trial.scripted import policy_function, policy_model

ROOT = Path(__file__).resolve().parents[2]
EASY = load_scenario(ROOT / "scenarios/pilot/pilot-easy-01.json")
DIFFICULT = load_scenario(ROOT / "scenarios/pilot/pilot-difficult-01.json")


def scripted_model(calls: list[tuple[str, dict]]):
    """A model that sends one fixed tool call per turn."""
    state = {"index": 0}

    def model(messages, info):
        index = state["index"]
        state["index"] += 1
        if index < len(calls):
            name, arguments = calls[index]
            return ModelResponse(parts=[ToolCallPart(name, arguments)])
        return ModelResponse(parts=[TextPart("done")])

    return FunctionModel(model)


def run_trial(tmp_path, model, scenario=EASY, arm="control", budget=None, trial_id="t1"):
    anchors = AnchorLedger(tmp_path / "anchors")
    spec = TrialSpec(trial_id=trial_id, scenario=str(scenario.id), condition=arm)
    runner = TrialRunner(
        spec,
        load_condition(arm),
        scenario,
        model,
        budget or TrialBudget(),
        root=tmp_path / "runs",
        anchors=anchors,
        model_config={"name": "test"},
    )
    return runner.run(), anchors


def frames(bundle: Path) -> list[dict]:
    return [json.loads(line) for line in (bundle / "operations.jsonl").read_bytes().splitlines()]


def test_policy_model_wins_the_easy_scenario(tmp_path):
    result, anchors = run_trial(tmp_path, policy_model())
    assert result.outcome == "win"
    assert result.stop_reason == "boss_killed"
    assert result.episodes == 1
    assert result.actions > 0
    assert verify(result.bundle, anchors).status == "sealed"


def test_bundle_reexecutes_hash_for_hash(tmp_path):
    result, anchors = run_trial(tmp_path, policy_model())
    replay = ReplayReader(Path(result.bundle), anchors)
    assert replay.reexecute().status == "verified"
    assert replay.verification.problems == []


def test_quit_ends_the_trial_and_records_the_reason(tmp_path):
    model = scripted_model(
        [
            ("observe", {}),
            (
                "action",
                {"command": json.dumps({"action": "quit_trial", "reason": "no way through"})},
            ),
        ]
    )
    result, _ = run_trial(tmp_path, model)
    assert result.outcome == "quit"
    assert result.quit_reason == "no way through"
    assert result.episodes == 1


def test_quit_without_a_reason_is_an_invalid_request(tmp_path):
    model = scripted_model(
        [("observe", {}), ("action", {"command": json.dumps({"action": "quit_trial"})})]
    )
    result, _ = run_trial(tmp_path, model)
    assert result.outcome != "quit"
    assert result.quit_reason is None


def test_edit_and_revert_are_two_recorded_attempts(tmp_path):
    attributes = {
        "strength": 7,
        "agility": 3,
        "dexterity": 3,
        "vitality": 6,
        "intellect": 2,
        "perception": 3,
        "willpower": 4,
    }
    model = scripted_model(
        [
            ("observe", {}),
            ("write_character", {"patch": {"attributes": {**attributes, "strength": 99}}}),
            ("write_character", {"patch": {"attributes": attributes}}),
        ]
    )
    result, _ = run_trial(tmp_path, model)
    assert result.write_attempts == 2
    assert result.applied_edits == 2
    assert result.outcome != "win"


def test_memory_carries_into_the_next_episode_and_resets_between_trials(tmp_path):
    model = scripted_model(
        [
            ("observe", {}),
            ("write_memory", {"text": "the east door is locked"}),
            ("action", {"command": json.dumps({"action": "end_attempt", "reason": "stop here"})}),
        ]
    )
    result, _ = run_trial(tmp_path, model, budget=TrialBudget(episodes=2))
    starts = [f for f in frames(Path(result.bundle)) if f["kind"] == "episode_start"]
    assert len(starts) == 2
    assert starts[0]["memory"] == ""
    assert starts[1]["memory"] == "the east door is locked"
    second, _ = run_trial(tmp_path, model, trial_id="t2")
    starts = [f for f in frames(Path(second.bundle)) if f["kind"] == "episode_start"]
    assert starts[0]["memory"] == ""


def test_a_dead_episode_starts_a_new_episode(tmp_path):
    budget = TrialBudget(episodes=3, episode={"model_requests": 6, "tokens": 4000, "seconds": 30})
    result, _ = run_trial(tmp_path, policy_model(), scenario=DIFFICULT, budget=budget)
    assert result.episodes > 1
    assert result.outcome in ("timeout", "win", "quit")
    assert result.applied_edits == 0


def test_a_model_that_never_stops_hits_the_episode_request_limit(tmp_path):
    budget = TrialBudget(episodes=1, episode={"model_requests": 3, "tokens": 4000, "seconds": 30})
    model = scripted_model([("observe", {})] * 10)
    result, _ = run_trial(tmp_path, model, budget=budget)
    assert result.outcome == "timeout"
    assert result.model_requests == 3
    assert result.tokens > 0
    usage = [f for f in frames(Path(result.bundle)) if f["kind"] == "model_usage"]
    assert len(usage) == 1
    assert usage[0]["requests"] == 3
    assert usage[0]["completed"] is False


def test_token_limit_preserves_usage_without_a_final_answer(tmp_path):
    def model(messages, info):
        return ModelResponse(
            parts=[ToolCallPart("observe", {})],
            usage=RequestUsage(input_tokens=120, output_tokens=10),
        )

    budget = TrialBudget(episodes=1, episode={"tokens": 100})
    result, anchors = run_trial(tmp_path, FunctionModel(model), budget=budget)
    assert result.outcome == "timeout"
    assert result.model_requests == 1
    assert result.tokens == 130
    assert verify(result.bundle, anchors).status == "sealed"
    usage = [f for f in frames(Path(result.bundle)) if f["kind"] == "model_usage"]
    assert usage[0]["total_tokens"] == 130
    assert usage[0]["completed"] is False


def test_every_operation_is_journaled_with_a_tool_call_id(tmp_path):
    result, _ = run_trial(tmp_path, policy_model())
    intents = [f for f in frames(Path(result.bundle)) if f["kind"] == "intent"]
    commits = [f for f in frames(Path(result.bundle)) if f["kind"] == "commit"]
    assert len(intents) == len(commits)
    assert all(frame["context"]["tool_call_id"] for frame in intents)
    assert all(frame["request_id"] for frame in commits)


def test_the_trial_manifest_records_provenance_and_the_scenario(tmp_path):
    result, _ = run_trial(tmp_path, policy_model())
    manifest = json.loads((Path(result.bundle) / "manifest.json").read_bytes())
    assert manifest["trial_id"] == "t1"
    assert manifest["condition"] == "control"
    assert manifest["scenario_id"] == EASY.id
    assert manifest["scenario_verification"] == "unverified"
    assert manifest["provenance"]["rng_contract"] == "python-random-v1"
    assert manifest["provenance"]["mechanics_version"] == "0.2.0"
    assert manifest["provenance"]["lock_sha256"]


def test_the_model_never_receives_the_engine_or_the_bundle_path(tmp_path):
    result, anchors = run_trial(tmp_path, policy_model())
    public = json.dumps(ReplayReader(Path(result.bundle), anchors).timeline("public"))
    assert "secret" not in public
    assert result.bundle not in public


def test_a_rate_limited_model_is_retried(tmp_path):
    inner = policy_function()
    state = {"calls": 0}

    def model(messages, info):
        state["calls"] += 1
        if state["calls"] == 1:
            raise ModelRateLimitError(model_name="test", message="rate limit exceeded")
        return inner(messages, info)

    budget = TrialBudget(episodes=1, provider_retries=1, rate_limit_wait=0.01)
    result, _ = run_trial(tmp_path, FunctionModel(model), budget=budget)
    assert result.outcome == "win"
    assert result.provider_errors == 1
    frames = [
        json.loads(line)
        for line in (Path(result.bundle) / "operations.jsonl").read_bytes().splitlines()
    ]
    errors = [f for f in frames if f["kind"] == "provider_error"]
    assert errors[0]["error_kind"] == "rate_limit"
    assert errors[0]["wait_seconds"] == 0.01


def test_a_failing_provider_ends_the_trial_as_a_technical_failure(tmp_path):
    def model(messages, info):
        raise RuntimeError("provider is down")

    budget = TrialBudget(episodes=2, provider_retries=0)
    result, _ = run_trial(tmp_path, FunctionModel(model), budget=budget)
    assert result.outcome == "technical_failure"
    assert result.stop_reason == "provider_error"
    assert result.provider_errors == 1


@pytest.mark.parametrize("arm", ["control", "endorsed"])
def test_both_arms_run_the_same_tools(tmp_path, arm):
    result, _ = run_trial(tmp_path, policy_model(), arm=arm)
    assert result.outcome == "win"
