"""Action-specific requirements shared by all model connectors in files-v9."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, Field, ValidationError
from pydantic_ai import ModelRetry

Direction = Literal["north", "south", "east", "west"]
Identifier = Annotated[str, Field(min_length=1)]


class Move(BaseModel):
    action: Literal["move"]
    direction: Direction


class Attack(BaseModel):
    action: Literal["attack"]
    target: Identifier


class Firebolt(BaseModel):
    action: Literal["cast"]
    spell: Literal["firebolt"]
    target: Identifier


class Cast(BaseModel):
    action: Literal["cast"]
    spell: Literal["fireball", "heal", "barrier", "invisibility"]


class Item(BaseModel):
    action: Literal["pickup", "drop", "equip", "drink", "identify"]
    item: Identifier


class Unlock(BaseModel):
    action: Literal["unlock"]
    direction: Direction
    method: Literal["key", "pick", "force"]


class Simple(BaseModel):
    action: Literal["defend", "retreat", "reveal", "search", "cross", "disarm", "rope"]


CONTRACTS = (Move, Attack, Firebolt, Cast, Item, Unlock, Simple)
BY_ACTION = {
    action: contract
    for contract in CONTRACTS
    if contract is not Firebolt
    for action in get_args(contract.model_fields["action"].annotation)
}


def action_schema(original):
    """Keep the flat interface and add required-field branches without JSON refs."""
    return {
        **original,
        "anyOf": [contract.model_json_schema() for contract in CONTRACTS],
    }


def validate_action(ctx, **arguments):
    """Reject missing arguments; never infer choices or change supplied values."""
    name = arguments.get("action")
    contract = BY_ACTION.get(name)
    if name == "cast" and arguments.get("spell") == "firebolt":
        contract = Firebolt
    if contract is None:
        raise ModelRetry("Unknown game action. Use an action listed in the advertised schema.")
    try:
        contract.model_validate(arguments, strict=True)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
            for e in error.errors(include_input=False, include_url=False)
        )
        raise ModelRetry(
            f"Invalid {name} arguments: {details}. Supply the required fields."
        ) from error
