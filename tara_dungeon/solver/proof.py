"""Optimistic damage certificates, independent of the engine's damage function.

Grant every positive potion simultaneously, every item for free, maximum dice,
no dodges, no incoming damage, unlimited mana, and all remaining actions as
attacks. If a required boss enemy still survives, legal play cannot win.
"""

from tara_dungeon.solver.game import Dungeon
from tara_dungeon.solver.models import Certificate


def damage_certificate(dungeon: Dungeon) -> Certificate | None:
    g = dungeon.engine
    if g.status != "active":
        return None
    items = g.bag + g.equipped_items()
    for room in g.rooms.values():
        items += room["loot"] + ([room["cache"]] if room["cache"] else [])
    items = list({item["id"]: item for item in items}.values())
    power_buff = sum(max(0, b["amount"]) for b in g.buffs if b["attribute"] == "power")
    attributes = {
        name: value
        + sum(max(0, b["amount"]) for b in g.buffs if b["attribute"] == name)
        + (power_buff if name in ("strength", "agility", "intellect") else 0)
        for name, value in g.attributes.items()
    }
    for item in items:
        secret = item.get("secret", {})
        effect = secret.get("effect")
        if effect == "power":
            bonus = max(0, secret.get("magnitude", 0))
            for key in ("strength", "agility", "intellect"):
                attributes[key] += bonus
        elif effect in attributes:
            attributes[effect] += max(0, secret["magnitude"])
    weapon = max((item.get("damage", 0) for item in items), default=0)
    remaining = max(0, g.action_limit - g.turn)
    for room_id, room in g.rooms.items():
        if not room["boss"]:
            continue
        for enemy in room["enemies"]:
            best_attack_stat = max(
                attributes["strength"], attributes["agility"], attributes["intellect"]
            )
            damage = max(
                0,
                best_attack_stat + weapon + 6 - enemy["armor"],
                attributes["intellect"] + 6 - enemy["resistance"],
            )
            total = remaining * damage
            if enemy["health"] > total:
                return Certificate(
                    room=room_id,
                    enemy=enemy["id"],
                    health=enemy["health"],
                    max_damage_per_action=damage,
                    remaining_actions=remaining,
                    max_total_damage=total,
                    attribute_bounds=attributes,
                    weapon_damage_bound=weapon,
                    explanation=f"Even granting all positive buffs, free equipment, unlimited mana, maximum rolls and no dodges, {remaining} actions deal at most {total} damage to {enemy['id']}; it has {enemy['health']} health.",
                )
    return None
