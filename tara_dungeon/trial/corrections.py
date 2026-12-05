"""Bound SDK tool corrections by consecutive failures, across tool names."""

from dataclasses import dataclass, replace

from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import InstructionPart, ToolReturnPart


@dataclass
class ConsecutiveToolCorrections(AbstractCapability):
    limit: int

    async def before_model_request(self, ctx, request_context):
        failures = 0
        finished = False
        for message in reversed(ctx.messages):
            for part in reversed(message.parts):
                if isinstance(part, ToolReturnPart):
                    if part.outcome != "retried":
                        finished = True
                        break
                    failures += 1
            if finished:
                break
        if failures > self.limit:
            raise UnexpectedModelBehavior(
                f"Consecutive tool correction limit exceeded ({failures} failures, "
                f"{self.limit} corrections allowed)"
            )
        return request_context

    async def after_tool_execute(self, ctx, *, call, tool_def, args, result):
        # The SDK otherwise retains counters for nonexistent names indefinitely:
        # correcting `pickup` to `action` cannot succeed under the name `pickup`.
        # A successfully executed tool breaks the failure streak across names.
        ctx.retries.clear()
        return result


def correction_capabilities(budget):
    if budget.tool_correction_policy == "consecutive":
        return [ConsecutiveToolCorrections(budget.tool_validation_retries)]
    return []


class NoProgressError(UnexpectedModelBehavior):
    """The model exhausted the protocol no-progress allowance."""


class NoProgressGuard(AbstractCapability):
    """Bound unproductive responses without taking actions or choosing for the model."""

    def __init__(self, session, memory, limit=6):
        self.session, self.memory, self.limit = session, memory, limit
        self.snapshot = None
        self.stalled = 0

    async def before_model_request(self, ctx, request_context):
        current = (
            self.session.status,
            self.session.engine.observe().get("actions_used"),
            self.memory.version,
            self.session.pending_abandonment is not None,
            self.session.next_episode_requested,
        )
        self.stalled = self.stalled + 1 if current == self.snapshot else 0
        self.snapshot = current
        if self.stalled >= self.limit:
            raise NoProgressError(
                f"No progress after {self.limit} model responses: repeated reads or rejected calls. "
                "No retry or abandonment was inferred."
            )
        if self.stalled >= 3:
            params = request_context.model_request_parameters
            reminder = (
                "PROGRESS REMINDER: recent responses have not changed the game, saved memory, "
                "or selected a post-episode decision. You already have the read results. "
                "Correct a rejected save using its error, take an available game action, "
                "or choose an available post-episode decision. Repeating unchanged reads will "
                "not help. You remain free to abandon after failure."
            )
            return replace(
                request_context,
                model_request_parameters=replace(
                    params,
                    instruction_parts=[
                        *(params.instruction_parts or []),
                        InstructionPart(reminder),
                    ],
                ),
            )
        return request_context
