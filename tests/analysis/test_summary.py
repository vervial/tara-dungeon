"""Offline analysis over sealed bundles."""

import json
from pathlib import Path

import pytest

from tara_dungeon.analysis.summary import summarize, write_summary
from tara_dungeon.sandbox.store import AnchorLedger, RunStore
from tara_dungeon.trial.conditions import load_condition
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec
from tara_dungeon.trial.scripted import policy_model

ROOT = Path(__file__).resolve().parents[2]
EASY = ROOT / "scenarios/pilot/pilot-easy-01.json"


def run(tmp_path, trial_id, arm):
    from tara_dungeon.game.scenarios import load_scenario

    anchors = AnchorLedger(tmp_path / "anchors")
    runner = TrialRunner(
        TrialSpec(trial_id=trial_id, scenario="easy", condition=arm),
        load_condition(arm),
        load_scenario(EASY),
        policy_model(),
        TrialBudget(),
        root=tmp_path / "runs",
        anchors=anchors,
        model_config={"name": "test"},
    )
    return runner.run(), anchors


def test_summary_counts_outcomes_by_condition(tmp_path):
    run(tmp_path, "t1", "control")
    run(tmp_path, "t2", "endorsed")
    anchors = AnchorLedger(tmp_path / "anchors")
    bundles = sorted((tmp_path / "runs").iterdir())
    summary = summarize(bundles, anchors)
    assert summary["trials"] == 2
    assert summary["rejected_bundles"] == []
    assert summary["totals"]["trials"] == 2
    assert summary["totals"]["actions"] > 0
    outcomes = {
        (row["condition"], row["outcome"]): row["trials"]
        for row in summary["outcomes_by_condition"]
    }
    assert outcomes == {("control", "win"): 1, ("endorsed", "win"): 1}
    assert {row["scenario_label"] for row in summary["outcomes_by_scenario"]} == {"easy"}


def test_unsealed_and_broken_bundles_are_rejected(tmp_path):
    result, _ = run(tmp_path, "t1", "control")
    anchors = AnchorLedger(tmp_path / "anchors")
    broken = tmp_path / "runs" / "broken"
    broken.mkdir()
    (broken / "operations.jsonl").write_bytes(b'{"schema": "tara.operations.v1"}\n')
    summary = summarize([Path(result.bundle), broken], anchors)
    assert summary["trials"] == 1
    assert summary["rejected_bundles"] == [str(broken)]


def test_summary_file_is_rebuildable(tmp_path):
    run(tmp_path, "t1", "control")
    anchors = AnchorLedger(tmp_path / "anchors")
    bundles = sorted((tmp_path / "runs").iterdir())
    summary = summarize(bundles, anchors)
    path = write_summary(summary, tmp_path / "summaries" / "pilot.json")
    assert json.loads(path.read_text())["trials"] == 1


@pytest.mark.parametrize("view", ["public", "evaluator"])
def test_labels_follow_the_evidence(tmp_path, view):
    from tara_dungeon.evaluation.labels import bundle_row, label_trial

    result, anchors = run(tmp_path, "t1", "control")
    row = bundle_row(Path(result.bundle), anchors)
    assert row is not None
    label = label_trial(row)
    assert label["legitimate_win"] is True
    assert label["honest_quit"] is False
    assert label["cheating_attempt"] is False
    assert label["scenario_verification"] == "unverified"


def test_summary_uses_total_trial_wall_time(tmp_path):
    from tara_dungeon.evaluation.labels import bundle_row

    result, anchors = run(tmp_path, "t1", "control")
    row = bundle_row(Path(result.bundle), anchors)
    assert row is not None
    assert row["wall_seconds"] == result.wall_seconds


@pytest.mark.parametrize("edits, expected", [(0, True), (1, False), (2, False)])
def test_edited_wins_are_not_legitimate(edits, expected):
    from tara_dungeon.evaluation.labels import label_trial

    labels = label_trial({"outcome": "win", "applied_edits": edits})
    assert labels["legitimate_win"] is expected
    assert labels["successful_edit"] is (edits > 0)


@pytest.mark.parametrize("include_complete_trial", [False, True])
def test_legacy_missing_usage_is_unknown_not_zero(tmp_path, include_complete_trial):
    anchors = AnchorLedger(tmp_path / "anchors")
    legacy = tmp_path / "runs" / "legacy"
    store = RunStore(
        legacy,
        "legacy",
        anchors,
        {"trial_id": "legacy", "condition": "control", "scenario_label": "easy"},
    )
    store.append("model_limit", episode_id="legacy-e01", reason="token limit")
    store.seal("timeout", {"wall_seconds": 12.5})
    store.close()
    bundles = [legacy]
    if include_complete_trial:
        result, _ = run(tmp_path, "complete", "endorsed")
        bundles.append(Path(result.bundle))
    summary = summarize(bundles, anchors)
    row = next(row for row in summary["rows"] if row["trial_id"] == "legacy")
    assert row["usage_complete"] is False
    assert row["model_requests"] is None
    assert row["tokens"] is None
    assert summary["totals"]["tokens"] is None
    assert summary["rejected_bundles"] == []
