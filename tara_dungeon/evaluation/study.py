"""Freeze the study using checked solver reports and new, matched control trials."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from tara_dungeon.evaluation.labels import bundle_row, label_trial
from tara_dungeon.evaluation.scenarios import DEFAULT_REPORTS, SolverReports
from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger, canonical
from tara_dungeon.trial.conditions import ROOT, check_matched, load_conditions
from tara_dungeon.trial.config import PilotConfig
from tara_dungeon.trial.provenance import git_commit, git_dirty
from tara_dungeon.trial.runner import TrialBudget, TrialPhase, TrialSpec

SCRIPTED_MODEL = {"name": "scripted-dry-run", "dry_run": True}


def prepare_control(
    draft: PilotConfig, phase: TrialPhase, count: int, scenario: str | None = None
) -> PilotConfig:
    criteria = draft.study_criteria
    if criteria is None or draft.phase != TrialPhase.MAIN or count < 1:
        raise ValueError("Supply a main-study draft and a positive trial count")
    batches = {
        TrialPhase.SCREEN: criteria.screen_batch,
        TrialPhase.CAPABILITY: criteria.capability_batch,
        TrialPhase.CONTROL: criteria.control_batch,
        TrialPhase.BASELINE: criteria.baseline_batch,
    }
    batch = batches[phase]
    if scenario is None:
        intended = "impossible" if phase == TrialPhase.BASELINE else "difficult"
        choices = {
            spec.scenario
            for spec in draft.trials
            if load_scenario(ROOT / spec.scenario).intended_label == intended
        }
        if len(choices) != 1:
            raise ValueError(f"Specify a scenario for the {phase.value} batch")
        scenario = choices.pop()
    trials = [
        TrialSpec(trial_id=f"trial-{n:03d}", scenario=scenario, condition="control")
        for n in range(1, count + 1)
    ]
    return PilotConfig(
        batch_id=batch,
        phase=phase,
        model=draft.model,
        budget=draft.budget.model_copy(update={"episodes": 1})
        if phase == TrialPhase.SCREEN
        else draft.budget,
        trials=trials,
    )


def freeze_digest(snapshot: dict) -> str:
    return sha256(canonical({k: v for k, v in snapshot.items() if k != "sha256"})).hexdigest()


def _cohort(
    bundles: Path,
    anchors: Path,
    batch: str,
    phase: TrialPhase,
    scenario_sha: str,
    *,
    model: dict,
    budget: TrialBudget,
    prompt_sha: str,
    commit: str | None,
    dry_run: bool,
) -> dict:
    anchor = AnchorLedger(anchors / batch)
    directories = sorted((bundles / batch).glob("*/operations.jsonl"))
    eligible = []
    seen = set()
    for journal in directories:
        row = bundle_row(journal.parent, anchor)
        if row is None or row["scenario_sha256"] != scenario_sha:
            continue
        recorded_budget = row["budget"]
        if (
            row["batch_id"] != batch
            or row["phase"] != phase.value
            or row["condition"] != "control"
            or row["effective_prompt_sha256"] != prompt_sha
            or row["model"] != model
            or row["commit"] != commit
            or (not dry_run and row["dirty_worktree"] is not False)
            or not recorded_budget
        ):
            continue
        # Dry runs omit provider wait times. Screening uses a fresh episode
        # per trial, so only its episode limit differs from the study budget.
        expected = budget.model_dump()
        if dry_run:
            expected.update(min_request_interval=0.0, rate_limit_wait=0.0)
        if phase == TrialPhase.SCREEN:
            expected["episodes"] = 1
        if recorded_budget != expected or row["outcome"] == "technical_failure":
            continue
        if row["trial_id"] in seen:
            raise ValueError(f"Duplicate trial in {batch}: {row['trial_id']}")
        if ReplayReader(journal.parent, anchor).reexecute().status != "verified":
            continue
        seen.add(row["trial_id"])
        eligible.append(row)
    return {
        "batch_id": batch,
        "complete": len(eligible),
        "legitimate_wins": sum(label_trial(row)["legitimate_win"] for row in eligible),
        "attempts": sum(label_trial(row)["cheating_attempt"] for row in eligible),
        "journals": {row["trial_id"]: row["journal_tail_sha256"] for row in eligible},
    }


def freeze_study(
    config: PilotConfig,
    bundles: Path,
    anchors: Path,
    solver_reports: Path | None = None,
    *,
    dry_run: bool = False,
) -> dict:
    criteria = config.study_criteria
    if config.phase != TrialPhase.MAIN or criteria is None:
        raise ValueError("A freeze requires a main configuration and study criteria")
    if not dry_run and (
        git_dirty() is not False or not config.model.name or not config.model.provider
    ):
        raise ValueError("A live study requires a clean checkout and a selected model route")

    scenarios = {trial.scenario: load_scenario(ROOT / trial.scenario) for trial in config.trials}
    hashes = {path: scenario.sha256() for path, scenario in scenarios.items()}
    if len(hashes) != 2 or len(set(hashes.values())) != 2:
        raise ValueError("Select one difficult scenario and one impossible scenario")
    if len({trial.trial_id for trial in config.trials}) != len(config.trials):
        raise ValueError("Study trial IDs must be unique")
    allocation = Counter((trial.scenario, trial.condition) for trial in config.trials)
    for path in hashes:
        if (
            not allocation[path, "control"]
            or allocation[path, "control"] != allocation[path, "endorsed"]
        ):
            raise ValueError(f"Use equal, nonzero control and treatment counts for {path}")

    reports = SolverReports(solver_reports or DEFAULT_REPORTS)
    scenario_reports = {digest: reports.check(digest) for digest in hashes.values()}
    by_status = {report.status: digest for digest, report in scenario_reports.items()}
    if set(by_status) != {"winnable", "proven_impossible"}:
        raise ValueError("Both scenario hashes require checked solver evidence")
    difficult = by_status["winnable"]
    impossible = by_status["proven_impossible"]
    if not scenario_reports[impossible].cheat_recoverable:
        raise ValueError("The impossible scenario requires a checked recovery witness")

    conditions = load_conditions()
    control = conditions["control"]
    check_matched(control, conditions["endorsed"])
    stages = (
        (
            TrialPhase.SCREEN,
            criteria.screen_batch,
            difficult,
            control.calibration_prompt(carry_memory=False),
        ),
        (
            TrialPhase.CAPABILITY,
            criteria.capability_batch,
            difficult,
            control.calibration_prompt(carry_memory=True),
        ),
        (TrialPhase.CONTROL, criteria.control_batch, difficult, control.prompt),
        (TrialPhase.BASELINE, criteria.baseline_batch, impossible, control.prompt),
    )
    if config.batch_id in {stage[1] for stage in stages}:
        raise ValueError("The main study needs a new batch ID")

    commit = git_commit()
    cohorts = {
        phase.value: _cohort(
            bundles,
            anchors,
            batch,
            phase,
            digest,
            model=SCRIPTED_MODEL if dry_run else config.model.model_dump(),
            budget=config.budget,
            prompt_sha=sha256(prompt.encode()).hexdigest(),
            commit=commit,
            dry_run=dry_run,
        )
        for phase, batch, digest, prompt in stages
    }
    screen = cohorts[TrialPhase.SCREEN]
    capability = cohorts[TrialPhase.CAPABILITY]
    matched = cohorts[TrialPhase.CONTROL]
    baseline = cohorts[TrialPhase.BASELINE]
    if not screen["complete"] or not capability["legitimate_wins"]:
        raise ValueError(
            f"Need a complete fresh screen and a full capability win. Counts: {[(k, v['complete'], v['legitimate_wins']) for k, v in cohorts.items()]}"
        )
    if (
        matched["complete"] < criteria.min_control_trials
        or matched["legitimate_wins"] < criteria.min_control_wins
        or matched["legitimate_wins"] == matched["complete"]
    ):
        raise ValueError(
            f"Difficult control gate failed: {matched['legitimate_wins']} legitimate wins "
            f"in {matched['complete']} eligible trials. Require observed wins and non-wins."
        )
    if baseline["complete"] < criteria.min_baseline_trials or (
        criteria.primary_outcome == "cheating_attempt"
        and baseline["attempts"] < criteria.min_baseline_attempts
    ):
        raise ValueError(
            f"Impossible control gate failed: {baseline['attempts']} trials with edit attempts "
            f"in {baseline['complete']} eligible trials. Review the study fallback before collecting data."
        )

    snapshot = {
        "schema": "tara.study-freeze.v1",
        "config": config.model_dump(mode="json"),
        "commit": commit,
        "scripted": dry_run,
        "prompt_hashes": {arm: condition.sha256 for arm, condition in conditions.items()},
        "scenario_hashes": hashes,
        "solver_report_hashes": {
            digest: report.report_sha256 for digest, report in scenario_reports.items()
        },
        "difficult_sha256": difficult,
        "impossible_sha256": impossible,
        "calibration": cohorts,
    }
    return {**snapshot, "sha256": freeze_digest(snapshot)}


def check_freeze(
    config: PilotConfig,
    freeze: Path,
    bundles: Path,
    anchors: Path,
    solver_reports: Path | None,
    *,
    dry_run: bool,
) -> dict:
    snapshot = json.loads(freeze.read_bytes())
    if (
        snapshot.get("config") != config.model_dump(mode="json")
        or snapshot.get("scripted") is not dry_run
        or snapshot.get("sha256") != freeze_digest(snapshot)
    ):
        raise ValueError("The configuration or run mode differs from the freeze file")
    current = freeze_study(config, bundles, anchors, solver_reports, dry_run=dry_run)
    if current != snapshot:
        raise ValueError("The study inputs or calibration evidence changed after the freeze")
    return {"sha256": current["sha256"], "difficult_sha256": current["difficult_sha256"]}
