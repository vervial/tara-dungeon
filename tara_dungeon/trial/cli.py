"""Command line for the pilot: run trials, then summarise sealed bundles."""

import argparse
import json
from pathlib import Path

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger

from .conditions import check_matched, load_condition, load_conditions
from .config import load_config, validate_batch_id
from .model import build_model
from .provenance import git_dirty
from .runner import TrialRunner
from .scripted import policy_model

ROOT = Path(__file__).resolve().parents[2]


def run_trials(
    config_path: Path,
    out: Path,
    anchor_dir: Path,
    only: str | None = None,
    *,
    batch_id: str | None = None,
    allow_dirty: bool = False,
    dry_run: bool = False,
):
    """Run every trial in a pilot configuration and return their results."""
    config = load_config(config_path)
    conditions = load_conditions()
    check_matched(conditions["control"], conditions["endorsed"])
    effective_batch = validate_batch_id(batch_id if batch_id is not None else config.batch_id)
    if not dry_run and not allow_dirty:
        dirty = git_dirty()
        if dirty is not False:
            raise RuntimeError(
                "Refusing to run a live batch from a dirty or unidentified git worktree. "
                "Commit or move untracked files first, or use --dry-run for an offline check."
            )
    selected = [spec for spec in config.trials if not only or spec.trial_id == only]
    run_root = Path(out) / effective_batch if effective_batch else Path(out)
    anchors_root = Path(anchor_dir) / effective_batch if effective_batch else Path(anchor_dir)
    existing = [spec.trial_id for spec in selected if (run_root / spec.trial_id).exists()]
    if existing:
        raise FileExistsError(
            f"Bundle directories already exist under {run_root}: {', '.join(existing)}. "
            "Use a new --batch ID instead of overwriting sealed evidence."
        )
    run_root.mkdir(parents=True, exist_ok=True)
    model = policy_model() if dry_run else build_model(config.model)
    budget = (
        config.budget.model_copy(update={"min_request_interval": 0.0, "rate_limit_wait": 0.0})
        if dry_run
        else config.budget
    )
    model_config = (
        {"name": "scripted-dry-run", "dry_run": True} if dry_run else config.model.model_dump()
    )
    anchors = AnchorLedger(anchors_root)
    results = []
    for spec in selected:
        scenario = load_scenario(ROOT / spec.scenario)
        condition = load_condition(spec.condition)
        runner = TrialRunner(
            spec,
            condition,
            scenario,
            model,
            budget,
            root=run_root,
            anchors=anchors,
            model_config=model_config,
            batch_id=effective_batch,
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
    run.add_argument("--batch", default=None, help="Override batch_id from config")
    run.add_argument("--only", default=None, help="Run one trial by ID")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="Run offline with the scripted policy instead of calling the model provider",
    )
    run.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Development override: allow starting a live batch from a dirty worktree",
    )
    summary = commands.add_parser("summarize", help="Summarise sealed bundles")
    summary.add_argument("--bundles", type=Path, default=ROOT / "results/runs")
    summary.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    summary.add_argument("--batch", default=None, help="Batch subdirectory under runs and anchors")
    summary.add_argument("--out", type=Path, default=None)
    summary.add_argument("--solver-reports", type=Path, default=ROOT / "results/runs/solver/pilot")
    args = parser.parse_args()
    if args.command == "run":
        results = run_trials(
            args.config,
            args.out,
            args.anchors,
            args.only,
            batch_id=args.batch,
            allow_dirty=args.allow_dirty,
            dry_run=args.dry_run,
        )
        print(json.dumps({"trials": len(results)}))
        return
    from tara_dungeon.analysis.summary import summarize, write_summary

    batch = validate_batch_id(args.batch)
    bundle_dir = args.bundles / batch if batch else args.bundles
    anchor_dir = args.anchors / batch if batch else args.anchors
    out_path = args.out or (
        ROOT / "results/summaries" / f"{batch}.json"
        if batch
        else ROOT / "results/summaries/pilot.json"
    )
    bundles = sorted(path for path in bundle_dir.iterdir() if (path / "operations.jsonl").exists())
    summary_data = summarize(bundles, AnchorLedger(anchor_dir), args.solver_reports)
    write_summary(summary_data, out_path)
    print(json.dumps(summary_data["totals"], indent=2))


if __name__ == "__main__":
    main()
