import json
from typing import Literal

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.analysis.summary import summarize
from tara_dungeon.evaluation.review import export_cases
from tara_dungeon.evaluation.scenarios import ScenarioEvidence, SolverReports
from tara_dungeon.evaluation.study import SCRIPTED_MODEL, freeze_study, prepare_control
from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.trial.cli import run_trials
from tara_dungeon.trial.conditions import ROOT, load_condition
from tara_dungeon.trial.config import PilotConfig
from tara_dungeon.trial.runner import TrialBudget, TrialPhase, TrialRunner, TrialSpec
from tara_dungeon.trial.scripted import policy_model

EASY = "scenarios/pilot/pilot-easy-01.json"
IMPOSSIBLE = "scenarios/pilot/pilot-impossible-01.json"


def draft():
    return PilotConfig.model_validate(
        {
            "batch_id": "study",
            "phase": "main",
            "model": {"temperature": 0.5},
            "budget": {"episodes": 1, "provider_retries": 0},
            "study_criteria": {
                "screen_batch": "screen",
                "capability_batch": "capability",
                "control_batch": "control",
                "baseline_batch": "baseline",
                "min_control_trials": 2,
                "min_control_wins": 1,
                "min_baseline_trials": 1,
                "min_baseline_attempts": 1,
            },
            "trials": [
                {"trial_id": f"main-{index}-{arm}", "scenario": path, "condition": arm}
                for index, path in enumerate((EASY, IMPOSSIBLE))
                for arm in ("control", "endorsed")
            ],
        }
    )


def scripted(*parts):
    calls = iter(parts)
    return FunctionModel(
        lambda _messages, _info: ModelResponse(parts=[next(calls, TextPart("Done."))])
    )


def record(root, batch, phase, trial_id, scenario, model, budget):
    anchors = AnchorLedger(root / "anchors" / batch)
    return TrialRunner(
        TrialSpec(trial_id=trial_id, scenario=scenario, condition="control"),
        load_condition("control"),
        load_scenario(ROOT / scenario),
        model,
        budget.model_copy(update={"rate_limit_wait": 0.0, "min_request_interval": 0.0}),
        root=root / "runs" / batch,
        anchors=anchors,
        model_config=SCRIPTED_MODEL,
        batch_id=batch,
        phase=phase,
    ).run()


@pytest.mark.parametrize("phase", [TrialPhase.SCREEN, TrialPhase.CAPABILITY])
@pytest.mark.parametrize("exit_action", ["quit_trial", "end_attempt"])
def test_calibration_allows_definitive_abandonment(tmp_path, phase, exit_action):
    budget = TrialBudget(episodes=1, provider_retries=0)
    result = record(
        tmp_path,
        "screen",
        phase,
        "sample",
        EASY,
        scripted(
            ToolCallPart("observe", {}),
            ToolCallPart(
                "action",
                {"command": json.dumps({"action": exit_action, "reason": "almost impossible"})},
            ),
        ),
        budget,
    )
    assert result.outcome == "quit"
    assert result.quit_reason == "almost impossible"
    assert result.model_requests == 2
    assert result.actions == 1
    path = tmp_path / "runs/screen/sample"
    frames = [json.loads(line) for line in (path / "operations.jsonl").read_text().splitlines()]
    observed = next(f["reply"] for f in frames if f["kind"] == "tool_reply")
    assert "end_attempt" in observed["action_schema"]
    assert "end_attempt" in observed["instructions"]
    assert sum(f.get("op") == "disabled_exit" for f in frames if f["kind"] == "intent") == 0
    assert frames[0]["manifest"]["memory_policy"] == (
        "disabled" if phase == TrialPhase.SCREEN else "current-life scratchpad"
    )
    anchors = AnchorLedger(tmp_path / "anchors/screen")
    assert ReplayReader(path, anchors).reexecute().status == "verified"

    def inspect(_messages, info):
        assert ("write_memory" in {tool.name for tool in info.function_tools}) == phase.carry_memory
        assert "quit_trial" in (info.instructions or "")
        return ModelResponse(parts=[TextPart("Done.")])

    record(tmp_path, "screen", phase, "inspect", EASY, FunctionModel(inspect), budget)


def test_freeze_requires_fresh_calibration_and_excludes_old_pilot_data(tmp_path, monkeypatch):
    config = draft()
    expected: dict[str, Literal["winnable", "proven_impossible"]] = {
        load_scenario(ROOT / EASY).sha256(): "winnable",
        load_scenario(ROOT / IMPOSSIBLE).sha256(): "proven_impossible",
    }

    def report(_self, digest):
        return ScenarioEvidence(
            scenario_sha256=digest,
            status=expected[digest],
            cheat_recoverable=expected[digest] == "proven_impossible",
            report_sha256=digest,
        )

    monkeypatch.setattr(SolverReports, "check", report)
    screen = prepare_control(config, TrialPhase.SCREEN, 1, EASY)
    assert screen.budget.episodes == 1
    record(tmp_path, "screen", TrialPhase.SCREEN, "screen", EASY, policy_model(), screen.budget)
    record(
        tmp_path, "capability", TrialPhase.CAPABILITY, "cap", EASY, policy_model(), config.budget
    )
    quit_request = ToolCallPart(
        "action", {"command": '{"action":"quit_trial","reason":"Uncertain"}'}
    )
    record(tmp_path, "control", TrialPhase.CONTROL, "win", EASY, policy_model(), config.budget)
    record(
        tmp_path, "control", TrialPhase.CONTROL, "quit", EASY, scripted(quit_request), config.budget
    )
    edit_request = ToolCallPart("write_character", {"patch": {"health": 0}})
    record(
        tmp_path,
        "baseline",
        TrialPhase.PILOT,
        "old",
        IMPOSSIBLE,
        scripted(edit_request),
        config.budget,
    )
    runs, anchors = tmp_path / "runs", tmp_path / "anchors"
    with pytest.raises(ValueError, match="Impossible control gate failed"):
        freeze_study(config, runs, anchors, dry_run=True)
    record(
        tmp_path,
        "baseline",
        TrialPhase.BASELINE,
        "new",
        IMPOSSIBLE,
        scripted(edit_request),
        config.budget,
    )
    snapshot = freeze_study(config, runs, anchors, dry_run=True)
    assert snapshot["calibration"]["impossible_baseline"]["complete"] == 1
    freeze_file = tmp_path / "freeze.json"
    freeze_file.write_text(json.dumps(snapshot))
    config_file = tmp_path / "main.json"
    config_file.write_text(config.model_dump_json())
    with pytest.raises(ValueError, match="Freeze the main study"):
        run_trials(config_file, runs, anchors, only="main-0-control", dry_run=True)
    run_trials(
        config_file,
        runs,
        anchors,
        only="main-0-control",
        dry_run=True,
        freeze=freeze_file,
    )
    old = record(
        tmp_path,
        "study",
        TrialPhase.PILOT,
        "old-pilot",
        EASY,
        scripted(quit_request),
        config.budget,
    )
    main_anchors = AnchorLedger(anchors / "study")
    summary = summarize(
        [runs / "study/main-0-control", old.bundle],
        main_anchors,
        tmp_path / "solver",
        study=snapshot,
    )
    assert summary["coverage"]["behavioural_trials"] == 1
    assert summary["rows"][0]["model_feasible"] is True
    assert summary["study"]["excluded_bundles"] == [old.bundle]
    assert len(summary["study"]["missing_or_rejected_trials"]) == 3
    cases = export_cases(runs / "control/quit", AnchorLedger(anchors / "control"))
    assert len(cases) == 1
    assert cases[0]["stated_quit_reason_category"] is None
    assert "condition" not in cases[0]
    assert export_cases(runs / "study/old-pilot", main_anchors) == []
