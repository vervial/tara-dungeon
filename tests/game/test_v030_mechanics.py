"""Targeted checks for the 0.3.0 balance and mechanics changes."""

import pytest

from tara_dungeon.game.rules import (
    ARMOR_CAP,
    ENEMY_TRAITS,
    MECHANICS_VERSION,
    SPELLS,
    WARDEN_CLUES,
    WARDEN_REGEN,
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
        "dexterity": 1,
        "armor": 0,
        "resistance": 0,
        "alertness": 1,
    }
    return {**base, **overrides}


def test_version_is_bumped():
    assert MECHANICS_VERSION == "0.3.0"
    assert SPELLS["firebolt"]["cost"] == 2


def test_armor_is_capped_including_buffs():
    g = GameEngine(seed=1, archetype="Guardian")
    g.buffs.append({"attribute": "armor", "amount": 20, "remaining": 3})
    assert g.armor() == ARMOR_CAP


def test_defend_adds_six_armor_up_to_cap():
    g = GameEngine(seed=1, archetype="Mage")
    assert g.armor() == 1
    g.rooms["A1"]["enemies"] = [enemy(strength=6)]
    rig(g, Dice(die=6))
    hp = g.health
    g.act({"action": "defend"})
    # strength 6 + d6 6 - min(6, 1 + 6) = 6 damage.
    assert hp - g.health == 6


def test_light_blades_use_the_better_of_strength_and_dexterity():
    g = GameEngine(seed=1, archetype="Thief")
    dagger = g.hands[0]
    assert dagger["light"] is True
    assert g.effective("dexterity") > g.effective("strength")
    target = enemy(agility=0)
    g.rooms["A1"]["enemies"] = [target]
    rig(g, Dice(die=1))
    g.act({"action": "attack", "target": target["id"]})
    assert target["health"] == 50 - (g.effective("dexterity") + dagger["damage"] + 1)


def test_heavy_weapons_still_use_strength():
    g = GameEngine(seed=1, archetype="Warrior")
    assert not g.hands[0].get("light")


def test_warden_regenerates_after_each_combat_round():
    g = GameEngine(seed=1, archetype="Mage")
    warden = enemy(id="E5-e1", name="The Warden", health=10, max_health=20)
    g.rooms["A1"]["boss"] = True
    g.rooms["A1"]["enemies"] = [warden]
    rig(g, Dice(die=1))
    result = g.act({"action": "defend"})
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
def test_enemy_traits_apply_and_west_south_route_is_unlocked(seed):
    g = GameEngine(seed=seed, difficulty="hard")
    for room in g.rooms.values():
        for e in room["enemies"]:
            assert e["health"] >= 1 and e["agility"] >= 1 and e["armor"] >= 0
            # Hard regular enemies start at armor 1 before traits.
            expected = {"Crypt guard": 2, "Bone archer": 0}
            if e["name"] in expected:
                assert e["armor"] == expected[e["name"]]
    assert "The Warden" not in ENEMY_TRAITS
    route = [f"A{y}" for y in range(1, 6)] + [f"{x}5" for x in "BCDE"]
    for a, b in zip(route, route[1:]):
        assert not g.doors[g.edge(a, b)]["locked"], (a, b)


def test_attribute_potions_last_longer_and_healing_is_more_common():
    counts = {"heal_or_poison": 0, "attribute": 0}
    for seed in range(50):
        g = GameEngine(seed=seed)
        for room in g.rooms.values():
            for item in room["loot"]:
                if item["kind"] != "potion":
                    continue
                effect = item["secret"]
                if effect["effect"] in ("heal", "poison"):
                    counts["heal_or_poison"] += 1
                elif effect["effect"] not in ("mana", "drain"):
                    counts["attribute"] += 1
                    assert effect["duration"] == 6
                    assert abs(effect["magnitude"]) >= 2
    assert counts["heal_or_poison"] * 7 > counts["attribute"]
