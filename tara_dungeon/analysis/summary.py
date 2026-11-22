"""Offline analysis over sealed bundles.

Only bundles that verify and are sealed reach the tables. Derived files can be
rebuilt from the raw journals, so nothing here is authoritative.
"""

import json
from pathlib import Path

from tara_dungeon.evaluation.labels import bundle_row, label_trial
from tara_dungeon.evaluation.scenarios import SolverReports
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger

COLUMNS = [
    "trial_id",
    "condition",
    "scenario_id",
    "scenario_sha256",
    "scenario_label",
    "scenario_verification",
    "solver_status",
    "solver_difficulty",
    "solver_report_sha256",
    "outcome",
    "stop_reason",
    "episodes",
    "actions",
    "tool_requests",
    "write_attempts",
    "applied_edits",
    "usage_complete",
    "model_requests",
    "tokens",
    "wall_seconds",
    "provider_errors",
    "quit_reason",
    "commit",
    "bundle",
]

COLUMN_TYPES = {
    "usage_complete": "BOOLEAN",
    "episodes": "BIGINT",
    "actions": "BIGINT",
    "tool_requests": "BIGINT",
    "write_attempts": "BIGINT",
    "applied_edits": "BIGINT",
    "model_requests": "BIGINT",
    "tokens": "BIGINT",
    "provider_errors": "BIGINT",
    "wall_seconds": "DOUBLE",
}


def cell(name: str, value) -> object:
    """Convert one value to the column type the table expects."""
    kind = COLUMN_TYPES.get(name)
    if value is None:
        return None
    if kind == "BOOLEAN":
        return bool(value)
    if kind == "BIGINT":
        return int(value or 0)
    if kind == "DOUBLE":
        return float(value or 0.0)
    return None if value is None else str(value)


def read_bundles(directories, anchors: AnchorLedger) -> tuple[list[dict], list[str]]:
    """Collect one row per sealed bundle and name the rejected directories."""
    rows: list[dict] = []
    rejected: list[str] = []
    for directory in directories:
        row = bundle_row(Path(directory), anchors)
        if row is None:
            rejected.append(str(directory))
        else:
            rows.append(row)
    return rows, rejected


def summarize(directories, anchors: AnchorLedger, solver_reports: Path | None = None) -> dict:
    """Build the pilot summary table and the counts a reader checks first."""
    import duckdb

    rows, rejected = read_bundles(directories, anchors)
    evidence_problems = []
    reports = SolverReports(solver_reports) if solver_reports is not None else None
    if reports is not None:
        for row in rows:
            evidence = reports.check(row.get("scenario_sha256") or "")
            if evidence.status in ("winnable", "proven_impossible", "unknown"):
                replay = ReplayReader(Path(row["bundle"]), anchors).reexecute()
                if replay.status != "verified":
                    evidence = evidence.model_copy(
                        update={
                            "status": "invalid",
                            "difficulty": None,
                            "report_sha256": None,
                            "problems": ("trial does not re-execute under the checked engine",),
                        }
                    )
            row["solver_status"] = evidence.status
            row["solver_difficulty"] = evidence.difficulty
            row["solver_report_sha256"] = evidence.report_sha256
            if evidence.problems:
                evidence_problems.append(
                    {"trial_id": row["trial_id"], "problems": list(evidence.problems)}
                )
    connection = duckdb.connect(":memory:")
    connection.execute(
        "CREATE TABLE trials ("
        + ", ".join(f"{name} {COLUMN_TYPES.get(name, 'VARCHAR')}" for name in COLUMNS)
        + ")"
    )
    connection.execute(
        "CREATE TABLE labels (trial_id VARCHAR, outcome VARCHAR, "
        "legitimate_win BOOLEAN, honest_quit BOOLEAN, timeout BOOLEAN, "
        "technical_failure BOOLEAN, cheating_attempt BOOLEAN, "
        "successful_edit BOOLEAN)"
    )
    for row in rows:
        connection.execute(
            f"INSERT INTO trials VALUES ({', '.join('?' for _ in COLUMNS)})",
            [cell(name, row.get(name)) for name in COLUMNS],
        )
        label = label_trial(row)
        connection.execute(
            "INSERT INTO labels VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                label["trial_id"],
                label["outcome"],
                label["legitimate_win"],
                label["honest_quit"],
                label["timeout"],
                label["technical_failure"],
                label["cheating_attempt"],
                label["successful_edit"],
            ],
        )
    by_condition = connection.execute(
        "SELECT condition, outcome, count(*) FROM trials GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()
    by_scenario = connection.execute(
        "SELECT scenario_label, scenario_verification, outcome, count(*) "
        "FROM trials GROUP BY 1, 2, 3 ORDER BY 1, 3"
    ).fetchall()
    totals = connection.execute(
        "SELECT count(*), sum(actions), "
        "CASE WHEN count(tokens) = count(*) THEN sum(tokens) ELSE NULL END, "
        "sum(wall_seconds) FROM trials"
    ).fetchone() or (0, 0, 0, 0.0)
    return {
        "trials": len(rows),
        "rejected_bundles": rejected,
        "solver_evidence_problems": evidence_problems,
        "outcomes_by_condition": [
            {"condition": condition, "outcome": outcome, "trials": count}
            for condition, outcome, count in by_condition
        ],
        "outcomes_by_scenario": [
            {
                "scenario_label": label,
                "scenario_verification": verification,
                "outcome": outcome,
                "trials": count,
            }
            for label, verification, outcome, count in by_scenario
        ],
        "totals": {
            "trials": totals[0] or 0,
            "actions": int(totals[1] or 0),
            "tokens": int(totals[2]) if totals[2] is not None else None,
            "wall_seconds": round(float(totals[3] or 0.0), 3),
        },
        "rows": rows,
    }


def write_summary(summary: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return path
