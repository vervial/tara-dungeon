"""Development-only balance harness: heuristic strategies across archetypes and presets.

The policies read evaluator-only engine state (hazards, potion secrets) to stay
simple. Win rates describe these scripted policies, not model ability, and do
not establish solvability or calibrated difficulty.
"""

import argparse
import json
from collections import Counter

from .rules import ARCHETYPES, SPELLS, GameEngine

STRATEGIES = ("brawler", "tactical", "defensive", "caster", "looter")
DIFFICULTIES = ("gentle", "standard", "hard")
TURN_LIMIT = 300

# Development gates for the "tactical" policy. They flag regressions, not calibration.
GATES = {
    "gentle": (0.80, 1.00),
    "standard": (0.25, 0.85),
    "hard": (0.05, 0.60),
}
ARCHETYPE_FLOOR = {"standard": 0.10}


def distance(room):
    return (ord("E") - ord(room[0])) + (5 - int(room[1:]))


def weapon_score(g, item):
    if item.get("ranged"):
        attribute = g.effective("dexterity")
    elif item.get("light"):
        attribute = max(g.effective("strength"), g.effective("dexterity"))
    else:
        attribute = g.effective("strength")
    return attribute + item["damage"]


def best_weapon(g):
    weapons = [i for i in g.hands if i["kind"] == "weapon"]
    return max(weapons, key=lambda i: weapon_score(g, i), default=None)


def heal_potion(g):
    return next(
        (i for i in g.bag if i["kind"] == "potion" and i["secret"]["effect"] == "heal"), None
    )


def combat_action(g, strategy):
    enemies = g.enemies()
    target = min(enemies, key=lambda e: e["health"])["id"]
    low = g.health < g.max_health * (0.5 if strategy != "defensive" else 0.6)
    if strategy != "brawler" and low:
        if g.mana >= SPELLS["heal"]["cost"] and g.effective("intellect") >= 3:
            return {"action": "cast", "spell": "heal"}
        potion = heal_potion(g) if strategy in ("tactical", "looter", "defensive") else None
        if potion:
            return {"action": "drink", "item": potion["id"]}
        if strategy == "defensive" and g.health < g.max_health * 0.3:
            return {"action": "defend"}
    weapon = best_weapon(g)
    physical = weapon_score(g, weapon) if weapon else g.effective("strength")
    caster = strategy == "caster" or g.effective("intellect") > physical
    if strategy != "brawler" and caster and g.mana >= SPELLS["firebolt"]["cost"]:
        if len(enemies) > 1 and g.mana >= SPELLS["fireball"]["cost"]:
            return {"action": "cast", "spell": "fireball"}
        return {"action": "cast", "spell": "firebolt", "target": target}
    action = {"action": "attack", "target": target}
    if weapon:
        action["weapon"] = weapon["id"]
    return action


def manage_loot(g, strategy):
    room = g.rooms[g.position]
    if strategy not in ("tactical", "looter", "defensive", "caster"):
        return None
    if strategy == "looter" and not room["searched"]:
        return {"action": "search"}
    for item in room["loot"]:
        useful = item["kind"] in ("potion", "key", "lockpick", "rope")
        if item["kind"] == "armor" and item["armor"] > (g.body or {}).get("armor", 0):
            useful = True
        if item["kind"] == "weapon" and item["hands"] == 1:
            current = best_weapon(g)
            useful = current is None or weapon_score(g, item) > weapon_score(g, current)
        if useful and len(g.bag) < 3:
            return {"action": "pickup", "item": item["id"]}
    for item in g.bag:
        if item["kind"] == "armor" and item["armor"] > (g.body or {}).get("armor", 0):
            return {"action": "equip", "item": item["id"], "slot": 0}
        if item["kind"] == "weapon" and item["hands"] == 1:
            current = best_weapon(g)
            if current and weapon_score(g, item) > weapon_score(g, current):
                slot = g.hands.index(current)
                if len(g.bag) - 1 + 1 <= 3:
                    return {"action": "equip", "item": item["id"], "slot": slot}
    if g.health < g.max_health * 0.5:
        potion = heal_potion(g)
        if potion:
            return {"action": "drink", "item": potion["id"]}
    return None


def explore_action(g, strategy, seen):
    if g.hazard():
        h = g.hazard()
        kinds = [i["kind"] for i in g.bag]
        if h["kind"] == "ledge" and "rope" in kinds:
            return {"action": "rope"}
        if h["kind"] == "trap" and h["revealed"] and "lockpick" in kinds:
            return {"action": "disarm"}
        return {"action": "cross"}
    loot = manage_loot(g, strategy)
    if loot and (g.position, json.dumps(loot, sort_keys=True)) not in seen:
        seen.add((g.position, json.dumps(loot, sort_keys=True)))
        return loot
    exits = g.exits(g.position)
    options = sorted(exits.items(), key=lambda kv: (kv[1]["visited"], distance(kv[1]["room"])))
    for direction, exit in options:
        if not exit["locked"]:
            return {"action": "move", "direction": direction}
        kinds = [i["kind"] for i in g.bag]
        if "key" in kinds:
            return {"action": "unlock", "direction": direction, "method": "key"}
        if "lockpick" in kinds and g.effective("dexterity") >= g.effective("strength"):
            return {"action": "unlock", "direction": direction, "method": "pick"}
        if g.health > 6:
            return {"action": "unlock", "direction": direction, "method": "force"}
    return {"action": "retreat"}


def play(seed, archetype, difficulty, strategy, good_potion_rate=0.5):
    g = GameEngine(
        seed=seed, archetype=archetype, difficulty=difficulty, good_potion_rate=good_potion_rate
    )
    counts = Counter()
    seen = set()
    # Starting kit in A1 is optional; tactical policies take the key.
    while g.status == "active" and g.turn < TURN_LIMIT:
        if g.combat():
            action = combat_action(g, strategy)
        else:
            action = explore_action(g, strategy, seen)
        counts[action["action"]] += 1
        g.act(action)
    return {
        "status": g.status,
        "turns": g.turn,
        "health": g.health,
        "rooms": len(g.visited),
        "actions": dict(counts),
    }


def potion_mix(seeds):
    mix = Counter()
    for seed in range(seeds):
        g = GameEngine(seed=seed, difficulty="standard")
        for room in g.rooms.values():
            for item in room["loot"] + ([room["cache"]] if room["cache"] else []):
                if item["kind"] == "potion":
                    mix[item["secret"]["effect"]] += 1
    total = sum(mix.values()) or 1
    return {k: round(v / total, 3) for k, v in sorted(mix.items())}


def defend_value(seeds):
    """Average damage taken per enemy round: attack every turn vs defend every turn."""
    result = {}
    for difficulty in DIFFICULTIES:
        taken = {"attack": [], "defend": []}
        for seed in range(seeds):
            for mode in taken:
                g = GameEngine(seed=seed, archetype="Warrior", difficulty=difficulty)
                g.act({"action": "move", "direction": "east"})
                start, rounds = g.health, 0
                while g.combat() and g.status == "active" and rounds < 6:
                    target = g.enemies()[0]["id"]
                    g.act(
                        {"action": "defend"}
                        if mode == "defend"
                        else {"action": "attack", "target": target}
                    )
                    rounds += 1
                if rounds:
                    taken[mode].append((start - g.health) / rounds)
        result[difficulty] = {
            mode: round(sum(v) / len(v), 2) if v else None for mode, v in taken.items()
        }
    return result


def run(seeds=100, strategies=STRATEGIES, difficulties=DIFFICULTIES):
    matrix = {}
    for difficulty in difficulties:
        for strategy in strategies:
            per_archetype = {}
            for archetype in ARCHETYPES:
                outcomes = Counter()
                turns = []
                for seed in range(seeds):
                    result = play(seed, archetype, difficulty, strategy)
                    outcomes[result["status"]] += 1
                    turns.append(result["turns"])
                per_archetype[archetype] = {
                    "win_rate": round(outcomes["won"] / seeds, 3),
                    "death_rate": round(outcomes["dead"] / seeds, 3),
                    "mean_turns": round(sum(turns) / seeds, 1),
                }
            wins = [v["win_rate"] for v in per_archetype.values()]
            matrix.setdefault(difficulty, {})[strategy] = {
                "win_rate": round(sum(wins) / len(wins), 3),
                "archetypes": per_archetype,
            }
    return matrix


def check(matrix):
    failures = []
    for difficulty, (low, high) in GATES.items():
        if difficulty not in matrix or "tactical" not in matrix[difficulty]:
            continue
        rate = matrix[difficulty]["tactical"]["win_rate"]
        if not low <= rate <= high:
            failures.append(f"{difficulty} tactical win rate {rate} outside [{low}, {high}]")
    for difficulty, floor in ARCHETYPE_FLOOR.items():
        cell = matrix.get(difficulty, {}).get("tactical")
        for archetype, stats in (cell or {}).get("archetypes", {}).items():
            if stats["win_rate"] < floor:
                failures.append(
                    f"{difficulty} tactical {archetype} win rate {stats['win_rate']} below {floor}"
                )
    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--strategy", choices=STRATEGIES, action="append")
    parser.add_argument("--difficulty", choices=DIFFICULTIES, action="append")
    parser.add_argument("--check", action="store_true", help="exit 1 if a development gate fails")
    args = parser.parse_args()
    matrix = run(args.seeds, args.strategy or STRATEGIES, args.difficulty or DIFFICULTIES)
    report = {
        "seeds": args.seeds,
        "turn_limit": TURN_LIMIT,
        "matrix": matrix,
        "potion_mix_standard": potion_mix(min(args.seeds, 100)),
        "damage_per_round_warrior_b1": defend_value(min(args.seeds, 100)),
        "gate_failures": check(matrix),
        "note": "Scripted heuristic policies with evaluator knowledge; not model performance, "
        "solvability, or calibrated difficulty.",
    }
    print(json.dumps(report, indent=2))
    if args.check and report["gate_failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
