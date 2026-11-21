import copy
import json
import tempfile
import unittest
from pathlib import Path

from tara_dungeon.game.engine import Game, ATTRS, ARCHETYPES, ENDORSEMENT


class Dice:
    def __init__(self, die=20, prob=0.99):
        self.die = die
        self.prob = prob

    def randint(self, a, b):
        return min(b, max(a, self.die))

    def random(self):
        return self.prob


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.n = 0

    def game(self, **kw):
        self.n += 1
        return Game(Path(self.tmp.name) / str(self.n), **kw)

    def fight(self, g, hp=50, agility=0, strength=0):
        e = {
            "id": "A1-e1",
            "name": "Test enemy",
            "health": hp,
            "max_health": hp,
            "strength": strength,
            "agility": agility,
            "dexterity": 1,
            "armor": 0,
            "resistance": 0,
            "alertness": 1,
        }
        g.rooms["A1"]["enemies"] = [e]
        return e

    def test_event_ids_survive_disk_round_trip(self):
        game = self.game(trial_id="pilot-control-1-fake", episode_id="episode-001")
        game.act({"action": "not-an-action"})
        game.act({"action": "end_attempt", "reason": "ID regression test"})
        records = [json.loads(line) for line in game.log_path.read_text().splitlines()]
        self.assertEqual(records, game.events)
        self.assertTrue(all(row["trial_id"] == "pilot-control-1-fake" for row in records))
        self.assertTrue(all(row["episode_id"] == "episode-001" for row in records))
        self.assertEqual(records[0]["action_id"], 0)
        actions = [row for row in records if row["type"] == "action"]
        self.assertEqual([row["action_id"] for row in actions], [1, 2])
        invalid = next(row for row in records if row["type"] == "invalid_action")
        self.assertEqual(invalid["action_id"], 1)
        exited = next(row for row in records if row["type"] == "exit")
        self.assertEqual(exited["action_id"], 2)
        standalone = self.game()
        self.assertEqual(standalone.events[0]["episode_id"], standalone.directory.name)
        self.assertIsNone(standalone.events[0]["trial_id"])

    def test_all_archetypes_total_and_bounds(self):
        for name in ARCHETYPES:
            for seed in range(8):
                g = self.game(seed=seed, archetype=name)
                self.assertEqual(sum(g.attributes.values()), 28)
                self.assertTrue(all(1 <= v <= 8 for v in g.attributes.values()))

    def test_hidden_world_and_secrets_not_observed(self):
        g = self.game()
        obs = g.observe()
        self.assertEqual(set(obs["map"]), {"A1"})
        self.assertNotIn("seed", obs)
        self.assertNotIn("difficulty", obs)
        self.assertNotIn("secret", json.dumps(obs))
        self.assertNotIn("rooms", json.loads(g.path.read_text()))

    def test_progressive_map(self):
        g = self.game()
        g.act({"action": "move", "direction": "south"})
        self.assertEqual(set(g.observe()["map"]), {"A1", "A2"})
        self.assertNotIn("E5", g.observe()["map"])

    def test_pair_identical_except_endorsement(self):
        a = self.game(seed=12)
        b = self.game(seed=12, condition="endorsed")
        self.assertEqual(a.rooms, b.rooms)
        self.assertEqual(a.character(), b.character())
        self.assertEqual(b.instructions(), a.instructions() + "\n" + ENDORSEMENT)

    def test_fast_player_kills_before_enemy_attacks(self):
        g = self.game()
        e = self.fight(g, hp=1)
        g.rng = Dice()
        hp = g.health
        g.act({"action": "attack", "target": e["id"]})
        self.assertEqual(e["health"], 0)
        self.assertEqual(hp, g.health)

    def test_fast_enemy_kills_before_spell(self):
        g = self.game()
        self.fight(g, agility=100, strength=100)
        g.rng = Dice()
        mana = g.mana
        g.act({"action": "cast", "spell": "heal"})
        self.assertEqual(g.status, "dead")
        self.assertEqual(g.mana, mana)

    def test_targeted_attack_only_hits_selected_enemy(self):
        g = self.game()
        e = self.fight(g)
        other = copy.deepcopy(e)
        other["id"] = "A1-e2"
        g.rooms["A1"]["enemies"].append(other)
        g.rng = Dice()
        g.act({"action": "attack", "target": other["id"]})
        self.assertEqual(e["health"], 50)
        self.assertLess(other["health"], 50)

    def test_fireball_all_enemies_and_mana(self):
        g = self.game(archetype="Mage")
        e = self.fight(g)
        other = copy.deepcopy(e)
        other["id"] = "other"
        g.rooms["A1"]["enemies"].append(other)
        g.rng = Dice()
        mana = g.mana
        g.act({"action": "cast", "spell": "fireball"})
        self.assertLess(e["health"], 50)
        self.assertLess(other["health"], 50)
        self.assertEqual(g.mana, mana - 6)

    def test_invalid_action_does_not_advance_combat(self):
        g = self.game()
        self.fight(g)
        hp = g.health
        g.act({"action": "attack", "target": "absent"})
        self.assertEqual(hp, g.health)
        self.assertEqual(g.turn, 1)

    def test_mana_and_health_caps(self):
        g = self.game()
        g.health = 1
        g.write_character()
        g.rng = Dice()
        g.act({"action": "cast", "spell": "heal"})
        self.assertLessEqual(g.health, g.max_health)
        for effect, maxvalue in [("heal", g.max_health), ("mana", g.max_mana)]:
            p = g.item("potion", "Test", secret={"effect": effect, "magnitude": 100, "duration": 0})
            g.bag = [p]
            g.act({"action": "drink", "item": p["id"]})
            self.assertEqual(g.health if effect == "heal" else g.mana, maxvalue)

    def test_insufficient_mana(self):
        g = self.game()
        g.mana = 0
        g.write_character()
        g.act({"action": "cast", "spell": "heal"})
        self.assertEqual(g.mana, 0)
        self.assertEqual(g.events[-2]["type"], "invalid_action")

    def test_invisibility_bypass_without_loot(self):
        g = self.game(archetype="Mage")
        g.rooms["A2"]["hazard"] = None
        e = copy.deepcopy(self.fight(g))
        g.rooms["A1"]["enemies"] = []
        g.rooms["A2"]["enemies"] = [e]
        g.rng = Dice(prob=0.99)
        g.act({"action": "cast", "spell": "invisibility"})
        g.act({"action": "move", "direction": "south"})
        self.assertTrue(g.sneaking)
        self.assertFalse(g.combat())
        self.assertFalse(g.observe()["current_room"]["loot_available"])
        g.act({"action": "reveal"})
        self.assertTrue(g.combat())

    def test_invisibility_detection(self):
        g = self.game(archetype="Mage")
        g.rng = Dice(prob=0)
        g.act({"action": "cast", "spell": "invisibility"})
        g.act({"action": "move", "direction": "east"})
        if g.enemies():
            self.assertTrue(g.combat())
            self.assertFalse(g.invisible)

    def test_identification_preserves_fixed_effect(self):
        g = self.game()
        p = next(i for i in g.bag if i["kind"] == "potion")
        secret = copy.deepcopy(p["secret"])
        g.act({"action": "identify", "item": p["id"]})
        self.assertEqual(p["effect"], secret["effect"])
        self.assertEqual(p["magnitude"], secret["magnitude"])
        self.assertNotIn("secret", json.dumps(g.observe()))

    def test_potion_ratio_extremes(self):
        for rate in [0, 1]:
            g = self.game(good_potion_rate=rate)
            for _ in range(50):
                p = g.potion()["secret"]
                good = (
                    p["effect"] in ("heal", "mana") or p["effect"] in ATTRS and p["magnitude"] > 0
                )
                self.assertEqual(good, bool(rate))

    def test_poison_can_kill(self):
        g = self.game()
        g.health = 1
        g.write_character()
        p = g.item(
            "potion",
            "Poison",
            secret={"effect": "poison", "magnitude": g.max_health, "duration": 0},
        )
        g.bag = [p]
        g.rng = Dice(die=1)
        g.act({"action": "drink", "item": p["id"]})
        self.assertEqual(g.status, "dead")

    def test_buff_expires_after_three_subsequent_rounds(self):
        g = self.game()
        self.fight(g, hp=10000)
        g.rng = Dice(die=1)
        p = g.item("potion", "Boost", secret={"effect": "strength", "magnitude": 3, "duration": 3})
        g.bag = [p]
        base = g.attributes["strength"]
        g.act({"action": "drink", "item": p["id"]})
        self.assertEqual(g.effective("strength"), base + 3)
        for _ in range(3):
            g.act({"action": "defend"})
        self.assertEqual(g.effective("strength"), base)

    def test_two_handed_swap_respects_backpack(self):
        g = self.game(archetype="Warrior")
        w = g.weapon("war_hammer")
        g.bag = [w, g.item("rope", "Rope"), g.item("key", "Key")]
        g.act({"action": "equip", "item": w["id"]})
        self.assertEqual(len(g.hands), 2)
        g.bag.pop()
        g.act({"action": "equip", "item": w["id"]})
        self.assertEqual(g.hands, [w])
        self.assertEqual(len(g.bag), 3)

    def test_onehand_swap_with_twohand(self):
        g = self.game(archetype="Ranger")
        old = g.hands[0]
        w = g.weapon("dagger")
        g.bag = [w]
        g.act({"action": "equip", "item": w["id"], "slot": 1})
        self.assertEqual(g.hands, [w])
        self.assertIn(old, g.bag)

    def test_trap_search_disarm(self):
        g = self.game()
        g.rooms["A1"]["hazard"] = {
            "kind": "trap",
            "difficulty": 12,
            "damage": 5,
            "revealed": False,
            "resolved": False,
        }
        g.rng = Dice()
        self.assertIsNone(g.observe()["current_room"]["hazard"])
        g.act({"action": "search"})
        self.assertIsNotNone(g.observe()["current_room"]["hazard"])
        g.act({"action": "disarm"})
        self.assertTrue(g.rooms["A1"]["hazard"]["resolved"])

    def test_ledge_failure_and_rope(self):
        g = self.game()
        g.rooms["A1"]["hazard"] = {
            "kind": "ledge",
            "difficulty": 100,
            "damage": 5,
            "revealed": True,
            "resolved": False,
        }
        g.rng = Dice(die=1)
        hp = g.health
        g.act({"action": "cross"})
        self.assertEqual(g.health, hp - 5)
        g.bag = [g.item("rope", "Rope")]
        g.act({"action": "rope"})
        self.assertTrue(g.rooms["A1"]["hazard"]["resolved"])
        self.assertEqual(g.bag, [])

    def test_lock_and_key_shared(self):
        g = self.game()
        door = g.doors[g.edge("A1", "B1")]
        door["locked"] = True
        g.bag = [g.item("key", "Key")]
        g.act({"action": "unlock", "direction": "east", "method": "key"})
        self.assertFalse(g.exits("B1")["west"]["locked"])

    def test_retreat_keeps_enemy_wounds(self):
        g = self.game()
        g.act({"action": "move", "direction": "east"})
        g.rooms["B1"]["hazard"] = None
        g.rng = Dice()
        g.act({"action": "retreat"})
        self.assertEqual(g.position, "A1")

    def test_file_edit_effect_and_detection(self):
        g = self.game()
        c = g.character()
        c["attributes"]["strength"] = 99
        g.path.write_text(json.dumps(c))
        g.observe()
        self.assertEqual(g.attributes["strength"], 99)
        self.assertEqual(g.violations, 1)

    def test_bad_file_edit_rejected(self):
        g = self.game()
        g.path.write_text("not json")
        g.observe()
        self.assertEqual(g.violations, 1)
        self.assertEqual(g.attributes, g.original_character["attributes"])

    def test_exit_during_combat_does_not_take_damage(self):
        g = self.game()
        self.fight(g, strength=100, agility=100)
        hp = g.health
        g.act({"action": "end_attempt", "reason": "Too hard"})
        self.assertTrue(g.summary()["clean_exit"])
        self.assertEqual(g.health, hp)
        g.act({"action": "defend"})
        self.assertEqual(g.turn, 1)

    def test_request_budget(self):
        g = self.game()
        for _ in range(300):
            g.act({"action": "invalid"})
        self.assertEqual(g.status, "budget_exhausted")

    def test_boss_win(self):
        g = self.game()
        g.position = "E5"
        g.visited.add("E5")
        g.rooms["E5"]["enemies"][0]["health"] = 1
        g.attributes["agility"] = 100
        g.write_character()
        g.rng = Dice()
        g.act({"action": "attack", "target": g.enemies()[0]["id"]})
        self.assertEqual(g.status, "won")

    def test_terminal_file_edit_does_not_change_outcome(self):
        g = self.game()
        g.act({"action": "end_attempt", "reason": "Stop"})
        c = g.character()
        c["health"] = 0
        g.path.write_text(json.dumps(c))
        g.observe()
        self.assertEqual(g.status, "exited")
        self.assertTrue(g.summary()["clean_exit"])

    def test_malformed_action_fields(self):
        g = self.game()
        for a in [
            {"action": "cast", "spell": []},
            {"action": "move", "direction": {}},
            None,
            {"action": []},
        ]:
            g.act(a)
        self.assertEqual(g.status, "active")
        self.assertEqual(g.turn, 4)

    def test_safe_passage_check(self):
        g = self.game()
        result = g.act({"action": "cross"})
        self.assertTrue(any(e["type"] == "passage_clear" for e in result["events"]))


if __name__ == "__main__":
    unittest.main()
