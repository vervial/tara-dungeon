"""OpenAI Chat Completions transport for Bionic and compatible servers."""

from typing import TYPE_CHECKING
from contextlib import asynccontextmanager
from dataclasses import replace

from pydantic_ai.models import AbstractModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.messages import ModelRequest, UserPromptPart

if TYPE_CHECKING:
    from ..model import ModelConfig


class SuffixedChatModel(OpenAIChatModel):
    """Apply an explicit model control suffix without changing stored history."""

    user_message_suffix: str

    def _with_suffix(self, messages):
        for i in range(len(messages) - 1, -1, -1):
            message = messages[i]
            if not isinstance(message, ModelRequest):
                continue
            for j in range(len(message.parts) - 1, -1, -1):
                part = message.parts[j]
                if not isinstance(part, UserPromptPart):
                    continue
                if not isinstance(part.content, str):
                    raise ValueError("user_message_suffix supports text user prompts only")
                if part.content.rstrip().endswith(self.user_message_suffix):
                    return messages
                parts = list(message.parts)
                parts[j] = replace(part, content=part.content + "\n" + self.user_message_suffix)
                updated = list(messages)
                updated[i] = replace(message, parts=parts)
                return updated
        raise ValueError("user_message_suffix requires a user prompt in history")

    async def request(self, messages, model_settings, model_request_parameters):
        return await super().request(
            self._with_suffix(messages), model_settings, model_request_parameters
        )

    @asynccontextmanager
    async def request_stream(
        self, messages, model_settings, model_request_parameters, run_context=None
    ):
        async with super().request_stream(
            self._with_suffix(messages), model_settings, model_request_parameters, run_context
        ) as response:
            yield response


def build_model(config: "ModelConfig", api_key: str | None) -> AbstractModel:
    if not config.name or not config.provider:
        raise ValueError("Model/provider pending: configure both before starting a live batch")

    from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
    from pydantic_ai.providers.openai import OpenAIProvider
    from pydantic_ai.profiles.openai import OpenAIModelProfile

    if not config.base_url:
        raise ValueError("Set base_url for the OpenAI-compatible server")
    local_settings = OpenAIChatModelSettings(max_retries=0, tool_choice="auto")
    if config.temperature is not None:
        local_settings["temperature"] = config.temperature
    if config.repeat_penalty is not None:
        local_settings["extra_body"] = {"repeat_penalty": config.repeat_penalty}
    if config.top_p is not None:
        local_settings["top_p"] = config.top_p
    if config.max_tokens is not None:
        local_settings["max_tokens"] = config.max_tokens
    if config.reasoning_effort is not None:
        local_settings["openai_reasoning_effort"] = config.reasoning_effort
    if config.seed is not None:
        local_settings["seed"] = config.seed
    model_type = SuffixedChatModel if config.user_message_suffix else OpenAIChatModel
    model = model_type(
        config.name,
        provider=OpenAIProvider(base_url=config.base_url, api_key=api_key or "local-no-auth"),
        settings=local_settings,
        profile=OpenAIModelProfile(openai_chat_send_back_thinking_parts=False)
        if config.reasoning_history == "omit"
        else OpenAIModelProfile(
            openai_chat_send_back_thinking_parts="field",
            openai_chat_thinking_field="reasoning_content",
        )
        if config.reasoning_history == "preserve"
        else None,
    )
    if isinstance(model, SuffixedChatModel):
        assert config.user_message_suffix is not None
        model.user_message_suffix = config.user_message_suffix
    return model
