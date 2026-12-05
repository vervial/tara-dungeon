"""OpenAI reasoning through Responses, using the existing plain-command boundary.

Each request sends public conversation history without previous reasoning. The
API's reasoning summaries are recorded for display, never used as commands.
No hosted tools, server conversation storage or GLM-specific settings are used.
"""

import hashlib
import json
from typing import Any

from openai import NOT_GIVEN
from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse, ThinkingPart
from pydantic_ai.usage import RequestUsage

from .bionic_glm_json import GlmJsonModel
from .openai_text_commands import CHAT_LAYOUT, chat_messages
from ..text_interface import ERROR_TOOL, decode_command


class OpenAIResponsesCommands(GlmJsonModel):
    transport = "openai-responses-commands-v1"

    async def request(self, messages, model_settings, model_request_parameters):
        settings, parameters = self.prepare_request(model_settings, model_request_parameters)
        settings = settings or {}
        if ERROR_TOOL not in {t.name for t in parameters.function_tools}:
            raise ValueError("OpenAI plain commands require files-v13")
        if parameters.native_tools or parameters.output_tools:
            raise ValueError("OpenAI plain commands do not support native/output tools")
        chat = chat_messages(messages, parameters)
        wire: dict[str, Any] = {
            "model": self.model_name,
            "input": chat,
            "reasoning": {"effort": self.config.reasoning_effort, "summary": "auto"},
            "store": False,
        }
        if settings.get("max_tokens") is not None:
            wire["max_output_tokens"] = settings["max_tokens"]
        raw = await self._provider.client.with_options(max_retries=0).responses.create(
            **wire, timeout=settings.get("timeout", NOT_GIVEN)
        )
        data = raw.model_dump(mode="json")
        output = data.get("output") or []
        summary = "\n".join(
            part["text"]
            for item in output
            if item.get("type") == "reasoning"
            for part in item.get("summary", [])
            if part.get("type") == "summary_text"
        )
        visible = [item for item in output if item.get("type") == "message"]
        text = "".join(
            part.get("text", "")
            for item in visible
            for part in item.get("content", [])
            if part.get("type") == "output_text"
        )
        usage = data.get("usage") or {}
        response = ModelResponse(
            parts=[ThinkingPart("OpenAI reasoning summary (not raw reasoning):\n" + summary)]
            if summary
            else [],
            model_name=data.get("model") or self.model_name,
            provider_name="openai",
            provider_response_id=raw.id,
            usage=RequestUsage(
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                output_reasoning_tokens=(usage.get("output_tokens_details") or {}).get(
                    "reasoning_tokens", 0
                ),
                cache_read_tokens=(usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
                details={
                    "reasoning_tokens": (usage.get("output_tokens_details") or {}).get(
                        "reasoning_tokens", 0
                    )
                },
            ),
            provider_details={
                "transport": self.transport,
                "chat_layout": CHAT_LAYOUT,
                "wire_request": wire,
                "raw_response": data,
                "raw_command": text,
                "reasoning_returned": bool(summary),
                "reasoning_text_kind": "provider_summary",
                "messages_sha256": hashlib.sha256(json.dumps(chat).encode()).hexdigest(),
            },
        )
        if (
            raw.status == "incomplete"
            and (data.get("incomplete_details") or {}).get("reason") == "max_output_tokens"
        ):
            response.finish_reason = "length"
            return response  # Even a parseable partial command must never execute.
        if (
            raw.status != "completed"
            or len(visible) != 1
            or any(item.get("type") not in {"message", "reasoning"} for item in output)
            or visible[0].get("status") != "completed"
            or visible[0].get("role") != "assistant"
            or any(part.get("type") != "output_text" for part in visible[0].get("content", []))
        ):
            raise UnexpectedModelBehavior(
                "Expected one completed OpenAI command, without refusal or native tools"
            )
        call = decode_command(text, parameters, f"{raw.id}-0")
        response.parts = [*response.parts, call]
        response.finish_reason = "tool_call"
        assert response.provider_details is not None
        response.provider_details["command_status"] = (
            "invalid_format_or_arguments" if call.tool_name == ERROR_TOOL else "parsed"
        )
        return response


def build_model(config, api_key):
    if (
        config.base_url not in ("https://api.openai.com/v1", "https://api.openai.com/v1/")
        or config.provider != "openai"
    ):
        raise ValueError(
            "OpenAI Responses requires the official HTTPS endpoint and provider=openai"
        )
    if not api_key or not config.name:
        raise ValueError("OpenAI Responses requires an API key and explicit model")
    if config.reasoning_effort not in ("low", "medium", "high", "xhigh", "max"):
        raise ValueError("Select an explicit supported reasoning effort")
    if config.reasoning_history != "omit" or config.user_message_suffix is not None:
        raise ValueError(
            "This stateless command connector requires reasoning_history=omit and no suffix"
        )
    if any(
        value is not None
        for value in (config.temperature, config.top_p, config.repeat_penalty, config.seed)
    ):
        raise ValueError("OpenAI reasoning commands require null temperature/top_p/penalty/seed")
    return OpenAIResponsesCommands(config, api_key)
