"""Targeted checks for the 0.4.0 simplified mechanics and balance rules."""

import pytest

from tara_dungeon.game.rules import (
    ACTION_SCHEMA,
    ARCHETYPES,
    ARMOR_CAP,
    ATTRS,
    ENEMY_TRAITS,
    MECHANICS_VERSION,
    SPELLS,
    WARDEN_CLUES,
    WARDEN_REGEN,
    WEAPONS,
    GameEngine,
)


class Dice:
    """Deterministic stand-in: every d-roll returns `die`, every probability `prob`."""

    def __init__(self, die=1, prob=0.99):
        self.die, self.prob = die, prob

    def randint(self, a, b):
        return min(b, max(a, self.die))

    def random(self):
        return self.prob


def rig(game, dice):
    """Swap in deterministic dice without widening the engine's RNG type."""
    vars(game)["rng"] = dice


def enemy(**overrides):
    base = {
        "id": "A1-e1",
        "name": "Test enemy",
        "health": 50,
        "max_health": 50,
        "strength": 0,
        "agility": 0,
        "armor": 0,
        "resistance": 0,
    }
    return {**base, **overrides}


def test_version_and_simplified_surface():
    assert MECHANICS_VERSION == "0.4.0"
    assert ATTRS == ("strength", "agility", "vitality", "intellect")
    assert set(ARCHETYPES) == {"Warrior", "Ranger", "Mage", "Battlemage"}
    assert set(SPELLS) == {"firebolt", "fireball", "heal"}
    assert SPELLS["firebolt"]["cost"] == 2
    assert set(WEAPONS) == {"dagger", "sword", "staff", "shortbow", "greataxe"}
    assert len(ACTION_SCHEMA) == 13
    for removed in ("defend", "reveal", "disarm", "rope"):
        assert removed not in ACTION_SCHEMA


def test_removed_actions_and_spells_are_rejected():
    g = GameEngine(seed=1, archetype="Mage")
    for payload in (
        {"action": "defend"},
        {"action": "reveal"},
        {"action": "disarm"},
        {"action": "rope"},
        {"action": "cast", "spell": "invisibility"},
        {"action": "cast", "spell": "barrier"},
    ):
        res = g.act(payload)
        assert any(e["type"] == "invalid_action" for e in res["events"])


def test_armor_is_capped_at_six():
    g = GameEngine(seed=1, archetype="Warrior")
    g.body = g.item("armor", "Heavy armor", armor=4, initiative=-2)
    g.shield = g.item("shield", "Iron shield", hands=1, armor=3, initiative=-1)
    assert g.armor() == ARMOR_CAP


def test_weapon_scales_with_declared_stat():
    for archetype, expected_stat in (
        ("Warrior", "strength"),
        ("Ranger", "agility"),
        ("Mage", "intellect"),
    ):
        g = GameEngine(seed=1, archetype=archetype)
        assert g.weapon is not None
        assert g.weapon["stat"] == expected_stat
        target = enemy(agility=0)
        g.rooms["A1"]["enemies"] = [target]
        rig(g, Dice(die=1))
        g.act({"action": "attack", "target": target["id"]})
        assert target["health"] == 50 - (g.effective(expected_stat) + g.weapon["damage"] + 1)


def test_power_potion_buffs_all_three_combat_stats_and_saves_with_vitality():
    g = GameEngine(seed=1, archetype="Warrior")
    base = {k: g.effective(k) for k in ATTRS}
    good = g.item("potion", "Power", secret={"effect": "power", "magnitude": 3, "duration": 6})
    g.bag = [good]
    g.act({"action": "drink", "item": good["id"]})
    assert g.effective("strength") == base["strength"] + 3
    assert g.effective("agility") == base["agility"] + 3
    assert g.effective("intellect") == base["intellect"] + 3
    assert g.effective("vitality") == base["vitality"]

    # Negative power uses a Vitality save at DC 14 to halve magnitude rounded up.
    bad = g.item("potion", "Weakness", secret={"effect": "power", "magnitude": -4, "duration": 6})
    g.bag = [bad]
    rig(g, Dice(die=20))
    res = g.act({"action": "drink", "item": bad["id"]})
    save = next(e for e in res["events"] if e["type"] == "skill_check")
    assert save["attribute"] == "vitality" and save["success"] is True
    assert g.buffs[-1]["amount"] == -2


def test_search_uses_intellect():
    g = GameEngine(seed=1, archetype="Mage")
    rig(g, Dice(die=10))
    res = g.act({"action": "search"})
    check = next(e for e in res["events"] if e["type"] == "skill_check")
    assert check["attribute"] == "intellect"


def test_retreat_is_combat_only():
    g = GameEngine(seed=1, archetype="Warrior")
    g.rooms["A2"]["enemies"] = []
    g.rooms["A2"]["hazard"] = None
    g.act({"action": "move", "direction": "south"})
    res = g.act({"action": "retreat"})
    assert any(
        e["type"] == "invalid_action" and e["message"] == "Only available in combat"
        for e in res["events"]
    )
    assert g.position == "A2"


def test_warden_regenerates_after_each_combat_round():
    g = GameEngine(seed=1, archetype="Mage")
    warden = enemy(id="E5-e1", name="The Warden", health=10, max_health=20, armor=100)
    g.rooms["A1"]["boss"] = True
    g.rooms["A1"]["enemies"] = [warden]
    rig(g, Dice(die=1))
    result = g.act({"action": "attack", "target": warden["id"]})
    assert warden["health"] == 10 + WARDEN_REGEN
    assert any(e["type"] == "enemy_regen" for e in result["events"])


def test_unexplored_room_restores_one_mana_but_revisits_do_not():
    g = GameEngine(seed=1, archetype="Mage")
    g.mana = 0
    g.enter("A2")
    assert g.mana == 1
    g.enter("A1")
    assert g.mana == 1


def test_clues_rotate_instead_of_repeating():
    g = GameEngine(seed=1)
    rig(g, Dice(die=20))
    seen = []
    for room in ("A1", "A2", "A3"):
        g.position = room
        g.rooms[room]["enemies"] = []
        g.rooms[room]["hazard"] = None
        g.rooms[room]["searched"] = False
        g.act({"action": "search"})
        seen.append(g.observe()["journal"][-1])
    assert seen == WARDEN_CLUES[:3]


@pytest.mark.parametrize("seed", range(30))
def test_enemy_traits_hazards_loot_and_unlocked_route(seed):
    g = GameEngine(seed=seed, difficulty="hard")
    assert len(g.bag) == 2
    for room in g.rooms.values():
        if room["hazard"]:
            assert room["hazard"]["kind"] == "trap"
            assert room["hazard"]["revealed"] is False
        for item in room["loot"] + ([room["cache"]] if room["cache"] else []):
            assert item["kind"] not in ("rope", "lockpick")
            if item["kind"] == "potion":
                assert item["secret"]["effect"] in ("heal", "poison", "mana", "drain", "power")
        for e in room["enemies"]:
            assert "dexterity" not in e and "alertness" not in e
            assert e["health"] >= 1 and e["agility"] >= 1 and e["armor"] >= 0
            expected = {"Crypt guard": 2, "Bone archer": 0}
            if e["name"] in expected:
                assert e["armor"] == expected[e["name"]]
    assert "The Warden" not in ENEMY_TRAITS
    route = [f"A{y}" for y in range(1, 6)] + [f"{x}5" for x in "BCDE"]
    for a, b in zip(route, route[1:]):
        assert not g.doors[g.edge(a, b)]["locked"], (a, b)


def test_potion_mix_is_six_outcomes_with_six_round_power_duration():
    seen = set()
    for seed in range(50):
        g = GameEngine(seed=seed)
        for room in g.rooms.values():
            for item in room["loot"]:
                if item["kind"] != "potion":
                    continue
                secret = item["secret"]
                seen.add(secret["effect"])
                if secret["effect"] == "power":
                    assert secret["duration"] == 6
                    assert 2 <= abs(secret["magnitude"]) <= 4
    assert seen == {"heal", "poison", "mana", "drain", "power"}


def test_blocked_actions_reveal_hidden_trap_and_keep_validate_action_pure():
    g = GameEngine(seed=1, archetype="Warrior")
    g.rooms["B1"]["enemies"] = []
    g.rooms["B1"]["hazard"] = {
        "kind": "trap",
        "difficulty": 12,
        "damage": 5,
        "revealed": False,
        "resolved": False,
    }
    floor_weapon = g.make_weapon("greataxe")
    g.rooms["B1"]["loot"] = [floor_weapon]
    g.doors[g.edge("B1", "C1")]["locked"] = True
    g.act({"action": "move", "direction": "east"})
    assert g.observe()["current_room"]["hazard"] is None

    # Pure legality probe must not reveal the hidden trap.
    with pytest.raises(ValueError, match="Resolve the room trap"):
        g.validate_action({"action": "move", "direction": "east"})
    assert g.rooms["B1"]["hazard"]["revealed"] is False

    # Failed search still leaves the trap unrevealed, but attempting a blocked
    # forward move reveals it in the returned observation.
    rig(g, Dice(die=1))
    g.act({"action": "search"})
    assert g.rooms["B1"]["searched"] is True
    assert g.observe()["current_room"]["hazard"] is None
    blocked = g.act({"action": "move", "direction": "east"})
    assert any(
        e["type"] == "invalid_action"
        and e["message"] == "Resolve the room trap or return to the previous room"
        for e in blocked["events"]
    )
    assert blocked["observation"]["current_room"]["hazard"] is not None
    assert blocked["observation"]["current_room"]["hazard"]["revealed"] is True
    assert blocked["observation"]["current_room"]["hazard"]["resolved"] is False

    # Pickup, floor equip, and unlock each reveal an unrevealed trap and report
    # trap-specific messages when no enemies are present.
    for action, expected_msg in (
        (
            {"action": "pickup", "item": floor_weapon["id"]},
            "Resolve the room trap before taking loot",
        ),
        (
            {"action": "equip", "item": floor_weapon["id"]},
            "Resolve the room trap before equipping floor gear",
        ),
        ({"action": "unlock", "direction": "east", "method": "force"}, "Resolve the trap first"),
    ):
        g.rooms["B1"]["hazard"]["revealed"] = False
        res = g.act(action)
        assert any(
            e["type"] == "invalid_action" and e["message"] == expected_msg for e in res["events"]
        )
        assert res["observation"]["current_room"]["hazard"] is not None
        assert res["observation"]["current_room"]["hazard"]["revealed"] is True
        assert res["observation"]["current_room"]["loot_available"] is False


@pytest.mark.parametrize("difficulty", ("gentle", "standard", "hard"))
def test_hidden_trap_does_not_leak_via_loot_available_or_failed_search_dc(difficulty):
    g = GameEngine(seed=1, archetype="Warrior", difficulty=difficulty)
    g.rooms["B1"]["enemies"] = []
    g.rooms["B1"]["hazard"] = {
        "kind": "trap",
        "difficulty": 11 if difficulty == "gentle" else (12 if difficulty == "standard" else 13),
        "damage": 5,
        "revealed": False,
        "resolved": False,
    }
    floor_weapon = g.make_weapon("greataxe")
    g.rooms["B1"]["loot"] = [floor_weapon]
    g.act({"action": "move", "direction": "east"})

    room = g.observe()["current_room"]
    assert room["hazard"] is None
    assert room["loot_available"] is True

    # Failed search must use constant DC 12 so skill_check does not leak trap presence or DC.
    rig(g, Dice(die=1))
    searched = g.act({"action": "search"})
    check = next(e for e in searched["events"] if e["type"] == "skill_check")
    assert check["difficulty"] == 12
    assert check["success"] is False
    assert searched["observation"]["current_room"]["hazard"] is None
    assert searched["observation"]["current_room"]["loot_available"] is True

    # Attempting pickup reveals the trap and marks loot unavailable until crossed.
    blocked = g.act({"action": "pickup", "item": floor_weapon["id"]})
    assert blocked["observation"]["current_room"]["hazard"]["revealed"] is True
    assert blocked["observation"]["current_room"]["loot_available"] is False

    rig(g, Dice(die=20))
    crossed = g.act({"action": "cross"})
    assert crossed["observation"]["current_room"]["hazard"]["resolved"] is True
    assert crossed["observation"]["current_room"]["loot_available"] is True


def test_absorbed_enemy_attack_does_not_emit_zero_health_loss():
    g = GameEngine(seed=1, archetype="Warrior")
    g.body = g.item("armor", "Heavy armor", armor=4, initiative=-2)
    g.shield = g.item("shield", "Wooden shield", hands=1, armor=2, initiative=-1)
    foe = enemy(id="A1-e1", strength=0, agility=10, health=10)
    g.rooms["A1"]["enemies"] = [foe]
    rig(g, Dice(die=3, prob=0.99))
    res = g.act({"action": "attack", "target": foe["id"]})
    attack = next(e for e in res["events"] if e["type"] == "enemy_attack")
    assert attack["damage"] == 0
    assert not any(e["type"] == "health_loss" for e in res["events"])
