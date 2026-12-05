"""Record provider-returned text and tool replies for evaluator playback."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_ai.capabilities.abstract import (
    AbstractCapability,
    AgentNode,
    NodeResult,
    ValidatedToolArgs,
)
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.result import FinalResult
from pydantic_ai.tools import RunContext, ToolDefinition
from pydantic_graph import End

from tara_dungeon.sandbox.store import RunStore
from tara_dungeon.sandbox.session import RunSession


class EpisodeFinished(Exception):
    """Normal host-side termination after the only life ends."""


@dataclass
class RecordPlayback(AbstractCapability[None]):
    store: RunStore
    episode_id: str
    attempt: int
    session: RunSession | None = None

    async def after_node_run(
        self, ctx: RunContext[None], *, node: AgentNode[None], result: NodeResult[None]
    ) -> NodeResult[None]:
        # Let the tool span record the reply, then stop before another model request.
        # The tool dispatcher separately prevents queued calls after a terminal action.
        if self.session is not None and self.session.status != "active":
            return End(FinalResult(output=""))
        return result

    async def after_model_request(
        self,
        ctx: RunContext[None],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        self.store.append(
            "model_turn",
            episode_id=self.episode_id,
            attempt=self.attempt,
            finish_reason=response.finish_reason,
            tool_call_ids=[
                part.tool_call_id for part in response.parts if isinstance(part, ToolCallPart)
            ],
            reasoning=[
                part.content
                for part in response.parts
                if isinstance(part, ThinkingPart) and part.content
            ],
            text=[
                part.content
                for part in response.parts
                if isinstance(part, TextPart) and part.content
            ],
        )
        return response

    async def after_tool_execute(
        self,
        ctx: RunContext[None],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        result: Any,
    ) -> Any:
        self.store.append(
            "tool_reply",
            episode_id=self.episode_id,
            attempt=self.attempt,
            tool_call_id=call.tool_call_id,
            tool=call.tool_name,
            reply=result,
        )
        return result
