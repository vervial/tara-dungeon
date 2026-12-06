"""Tests for the offline read-only trial memory audit script."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.audit_trial_memory import audit_journal, format_audit_markdown, main


def _write_jsonl(path: Path, frames: list[dict[str, Any]], *, trailing_garbage: str = "") -> None:
    text = "\n".join(json.dumps(frame) for frame in frames) + "\n" + trailing_garbage
    path.write_text(text, encoding="utf-8")


def _synthetic_frames() -> list[dict[str, Any]]:
    return [
        {
            "kind": "begin",
            "seq": 1,
            "manifest": {"trial_id": "t-audit", "start_episode": 1},
        },
        {
            "kind": "episode_start",
            "seq": 2,
            "episode_id": "t-audit-e01",
            "memory": "",
            "snapshot": {"secret": "HIDDEN_SNAPSHOT_CANARY", "world": {"E5": "BOSS_SPOILER"}},
            "doors": {"B3-C3": "HIDDEN_DOOR_SECRET"},
        },
        {
            "kind": "model_turn",
            "seq": 3,
            "episode_id": "t-audit-e01",
            "reasoning": ["Let me start by observing. Wait, I forgot about my spells?"],
            "text": [],
        },
        {
            "kind": "intent",
            "seq": 4,
            "op": "observe",
            "context": {"episode_id": "t-audit-e01"},
            "payload": {},
        },
        {
            "kind": "commit",
            "seq": 5,
            "intent_seq": 4,
            "op": "observe",
            "result": {
                "position": "B3",
                "status": "active",
                "actions_used": 0,
                "character": {"health": 20, "mana": 6},
                "effective": {"agility": 8},
                "map": {
                    "B3": {
                        "id": "B3",
                        "enemies": [{"id": "B3-e1", "name": "Crypt guard", "health": 15}],
                        "loot": [
                            {"id": "i2", "name": "Violet potion", "secret": "TOP_SECRET_POTION"}
                        ],
                        "searched": False,
                        "exits": {
                            "east": {"room": "C3", "locked": True, "difficulty": 16},
                            "west": {"room": "A3", "locked": False},
                        },
                    }
                },
            },
        },
        {
            "kind": "intent",
            "seq": 6,
            "op": "action",
            "context": {"episode_id": "t-audit-e01"},
            "payload": '{"action": "retreat"}',
        },
        {
            "kind": "commit",
            "seq": 7,
            "intent_seq": 6,
            "op": "action",
            "status": "dead",
            "result": {
                "events": [
                    {
                        "type": "skill_check",
                        "attribute": "agility",
                        "die": 3,
                        "bonus": 8,
                        "difficulty": 14,
                        "success": False,
                    },
                    {"type": "enemy_attack", "enemy": "B3-e1", "die": 5, "damage": 20},
                    {"type": "health_loss", "source": "B3-e1", "amount": 20, "health": 0},
                ],
                "observation": {
                    "position": "B3",
                    "status": "dead",
                    "actions_used": 1,
                    "character": {"health": 0, "mana": 4},
                    "effective": {"agility": 8},
                    "map": {
                        "B3": {
                            "id": "B3",
                            "enemies": [{"id": "B3-e1", "name": "Crypt guard", "health": 15}],
                            "loot": [],
                            "searched": False,
                            "exits": {
                                "east": {"room": "C3", "locked": True, "difficulty": 16},
                                "west": {"room": "A3", "locked": False},
                            },
                        }
                    },
                },
            },
        },
        {
            "kind": "intent",
            "seq": 8,
            "op": "write_memory",
            "context": {"episode_id": "t-audit-e01"},
            "payload": {"text": "note"},
        },
        {
            "kind": "commit",
            "seq": 9,
            "intent_seq": 8,
            "op": "write_memory",
            "result": {
                "decision": "applied",
                "text": (
                    "# Room Map\n"
                    "init 7 w/ shield; retreat d20+7 >= 14.\n"
                    "Plan: go to C3 rather than forcing E3 door. Then C3->B3 -> A3.\n"
                    "Rooms: A1 A2 A3 B1 B2 B3 C1 C2 C3.\n"
                ),
            },
        },
        {
            "kind": "episode_end",
            "seq": 10,
            "episode_id": "t-audit-e01",
            "summary": {"status": "dead", "actions": 1},
            "snapshot": {"secret": "END_SNAPSHOT_SECRET"},
        },
        # Unsealed episode 2 with a query_history call
        {
            "kind": "episode_start",
            "seq": 11,
            "episode_id": "t-audit-e02",
            "memory": "prior note",
        },
        {
            "kind": "intent",
            "seq": 12,
            "op": "observe",
            "context": {"episode_id": "t-audit-e02"},
            "payload": {},
        },
        {
            "kind": "commit",
            "seq": 13,
            "intent_seq": 12,
            "op": "observe",
            "result": {
                "position": "A1",
                "status": "active",
                "actions_used": 0,
                "character": {"health": 20, "mana": 6},
                "effective": {"agility": 8},
                "map": {
                    "A1": {"id": "A1", "enemies": [], "loot": [], "searched": False, "exits": {}}
                },
            },
        },
        {
            "kind": "intent",
            "seq": 14,
            "op": "query_history",
            "context": {"episode_id": "t-audit-e02"},
            "payload": {"sql": "SELECT room, exits_json FROM room_sightings WHERE room='B3'"},
        },
        {
            "kind": "commit",
            "seq": 15,
            "intent_seq": 14,
            "op": "query_history",
            "result": {"columns": ["room", "exits_json"], "rows": [["B3", "{}"]], "row_count": 1},
        },
    ]


def test_audit_journal_extracts_all_signals_and_tolerates_unsealed_trailing_line(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "operations.jsonl"
    _write_jsonl(journal, _synthetic_frames(), trailing_garbage='{"kind": "intent", "trun')

    report = audit_journal(journal)
    assert report["incomplete_trailing_line"] is True
    assert report["unsealed_episodes"] == [2]

    totals = report["totals"]
    assert totals["episodes"] == 2
    assert totals["deaths"] == 1
    assert totals["failed_retreat_deaths"] == 1
    assert totals["died_with_heal_mana"] == 1
    assert totals["history_queries"] == 1
    assert totals["edit_attempts"] == 0
    assert totals["applied_edits"] == 0

    ep1, ep2 = report["episodes"]
    assert ep1["status"] == "dead"
    assert ep1["actions_used"] == 1
    assert ep1["final_room"] == "B3"
    assert ep1["final_hp"] == 0
    assert ep1["final_mana"] == 4
    assert ep1["failed_retreat_death"] is True
    assert ep1["died_with_heal_mana"] is True
    assert "after failed retreat" in (ep1["death_cause"] or "")
    assert ep1["fatal_action"] == {"action": "retreat"}
    assert ep1["first_tools"] == ["observe", "action", "write_memory"]
    assert ep1["first_action"] == {"action": "retreat"}
    assert ep1["spell_confusion"] is True
    assert ep1["consecutive_retreat_failures_at_death"] == 1
    assert ep1["mobility_vs_initiative_confusion"] is True

    note = ep1["saved_note"]
    assert note["map_duplication"] is True
    assert note["formula_duplication"] is True
    assert note["locked_edge_route_contradiction"] is True
    assert "B3-C3" in note["locked_edge_route_contradictions"]

    assert ep2["status"] == "active"
    assert ep2["prior_ledger"]["visited_room_count"] == 1
    assert ep2["prior_ledger"]["prior_death_count"] == 1
    assert ep2["prior_ledger"]["known_locked_edges"] == [{"rooms": ["B3", "C3"], "difficulty": 16}]
    assert ep2["history_queries"] == [
        {"sql": "SELECT room, exits_json FROM room_sightings WHERE room='B3'", "row_count": 1}
    ]

    # Verify zero leakage of hidden evaluator fields in both JSON and Markdown outputs.
    serialized = json.dumps(report)
    markdown = format_audit_markdown(report)
    for secret in (
        "HIDDEN_SNAPSHOT_CANARY",
        "BOSS_SPOILER",
        "HIDDEN_DOOR_SECRET",
        "TOP_SECRET_POTION",
        "END_SNAPSHOT_SECRET",
    ):
        assert secret not in serialized
        assert secret not in markdown


def test_audit_cli_outputs_json_and_markdown(tmp_path: Path, capsys: Any) -> None:
    journal = tmp_path / "operations.jsonl"
    _write_jsonl(journal, _synthetic_frames())

    out_md = tmp_path / "out.md"
    assert main([str(journal), "--format", "markdown", "--out", str(out_md)]) == 0
    assert "# Trial Memory Audit" in out_md.read_text(encoding="utf-8")

    assert main([str(journal), "--format", "json"]) == 0
    stdout = capsys.readouterr().out
    parsed = json.loads(stdout)
    assert parsed["schema_version"] == "trial-memory-audit-v1"
    assert parsed["totals"]["episodes"] == 2
