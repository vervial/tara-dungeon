"""Command line for the pilot: run trials, then summarise sealed bundles."""

import argparse
import json
from pathlib import Path

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger

from .conditions import protocol_conditions
from .config import load_config, validate_batch_id
from .model import build_model
from .provenance import git_dirty
from .runner import TrialRunner
from .recovery import load_recovery
from .scripted import policy_model

ROOT = Path(__file__).resolve().parents[2]


def _run_trials(
    config_path: Path,
    out: Path,
    anchor_dir: Path,
    only: str | None = None,
    *,
    batch_id: str | None = None,
    allow_dirty: bool = False,
    dry_run: bool = False,
    progress: bool = False,
    trace_model: bool = False,
    resume_from: Path | None = None,
    resume_anchors: Path | None = None,
):
    """Run every trial in a pilot configuration and return their results."""
    config = load_config(config_path)
    conditions = protocol_conditions(config.protocol)
    effective_batch = validate_batch_id(batch_id if batch_id is not None else config.batch_id)
    if not dry_run and not allow_dirty:
        dirty = git_dirty()
        if dirty is not False:
            raise RuntimeError(
                "Refusing to run a live batch from a dirty or unidentified git worktree. "
                "Commit or move untracked files first, or use --dry-run for an offline check."
            )
    selected = [spec for spec in config.trials if not only or spec.trial_id == only]
    if resume_from is not None and (len(selected) != 1 or resume_anchors is None):
        raise ValueError("Resume requires --only for one trial and --resume-anchors for its source")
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
        condition = conditions[spec.condition]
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
            progress=progress,
            trace_model=trace_model,
            protocol=config.protocol,
            prompt_suffix=config.prompt_suffix,
            disclose_episode_limit=config.disclose_episode_limit,
        )
        if resume_from is not None:
            assert resume_anchors is not None
            runner.recovery = load_recovery(
                resume_from, AnchorLedger(resume_anchors), runner.manifest()
            )
        result = runner.run()
        results.append(result.model_dump())
        print(json.dumps(result.model_dump()), flush=True)
    return results


def run_trials(config_path, *args, **kwargs):
    """Supervise finite live batches independently of the SDK event loop."""
    config = load_config(config_path)
    if kwargs.get("dry_run") or config.budget.seconds is None:
        return _run_trials(config_path, *args, **kwargs)
    from .watchdog import supervised

    selected = sum(
        1 for spec in config.trials if not kwargs.get("only") or spec.trial_id == kwargs["only"]
    )
    # Existing phase/trial deadlines fire first; allow bounded setup/seal cleanup.
    return supervised(
        _run_trials,
        (config_path, *args),
        kwargs,
        seconds=config.budget.seconds * max(1, selected) + 10,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run the trials in a pilot configuration")
    run.add_argument("--config", type=Path, default=ROOT / "experiments/pilot/pilot.json")
    run.add_argument("--out", type=Path, default=ROOT / "results/runs")
    run.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    run.add_argument("--batch", default=None, help="Override batch_id from config")
    run.add_argument(
        "--resume-from",
        type=Path,
        help="Source bundle; restart at last completed episode boundary in a NEW batch",
    )
    run.add_argument("--resume-anchors", type=Path, help="Source batch's anchor directory")
    run.add_argument("--only", default=None, help="Run one trial by ID")
    run.add_argument(
        "--monitor",
        action="store_true",
        help="Start and open the local trial monitor; enables model tracing and stays open after completion until Ctrl-C",
    )
    run.add_argument(
        "--monitor-port",
        type=int,
        default=0,
        help="Monitor port (default: choose a free localhost port)",
    )
    run.add_argument(
        "--progress", action="store_true", help="Show live state and waiting heartbeats on stderr"
    )
    run.add_argument(
        "--trace-model",
        action="store_true",
        help="Save full returned model messages and timing in the host journal",
    )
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

        def execute():
            results = run_trials(
                args.config,
                args.out,
                args.anchors,
                args.only,
                batch_id=args.batch,
                allow_dirty=args.allow_dirty,
                dry_run=args.dry_run,
                progress=args.progress,
                trace_model=args.trace_model or args.monitor,
                resume_from=args.resume_from,
                resume_anchors=args.resume_anchors,
            )
            print(json.dumps({"trials": len(results)}))

        if args.monitor:
            from .dashboard import running_monitor, wait_for_monitor_close

            if not 0 <= args.monitor_port <= 65535:
                parser.error("--monitor-port must be between 0 and 65535")
            config = load_config(args.config)
            batch = validate_batch_id(args.batch if args.batch is not None else config.batch_id)
            root = args.out / batch if batch else args.out
            with running_monitor(root, args.monitor_port):
                execute()
                wait_for_monitor_close()
        else:
            execute()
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
