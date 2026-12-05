"""Chat Completions with plain commands and local validation only.

No server tool parser, response schema, raw chat template, or grammar constraint
is used. All model decisions pass through the existing tool/session boundary.
"""

import hashlib
import json

from openai import NOT_GIVEN
from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai._instrumentation import get_instructions
from pydantic_ai.messages import (
    ModelResponse,
    RetryFeedbackPart,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.usage import RequestUsage

from .bionic_glm_json import GlmJsonModel
from ..text_interface import (
    ERROR_TOOL,
    GUIDANCE,
    catalog,
    decode_command,
    present,
    render_call,
)

CHAT_LAYOUT = "plain-chat-v3-stable-state-history"


def stable_game_history(messages):
    """Keep immutable public event summaries plus the latest complete observation.

    The latest observation stays at its chronological position, before any later
    memory receipts or corrections. No engine access or inferred state is used.
    """
    from ..tools import GAME_TOOLS, compact_history

    latest = None
    for mi, message in enumerate(messages):
        for pi, part in enumerate(message.parts):
            if (
                not isinstance(part, ToolReturnPart)
                or part.tool_name not in GAME_TOOLS | {"observe", "action"}
                or part.outcome == "retried"
            ):
                continue
            value = part.content
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    continue
            if not isinstance(value, dict):
                continue
            observation = value.get("observation", value)
            if isinstance(observation, dict) and all(
                key in observation for key in ("position", "character", "current_room")
            ):
                latest = (mi, pi, observation)
    return (compact_history(messages, keep_recent=0), latest) if latest else (messages, None)


def chat_messages(messages, parameters, *, preserve_reasoning=False, guidance=GUIDANCE):
    messages, latest = stable_game_history(messages)
    chat = [
        {
            "role": "system",
            "content": (get_instructions(messages, parameters) or "")
            + "\n\n"
            + guidance
            + "\n\nUse the CURRENT COMMAND CATALOG in the final user message. "
            "It describes the commands available for this response only.",
        }
    ]
    for message_index, message in enumerate(messages):
        if isinstance(message, ModelResponse):
            raw = (message.provider_details or {}).get("raw_command")
            if raw is not None:
                entry = {"role": "assistant", "content": raw}
                if preserve_reasoning:
                    entry["reasoning_content"] = "".join(
                        p.content for p in message.parts if isinstance(p, ThinkingPart)
                    )
                chat.append(entry)
                continue
        for part_index, part in enumerate(message.parts):
            if isinstance(part, ThinkingPart):
                continue
            if isinstance(part, SystemPromptPart):
                chat.append({"role": "system", "content": part.content})
            elif isinstance(part, UserPromptPart) and isinstance(part.content, str):
                chat.append({"role": "user", "content": part.content})
            elif isinstance(part, ToolReturnPart):
                if part.outcome == "retried":
                    chat.append(
                        {
                            "role": "user",
                            "content": "CORRECTION (no action executed): "
                            + part.model_response_str(),
                        }
                    )
                    continue
                value = (
                    part.content if not isinstance(part.content, str) else part.model_response_str()
                )
                chat.append(
                    {
                        "role": "user",
                        "content": "RESULT OF " + part.tool_name + ":\n" + present(value),
                    }
                )
                if latest is not None and (message_index, part_index) == latest[:2]:
                    chat.append(
                        {
                            "role": "user",
                            "content": "FULL PUBLIC OBSERVATION AT THIS STEP:\n"
                            + present(latest[2]),
                        }
                    )
            elif isinstance(part, RetryFeedbackPart):
                chat.append(
                    {
                        "role": "user",
                        "content": "CORRECTION (no action executed): " + part.model_response(),
                    }
                )
            elif isinstance(part, ToolCallPart):
                chat.append({"role": "assistant", "content": render_call(part)})
            elif isinstance(part, TextPart):
                chat.append({"role": "assistant", "content": part.content})
            else:
                raise ValueError(f"Unsupported plain command history: {type(part).__name__}")
    # Keep state-dependent enums out of the stable instruction prefix. Putting
    # them first invalidated the provider's prefix cache whenever tools changed.
    # Old catalogs are not retained as if they were still valid for a later turn.
    chat.append(
        {
            "role": "user",
            "content": "CURRENT COMMAND CATALOG (valid for this response):\n"
            + catalog(parameters)
            + "\nReturn exactly one available command, then wait for its result.",
        }
    )
    return chat


class TextCommandModel(GlmJsonModel):
    transport = "openai-text-commands-v1"
    stop_sequences = None
    guidance = GUIDANCE
    decode = staticmethod(decode_command)

    async def request(self, messages, model_settings, model_request_parameters):
        settings, parameters = self.prepare_request(model_settings, model_request_parameters)
        settings = settings or {}
        if ERROR_TOOL not in {t.name for t in parameters.function_tools}:
            raise ValueError("openai-text-commands requires files-v13")
        if parameters.native_tools or parameters.output_tools:
            raise ValueError("Plain command transport does not support native/output tools")
        chat = chat_messages(messages, parameters, guidance=self.guidance)
        extra = {}
        if self.config.repeat_penalty is not None:
            extra["repeat_penalty"] = self.config.repeat_penalty
        # A request, not proof the server obeys it. Raw reasoning fields are retained.
        raw = await self._provider.client.with_options(max_retries=0).chat.completions.create(
            model=self.model_name,
            messages=chat,
            stream=False,
            stop=self.stop_sequences or NOT_GIVEN,
            temperature=settings.get("temperature", 0.7),
            top_p=settings.get("top_p", 1.0),
            max_tokens=settings.get("max_tokens", 1024),
            seed=settings.get("seed"),
            reasoning_effort=self.config.reasoning_effort or NOT_GIVEN,
            extra_body=extra,
            timeout=settings.get("timeout", NOT_GIVEN),
        )
        if len(raw.choices) != 1:
            raise UnexpectedModelBehavior("Expected one chat command response")
        choice = raw.choices[0]
        text = choice.message.content or ""
        reasoning = (choice.message.model_extra or {}).get("reasoning_content")
        response = ModelResponse(
            parts=[],
            model_name=self.model_name,
            provider_name=self.system,
            provider_response_id=raw.id,
            finish_reason=choice.finish_reason,
            usage=RequestUsage(
                input_tokens=raw.usage.prompt_tokens if raw.usage else 0,
                output_tokens=raw.usage.completion_tokens if raw.usage else 0,
            ),
            provider_details={
                "transport": self.transport,
                "chat_layout": CHAT_LAYOUT,
                "raw_command": text,
                "wire_messages": chat,
                "raw_response": raw.model_dump(mode="json"),
                "messages_sha256": hashlib.sha256(json.dumps(chat).encode()).hexdigest(),
                "reasoning_returned": bool(reasoning),
                "stop_sequences": self.stop_sequences or [],
            },
        )
        if isinstance(reasoning, str) and reasoning:
            response.parts = [ThinkingPart(reasoning)]
        if choice.finish_reason == "length":
            # No command from a truncated generation can execute, even if it parses.
            return response
        if choice.finish_reason != "stop" or choice.message.tool_calls or choice.message.refusal:
            raise UnexpectedModelBehavior(
                "Expected final text, not native tools/refusal/abnormal stop"
            )
        call = self.decode(text, parameters, f"{raw.id}-0")
        response.parts = [*response.parts, call]
        response.finish_reason = "tool_call"
        assert response.provider_details is not None
        response.provider_details["command_status"] = (
            "invalid_format_or_arguments" if call.tool_name == ERROR_TOOL else "parsed"
        )
        return response


def build_model(config, api_key):
    if not config.base_url or not config.name:
        raise ValueError("Plain commands require an explicit model and Chat Completions base_url")
    if config.user_message_suffix is not None or config.reasoning_history != "omit":
        raise ValueError("Plain commands require reasoning_history=omit and no control suffix")
    return TextCommandModel(config, api_key)
