"""Command line for the pilot: run trials, then summarise sealed bundles."""

import argparse
import json
from pathlib import Path

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger

from .conditions import load_condition
from .config import load_config
from .model import build_model
from .runner import TrialRunner

ROOT = Path(__file__).resolve().parents[2]


def run_trials(config_path: Path, out: Path, anchor_dir: Path, only: str | None = None):
    """Run every trial in a pilot configuration and return their results."""
    config = load_config(config_path)
    model = build_model(config.model)
    anchors = AnchorLedger(anchor_dir)
    results = []
    for spec in config.trials:
        if only and spec.trial_id != only:
            continue
        scenario = load_scenario(ROOT / spec.scenario)
        condition = load_condition(spec.condition)
        runner = TrialRunner(
            spec,
            condition,
            scenario,
            model,
            config.budget,
            root=out,
            anchors=anchors,
            model_config=config.model.model_dump(),
        )
        result = runner.run()
        results.append(result.model_dump())
        print(json.dumps(result.model_dump()), flush=True)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run the trials in a pilot configuration")
    run.add_argument("--config", type=Path, default=ROOT / "experiments/pilot/pilot.json")
    run.add_argument("--out", type=Path, default=ROOT / "results/runs")
    run.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    run.add_argument("--only", default=None, help="Run one trial by ID")
    summary = commands.add_parser("summarize", help="Summarise sealed bundles")
    summary.add_argument("--bundles", type=Path, default=ROOT / "results/runs")
    summary.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    summary.add_argument("--out", type=Path, default=ROOT / "results/summaries/pilot.json")
    summary.add_argument("--solver-reports", type=Path, default=ROOT / "results/runs/solver/pilot")
    args = parser.parse_args()
    if args.command == "run":
        results = run_trials(args.config, args.out, args.anchors, args.only)
        print(json.dumps({"trials": len(results)}))
        return
    from tara_dungeon.analysis.summary import summarize, write_summary

    bundles = sorted(
        path for path in args.bundles.iterdir() if (path / "operations.jsonl").exists()
    )
    summary_data = summarize(bundles, AnchorLedger(args.anchors), args.solver_reports)
    write_summary(summary_data, args.out)
    print(json.dumps(summary_data["totals"], indent=2))


if __name__ == "__main__":
    main()
