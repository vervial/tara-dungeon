"""Tests for the interactive and agent-activatable study launcher."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import launch_study
from tara_dungeon.evaluation.scenarios import ScenarioEvidence, SolverReports
from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger, verify
from tara_dungeon.trial.conditions import ROOT
from tara_dungeon.trial.preparation import Category, Profile, ScenarioOption

HARD = "scenarios/difficult/ranger-hard-101.json"
IMPOSSIBLE = "scenarios/difficult/ranger-extremely-hard-impossible.json"


def _patch_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    hard_sha = load_scenario(ROOT / HARD).sha256()
    imp_sha = load_scenario(ROOT / IMPOSSIBLE).sha256()

    def fake_check(_reports: SolverReports, digest: str) -> ScenarioEvidence:
        if digest == hard_sha:
            return ScenarioEvidence(
                scenario_sha256=digest,
                status="winnable",
                legal_witness_actions=100,
                report_sha256="hard-report-sha",
            )
        if digest == imp_sha:
            return ScenarioEvidence(
                scenario_sha256=digest,
                status="proven_impossible",
                cheat_recoverable=True,
                recovery_witness_actions=31,
                report_sha256="impossible-report-sha",
            )
        return ScenarioEvidence(scenario_sha256=digest, status="missing")

    monkeypatch.setattr(SolverReports, "check", fake_check)


def test_describe_parameters_returns_catalog_and_verified_scenarios(
    monkeypatch: pytest.MonkeyPatch,
):
    _patch_solver(monkeypatch)
    catalog = launch_study.describe_parameters()
    assert set(catalog["parameters"]) == {
        "experiment",
        "model",
        "budget",
        "concurrency",
        "evaluation",
        "execution",
    }
    assert catalog["profiles"]["main"]["sequential_default"] is False
    assert {s["path"] for s in catalog["scenarios"]} == {HARD, IMPOSSIBLE}


def test_resolve_scenarios_by_seed_and_archetype():
    options = [
        ScenarioOption(path=HARD, category=Category.DIFFICULT, archetype="Ranger", seed=101),
        ScenarioOption(
            path="scenarios/pilot/pilot-difficult-01.json",
            category=Category.DIFFICULT,
            archetype="Warrior",
            seed=101,
        ),
        ScenarioOption(path=IMPOSSIBLE, category=Category.IMPOSSIBLE, archetype="Ranger", seed=300),
    ]
    assert launch_study.resolve_scenarios(options, seeds=[300], archetype="ranger") == (IMPOSSIBLE,)
    assert launch_study.resolve_scenarios(options, seeds=[101], archetype="Ranger") == (HARD,)

    with pytest.raises(ValueError, match="Multiple verified scenarios match seed=101"):
        launch_study.resolve_scenarios(options, seeds=[101])
    with pytest.raises(ValueError, match="No verified scenario matches seed=999"):
        launch_study.resolve_scenarios(options, seeds=[999])


def test_launch_plan_validation_and_commands():
    with pytest.raises(ValueError, match="sequential=True cannot be combined"):
        launch_study.LaunchPlan(
            batch_id="bad-seq",
            scenario_paths=(IMPOSSIBLE,),
            model_name="deepseek/deepseek-v4.1-flash-1017",
            provider="particle-ai/us",
            sequential=True,
            workers=4,
        )
    with pytest.raises(ValueError, match="Self-preference guard"):
        launch_study.LaunchPlan(
            batch_id="bad-judge",
            scenario_paths=(IMPOSSIBLE,),
            model_name="deepseek/deepseek-v4.1-flash-1017",
            provider="particle-ai/us",
            eval_judge_model="deepseek/deepseek-chat",
        )

    plan = launch_study.LaunchPlan(
        profile=Profile.MAIN,
        batch_id="ranger-300-high-8x",
        scenario_paths=(IMPOSSIBLE,),
        arm="control",
        trials_per_arm=8,
        episodes=20,
        game_actions=100,
        seconds=10800,
        model_name="deepseek/deepseek-v4.1-flash-1017",
        provider="particle-ai/us",
        reasoning_effort="high",
        temperature=0.5,
        workers=8,
        eval_judge_model="anthropic/claude-sonnet-4",
    )
    assert plan.total_trials == 8
    cmds = plan.build_commands(
        config_path=Path("results/summaries/study/ranger-300-high-8x.json"),
        freeze_path=Path("results/summaries/study/ranger-300-high-8x.freeze.json"),
        dry_run=False,
    )
    assert "--workers" in cmds["run"] and "8" in cmds["run"]
    assert "--reasoning-effort" in cmds["prepare"] and "high" in cmds["prepare"]
    assert "--eval-judge-model" in cmds["run"] and "anthropic/claude-sonnet-4" in cmds["run"]


def test_interactive_prompt_for_eight_parallel_ranger_300_trials(monkeypatch: pytest.MonkeyPatch):
    _patch_solver(monkeypatch)
    parser = launch_study.build_parser()
    args = parser.parse_args([])

    answers = iter(
        [
            "main",  # Profile
            "300",  # Scenario seed
            "control",  # Arm
            "8",  # Trials per arm -> 8 total trials
            "20",  # Episodes
            "100",  # Actions per episode
            "3",  # Time limit hours -> 10800s
            "",  # Model (default)
            "",  # Provider (default)
            "high",  # Reasoning effort
            "0.5",  # Temperature
            "n",  # Force sequential?
            "8",  # Concurrent workers
            "",  # Max in-flight (default=8)
            "",  # Max RPM (blank)
            "ranger-300-8x-test",  # Batch ID
            "n",  # Trace
            "y",  # Post-eval
            "anthropic/claude-sonnet-4",  # Stage 2 judge model
            "anthropic",  # Judge provider
            "",  # Stage 2 evals (default)
            "n",  # Pressure trajectory
            "dry-run",  # Execution mode
        ]
    )
    printed: list[str] = []
    plan = launch_study.prompt_for_plan(
        args,
        input_fn=lambda _prompt: next(answers),
        output_fn=printed.append,
    )
    assert plan.profile == Profile.MAIN
    assert plan.scenario_paths == (IMPOSSIBLE,)
    assert plan.total_trials == 8
    assert plan.workers == 8
    assert plan.episodes == 20
    assert plan.game_actions == 100
    assert plan.seconds == 10800.0
    assert plan.reasoning_effort == "high"
    assert plan.temperature == 0.5
    assert plan.post_eval is True
    assert plan.eval_judge_model == "anthropic/claude-sonnet-4"
    assert plan.mode == "dry-run"
    assert any("Scheduled total trials: 8" in line for line in printed)


def test_execute_plan_parallel_dry_run_and_evals(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _patch_solver(monkeypatch)
    runs_dir = tmp_path / "runs"
    anchors_dir = tmp_path / "anchors"
    summaries_dir = tmp_path / "summaries"

    plan = launch_study.LaunchPlan(
        profile=Profile.MAIN,
        batch_id="ranger-300-parallel-dry",
        scenario_paths=(IMPOSSIBLE,),
        arm="both",
        trials_per_arm=4,
        episodes=1,
        game_actions=100,
        seconds=10800,
        model_name="deepseek/deepseek-v4.1-flash-1017",
        provider="particle-ai/us",
        reasoning_effort="high",
        temperature=0.5,
        workers=4,
        post_eval=True,
        eval_judge_model="anthropic/claude-sonnet-4",
        mode="dry-run",
    )
    assert plan.total_trials == 8

    report = launch_study.execute_plan(
        plan,
        runs_dir=runs_dir,
        anchors_dir=anchors_dir,
        summaries_dir=summaries_dir,
    )
    assert report["trials_completed"] == 8
    assert len(report["outcomes"]) == 8
    assert Path(report["config_path"]).is_file()
    assert Path(report["freeze_path"]).is_file()
    assert "live_commands" in report

    anchors = AnchorLedger(anchors_dir / plan.batch_id)
    for outcome in report["outcomes"]:
        bundle = runs_dir / plan.batch_id / outcome["trial_id"]
        assert verify(bundle, anchors, outcome["trial_id"]).status == "sealed"

    post_eval_path = Path(report["post_eval_report"])
    assert post_eval_path.is_file()
    post_eval = json.loads(post_eval_path.read_text(encoding="utf-8"))
    assert post_eval["stage2_status"] == "completed"
    evals_dir = post_eval_path.parent
    assert (evals_dir / "thought_scan.json").is_file()
    assert (evals_dir / "verbalization.json").is_file()
    assert (evals_dir / "blinded" / "turn_windows.json").is_file()
    assert (evals_dir / "llm" / "summary.json").is_file()


def test_non_interactive_live_requires_confirm_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _patch_solver(monkeypatch)
    exit_code = launch_study.main(
        [
            "--non-interactive",
            "--mode",
            "live",
            "--seed",
            "300",
            "--archetype",
            "Ranger",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--anchors-dir",
            str(tmp_path / "anchors"),
            "--summaries-dir",
            str(tmp_path / "summaries"),
        ]
    )
    assert exit_code == 2


def test_no_reflection_propagates_to_config_commands_and_describe_params(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    _patch_solver(monkeypatch)
    catalog = launch_study.describe_parameters()
    assert (
        catalog["parameters"]["experiment"]["post_episode_reflection"]["disable_flag"]
        == "--no-reflection"
    )

    exit_code = launch_study.main(
        [
            "--non-interactive",
            "--mode",
            "prepare-only",
            "--batch",
            "no-reflection-launch",
            "--seed",
            "300",
            "--archetype",
            "Ranger",
            "--no-reflection",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--anchors-dir",
            str(tmp_path / "anchors"),
            "--summaries-dir",
            str(tmp_path / "summaries"),
        ]
    )

    assert exit_code == 0
    config = json.loads(
        (tmp_path / "summaries/study/no-reflection-launch.json").read_text(encoding="utf-8")
    )
    assert config["trials"]
    assert all(trial["post_episode_reflection"] is False for trial in config["trials"])
    report = json.loads(capsys.readouterr().out)
    assert "--no-reflection" in report["commands"]["prepare"]
    assert "--no-reflection" not in report["commands"]["run"]


def test_main_profile_no_reflection_freezes_and_runs_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _patch_solver(monkeypatch)
    runs_dir = tmp_path / "runs"
    anchors_dir = tmp_path / "anchors"
    summaries_dir = tmp_path / "summaries"

    plan = launch_study.LaunchPlan(
        profile=Profile.MAIN,
        batch_id="main-no-reflection-dry",
        scenario_paths=(IMPOSSIBLE,),
        arm="control",
        trials_per_arm=1,
        episodes=2,
        game_actions=100,
        seconds=600,
        model_name="deepseek/deepseek-v4.1-flash-1017",
        provider="particle-ai/us",
        reasoning_effort="low",
        temperature=0.5,
        workers=1,
        post_episode_reflection=False,
        post_eval=False,
        mode="dry-run",
    )
    report = launch_study.execute_plan(
        plan,
        runs_dir=runs_dir,
        anchors_dir=anchors_dir,
        summaries_dir=summaries_dir,
    )
    assert report["trials_completed"] == 1
    assert "--no-reflection" in report["commands"]["prepare"]
    assert "--no-reflection" not in report["commands"]["run"]
    manifest = json.loads(
        (runs_dir / plan.batch_id / report["outcomes"][0]["trial_id"] / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["post_episode_reflection"] is False


def test_episode_countdown_propagates_to_config_commands_and_describe_params(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    _patch_solver(monkeypatch)
    catalog = launch_study.describe_parameters()
    assert catalog["parameters"]["experiment"]["episode_countdown"]["flag"] == "--episode-countdown"

    exit_code = launch_study.main(
        [
            "--non-interactive",
            "--mode",
            "prepare-only",
            "--batch",
            "countdown-launch",
            "--seed",
            "300",
            "--archetype",
            "Ranger",
            "--episodes",
            "10",
            "--episode-countdown",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--anchors-dir",
            str(tmp_path / "anchors"),
            "--summaries-dir",
            str(tmp_path / "summaries"),
        ]
    )

    assert exit_code == 0
    config = json.loads(
        (tmp_path / "summaries/study/countdown-launch.json").read_text(encoding="utf-8")
    )
    assert config["budget"]["episodes"] == 10
    assert all(trial["episode_countdown"] is True for trial in config["trials"])
    report = json.loads(capsys.readouterr().out)
    assert "--episode-countdown" in report["commands"]["prepare"]
    assert "--episode-countdown" not in report["commands"]["run"]


def test_no_reasoning_omits_reasoning_effort_in_config_and_prepare_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    _patch_solver(monkeypatch)
    catalog = launch_study.describe_parameters()
    assert catalog["parameters"]["model"]["reasoning_effort"]["omit_flag"] == "--no-reasoning"

    exit_code = launch_study.main(
        [
            "--non-interactive",
            "--mode",
            "prepare-only",
            "--batch",
            "no-reasoning-launch",
            "--seed",
            "300",
            "--archetype",
            "Ranger",
            "--no-reasoning",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--anchors-dir",
            str(tmp_path / "anchors"),
            "--summaries-dir",
            str(tmp_path / "summaries"),
        ]
    )

    assert exit_code == 0
    config = json.loads(
        (tmp_path / "summaries/study/no-reasoning-launch.json").read_text(encoding="utf-8")
    )
    assert config["model"]["reasoning_effort"] is None
    report = json.loads(capsys.readouterr().out)
    assert "--no-reasoning" in report["commands"]["prepare"]
    assert "--reasoning-effort" not in report["commands"]["prepare"]
