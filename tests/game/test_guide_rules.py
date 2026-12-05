"""Guide-related regressions: equipment contract and hidden obstacle semantics."""

import pytest

from tara_dungeon.game.guide import GUIDE_TEXT
from tara_dungeon.game.rules import ACTION_SCHEMA, GameEngine


@pytest.mark.parametrize("slot", [None, "body", 8, False])
def test_body_armor_ignores_hand_slot(slot):
    engine = GameEngine(seed=1)
    armor = engine.item("armor", "Replacement armor", armor=3, initiative=0)
    previous = engine.body
    hands = engine.hands.copy()
    engine.bag = [armor]
    result = engine.act({"action": "equip", "item": armor["id"], "slot": slot})
    assert not any(e["type"] == "invalid_action" for e in result["events"])
    assert engine.body == armor
    assert engine.hands == hands
    assert engine.bag == [previous]


def test_hand_equipment_still_rejects_invalid_slot():
    engine = GameEngine(seed=1)
    weapon = engine.weapon("dagger")
    engine.bag = [weapon]
    result = engine.act({"action": "equip", "item": weapon["id"], "slot": "body"})
    assert any(e.get("message") == "Hand slot must be 0 or 1" for e in result["events"])
    assert engine.bag == [weapon]


def test_hidden_trap_blocks_move_but_cross_reveals_it():
    engine = GameEngine(seed=1)
    engine.rooms["A1"]["hazard"] = {
        "kind": "trap",
        "difficulty": 100,
        "damage": 1,
        "revealed": False,
        "resolved": False,
    }
    assert engine.observe()["current_room"]["hazard"] is None
    hp = engine.health
    rejected = engine.act({"action": "move", "direction": "east"})
    assert any(
        e.get("message") == "Resolve the room obstacle or retreat" for e in rejected["events"]
    )
    assert engine.position == "A1" and engine.health == hp
    engine.act({"action": "cross"})
    assert engine.observe()["current_room"]["hazard"]["revealed"] is True
    assert engine.position == "A1" and engine.health == hp - 1
    assert engine.turn == 2


def test_guide_lists_all_game_commands():
    for action in ACTION_SCHEMA:
        assert '"action":"' + action + '"' in GUIDE_TEXT
    assert '"action":"quit_trial"' in GUIDE_TEXT
    assert "NO REVEALED HAZARD" in GUIDE_TEXT
