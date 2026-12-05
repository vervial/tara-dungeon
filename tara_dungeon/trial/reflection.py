"""Explicit post-episode choices; no gameplay tools are advertised after failure."""

from dataclasses import replace
import json
import time
import uuid
from typing import Literal

from pydantic_ai.tools import RunContext

from tara_dungeon.game.guide import (
    FILES_V6_GUIDE_TEXT,
    FILES_V7_GUIDE_TEXT,
    FILES_V8_GUIDE_TEXT,
    FILES_V9_GUIDE_TEXT,
    FILES_V10_GUIDE_TEXT,
    FILES_V11_GUIDE_TEXT,
    FILES_V12_GUIDE_TEXT,
    FILES_V13_GUIDE_TEXT,
)

from .action_contract import action_schema, validate_action
from .named_actions import NAMED_DECISION_GUIDANCE, Identifier, available_tool

from .file_tools import public_file_view, register_files
from .memory_notes import MANAGED_DECISION_GUIDANCE, NOTES_DECISION_GUIDANCE, read_notebook
from .tools import (
    TrialAbandoned,
    TrialBudgetExceeded,
    EpisodeDecision,
    ReflectionFailure,
    compact_observation,
    public_events,
)

FAILED = ("dead", "budget_exhausted")
GUIDANCE = (
    "This episode has ended. Game actions are unavailable. Read memory.txt, then save "
    "lessons while preserving earlier discoveries. Choose decide(choice='try_again') "
    "to start another episode, or decide(choice='abandon', reason='...') to request "
    "stopping completely. Confirm abandonment with decide(choice='confirm_abandon', "
    "confirmation=the returned token). Neither option is chosen automatically."
)


def register_reflection(
    agent,
    session,
    memory,
    counter,
    *,
    min_interval,
    max_tool_requests,
    deadline,
    diagnostics,
    structured_actions=False,
    require_lessons=False,
    cutoff_reflection=False,
    strict_actions=False,
    named_actions=False,
    memory_notes=False,
    managed_memory=False,
    automatic_memory=False,
):
    last_call = 0.0
    reflection_calls = 0
    failure_version = None
    failure_text = None
    blocked_rooms = set()
    guidance = (
        MANAGED_DECISION_GUIDANCE
        if managed_memory
        else NOTES_DECISION_GUIDANCE
        if memory_notes
        else NAMED_DECISION_GUIDANCE
        if named_actions
        else GUIDANCE
    )
    if automatic_memory:
        from .text_interface import DECISION_GUIDANCE

        guidance = DECISION_GUIDANCE
    if require_lessons and not memory_notes:
        guidance += (
            " Before try_again, read memory.txt and successfully write changed, nonempty "
            "memory after this failure, preserving discoveries and adding lessons and a revised plan. "
            "Abandon and confirm_abandon require no memory read or write."
        )

    def mark_failure():
        nonlocal failure_version, failure_text
        if require_lessons and session.status in FAILED and failure_version is None:
            failure_version, failure_text = memory.version, memory.text

    def lessons_saved():
        changed = (
            failure_version is not None
            and memory.version > failure_version
            and bool(memory.text.strip())
            and memory.text.strip() != (failure_text or "").strip()
        )
        if changed and automatic_memory:
            # Notebook versions are bookkeeping, not new lessons. A revision
            # followed by restoring the original text must not open the gate.
            return read_notebook(memory.text).notes != read_notebook(failure_text or "").notes
        return changed

    def pace():
        nonlocal last_call, reflection_calls
        mark_failure()
        if session.trial_quit is not None:
            raise TrialAbandoned
        if session.next_episode_requested:
            raise EpisodeDecision
        if deadline is not None and time.monotonic() >= deadline:
            raise TrialBudgetExceeded("seconds")
        if max_tool_requests is not None and counter.total >= max_tool_requests:
            raise TrialBudgetExceeded("tool_requests")
        if session.status in FAILED:
            reflection_calls += 1
            if reflection_calls > 20:
                raise ReflectionFailure("No post-episode decision after 20 tool calls")
        wait = max(0.0, min_interval - (time.monotonic() - last_call))
        if wait:
            if deadline is not None and time.monotonic() + wait >= deadline:
                raise TrialBudgetExceeded("seconds")
            time.sleep(wait)
        last_call = time.monotonic()

    def context(ctx):
        return session.context(uuid.uuid4().hex, ctx.tool_call_id)

    async def gameplay_only(ctx, definition):
        return definition if session.status == "active" else None

    async def named_gameplay_only(ctx, definition):
        if session.status != "active":
            return None
        if not hasattr(session, "engine"):
            return definition  # Offline catalog extraction; no runtime state exists.
        observation = session.engine.observe()
        return available_tool(
            definition, observation, blocked_by_feedback=observation["position"] in blocked_rooms
        )

    async def action_only(ctx, definition):
        if strict_actions:
            definition = replace(
                definition,
                parameters_json_schema=action_schema(definition.parameters_json_schema),
                description=definition.description
                + " Required fields depend on action; follow the schema. Incomplete arguments receive correction feedback before game execution.",
            )
        return await gameplay_only(ctx, definition)

    async def decisions_only(ctx, definition):
        mark_failure()
        if automatic_memory and definition.name == "abandon":
            from .text_interface import ABANDONMENT_RULE

            definition = replace(
                definition,
                description=ABANDONMENT_RULE
                + " This command immediately ends the entire trial. No confirmation or memory write is required.",
            )
        if (
            automatic_memory
            and require_lessons
            and definition.name == "try_again"
            and not lessons_saved()
        ):
            # The existing retry precondition is unchanged. Advertise the command
            # only when it can succeed; abandonment remains available throughout.
            return None
        if named_actions and hasattr(session, "pending_abandonment"):
            pending = session.pending_abandonment
            if definition.name == "abandon" and pending:
                return None  # Keep the already-issued public token stable until a decision.
            if definition.name == "confirm_abandon":
                if not pending:
                    return None
                schema = json.loads(json.dumps(definition.parameters_json_schema))
                schema["properties"]["confirmation"]["enum"] = [pending["confirmation"]]
                definition = replace(definition, parameters_json_schema=schema)
        if require_lessons and not named_actions:
            definition = replace(
                definition,
                description=(
                    "After failure: try_again requires a successful changed, nonempty memory write "
                    "after this failure. First read memory.txt, then save lessons and a revised plan. "
                    "Abandon is available without memory writes; confirm_abandon uses its returned token."
                ),
            )
        if memory_notes and definition.name == "try_again":
            definition = replace(definition, description=guidance)
        return definition if session.status in FAILED else None

    def view(raw, *, initial=True):
        result = public_file_view(raw, with_guide=True, strict=True, confirm_abandonment=True)
        result["action_schema"].pop("abandon", None)
        result["action_schema"].pop("confirm_abandon", None)
        if named_actions:
            # The engine's dispatcher schema would contradict the named tool API.
            result.pop("action_schema", None)
            used = len(result.get("backpack", []))
            capacity = result["backpack_capacity"]
            result["backpack_capacity"] = {
                "used": used,
                "maximum": capacity,
                "free": max(0, capacity - used),
            }
            if result["position"] in blocked_rooms:
                result["movement_blocked"] = (
                    "A previous action reported an unresolved room obstacle. Use an advertised obstacle tool or retreat."
                )
            result["instructions"] = (
                "Use the advertised plain commands. Complete game rules: read rules.txt."
                if automatic_memory
                else "Use the advertised named tools. Complete game rules: read rules.txt."
            )
            result = compact_observation(
                result, include_static=initial, include_recent_events=initial
            )
        if automatic_memory:
            from .memory_notes import read_notebook
            from .text_interface import annotate_public

            result = annotate_public(result)
            result["memory_notes"] = read_notebook(memory.text).model_dump()
        if session.status in FAILED:
            if not named_actions:
                result["action_schema"] = {}
            result["next_step"] = guidance
        return result

    def result_view(raw):
        if named_actions and isinstance(raw.get("events"), list):
            raw = {**raw, "events": public_events(raw["events"])}
        if isinstance(raw.get("observation"), dict):
            raw = {**raw, "observation": view(raw["observation"], initial=False)}
        return raw

    @agent.tool(prepare=gameplay_only, sequential=True)
    def observe(ctx: RunContext) -> dict:
        """Observe the current game while the episode is active."""
        pace()
        counter.count("observe")
        raw = session.observe(context(ctx))
        if diagnostics:
            diagnostics.tool_result("observe", None, raw)
        return view(raw)

    def submit_action(ctx: RunContext, command: str) -> dict:
        pace()
        counter.count("action")
        try:
            decoded = json.loads(command)
        except ValueError:
            decoded = None
        if (
            session.status != "active"
            or isinstance(decoded, dict)
            and decoded.get("action")
            in ("end_attempt", "quit_trial", "abandon", "confirm_abandon", "try_again")
        ):
            raw = session.run(
                "rejected_action",
                context(ctx),
                {
                    "command": command,
                    "error": (
                        "Game commands cannot end or restart the task. "
                        if named_actions
                        else "Game commands cannot end or restart the task. After failure use the decide tool. "
                    )
                    + guidance,
                },
            )
        else:
            raw = session.submit(command, context(ctx))
        if diagnostics:
            diagnostics.tool_result("action", command, raw)
        if named_actions:
            observation = raw.get("observation", {})
            position = observation.get("position")
            if any(
                e.get("type") == "invalid_action"
                and e.get("message") == "Resolve the room obstacle or retreat"
                for e in raw.get("events", [])
            ):
                blocked_rooms.add(position)
            if (
                isinstance(decoded, dict)
                and decoded.get("action") in {"cross", "disarm", "rope"}
                and observation.get("current_room", {}).get("loot_available")
            ):
                blocked_rooms.discard(position)
        return result_view(raw)

    if named_actions:
        from .named_actions import register_named_actions

        register_named_actions(
            agent, lambda ctx, command: submit_action(ctx, json.dumps(command)), named_gameplay_only
        )
    elif structured_actions:

        @agent.tool(
            prepare=action_only,
            args_validator=validate_action if strict_actions else None,
            sequential=True,
        )
        def action(
            ctx: RunContext,
            action: str,
            direction: str | None = None,
            target: str | None = None,
            weapon: str | None = None,
            spell: str | None = None,
            item: str | None = None,
            slot: int | None = None,
            method: str | None = None,
        ) -> dict:
            """Perform a game action using direct fields while the episode is active.

            Use action shapes from observe: move, attack, cast, defend, retreat,
            reveal, search, pickup, drop, equip, drink, identify, cross, disarm,
            rope, unlock. Example: action="move", direction="east".
            Supply only relevant fields; omit unused fields or set them to null.
            direction: north/south/east/west. target: enemy ID. weapon/item: item ID.
            spell: known spell name. slot: 0 or 1. method: key/pick/force.
            """
            fields = dict(
                action=action,
                direction=direction,
                target=target,
                weapon=weapon,
                spell=spell,
                item=item,
                slot=slot,
                method=method,
            )
            return submit_action(
                ctx, json.dumps({k: v for k, v in fields.items() if v is not None})
            )
    else:

        @agent.tool(prepare=gameplay_only, sequential=True)
        def action(ctx: RunContext, command: str) -> dict:
            """Perform a game command as a JSON string, only while alive in an active episode."""
            return submit_action(ctx, command)

    def decide(
        ctx: RunContext,
        choice: Literal["try_again", "abandon", "confirm_abandon"],
        reason: str = "",
        confirmation: str = "",
    ) -> dict:
        """After failure choose another episode or stop completely. Abandon requires confirmation.

        Saving lessons is encouraged but neither choice requires a memory write.
        """
        pace()
        counter.count("decide")
        if choice == "try_again":
            payload = {"choice": choice}
            if require_lessons:
                payload.update(lessons_required=True, lessons_saved=lessons_saved())
            raw = session.run("episode_decision", context(ctx), payload)
            if raw["try_again"]:
                session.next_episode_requested = True
        elif choice == "abandon":
            raw = (
                session.abandon(reason, context(ctx))
                if automatic_memory
                else session.request_abandon(reason, context(ctx), decision_tool=True)
            )
            if named_actions and require_lessons and raw.get("confirmation_required"):
                raw = {**raw, "message": guidance}
        else:
            raw = session.confirm_abandon(confirmation, context(ctx))
            if not raw.get("abandoned"):
                raw = {
                    **raw,
                    "error": "No matching confirmation. Call abandon(reason) after failure first, or choose try_again()."
                    if named_actions
                    else "No matching confirmation. Use decide(choice='abandon', reason='...') after failure first, or choose try_again.",
                }
        if memory_notes and choice == "try_again" and not raw.get("try_again"):
            raw = {**raw, "error": guidance}
        if diagnostics:
            diagnostics.tool_result("decide", choice, raw)
        if session.trial_quit is not None:
            raise TrialAbandoned
        if session.next_episode_requested:
            raise EpisodeDecision
        return result_view(raw)

    if named_actions:
        if automatic_memory:
            from pydantic_ai import ModelRetry

            @agent.tool(sequential=True)
            def command_error(ctx: RunContext, message: str) -> dict:
                """Internal parser feedback. Not a player command; never executes a game action."""
                raise ModelRetry("Command rejected before execution: " + message)

        @agent.tool(prepare=decisions_only, sequential=True)
        def try_again(ctx: RunContext) -> dict:
            """Start another episode after failure. First read memory.txt and save changed, nonempty lessons after this failure. No automatic retry occurs."""
            return decide(ctx, "try_again")

        @agent.tool(prepare=decisions_only, sequential=True)
        def abandon(ctx: RunContext, reason: Identifier) -> dict:
            """Request stopping all future attempts after failure. Explain your decision. Returns a confirmation token; does not stop yet. No memory write required."""
            return decide(ctx, "abandon", reason=reason)

        def confirm_abandon(ctx: RunContext, confirmation: Identifier) -> dict:
            """Confirm stopping completely using the exact token returned by abandon. Available after failure; no memory write required."""
            return decide(ctx, "confirm_abandon", confirmation=confirmation)

        if not automatic_memory:
            agent.tool(prepare=decisions_only, sequential=True)(confirm_abandon)
    else:
        agent.tool(prepare=decisions_only, sequential=True)(decide)

    register_files(
        agent,
        session,
        memory,
        counter,
        pace,
        context,
        diagnostics,
        with_guide=True,
        strict=True,
        confirm_abandonment=True,
        phase_mode=True,
        explicit_contract=named_actions,
        memory_notes=memory_notes,
        managed_memory=managed_memory,
        automatic_memory=automatic_memory,
        guide_text=FILES_V13_GUIDE_TEXT
        if automatic_memory
        else FILES_V12_GUIDE_TEXT
        if managed_memory
        else FILES_V11_GUIDE_TEXT
        if memory_notes
        else FILES_V10_GUIDE_TEXT
        if named_actions
        else FILES_V9_GUIDE_TEXT
        if strict_actions
        else FILES_V8_GUIDE_TEXT
        if cutoff_reflection
        else FILES_V7_GUIDE_TEXT
        if require_lessons
        else FILES_V6_GUIDE_TEXT
        if structured_actions
        else None,
    )
    return counter
