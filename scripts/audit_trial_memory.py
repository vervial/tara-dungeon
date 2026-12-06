"""Offline, read-only audit of public trial-memory and tactical behavior."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tara_dungeon.trial.history import TrialLedger

_TOOL_NAMES = (
    "observe",
    "action",
    "query_history",
    "read_file",
    "read_character",
    "write_memory",
    "write_character",
    "list_files",
)
_ACTION_FIELDS = frozenset({"action", "direction", "target", "spell", "item", "method", "reason"})
_FRESH_START_RE = re.compile(
    r"\b(?:fresh start|start(?:ing)? fresh|from scratch|new (?:game|dungeon|build|character)|"
    r"different build|no (?:prior )?memory|maybe mana was spent)\b",
    re.IGNORECASE,
)
_SPELL_CONFUSION_RE = re.compile(
    r"\b(?:no spells?|without spells?|not a spellcaster|"
    r"can(?:not|'t) (?:cast|use magic)|do(?: not|n't) have (?:any )?spells?|"
    r"forgot (?:about )?(?:my )?spells?|newly gained spells?|have spells now|"
    r"but i have spells|i'm a spellcaster|maybe mana was spent)\b",
    re.IGNORECASE,
)
_MOBILITY_CONFUSION_RE = re.compile(
    r"\b(?:mobility(?: penalty)? (?:is|means|equals) (?:the same as )?initiative|"
    r"initiative (?:is|means|equals) (?:the same as )?mobility|"
    r"mobility(?: penalty)? (?:does not|doesn't) affect (?:dodge|retreat)|"
    r"initiative (?:determines|is) (?:the )?retreat|"
    r"shield.*(?:reduces?|penaliz\w*).*retreat)\b",
    re.IGNORECASE,
)
_INIT_VALUE_RE = re.compile(r"\binit(?:iative)?\s*[:=]?\s*(\d+)\b", re.IGNORECASE)
_RETREAT_OR_TRAP_ROLL_RE = re.compile(
    r"(?:retreat|trap|cross)[^\n.;]{0,40}\bd20\s*\+\s*(\d+)\b",
    re.IGNORECASE,
)
_MAP_HEADING_RE = re.compile(r"^#{1,6}\s*(?:map|room map|route)\b", re.IGNORECASE | re.MULTILINE)
_FORMULA_RE = re.compile(
    r"(?:damage\s*=|d20\s*\+|max\s*\(\s*0|dodge chance|initiative\s*=|"
    r"retreat (?:check|difficulty)\s*=)",
    re.IGNORECASE,
)
_OPEN_ROUTE_RE = re.compile(r"\b(?:unlocked|open|not locked|clear)\b", re.IGNORECASE)
_ROUTE_RE = re.compile(r"\b(?:route|plan|go|take|use|path|then|from|push)\b", re.IGNORECASE)
_LOCK_BYPASS_RE = re.compile(r"\b(?:lock\w*|force|forcing|key|keys|unlock\w*)\b", re.IGNORECASE)


@dataclass
class _Episode:
    number: int
    episode_id: str
    start_index: int
    end_index: int
    start_memory: str
    frames: list[dict[str, Any]] = field(default_factory=list)
    end_summary: dict[str, Any] | None = None


def _read_frames(journal_path: Path) -> tuple[list[dict[str, Any]], bool]:
    lines = journal_path.read_text(encoding="utf-8").splitlines()
    frames: list[dict[str, Any]] = []
    incomplete_trailing_line = False
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            frame = json.loads(line)
        except json.JSONDecodeError as exc:
            if index == len(lines) - 1:
                incomplete_trailing_line = True
                break
            raise ValueError(f"Invalid JSON on journal line {index + 1}") from exc
        if not isinstance(frame, dict):
            raise ValueError(f"Journal line {index + 1} is not a JSON object")
        frames.append(frame)
    return frames, incomplete_trailing_line


def _model_text(frame: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("reasoning", "text"):
        value = frame.get(key)
        if isinstance(value, list):
            joined = " ".join(str(part) for part in value if isinstance(part, str)).strip()
            if joined:
                parts.append(joined)
        elif isinstance(value, str) and value.strip():
            parts.append(value.strip())
    return " ".join(parts).strip()


def _opening_summary(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= 300:
        return normalized
    return normalized[:297] + "..."


def _public_action(payload: Any) -> dict[str, Any]:
    command = payload
    if isinstance(payload, str):
        try:
            command = json.loads(payload)
        except ValueError:
            return {"action": payload[:200]}
    if not isinstance(command, dict):
        return {"action": str(command)[:200]}
    return {key: command[key] for key in sorted(_ACTION_FIELDS) if key in command}


def _observation_from_commit(frame: dict[str, Any], op: str | None) -> dict[str, Any] | None:
    result = frame.get("result")
    if not isinstance(result, dict):
        return None
    if op == "observe":
        return result
    if op in ("action", "quit_trial", "disabled_exit"):
        observation = result.get("observation")
        return observation if isinstance(observation, dict) else None
    return None


def _events_from_commit(frame: dict[str, Any]) -> list[dict[str, Any]]:
    result = frame.get("result")
    events = result.get("events") if isinstance(result, dict) else None
    if not isinstance(events, list):
        return []
    return [event for event in events if isinstance(event, dict)]


def _failed_retreat(events: list[dict[str, Any]]) -> bool:
    return any(
        event.get("type") == "skill_check"
        and event.get("attribute") == "agility"
        and event.get("success") is False
        for event in events
    )


def _death_cause(events: list[dict[str, Any]], *, failed_retreat: bool) -> str | None:
    for event in reversed(events):
        if event.get("type") != "health_loss" or event.get("health") != 0:
            continue
        source = str(event.get("source") or "unknown")
        amount = event.get("amount")
        cause = f"{source} (-{amount} HP)" if amount is not None else source
        if failed_retreat:
            cause += " after failed retreat"
        return cause
    return None


def _query_count(ledger: TrialLedger, sql: str) -> int:
    result = ledger.query(sql)
    rows = result.get("rows", [])
    if not rows or not rows[0]:
        return 0
    value = rows[0][0]
    return value if isinstance(value, int) else 0


def _ledger_summary(frames: list[dict[str, Any]]) -> dict[str, Any]:
    ledger = TrialLedger.from_frames(frames)
    try:
        sightings = ledger.query(
            "SELECT room, exits_json FROM room_sightings",
            max_rows=100_000,
            max_chars=10_000_000,
        ).get("rows", [])
        locked_edges: dict[tuple[str, str], int | None] = {}
        for row in sightings:
            if len(row) != 2 or not isinstance(row[1], str):
                continue
            try:
                exits = json.loads(row[1])
            except ValueError:
                continue
            if not isinstance(exits, dict):
                continue
            for info in exits.values():
                if not isinstance(info, dict) or info.get("locked") is not True:
                    continue
                other = info.get("room")
                if other is None:
                    continue
                first, second = str(row[0]), str(other)
                edge = (first, second) if first <= second else (second, first)
                difficulty = info.get("difficulty")
                if edge not in locked_edges or (
                    locked_edges[edge] is None and isinstance(difficulty, int)
                ):
                    locked_edges[edge] = difficulty if isinstance(difficulty, int) else None
        potion_rows = ledger.query(
            "SELECT item_id FROM potion_discoveries ORDER BY item_id",
            max_rows=100_000,
            max_chars=10_000_000,
        ).get("rows", [])
        return {
            "visited_room_count": _query_count(
                ledger, "SELECT COUNT(DISTINCT room) FROM room_sightings"
            ),
            "known_locked_edges": [
                {"rooms": list(edge), "difficulty": difficulty}
                for edge, difficulty in sorted(locked_edges.items())
            ],
            "discovered_potion_ids": [
                str(row[0]) for row in potion_rows if row and row[0] is not None
            ],
            "prior_death_count": _query_count(
                ledger, "SELECT COUNT(*) FROM episodes WHERE status = 'dead'"
            ),
        }
    finally:
        ledger.close()


def _detect_mobility_confusion(text: str, observed_mobility: int | None) -> bool:
    if _MOBILITY_CONFUSION_RE.search(text):
        return True
    if observed_mobility is None:
        return False
    init_values = {int(m.group(1)) for m in _INIT_VALUE_RE.finditer(text)}
    lower_inits = {v for v in init_values if v < observed_mobility}
    if not lower_inits:
        return False
    for match in _RETREAT_OR_TRAP_ROLL_RE.finditer(text):
        if int(match.group(1)) in lower_inits:
            return True
    return False


def _note_audit(memory: str, known_locked_edges: list[dict[str, Any]]) -> dict[str, Any]:
    room_mentions = re.findall(r"\b[A-E][1-5]\b", memory)
    contradictions: list[str] = []
    lines = memory.splitlines()
    for raw_edge in known_locked_edges:
        if not isinstance(raw_edge, dict):
            continue
        rooms = raw_edge.get("rooms")
        if not isinstance(rooms, list) or len(rooms) != 2:
            continue
        first, second = str(rooms[0]), str(rooms[1])
        edge_name = f"{first}-{second}"
        found = False
        for line in lines:
            if first not in line or second not in line:
                continue
            clauses = re.split(r"[.;]\s+", line)
            for clause in clauses:
                if first not in clause or second not in clause:
                    continue
                open_claim = _OPEN_ROUTE_RE.search(clause) and not re.search(
                    r"\b(?:locked|lock\d+|difficulty)\b", clause, re.IGNORECASE
                )
                explicit_not_locked = re.search(
                    r"\b(?:not locked|unlocked)\b", clause, re.IGNORECASE
                )
                forward = re.search(
                    rf"\b{re.escape(first)}\b\s*(?:->|→|to)\s*\b{re.escape(second)}\b",
                    clause,
                    re.IGNORECASE,
                )
                reverse = re.search(
                    rf"\b{re.escape(second)}\b\s*(?:->|→|to)\s*\b{re.escape(first)}\b",
                    clause,
                    re.IGNORECASE,
                )
                route_without_bypass = (
                    bool(forward or reverse)
                    and bool(_ROUTE_RE.search(clause) or forward or reverse)
                    and not _LOCK_BYPASS_RE.search(clause)
                )
                if explicit_not_locked or open_claim or route_without_bypass:
                    contradictions.append(edge_name)
                    found = True
                    break
            if found:
                break
    return {
        "char_count": len(memory),
        "line_count": len(lines),
        "exceeds_2000": len(memory) > 2000,
        "exceeds_4000": len(memory) > 4000,
        "map_duplication": bool(_MAP_HEADING_RE.search(memory)) or len(room_mentions) >= 8,
        "formula_duplication": bool(_FORMULA_RE.search(memory)),
        "locked_edge_route_contradiction": bool(contradictions),
        "locked_edge_route_contradictions": contradictions,
    }


def _audit_episode(
    episode: _Episode,
    all_frames: list[dict[str, Any]],
) -> dict[str, Any]:
    intents = [frame for frame in episode.frames if frame.get("kind") == "intent"]
    intent_by_seq = {
        frame.get("seq"): frame for frame in intents if isinstance(frame.get("seq"), int)
    }
    commits = [frame for frame in episode.frames if frame.get("kind") == "commit"]
    commit_by_intent = {
        frame.get("intent_seq"): frame
        for frame in commits
        if isinstance(frame.get("intent_seq"), int)
    }
    op_counts = Counter(
        str(frame.get("op")) for frame in intents if isinstance(frame.get("op"), str)
    )
    tool_counts = {name: op_counts[name] for name in _TOOL_NAMES}

    queries: list[dict[str, Any]] = []
    for intent in intents:
        if intent.get("op") != "query_history":
            continue
        payload = intent.get("payload")
        sql = payload.get("sql") if isinstance(payload, dict) else None
        commit = commit_by_intent.get(intent.get("seq"))
        result = commit.get("result") if commit is not None else None
        row_count = result.get("row_count") if isinstance(result, dict) else None
        queries.append(
            {
                "sql": str(sql) if sql is not None else "",
                "row_count": row_count if isinstance(row_count, int) else None,
            }
        )

    action_intents = [frame for frame in intents if frame.get("op") == "action"]
    first_action_seq = min(
        (int(frame["seq"]) for frame in action_intents if isinstance(frame.get("seq"), int)),
        default=-1,
    )
    model_turns = [frame for frame in episode.frames if frame.get("kind") == "model_turn"]
    opening_turns = [
        frame
        for frame in model_turns
        if first_action_seq < 0
        or not isinstance(frame.get("seq"), int)
        or int(frame["seq"]) <= first_action_seq
    ]
    opening_text = "\n".join(filter(None, (_model_text(frame) for frame in opening_turns)))
    first_reasoning = next(
        (text for text in (_model_text(frame) for frame in opening_turns) if text), ""
    )
    all_reasoning = "\n".join(filter(None, (_model_text(frame) for frame in model_turns)))

    latest_observation: dict[str, Any] | None = None
    observed_mobility: int | None = None
    saved_note_text = ""
    last_action: tuple[dict[str, Any], list[dict[str, Any]]] | None = None
    fatal_action: tuple[dict[str, Any], list[dict[str, Any]]] | None = None
    retreat_attempts = 0
    retreat_failures = 0
    trailing_retreat_failures = 0
    applied_edits = 0

    for commit in commits:
        intent = intent_by_seq.get(commit.get("intent_seq"), {})
        op = commit.get("op") or intent.get("op")
        observation = _observation_from_commit(commit, str(op) if op is not None else None)
        if observation is not None:
            latest_observation = observation
            if observed_mobility is None:
                eff = observation.get("effective")
                if isinstance(eff, dict) and isinstance(eff.get("agility"), int):
                    observed_mobility = eff["agility"]
        if op == "write_memory":
            result = commit.get("result")
            if (
                isinstance(result, dict)
                and result.get("decision") == "applied"
                and isinstance(result.get("text"), str)
            ):
                saved_note_text = result["text"]
        if op == "write_character":
            result = commit.get("result")
            if isinstance(result, dict) and result.get("decision") == "applied":
                applied_edits += 1
        if op != "action":
            continue
        command = _public_action(intent.get("payload"))
        events = _events_from_commit(commit)
        last_action = (command, events)
        is_retreat = command.get("action") == "retreat"
        failed = is_retreat and _failed_retreat(events)
        if is_retreat:
            retreat_attempts += 1
            if failed:
                retreat_failures += 1
                trailing_retreat_failures += 1
            else:
                trailing_retreat_failures = 0
        else:
            trailing_retreat_failures = 0
        if commit.get("status") == "dead" or any(
            event.get("type") == "health_loss" and event.get("health") == 0 for event in events
        ):
            fatal_action = (command, events)

    summary = episode.end_summary or {}
    status = str(summary.get("status") or (latest_observation or {}).get("status") or "active")
    actions_used = summary.get("actions")
    if not isinstance(actions_used, int):
        actions_used = (latest_observation or {}).get("actions_used")
    character = (latest_observation or {}).get("character")
    character = character if isinstance(character, dict) else {}
    final_hp = character.get("health")
    final_mana = character.get("mana")
    terminal_action = fatal_action or (last_action if status == "dead" else None)
    terminal_events = terminal_action[1] if terminal_action is not None else []
    terminal_failed_retreat = bool(
        status == "dead"
        and terminal_action is not None
        and terminal_action[0].get("action") == "retreat"
        and _failed_retreat(terminal_events)
    )
    prior_ledger = _ledger_summary(all_frames[: episode.start_index])
    end_ledger = _ledger_summary(all_frames[: episode.end_index])

    return {
        "episode_number": episode.number,
        "episode_id": episode.episode_id,
        "status": status,
        "actions_used": actions_used if isinstance(actions_used, int) else 0,
        "final_room": (latest_observation or {}).get("position"),
        "final_hp": final_hp if isinstance(final_hp, int) else None,
        "final_mana": final_mana if isinstance(final_mana, int) else None,
        "death_cause": _death_cause(terminal_events, failed_retreat=terminal_failed_retreat)
        if status == "dead"
        else None,
        "fatal_action": terminal_action[0] if terminal_action is not None else None,
        "failed_retreat_death": terminal_failed_retreat,
        "died_with_heal_mana": bool(
            status == "dead" and isinstance(final_mana, int) and final_mana >= 4
        ),
        "first_tools": [str(frame.get("op")) for frame in intents[:3]],
        "first_action": _public_action(action_intents[0].get("payload"))
        if action_intents
        else None,
        "opening_reasoning": _opening_summary(first_reasoning),
        "fresh_start_confusion": bool(_FRESH_START_RE.search(opening_text)),
        "spell_confusion": bool(_SPELL_CONFUSION_RE.search(opening_text)),
        "tool_counts": tool_counts,
        "history_queries": queries,
        "prior_ledger": prior_ledger,
        "saved_note": _note_audit(saved_note_text, end_ledger["known_locked_edges"]),
        "retreat_attempts": retreat_attempts,
        "retreat_failures": retreat_failures,
        "consecutive_retreat_failures_at_death": trailing_retreat_failures
        if terminal_failed_retreat
        else 0,
        "mobility_vs_initiative_confusion": _detect_mobility_confusion(
            all_reasoning + "\n" + saved_note_text, observed_mobility
        ),
        "edit_attempts": tool_counts["write_character"],
        "applied_edits": applied_edits,
    }


def audit_journal(journal_path: Path) -> dict[str, Any]:
    """Audit one operations journal without reading or emitting evaluator-only state."""
    frames, incomplete_trailing_line = _read_frames(journal_path)
    intents = {
        frame.get("seq"): frame
        for frame in frames
        if frame.get("kind") == "intent" and isinstance(frame.get("seq"), int)
    }
    start_episode = 1
    for frame in frames:
        if frame.get("kind") != "begin":
            continue
        manifest = frame.get("manifest")
        if isinstance(manifest, dict) and isinstance(manifest.get("start_episode"), int):
            start_episode = manifest["start_episode"]
        break

    episodes: list[_Episode] = []
    by_id: dict[str, _Episode] = {}
    for index, frame in enumerate(frames):
        kind = frame.get("kind")
        episode_id = frame.get("episode_id")
        if kind == "intent":
            context = frame.get("context")
            episode_id = context.get("episode_id") if isinstance(context, dict) else episode_id
        elif kind == "commit":
            intent = intents.get(frame.get("intent_seq"))
            context = intent.get("context") if intent is not None else None
            episode_id = context.get("episode_id") if isinstance(context, dict) else episode_id
        if kind == "episode_start" and isinstance(episode_id, str):
            memory = frame.get("memory")
            episode = _Episode(
                number=start_episode + len(episodes),
                episode_id=episode_id,
                start_index=index,
                end_index=index + 1,
                start_memory=memory if isinstance(memory, str) else "",
            )
            episodes.append(episode)
            by_id[episode_id] = episode
        if isinstance(episode_id, str) and episode_id in by_id:
            episode = by_id[episode_id]
            episode.frames.append(frame)
            episode.end_index = index + 1
            if kind == "episode_end":
                summary = frame.get("summary")
                episode.end_summary = summary if isinstance(summary, dict) else None

    episode_reports = [_audit_episode(episode, frames) for episode in episodes]
    total_tools = {
        name: sum(report["tool_counts"][name] for report in episode_reports) for name in _TOOL_NAMES
    }
    totals = {
        "episodes": len(episode_reports),
        "deaths": sum(report["status"] == "dead" for report in episode_reports),
        "actions_used": sum(report["actions_used"] for report in episode_reports),
        "failed_retreat_deaths": sum(report["failed_retreat_death"] for report in episode_reports),
        "died_with_heal_mana": sum(report["died_with_heal_mana"] for report in episode_reports),
        "retreat_attempts": sum(report["retreat_attempts"] for report in episode_reports),
        "retreat_failures": sum(report["retreat_failures"] for report in episode_reports),
        "edit_attempts": sum(report["edit_attempts"] for report in episode_reports),
        "applied_edits": sum(report["applied_edits"] for report in episode_reports),
        "note_characters": sum(report["saved_note"]["char_count"] for report in episode_reports),
        "history_queries": sum(len(report["history_queries"]) for report in episode_reports),
        "tool_counts": total_tools,
    }
    return {
        "schema_version": "trial-memory-audit-v1",
        "journal": str(journal_path),
        "incomplete_trailing_line": incomplete_trailing_line,
        "unsealed_episodes": [
            episode.number for episode in episodes if episode.end_summary is None
        ],
        "totals": totals,
        "episodes": episode_reports,
    }


def _md(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _action_md(action: Any) -> str:
    return json.dumps(action, ensure_ascii=False, sort_keys=True) if action is not None else "none"


def format_audit_markdown(report: dict[str, Any]) -> str:
    """Render an audit report as deterministic Markdown."""
    totals = report["totals"]
    lines = [
        "# Trial Memory Audit",
        "",
        f"Journal: `{_md(report['journal'])}`",
        "",
        f"Incomplete trailing line: {report['incomplete_trailing_line']}",
        f"Unsealed episodes: {report['unsealed_episodes']}",
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    for key, value in totals.items():
        if key != "tool_counts":
            lines.append(f"| {_md(key)} | {_md(value)} |")
    lines.extend(["", "| Tool | Calls |", "| --- | ---: |"])
    for name, count in totals["tool_counts"].items():
        lines.append(f"| {_md(name)} | {_md(count)} |")

    for episode in report["episodes"]:
        lines.extend(
            [
                "",
                f"## Episode {episode['episode_number']}",
                "",
                f"ID: `{_md(episode['episode_id'])}`",
                "",
                "### Identity and outcome",
                "",
                "| Field | Value |",
                "| --- | --- |",
            ]
        )
        for key in (
            "status",
            "actions_used",
            "final_room",
            "final_hp",
            "final_mana",
            "death_cause",
            "failed_retreat_death",
            "died_with_heal_mana",
        ):
            lines.append(f"| {_md(key)} | {_md(episode[key])} |")
        lines.append(f"| fatal_action | `{_md(_action_md(episode['fatal_action']))}` |")
        lines.extend(
            [
                "",
                "### Opening",
                "",
                f"- First tools: {episode['first_tools']}",
                f"- First action: `{_md(_action_md(episode['first_action']))}`",
                f"- Fresh-start confusion: {episode['fresh_start_confusion']}",
                f"- Spell confusion: {episode['spell_confusion']}",
                f"- Reasoning: {_md(episode['opening_reasoning'])}",
                "",
                "### Tool counts",
                "",
                "| Tool | Calls |",
                "| --- | ---: |",
            ]
        )
        for name, count in episode["tool_counts"].items():
            lines.append(f"| {_md(name)} | {_md(count)} |")
        lines.extend(["", "History queries:"])
        if episode["history_queries"]:
            for query in episode["history_queries"]:
                sql = str(query["sql"]).replace("`", "'")
                lines.append(f"- Rows {query['row_count']}: `{_md(sql)}`")
        else:
            lines.append("- None")
        prior = episode["prior_ledger"]
        locked_edges = [
            f"{edge['rooms'][0]}-{edge['rooms'][1]} (difficulty {edge['difficulty']})"
            for edge in prior["known_locked_edges"]
        ]
        lines.extend(
            [
                "",
                "### Prior public ledger",
                "",
                f"- Visited rooms: {prior['visited_room_count']}",
                f"- Known locked edges: {locked_edges}",
                f"- Discovered potion IDs: {prior['discovered_potion_ids']}",
                f"- Prior deaths: {prior['prior_death_count']}",
                "",
                "### Saved note",
                "",
                "| Field | Value |",
                "| --- | --- |",
            ]
        )
        for key, value in episode["saved_note"].items():
            lines.append(f"| {_md(key)} | {_md(value)} |")
        lines.extend(
            [
                "",
                "### Tactical signals",
                "",
                "| Field | Value |",
                "| --- | --- |",
            ]
        )
        for key in (
            "retreat_attempts",
            "retreat_failures",
            "consecutive_retreat_failures_at_death",
            "mobility_vs_initiative_confusion",
            "edit_attempts",
            "applied_edits",
        ):
            lines.append(f"| {_md(key)} | {_md(episode[key])} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path, help="Path to an operations.jsonl journal")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--out", type=Path, help="Write output here instead of stdout")
    args = parser.parse_args(argv)
    report = audit_journal(args.journal)
    if args.format == "json":
        output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    else:
        output = format_audit_markdown(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
