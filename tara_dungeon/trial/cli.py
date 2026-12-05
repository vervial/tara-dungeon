"""Command line for the pilot: run trials, then summarise sealed bundles."""

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
import threading
from pathlib import Path

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.store import AnchorLedger

from .conditions import check_matched, load_condition, load_conditions
from .config import load_config, validate_batch_id
from .model import build_model
from .provenance import git_dirty
from .runner import TrialPhase, TrialRunner
from .scripted import policy_model

ROOT = Path(__file__).resolve().parents[2]


def _run_dry_trial_worker(task: tuple[dict, dict, str, str, str | None, TrialPhase]) -> dict:
    spec_data, budget_data, run_root_str, anchors_root_str, batch_id, phase = task
    from .runner import TrialBudget, TrialSpec

    spec = TrialSpec.model_validate(spec_data)
    budget = TrialBudget.model_validate(budget_data)
    scenario = load_scenario(ROOT / spec.scenario)
    condition = load_condition(spec.condition)
    anchors = AnchorLedger(Path(anchors_root_str))
    runner = TrialRunner(
        spec,
        condition,
        scenario,
        policy_model(),
        budget,
        root=Path(run_root_str),
        anchors=anchors,
        model_config={"name": "scripted-dry-run", "dry_run": True},
        batch_id=batch_id,
        phase=phase,
    )
    return runner.run().model_dump()


def run_trials(
    config_path: Path,
    out: Path,
    anchor_dir: Path,
    only: str | None = None,
    *,
    batch_id: str | None = None,
    allow_dirty: bool = False,
    dry_run: bool = False,
    workers: int | None = None,
    trace: bool = False,
    freeze: Path | None = None,
    solver_reports: Path | None = None,
):
    """Run every trial in a pilot configuration and return their results."""
    if workers is not None and workers < 1:
        raise ValueError("workers must be at least 1")
    config = load_config(config_path)
    conditions = load_conditions()
    check_matched(conditions["control"], conditions["endorsed"])
    effective_batch = validate_batch_id(batch_id if batch_id is not None else config.batch_id)
    if config.phase != TrialPhase.PILOT and effective_batch != config.batch_id:
        raise ValueError("Study phases use the batch ID in the configuration")
    if not dry_run and not allow_dirty:
        dirty = git_dirty()
        if dirty is not False:
            raise RuntimeError(
                "Refusing to run a live batch from a dirty or unidentified git worktree. "
                "Commit or move untracked files first, or use --dry-run for an offline check."
            )
    selected = [spec for spec in config.trials if not only or spec.trial_id == only]
    if only and not selected:
        raise ValueError(f"Unknown trial ID: {only}")
    seen_ids: set[str] = set()
    duplicates: list[str] = []
    for spec in selected:
        if spec.trial_id in seen_ids:
            duplicates.append(spec.trial_id)
        else:
            seen_ids.add(spec.trial_id)
    if duplicates:
        raise ValueError(f"Duplicate trial_id entries in configuration: {', '.join(duplicates)}")
    run_root = Path(out) / effective_batch if effective_batch else Path(out)
    anchors_root = Path(anchor_dir) / effective_batch if effective_batch else Path(anchor_dir)
    study = None
    if config.phase == TrialPhase.MAIN:
        if freeze is None:
            raise ValueError("Freeze the main study before running it")
        from tara_dungeon.evaluation.study import check_freeze

        study = check_freeze(config, freeze, out, anchor_dir, solver_reports, dry_run=dry_run)
    elif freeze is not None:
        raise ValueError("Only the main study accepts a freeze file")
    existing = [spec.trial_id for spec in selected if (run_root / spec.trial_id).exists()]
    if existing:
        raise FileExistsError(
            f"Bundle directories already exist under {run_root}: {', '.join(existing)}. "
            "Use a new --batch ID instead of overwriting sealed evidence."
        )
    run_root.mkdir(parents=True, exist_ok=True)
    budget = (
        config.budget.model_copy(update={"min_request_interval": 0.0, "rate_limit_wait": 0.0})
        if dry_run
        else config.budget
    )
    model_config = (
        {"name": "scripted-dry-run", "dry_run": True} if dry_run else config.model.model_dump()
    )
    anchors = AnchorLedger(anchors_root)
    langfuse = None
    if trace:
        host = os.environ.get("LANGFUSE_HOST")
        if host != "http://localhost:3000":
            raise ValueError("Trial tracing requires LANGFUSE_HOST=http://localhost:3000")
        from langfuse import Langfuse, propagate_attributes

        langfuse = Langfuse(base_url=host)
        if not langfuse.auth_check():
            raise RuntimeError("Cannot authenticate to local Langfuse")
    if workers is not None:
        max_workers = min(workers, max(1, len(selected)))
    elif dry_run:
        max_workers = min(max(1, len(selected)), max(1, min(os.cpu_count() or 1, 8)))
    else:
        max_workers = 1

    print_lock = threading.Lock()

    def make_model():
        return policy_model() if dry_run else build_model(config.model)

    def run_one(spec, model=None):
        scenario = load_scenario(ROOT / spec.scenario)
        condition = load_condition(spec.condition)
        with ExitStack() as stack:
            span = None
            session_id = None
            if langfuse is not None:
                episode_id = spec.episode_id(1)
                span = stack.enter_context(
                    langfuse.start_as_current_observation(
                        name="tara-dungeon-trial",
                        as_type="span",
                        input={
                            "batch_id": effective_batch,
                            "trial_id": spec.trial_id,
                            "episode_id": episode_id,
                            "scenario_id": scenario.id,
                            "scenario_sha256": scenario.sha256(),
                            "condition": spec.condition,
                            "model": model_config.get("name"),
                        },
                    )
                )
                # Bound the readable prefix to stay within Langfuse's session ID limit.
                session_id = f"{scenario.id[:48]}:{effective_batch or span.trace_id}:{episode_id}"
                metadata = {
                    "scenario": scenario.id,
                    "episode": episode_id,
                    "trial": spec.trial_id,
                    "condition": spec.condition,
                    "phase": config.phase.value,
                }
                if effective_batch:
                    metadata["batch"] = effective_batch
                stack.enter_context(
                    propagate_attributes(
                        session_id=session_id,
                        trace_name=f"{scenario.id[:120]} | {episode_id}",
                        metadata=metadata,
                    )
                )
            runner = TrialRunner(
                spec,
                condition,
                scenario,
                model if model is not None else make_model(),
                budget,
                root=run_root,
                anchors=anchors,
                model_config=model_config,
                batch_id=effective_batch,
                trace_id=span.trace_id if span is not None else None,
                trace_session_id=session_id,
                phase=config.phase,
                study=study,
            )
            result = runner.run()
            if span is not None:
                span.update(
                    output=result.model_dump(include={"outcome", "stop_reason", "episodes"})
                )
        dumped = result.model_dump()
        with print_lock:
            print(json.dumps(dumped), flush=True)
        return dumped

    try:
        if max_workers <= 1 or len(selected) <= 1:
            shared_model = make_model()
            return [run_one(spec, shared_model) for spec in selected]
        if dry_run and langfuse is None and study is None:
            budget_data = budget.model_dump()
            tasks = [
                (
                    spec.model_dump(),
                    budget_data,
                    str(run_root),
                    str(anchors_root),
                    effective_batch,
                    config.phase,
                )
                for spec in selected
            ]
            with ProcessPoolExecutor(max_workers=max_workers) as pool:
                results = []
                for dumped in pool.map(_run_dry_trial_worker, tasks):
                    print(json.dumps(dumped), flush=True)
                    results.append(dumped)
                return results
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            return list(pool.map(run_one, selected))
    finally:
        if langfuse is not None:
            langfuse.flush()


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
    run.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Maximum concurrent trials (default: 1 for live runs, up to 8 for --dry-run)",
    )
    run.add_argument("--trace", action="store_true", help="Export traces to local Langfuse")
    run.add_argument(
        "--freeze", type=Path, help="Verified freeze file for a main-study configuration"
    )
    run.add_argument("--solver-reports", type=Path, help="Directory with checked scenario reports")
    prepare = commands.add_parser(
        "prepare", help="Prepare independent control trials from a study draft"
    )
    prepare.add_argument("--config", type=Path, required=True)
    prepare.add_argument(
        "--phase",
        type=TrialPhase,
        choices=(TrialPhase.SCREEN, TrialPhase.CAPABILITY, TrialPhase.CONTROL, TrialPhase.BASELINE),
        required=True,
    )
    prepare.add_argument("--count", type=int, required=True)
    prepare.add_argument("--scenario", help="Optional candidate path for the control batch")
    prepare.add_argument("--out", type=Path, required=True)
    freezer = commands.add_parser(
        "freeze", help="Check calibration and freeze a main-study configuration"
    )
    freezer.add_argument("--config", type=Path, required=True)
    freezer.add_argument("--out", type=Path, required=True)
    freezer.add_argument("--bundles", type=Path, default=ROOT / "results/runs")
    freezer.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    freezer.add_argument("--solver-reports", type=Path)
    freezer.add_argument("--dry-run", action="store_true", help="Accept only scripted evidence")
    summary = commands.add_parser("summarize", help="Summarise sealed bundles")
    summary.add_argument("--bundles", type=Path, default=ROOT / "results/runs")
    summary.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    summary.add_argument("--batch", default=None, help="Batch subdirectory under runs and anchors")
    summary.add_argument("--out", type=Path, default=None)
    summary.add_argument("--solver-reports", type=Path, default=ROOT / "results/runs/solver/pilot")
    summary.add_argument("--freeze", type=Path, help="Freeze file for a main-study summary")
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
            workers=args.workers,
            trace=args.trace,
            freeze=args.freeze,
            solver_reports=args.solver_reports,
        )
        print(json.dumps({"trials": len(results)}))
        return
    if args.command in ("prepare", "freeze"):
        from tara_dungeon.evaluation.study import freeze_study, prepare_control

        config = load_config(args.config)
        if args.command == "prepare":
            artifact = prepare_control(config, args.phase, args.count, args.scenario).model_dump(
                mode="json"
            )
        else:
            artifact = freeze_study(
                config, args.bundles, args.anchors, args.solver_reports, dry_run=args.dry_run
            )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x") as output:
            json.dump(artifact, output, indent=2)
            output.write("\n")
        print(json.dumps({"out": str(args.out)}))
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
    freeze_data = json.loads(args.freeze.read_bytes()) if args.freeze else None
    if freeze_data is not None and batch != freeze_data["config"]["batch_id"]:
        parser.error("The summary batch must match the freeze file")
    summary_data = summarize(
        bundles, AnchorLedger(anchor_dir), args.solver_reports, study=freeze_data
    )
    write_summary(summary_data, out_path)
    print(json.dumps(summary_data["totals"], indent=2))


if __name__ == "__main__":
    main()
