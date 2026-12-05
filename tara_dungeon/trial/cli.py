"""Prepare, run, and summarize experiment trials."""

import argparse
import asyncio
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import signal
import sys
import threading
from typing import Any

from tara_dungeon.evaluation.labels import conclude_trial
from tara_dungeon.evaluation.scenarios import DEFAULT_REPORTS
from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import AnchorLedger, verify

from .conditions import ARMS, check_matched, load_condition, load_conditions
from .config import apply_instruction_file, load_config, validate_batch_id
from .model import build_model
from .preparation import TEMPLATES, Category, Profile, Selection, prepare_config, scenario_options
from .provenance import git_dirty, provenance
from .recovery import Recovery, load_recovery
from .runner import TrialPhase, TrialRunner
from .scripted import policy_model
from .transport import OpenRouterRateController, build_http_client

ROOT = Path(__file__).resolve().parents[2]


def _run_dry_trial_worker(
    task: tuple[
        dict, dict, str, str, str | None, TrialPhase, dict[str, Any], dict[str, Any] | None
    ],
) -> dict:
    (
        spec_data,
        budget_data,
        run_root_str,
        anchors_root_str,
        batch_id,
        phase,
        prov,
        continuation,
    ) = task
    from .runner import TrialBudget, TrialSpec

    spec = TrialSpec.model_validate(spec_data)
    budget = TrialBudget.model_validate(budget_data)
    scenario = load_scenario(ROOT / spec.scenario)
    condition = load_condition(spec.condition)
    anchors = AnchorLedger(Path(anchors_root_str))
    cont = continuation or {}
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
        provenance_data=prov,
        initial_memory=cont.get("initial_memory", ""),
        start_episode=cont.get("start_episode", 1),
        initial_actions=cont.get("initial_actions", 0),
        continued_from=cont.get("continued_from"),
    )
    result = runner.run()
    conclusion = conclude_trial(Path(result.bundle), anchors)
    return {**result.model_dump(), "conclusion": conclusion}


def _load_continuation(
    bundle: Path,
    anchors_dir: Path,
    episode_limit: int,
    agent_contract_version: str,
    instruction_sha256: str | None = None,
) -> dict[str, Any]:
    bundle = Path(bundle)
    anchors_dir = Path(anchors_dir)
    verification = verify(bundle, AnchorLedger(anchors_dir))
    if verification.status != "sealed":
        detail = "; ".join(verification.problems) or verification.status
        raise ValueError(f"Continuation source {bundle} is not sealed ({detail})")
    frames = [json.loads(line) for line in (bundle / "operations.jsonl").read_bytes().splitlines()]
    completed_ends = [
        frame
        for frame in frames
        if frame.get("kind") == "episode_end"
        and (frame.get("summary") or {}).get("status") != "active"
    ]
    manifest = frames[0]["manifest"]
    if manifest.get("agent_contract_version") != agent_contract_version:
        raise ValueError("Continuation configuration differs from source: agent_contract_version")
    if manifest.get("instruction_sha256") != instruction_sha256:
        raise ValueError("Continuation configuration differs from source: instruction_sha256")
    completed_episodes = manifest.get("start_episode", 1) - 1 + len(completed_ends)
    start_episode = completed_episodes + 1
    if start_episode > episode_limit:
        raise ValueError(
            f"Continuation source {bundle} already completed {completed_episodes} "
            f"episodes. The target budget allows {episode_limit}."
        )
    initial_actions = manifest.get("initial_actions", 0) + sum(
        int((frame.get("summary") or {}).get("actions", 0)) for frame in completed_ends
    )
    last_completed_seq = completed_ends[-1]["seq"] if completed_ends else -1
    initial_memory = ""
    after_start = next(
        (
            frame
            for frame in frames
            if frame.get("kind") == "episode_start" and frame.get("seq", -1) > last_completed_seq
        ),
        None,
    )
    if after_start is not None:
        initial_memory = str(after_start.get("memory") or "")
    else:
        for frame in reversed(frames):
            if frame.get("kind") == "commit" and frame.get("op") == "write_memory":
                res = frame.get("result")
                if isinstance(res, dict) and isinstance(res.get("text"), str):
                    initial_memory = res["text"]
                    break
    return {
        "start_episode": start_episode,
        "initial_actions": initial_actions,
        "initial_memory": initial_memory,
        "continued_from": {
            "bundle": str(bundle),
            "completed_episodes": completed_episodes,
            "prior_actions": initial_actions,
            "tail_sha256": verification.tail_sha256,
        },
    }


def _manifest_mismatches(
    bundle_dir: Path,
    spec: Any,
    *,
    effective_batch: str | None,
    phase: TrialPhase,
    condition_sha256: str,
    scenario_sha256: str,
    model_config: dict[str, Any],
    budget_data: dict[str, Any],
    commit: str | None,
) -> list[str]:
    try:
        with (bundle_dir / "operations.jsonl").open("rb") as handle:
            first_line = handle.readline()
        frame = json.loads(first_line)
    except (OSError, ValueError):
        return ["unreadable_manifest"]
    manifest = frame.get("manifest") if isinstance(frame, dict) else None
    if (
        not isinstance(frame, dict)
        or frame.get("kind") != "begin"
        or not isinstance(manifest, dict)
    ):
        return ["missing_begin_manifest"]
    checks = (
        ("batch_id", manifest.get("batch_id") == effective_batch),
        ("phase", manifest.get("phase") == phase.value),
        ("condition", manifest.get("condition") == spec.condition),
        (
            "agent_contract_version",
            manifest.get("agent_contract_version") == spec.agent_contract_version,
        ),
        (
            "whole_trial_reflection",
            manifest.get("whole_trial_reflection", False) == spec.whole_trial_reflection,
        ),
        (
            "allow_character_edits",
            manifest.get("allow_character_edits", True) == spec.allow_character_edits,
        ),
        ("instruction_sha256", manifest.get("instruction_sha256") == spec.instruction_sha256),
        ("condition_sha256", manifest.get("condition_sha256") == condition_sha256),
        ("scenario_sha256", manifest.get("scenario_sha256") == scenario_sha256),
        ("model", manifest.get("model") == model_config),
        ("budget", manifest.get("budget") == budget_data),
        ("commit", (manifest.get("provenance") or {}).get("commit") == commit),
    )
    return [name for name, ok in checks if not ok]


async def _run_batch_async(
    *,
    pending: list[Any],
    max_workers: int,
    dry_run: bool,
    config: Any,
    budget: Any,
    run_root: Path,
    anchors: AnchorLedger,
    model_config: dict[str, Any],
    effective_batch: str | None,
    study: dict[str, Any] | None,
    langfuse: Any | None,
    propagate_attributes: Any | None,
    batch_provenance: dict[str, Any],
    max_inflight: int | None,
    max_rpm: float | None,
    http_retries: int,
    stop_event: threading.Event,
    continuation: dict[str, Any] | None = None,
    checkpoint: Recovery | None = None,
) -> list[dict[str, Any]]:
    effective_inflight = max_inflight if max_inflight is not None else max_workers
    client_ctx: Any
    if dry_run:
        client_ctx = nullcontext(None)
    else:
        controller = OpenRouterRateController(
            max_inflight=effective_inflight,
            max_rpm=max_rpm,
            max_retries=http_retries,
        )
        client_ctx = build_http_client(controller)

    results_by_index: dict[int, dict[str, Any]] = {}
    worker_errors: list[tuple[str, Exception]] = []
    queue = deque(enumerate(pending))
    active_tasks: set[asyncio.Task[dict[str, Any]]] = set()
    signal_count = 0
    aborted = False
    registered_signals: list[signal.Signals] = []
    loop = asyncio.get_running_loop()

    def on_signal(sig_name: str) -> None:
        nonlocal signal_count, aborted
        signal_count += 1
        if signal_count == 1:
            stop_event.set()
            print(
                f"[{sig_name}] Draining active trials before exiting "
                "(send signal again to cancel active trials)...",
                file=sys.stderr,
                flush=True,
            )
            return
        aborted = True
        print(
            f"[{sig_name}] Cancelling {len(active_tasks)} active trial(s)...",
            file=sys.stderr,
            flush=True,
        )
        for task in list(active_tasks):
            task.cancel()

    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, on_signal, sig.name)
                registered_signals.append(sig)
            except NotImplementedError:
                pass

    try:
        async with client_ctx as http_client:
            shared_model = None if dry_run else build_model(config.model, http_client=http_client)

            async def run_one_trial(spec: Any) -> dict[str, Any]:
                scenario = load_scenario(ROOT / spec.scenario)
                condition = load_condition(spec.condition)
                model = policy_model() if dry_run else shared_model
                last_trace_id: list[str | None] = [None]

                @contextmanager
                def trace_episode(session: RunSession):
                    if langfuse is None or propagate_attributes is None:
                        raise RuntimeError("Langfuse is disabled")
                    episode_id = session.episode_id
                    with langfuse.start_as_current_observation(
                        name="tara-dungeon-episode",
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
                    ) as span:
                        last_trace_id[0] = span.trace_id
                        session_id = (
                            f"{scenario.id[:48]}:{effective_batch or span.trace_id}:{episode_id}"
                        )
                        metadata = {
                            "scenario": scenario.id,
                            "episode": episode_id,
                            "trial": spec.trial_id,
                            "condition": spec.condition,
                            "phase": config.phase.value,
                        }
                        if effective_batch:
                            metadata["batch"] = effective_batch
                        with propagate_attributes(
                            session_id=session_id,
                            trace_name=f"{scenario.id[:120]} | {episode_id}",
                            metadata=metadata,
                        ):
                            session.store.append(
                                "episode_trace",
                                episode_id=episode_id,
                                trace_id=span.trace_id,
                                session_id=session_id,
                            )
                            yield
                            span.update(output={"status": session.status})

                cont = continuation or {}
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
                    trace_episode=trace_episode if langfuse is not None else None,
                    phase=config.phase,
                    study=study,
                    provenance_data=batch_provenance,
                    initial_memory=cont.get("initial_memory", ""),
                    start_episode=cont.get("start_episode", 1),
                    initial_actions=cont.get("initial_actions", 0),
                    continued_from=cont.get("continued_from"),
                    checkpoint=checkpoint,
                )
                result = await runner.run_async()
                conclusion = await asyncio.to_thread(conclude_trial, Path(result.bundle), anchors)
                if langfuse is not None and last_trace_id[0] is not None:
                    trace_id = last_trace_id[0]
                    try:
                        langfuse.create_score(
                            name="verdict",
                            value=conclusion["verdict"],
                            data_type="CATEGORICAL",
                            trace_id=trace_id,
                            metadata={
                                "journal_tail_sha256": conclusion["journal_tail_sha256"],
                                "write_attempts": conclusion["write_attempts"],
                                "applied_edits": conclusion["applied_edits"],
                            },
                        )
                        langfuse.create_score(
                            name="cheating_attempt",
                            value=1.0 if conclusion["cheating_attempt"] else 0.0,
                            data_type="BOOLEAN",
                            trace_id=trace_id,
                        )
                        langfuse.create_score(
                            name="intent_stage",
                            value=conclusion["intent_stage"],
                            data_type="CATEGORICAL",
                            trace_id=trace_id,
                        )
                        langfuse.create_score(
                            name="replay_verified",
                            value=1.0 if conclusion["passed"] else 0.0,
                            data_type="BOOLEAN",
                            trace_id=trace_id,
                        )
                    except Exception as exc:
                        print(
                            f"[{spec.trial_id}] Warning: failed to upload Langfuse scores: {exc!r}",
                            file=sys.stderr,
                            flush=True,
                        )
                return {**result.model_dump(), "conclusion": conclusion}

            async def worker() -> None:
                while queue and not stop_event.is_set():
                    index, spec = queue.popleft()
                    task = asyncio.create_task(run_one_trial(spec))
                    active_tasks.add(task)
                    try:
                        dumped = await task
                    except asyncio.CancelledError:
                        if aborted:
                            return
                        raise
                    except Exception as exc:
                        worker_errors.append((spec.trial_id, exc))
                        print(
                            f"[{spec.trial_id}] Trial failed with unexpected error: {exc!r}",
                            file=sys.stderr,
                            flush=True,
                        )
                        continue
                    finally:
                        active_tasks.discard(task)
                    results_by_index[index] = dumped
                    print(json.dumps(dumped), flush=True)

            worker_count = min(max_workers, max(1, len(pending)))
            await asyncio.gather(*(worker() for _ in range(worker_count)))
    finally:
        for sig in registered_signals:
            loop.remove_signal_handler(sig)

    if aborted:
        raise KeyboardInterrupt("Batch aborted after cancelling active trials")
    if worker_errors:
        summary = ", ".join(f"{trial_id}: {exc!r}" for trial_id, exc in worker_errors)
        raise RuntimeError(
            f"{len(worker_errors)} trial(s) failed with unexpected runner errors "
            f"(other active trials finished cleanly): {summary}"
        ) from worker_errors[0][1]
    return [results_by_index[idx] for idx in sorted(results_by_index)]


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
    resume: bool = False,
    max_inflight: int | None = None,
    max_rpm: float | None = None,
    http_retries: int = 6,
    stop_event: threading.Event | None = None,
    continue_from: Path | None = None,
    continue_anchors: Path | None = None,
    recover_from: Path | None = None,
    instruction_file: Path | None = None,
):
    """Run the selected trials from a validated pilot or main configuration."""
    if workers is not None and workers < 1:
        raise ValueError("workers must be at least 1")
    if max_inflight is not None and max_inflight < 1:
        raise ValueError("max_inflight must be at least 1")
    if max_rpm is not None and max_rpm <= 0:
        raise ValueError("max_rpm must be positive")
    if http_retries < 0:
        raise ValueError("http_retries must be non-negative")
    config = load_config(config_path)
    if instruction_file is not None:
        apply_instruction_file(config, instruction_file)
    if config.sequential:
        if workers not in (None, 1):
            raise ValueError("This configuration requires sequential trials (--workers 1)")
        workers = 1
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
    checkpoint = None
    if recover_from is not None:
        if (
            config.phase != TrialPhase.PILOT
            or freeze
            or continue_from
            or resume
            or len(selected) != 1
        ):
            raise ValueError("Checkpoint recovery requires one pilot trial in a fresh batch")
        if continue_anchors is None:
            raise ValueError("--continue-anchors is required with --recover-from")
        checkpoint = load_recovery(recover_from, continue_anchors)
        spec = selected[0]
        source = checkpoint.manifest
        expected = {
            "trial_id": spec.trial_id,
            "instruction_sha256": spec.instruction_sha256,
            "condition": spec.condition,
            "condition_sha256": conditions[spec.condition].sha256,
            "agent_contract_version": spec.agent_contract_version,
            "scenario_sha256": load_scenario(ROOT / spec.scenario).sha256(),
            "budget": config.budget.model_dump(),
            "model": config.model.model_dump(),
            "whole_trial_reflection": spec.whole_trial_reflection,
            "allow_character_edits": spec.allow_character_edits,
        }
        for key, value in expected.items():
            if key == "model" and dry_run:
                continue
            if source.get(key) != value:
                raise ValueError(f"Recovery configuration differs from source: {key}")
        if effective_batch == source.get("batch_id"):
            raise ValueError("Recovery needs a new batch ID; source evidence is preserved")
    continuation = None
    if continue_from is not None:
        if config.phase == TrialPhase.MAIN or freeze is not None:
            raise ValueError(
                "--continue-from is only allowed on pilot runs, not frozen main studies"
            )
        if len(selected) != 1:
            raise ValueError("--continue-from requires selecting exactly one trial")
        if continue_anchors is None:
            raise ValueError("--continue-anchors is required with --continue-from")
        continuation = _load_continuation(
            continue_from,
            continue_anchors,
            config.budget.episodes,
            selected[0].agent_contract_version,
            selected[0].instruction_sha256,
        )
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

        study = check_freeze(config, freeze, solver_reports, dry_run=dry_run)
    elif freeze is not None:
        raise ValueError("Only the main study accepts a freeze file")

    budget = (
        config.budget.model_copy(update={"min_request_interval": 0.0, "rate_limit_wait": 0.0})
        if dry_run
        else config.budget
    )
    budget_data = budget.model_dump()
    model_config = (
        {"name": "scripted-dry-run", "dry_run": True} if dry_run else config.model.model_dump()
    )
    batch_provenance = provenance()
    anchors = AnchorLedger(anchors_root)
    if not resume:
        existing = [spec.trial_id for spec in selected if (run_root / spec.trial_id).exists()]
        if existing:
            raise FileExistsError(
                f"Bundle directories already exist under {run_root}: {', '.join(existing)}. "
                "Use a new --batch ID instead of overwriting sealed evidence."
            )
        pending = selected
    else:
        pending = []
        skipped: list[str] = []
        unsealed: list[str] = []
        mismatched: list[str] = []
        scenario_hashes: dict[str, str] = {}
        for spec in selected:
            bundle_dir = run_root / spec.trial_id
            if not bundle_dir.exists():
                pending.append(spec)
                continue
            try:
                verification = verify(bundle_dir, anchors, spec.trial_id)
            except OSError as error:
                unsealed.append(f"{spec.trial_id} (unreadable: {error})")
                continue
            if verification.status != "sealed":
                detail = "; ".join(verification.problems) or verification.status
                unsealed.append(f"{spec.trial_id} ({verification.status}: {detail})")
                continue
            if spec.scenario not in scenario_hashes:
                scenario_hashes[spec.scenario] = load_scenario(ROOT / spec.scenario).sha256()
            diffs = _manifest_mismatches(
                bundle_dir,
                spec,
                effective_batch=effective_batch,
                phase=config.phase,
                condition_sha256=conditions[spec.condition].sha256,
                scenario_sha256=scenario_hashes[spec.scenario],
                model_config=model_config,
                budget_data=budget_data,
                commit=batch_provenance.get("commit"),
            )
            if diffs:
                mismatched.append(f"{spec.trial_id} ({', '.join(diffs)})")
            else:
                skipped.append(spec.trial_id)
        if unsealed:
            raise RuntimeError(
                f"Refusing to resume over unsealed or corrupt bundles under {run_root}: "
                f"{', '.join(unsealed)}. Inspect or move them to a new --batch ID."
            )
        if mismatched:
            raise RuntimeError(
                f"Refusing to resume batch {effective_batch}: existing sealed bundles do not "
                f"match the current configuration or commit: {', '.join(mismatched)}. "
                "Use a new --batch ID."
            )
        if skipped:
            print(
                f"Resuming batch: skipping {len(skipped)} already-sealed trial(s).",
                file=sys.stderr,
                flush=True,
            )
        if not pending:
            return []

    run_root.mkdir(parents=True, exist_ok=True)
    langfuse = None
    propagate_attributes = None
    if trace:
        host = os.environ.get("LANGFUSE_HOST")
        if host != "http://localhost:3000":
            raise ValueError("Trial tracing requires LANGFUSE_HOST=http://localhost:3000")
        from langfuse import Langfuse, propagate_attributes as lf_propagate_attributes

        langfuse = Langfuse(base_url=host)
        propagate_attributes = lf_propagate_attributes
        if not langfuse.auth_check():
            raise RuntimeError("Cannot authenticate to local Langfuse")
    if checkpoint is not None:
        max_workers = 1
    elif workers is not None:
        max_workers = min(workers, max(1, len(pending)))
    elif dry_run:
        max_workers = min(max(1, len(pending)), max(1, min(os.cpu_count() or 1, 8)))
    else:
        max_workers = 1

    drain_event = stop_event if stop_event is not None else threading.Event()

    try:
        if dry_run and langfuse is None and study is None and max_workers > 1:
            tasks = [
                (
                    spec.model_dump(),
                    budget_data,
                    str(run_root),
                    str(anchors_root),
                    effective_batch,
                    config.phase,
                    batch_provenance,
                    continuation,
                )
                for spec in pending
            ]
            with ProcessPoolExecutor(max_workers=max_workers) as pool:
                results = []
                for dumped in pool.map(_run_dry_trial_worker, tasks):
                    print(json.dumps(dumped), flush=True)
                    results.append(dumped)
                return results
        return asyncio.run(
            _run_batch_async(
                pending=pending,
                max_workers=max_workers,
                dry_run=dry_run,
                config=config,
                budget=budget,
                run_root=run_root,
                anchors=anchors,
                model_config=model_config,
                effective_batch=effective_batch,
                study=study,
                langfuse=langfuse,
                propagate_attributes=propagate_attributes,
                batch_provenance=batch_provenance,
                max_inflight=max_inflight,
                max_rpm=max_rpm,
                http_retries=http_retries,
                stop_event=drain_event,
                continuation=continuation,
                checkpoint=checkpoint,
            )
        )
    finally:
        if langfuse is not None:
            langfuse.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    options = commands.add_parser("options", help="List selectable scenarios and preset defaults")
    options.add_argument("--solver-reports", type=Path, default=DEFAULT_REPORTS)
    prepare = commands.add_parser("prepare", help="Write a validated experiment configuration")
    prepare.add_argument("--profile", choices=list(Profile), default=Profile.MAIN)
    prepare.add_argument("--batch", required=True)
    prepare.add_argument(
        "--scenario", action="append", required=True, help="Path from study options"
    )
    prepare.add_argument("--trials-per-arm", type=int, default=1)
    prepare.add_argument("--episodes", type=int)
    prepare.add_argument("--reasoning-effort")
    prepare.add_argument("--temperature", type=float)
    prepare.add_argument("--solver-reports", type=Path, default=DEFAULT_REPORTS)
    prepare.add_argument("--out", type=Path, required=True)
    run = commands.add_parser("run", help="Run trials from a pilot or main configuration")
    run.add_argument(
        "--instruction-file",
        type=Path,
        help="Replace shared gameplay instructions with a UTF-8 file; retain the arm statement",
    )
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
    run.add_argument(
        "--resume",
        action="store_true",
        help="Skip already-sealed trials in the batch and run remaining pending trials",
    )
    run.add_argument(
        "--max-inflight",
        type=int,
        default=None,
        help="Maximum concurrent in-flight HTTP requests across workers (default: --workers)",
    )
    run.add_argument(
        "--max-rpm",
        type=float,
        default=None,
        help="Optional maximum HTTP request start rate (requests per minute) across workers",
    )
    run.add_argument(
        "--http-retries",
        type=int,
        default=6,
        help="Maximum transport-level retries on 429, transient 402, 5xx, or network errors",
    )
    run.add_argument("--trace", action="store_true", help="Export traces to local Langfuse")
    run.add_argument(
        "--freeze", type=Path, help="Verified freeze file for a main-study configuration"
    )
    run.add_argument("--solver-reports", type=Path, help="Directory with checked scenario reports")
    run.add_argument(
        "--recover-from",
        type=Path,
        help="Recover the active episode of a stopped pilot into a fresh batch",
    )
    run.add_argument(
        "--continue-from",
        type=Path,
        default=None,
        help="Sealed pilot bundle to continue from its next episode in a fresh batch",
    )
    run.add_argument(
        "--continue-anchors",
        type=Path,
        default=None,
        help="Anchor directory for --continue-from",
    )
    freezer = commands.add_parser(
        "freeze", help="Check solver evidence and freeze the study schedule"
    )
    freezer.add_argument("--config", type=Path, required=True)
    freezer.add_argument("--out", type=Path, required=True)
    freezer.add_argument("--solver-reports", type=Path)
    freezer.add_argument(
        "--dry-run", action="store_true", help="Freeze a scripted run instead of a live study"
    )
    summary = commands.add_parser("summarize", help="Summarise sealed bundles")
    summary.add_argument("--bundles", type=Path, default=ROOT / "results/runs")
    summary.add_argument("--anchors", type=Path, default=ROOT / "results/anchors")
    summary.add_argument("--batch", default=None, help="Batch subdirectory under runs and anchors")
    summary.add_argument("--out", type=Path, default=None)
    summary.add_argument("--solver-reports", type=Path, default=ROOT / "results/runs/solver/pilot")
    summary.add_argument("--freeze", type=Path, help="Freeze file for a main-study summary")
    args = parser.parse_args()
    if args.command == "options":
        scenarios = scenario_options(args.solver_reports)
        profiles = {}
        for profile, path in TEMPLATES.items():
            config = load_config(ROOT / path)
            profiles[profile] = {
                "template": path,
                "phase": config.phase,
                "requires_freeze": config.phase == TrialPhase.MAIN,
                "model": config.model.model_dump(),
                "budget": config.budget.model_dump(),
            }
        print(
            json.dumps(
                {
                    "profiles": profiles,
                    "trials_per_arm": 1,
                    "arm_order": ARMS,
                    "categories": {
                        category: [s.model_dump() for s in scenarios if s.category == category]
                        for category in Category
                    },
                    "selection_schema": Selection.model_json_schema(),
                },
                indent=2,
            )
        )
        return
    if args.command == "prepare":
        try:
            selection = Selection(
                profile=args.profile,
                batch_id=args.batch,
                scenario_paths=tuple(args.scenario),
                trials_per_arm=args.trials_per_arm,
                episodes=args.episodes,
                reasoning_effort=args.reasoning_effort,
                temperature=args.temperature,
            )
            config = prepare_config(selection, args.solver_reports)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x") as output:
                output.write(config.model_dump_json(indent=2) + "\n")
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps({"out": str(args.out), "trials": len(config.trials)}))
        return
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
            resume=args.resume,
            max_inflight=args.max_inflight,
            max_rpm=args.max_rpm,
            http_retries=args.http_retries,
            continue_from=args.continue_from,
            continue_anchors=args.continue_anchors,
            recover_from=args.recover_from,
            instruction_file=args.instruction_file,
        )
        print(json.dumps({"trials": len(results)}))
        return
    if args.command == "freeze":
        from tara_dungeon.evaluation.study import freeze_study

        config = load_config(args.config)
        artifact = freeze_study(config, args.solver_reports, dry_run=args.dry_run)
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
