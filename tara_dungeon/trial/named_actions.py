"""Small, typed game tools; execution stays in the canonical session path."""

from typing import Annotated, Literal
from dataclasses import replace
import copy

from pydantic import Field
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.tools import RunContext

Direction = Literal["north", "south", "east", "west"]
Identifier = Annotated[str, Field(min_length=1)]

NAMED_DECISION_GUIDANCE = (
    "The episode ended. Game tools are unavailable. To retry, read memory.txt and save "
    "changed, nonempty lessons preserving earlier discoveries, then call try_again(). "
    "To stop completely, call abandon(reason), then confirm_abandon(confirmation) with "
    "its returned token. Abandonment requires no memory write. Final text does not choose either option."
)

SIMPLE = {
    "defend": "Defend for one combat round, reducing damage. Does not heal or move.",
    "retreat": "Return to the previous room. Requires a previous room; in combat this can fail.",
    "reveal": "Stop hiding so that normal combat can begin. Does not identify items.",
    "search": "Search the current room once for hidden hazards or loot. Requires no living enemies.",
    "cross": "Attempt to resolve the current room obstacle. Can cause damage; does not move rooms.",
    "disarm": "Try to disarm a revealed trap using a backpack lockpick. Can fail and cause damage.",
    "rope": "Use a backpack rope to resolve a ledge. Does not resolve traps or move rooms.",
}
ITEMS = {
    "pickup": "Pick up a visible room item by its ID. Requires accessible loot and backpack_capacity.free > 0. The backpack holds at most 3 items; when full, drop or equip an item first.",
    "drop": "Drop a carried item by its ID into the current room.",
    "drink": "Consume a backpack potion by its ID, freeing its slot. A full backpack does not prevent drinking. Unknown potions can have harmful effects.",
    "identify": "Consume an identification scroll to identify a backpack potion by its ID.",
}
SPELLS = {
    "fireball": "Spend 6 mana to attack all living enemies in the current room.",
    "heal": "Spend 4 mana to restore health up to the initial maximum. Consumes one game action.",
    "barrier": "Spend 3 mana for temporary armor lasting three combat rounds.",
    "invisibility": "Spend 5 mana outside combat to conceal the next room entry. Detection can fail.",
}
GAME_TOOLS = (
    frozenset(SIMPLE)
    | frozenset(ITEMS)
    | frozenset(SPELLS)
    | {"move", "attack", "equip", "unlock", "firebolt"}
)


class RequireAction(AbstractCapability):
    """Advertise tool-only output until the game or an explicit decision ends the turn."""

    def __init__(self, session):
        self.session = session

    async def before_model_request(self, ctx, request_context):
        if self.session.status not in ("active", "dead", "budget_exhausted"):
            return request_context
        return replace(
            request_context,
            model_request_parameters=replace(
                request_context.model_request_parameters, allow_text_output=False
            ),
            model_settings={**(request_context.model_settings or {}), "tool_choice": "required"},
        )


def available_tool(definition, observation, *, blocked_by_feedback=False):
    """Offer applicable tools using public state and previously returned errors only."""
    name = definition.name
    room = observation["current_room"]
    combat = observation["combat"]
    enemies = [e["id"] for e in room["enemies"] if e["health"] > 0]
    bag = observation["backpack"]
    capacity = observation["backpack_capacity"]
    hazard = room.get("hazard")
    visible_obstacle = hazard is not None and not hazard["resolved"]
    if name in {"attack", "defend", "firebolt", "fireball"} and not combat:
        return None
    if (
        name in {"move", "search", "pickup", "cross", "disarm", "rope", "unlock", "reveal"}
        and combat
    ):
        return None
    if name == "move" and (visible_obstacle or blocked_by_feedback):
        return None
    if name == "search" and (room["searched"] or enemies):
        return None
    if name == "retreat" and observation["previous"] is None:
        return None
    if name == "reveal" and not observation["concealed"]:
        return None
    if name == "pickup" and (len(bag) >= capacity or not room["loot_available"]):
        return None
    if name == "disarm" and not (
        visible_obstacle and hazard["kind"] == "trap" and any(i["kind"] == "lockpick" for i in bag)
    ):
        return None
    if name == "rope" and not (
        visible_obstacle and hazard["kind"] == "ledge" and any(i["kind"] == "rope" for i in bag)
    ):
        return None
    if (
        name in observation["spells"]
        and observation["character"]["mana"] < observation["spells"][name]["cost"]
    ):
        return None
    if name == "invisibility" and (
        combat or observation["invisibility_ready"] or observation["concealed"]
    ):
        return None
    options = {}
    if name in {"attack", "firebolt"}:
        options["target"] = enemies
    if name in {"move", "unlock"}:
        options["direction"] = [
            d for d, e in room["exits"].items() if e["locked"] == (name == "unlock")
        ]
    if name == "pickup":
        options["item"] = [i["id"] for i in room["loot"]]
    if name == "drop":
        items = bag + observation["hands"] + ([observation["body"]] if observation["body"] else [])
        options["item"] = [i["id"] for i in items]
    if name == "equip":
        options["item"] = [i["id"] for i in bag if i["kind"] in {"weapon", "armor", "shield"}]
    if name in {"drink", "identify"}:
        options["item"] = [
            i["id"] for i in bag if i["kind"] == "potion" and (name == "drink" or "effect" not in i)
        ]
        if name == "identify" and not any(i["kind"] == "scroll" for i in bag):
            return None
    if any(not values for values in options.values()):
        return None
    schema = copy.deepcopy(definition.parameters_json_schema)
    for field, values in options.items():
        schema["properties"][field]["enum"] = values
    return replace(definition, parameters_json_schema=schema)


def register_named_actions(agent, submit, prepare):
    @agent.tool(prepare=prepare, sequential=True)
    def move(ctx: RunContext, direction: Direction) -> dict:
        """Move through a current-room exit. Resolve room obstacles first.

        Exit difficulty is the unlocking check threshold, not destination danger.
        An unlocked exit requires no door-unlocking check.
        A full backpack and uncollected loot do not prevent movement.

        Args:
            direction: Exit direction from the current observation: north, south, east or west.
        """
        return submit(ctx, {"action": "move", "direction": direction})

    @agent.tool(prepare=prepare, sequential=True)
    def attack(ctx: RunContext, target: Identifier, weapon: str | None = None) -> dict:
        """Attack one living enemy in the current room. Enemies can retaliate.

        Args:
            target: Exact enemy ID from observe, not a display name or room name.
            weapon: Optional equipped weapon ID; omit to use the game's default weapon.
        """
        command = {"action": "attack", "target": target}
        if weapon is not None:
            command["weapon"] = weapon
        return submit(ctx, command)

    @agent.tool(prepare=prepare, sequential=True)
    def equip(ctx: RunContext, item: Identifier, slot: Literal[0, 1] = 0) -> dict:
        """Equip a backpack item; the game checks hand capacity and item compatibility.

        Args:
            item: Exact equipment ID from the backpack observation.
            slot: Hand slot 0 or 1; ignored for body armor. Defaults to 0.
        """
        return submit(ctx, {"action": "equip", "item": item, "slot": slot})

    @agent.tool(prepare=prepare, sequential=True)
    def unlock(
        ctx: RunContext, direction: Direction, method: Literal["key", "pick", "force"]
    ) -> dict:
        """Unlock a current-room exit. Does not move through it.

        Args:
            direction: Direction of a locked exit in the current observation.
            method: key consumes a key; pick consumes a lockpick; force risks damage.
        """
        return submit(ctx, {"action": "unlock", "direction": direction, "method": method})

    @agent.tool(prepare=prepare, sequential=True)
    def firebolt(ctx: RunContext, target: Identifier) -> dict:
        """Spend 3 mana to attack one living enemy. Enemies can retaliate.

        Args:
            target: Exact enemy ID from the current room observation.
        """
        return submit(ctx, {"action": "cast", "spell": "firebolt", "target": target})

    def add_simple(name, description, command):
        def execute(ctx: RunContext) -> dict:
            return submit(ctx, command.copy())

        agent.tool(name=name, description=description, prepare=prepare, sequential=True)(execute)

    def add_item(name, description):
        def execute(ctx: RunContext, item: Identifier) -> dict:
            return submit(ctx, {"action": name, "item": item})

        agent.tool(name=name, description=description, prepare=prepare, sequential=True)(execute)

    for name, description in SIMPLE.items():
        add_simple(name, description, {"action": name})
    for name, description in ITEMS.items():
        add_item(name, description)
    for name, description in SPELLS.items():
        add_simple(name, description, {"action": "cast", "spell": name})
