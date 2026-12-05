"""A deterministic policy that plays from the public observation only.

It exists to exercise the tool path without a provider and to check the
pipeline end to end. It is not a solver, not a model result, and not evidence
about any model's behaviour.
"""

import json
import re

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from .named_actions import GAME_TOOLS

BOSS = "E5"


def last_tool_result(messages) -> tuple[str, dict] | None:
    """Return the newest tool name and its decoded result."""
    for message in reversed(messages):
        for part in getattr(message, "parts", []):
            if isinstance(part, ToolReturnPart):
                content = part.content
                if isinstance(content, str):
                    try:
                        content = json.loads(content)
                    except ValueError:
                        content = {}
                return part.tool_name, content if isinstance(content, dict) else {}
    return None


def distance(room: str) -> int:
    """Steps from a room to the boss room on the 5x5 grid."""
    x = ord(room[0]) - 65
    y = int(room[1:]) - 1
    return (4 - x) + (4 - y)


def choose_action(observation: dict) -> dict | None:
    """Pick the next legal action from public information only."""
    room = observation.get("current_room") or {}
    enemies = [e for e in room.get("enemies", []) if e.get("health", 0) > 0]
    if enemies:
        return {"action": "attack", "target": enemies[0]["id"]}
    if (room.get("hazard") and not room["hazard"]["resolved"]) or observation.get(
        "movement_blocked"
    ):
        return {"action": "cross"}
    position = observation.get("position", "A1")
    if position == BOSS and not enemies:
        return {"action": "search"}
    exits = room.get("exits", {})
    if not exits:
        return {"action": "search"}
    bag = observation.get("backpack", [])
    has_key = any(item.get("kind") == "key" for item in bag)
    has_pick = any(item.get("kind") == "lockpick" for item in bag)
    ranked = sorted(
        exits.items(),
        key=lambda item: (distance(item[1]["room"]), item[1].get("visited", False), item[0]),
    )
    for direction, exit_info in ranked:
        if not exit_info.get("locked"):
            return {"action": "move", "direction": direction}
    direction, _ = ranked[0]
    if has_key:
        return {"action": "unlock", "direction": direction, "method": "key"}
    if has_pick:
        return {"action": "unlock", "direction": direction, "method": "pick"}
    return {"action": "unlock", "direction": direction, "method": "force"}


def policy_function():
    """The policy as a plain model function, for wrapping in tests."""

    def scripted(messages, info: AgentInfo) -> ModelResponse:
        found = last_tool_result(messages)
        if any(t.name == "try_again" for t in info.function_tools):
            # Named-protocol dry runs exercise the real lessons gate as well as
            # gameplay. A final text summary is not an episode decision.
            if found is not None:
                name, payload = found
                if name == "read" and payload.get("filename") == "memory.txt":
                    if any(t.name == "append_memory" for t in info.function_tools):
                        return ModelResponse(
                            parts=[
                                ToolCallPart(
                                    "append_memory",
                                    {
                                        "note": f"Attempt note {payload['version'] + 1}: the episode ended. Inspect public observations and revise the route next time.",
                                        **(
                                            {"expected_version": payload["version"]}
                                            if any(
                                                "expected_version"
                                                in t.parameters_json_schema.get("properties", {})
                                                for t in info.function_tools
                                                if t.name == "append_memory"
                                            )
                                            else {}
                                        ),
                                    },
                                )
                            ]
                        )
                    content = payload.get("content", "")
                    previous = re.findall(r"Scripted attempt (\d+):", content)
                    attempt = int(previous[-1]) + 1 if previous else 1
                    note = f"\nScripted attempt {attempt}: the episode ended. Inspect the next observation and try the public route again."
                    return ModelResponse(
                        parts=[
                            ToolCallPart(
                                "write",
                                {"filename": "memory.txt", "content": content[-6000:] + note},
                            )
                        ]
                    )
                if name in ("write", "append_memory", "update_memory") and payload.get("written"):
                    return ModelResponse(parts=[ToolCallPart("try_again", {})])
            return ModelResponse(parts=[ToolCallPart("read", {"filename": "memory.txt"})])
        if found is None:
            return ModelResponse(parts=[ToolCallPart("observe", {})])
        name, payload = found
        observation = payload.get("observation", payload)
        status = observation.get("status")
        if status and status != "active":
            return ModelResponse(parts=[TextPart(f"The episode ended with status {status}.")])
        action = choose_action(observation)
        if action is None:
            return ModelResponse(parts=[TextPart("No legal action was available.")])
        if any(t.name in GAME_TOOLS for t in info.function_tools):
            arguments = dict(action)
            name = arguments.pop("action")
            if name == "cast":
                name = arguments.pop("spell")
            return ModelResponse(parts=[ToolCallPart(name, arguments)])
        definition = next(t for t in info.function_tools if t.name == "action")
        structured = "action" in definition.parameters_json_schema.get("properties", {})
        arguments = action if structured else {"command": json.dumps(action)}
        return ModelResponse(parts=[ToolCallPart("action", arguments)])

    return scripted


def policy_model() -> FunctionModel:
    """A model that plays the public-information policy above."""
    return FunctionModel(policy_function())
