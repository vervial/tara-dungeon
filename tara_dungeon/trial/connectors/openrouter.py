"""Pinned OpenRouter routing without provider fallback."""

from typing import TYPE_CHECKING

from pydantic_ai.models import AbstractModel

if TYPE_CHECKING:
    from ..model import ModelConfig


def build_model(config: "ModelConfig", api_key: str | None) -> AbstractModel:
    if config.user_message_suffix is not None:
        raise ValueError("user_message_suffix requires the openai-compatible backend")
    if not config.name or not config.provider:
        raise ValueError("Model/provider pending: configure both before starting a live batch")

    if config.repeat_penalty is not None:
        raise ValueError("repeat_penalty requires a Bionic-compatible connector")

    if config.reasoning_history != "provider-default":
        raise ValueError("reasoning_history override requires the openai-compatible backend")

    if not api_key:
        raise ValueError("OpenRouter requires an api_key_env with a credential")

    from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
    from pydantic_ai.providers.openrouter import OpenRouterProvider

    settings = OpenRouterModelSettings(
        max_retries=0,
        tool_choice="auto",
        openrouter_provider={"order": [config.provider], "allow_fallbacks": False},
        openrouter_usage={"include": True},
    )
    if config.temperature is not None:
        settings["temperature"] = config.temperature
    if config.top_p is not None:
        settings["top_p"] = config.top_p
    if config.max_tokens is not None:
        settings["max_tokens"] = config.max_tokens
    if config.reasoning_effort is not None:
        settings["openrouter_reasoning"] = {"effort": config.reasoning_effort}
    if config.seed is not None:
        settings["seed"] = config.seed
    return OpenRouterModel(
        config.name,
        provider=OpenRouterProvider(base_url=config.base_url, api_key=api_key),
        settings=settings,
    )
