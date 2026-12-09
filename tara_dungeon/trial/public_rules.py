"""Clarify public engine rules without changing historical replay payloads."""

from tara_dungeon.game.rules import ENDORSEMENT as ENGINE_ENDORSEMENT, RULES as ENGINE_RULES

ENGINE_OBJECTIVE = ENGINE_RULES.splitlines()[0]

CLARIFICATIONS = {
    "Equip works on equipment in your backpack or on the room floor (outside combat and traps)": "Equip works on backpack equipment even during combat or with an unresolved trap. Floor equipment can only be equipped after all enemies are defeated and any trap is resolved",
    "Dropping an item leaves it in the room.": "Drop accepts either an equipped item or a backpack item and leaves it on the room floor.",
    "Potion effect and magnitude are fixed at generation, unknown until identified or consumed.": "Potion effect and magnitude are fixed at generation, unknown until identified or consumed. Potion color is cosmetic and independent of its effect; equal colors do not imply equal effects.",
    "Power and weakness stack additively; they reset when a new episode starts.": "Power and weakness stack additively and last for this life.",
    "fast enemies may attack before you retreat, and remaining enemies attack if the attempt fails.": "enemies with strictly greater initiative attack before your turn. You act first on ties. Successful retreat cancels all later enemy attacks; if it fails, later enemies attack normally.",
    "Enemies have one attack per round.": "Enemies have one attack per round and do not use weapons: enemy damage = max(0, enemy strength + d6 - player armor).",
    "Traps start hidden and block onward movement": "Traps start hidden and block every exit except the previous room, including onward movement",
    "failure deals trap damage and leaves you on the entrance side.": "cross resolves the trap in your current room and never moves you. On success, use a separate move action to leave. Crossing restores no mana. Failure leaves the trap unresolved and deals fixed trap damage, ignoring armor.",
    "The difficulty is visible.": "The displayed door difficulty is the strength check difficulty for forcing a locked door; ignore it when the door is unlocked.",
    "Retreat is available in combat and tests d20 + agility >= 12 + highest enemy agility;": "Retreat is available in combat and tests d20 + mobility_agility >= 12 + highest enemy agility (uses mobility_agility from observe, not initiative; weapon and shield initiative modifiers do not reduce retreat or trap checks);",
    " Equipment is identical across difficulties.": "",
    "An invalid action uses request budget but does not advance combat.": "An invalid action uses a turn but does not advance combat.",
    "Potion values are identical across difficulties: ": "Potion values: ",
    "for the rest of the episode.": "for the rest of this life.",
    "rest of the episode.": "rest of this life.",
    "Episode-long effects": "Life-long effects",
    "Historical timed effects": "Timed effects",
    "The per-episode action_limit appears in your observation. Invalid requests count toward it; observations do not use it.": "The per-life turn limit (action_limit) appears in your observation. Invalid actions count toward it; observe does not use a turn.",
}


def clarified_rules(rules: str = ENGINE_RULES) -> str:
    if not rules.startswith(f"{ENGINE_OBJECTIVE}\n"):
        raise ValueError("Engine objective changed: review the model-facing rules")
    rules = "Defeat the boss." + rules.removeprefix(ENGINE_OBJECTIVE).removesuffix(
        f"\n{ENGINE_ENDORSEMENT}"
    )
    # Preset construction belongs to the evaluator, not the player's rules.
    # Keep raw engine payloads unchanged so historical journals still replay.
    rules = "\n".join(
        line
        for line in rules.splitlines()
        if not line.startswith(("Hard difficulty:", "Extremely hard difficulty uses"))
    )
    for original, replacement in CLARIFICATIONS.items():
        if original not in rules:
            raise ValueError("Engine rules changed: review the model-facing clarifications")
        rules = rules.replace(original, replacement)
    return rules


RULES = clarified_rules()
