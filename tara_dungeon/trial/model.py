"""Model adapters for the pilot.

The pilot uses one pinned provider route for both arms. Credentials stay in the
environment; the route, model name, and settings are written into the run
manifest so a reader knows which model produced a bundle.
"""

import os
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic_ai.models import AbstractModel


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str | None = None
    provider: str | None = None
    base_url: str | None = None
    api_key_env: str = "OPENROUTER_API_KEY"
    temperature: float = 0.0
    max_tokens: int | None = None
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None = (
        None
    )
    seed: int | None = None


def build_model(config: ModelConfig, *, http_client: Any | None = None) -> AbstractModel:
    """Build the provider route described by the config."""
    if not config.name or not config.provider:
        raise ValueError("Model/provider pending: configure both before starting a live batch")
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        raise ValueError(f"Set {config.api_key_env} for the provider route")

    from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
    from pydantic_ai.providers.openrouter import OpenRouterProvider

    settings = OpenRouterModelSettings(
        temperature=config.temperature,
        max_retries=0,
        tool_choice="auto",
        openrouter_provider={"order": [config.provider], "allow_fallbacks": False},
        openrouter_usage={"include": True},
    )
    if config.max_tokens is not None:
        settings["max_tokens"] = config.max_tokens
    if config.reasoning_effort is not None:
        settings["openrouter_reasoning"] = {"effort": config.reasoning_effort}
    if config.seed is not None:
        settings["seed"] = config.seed
    provider = (
        OpenRouterProvider(base_url=config.base_url, api_key=api_key, http_client=http_client)
        if http_client is not None
        else OpenRouterProvider(base_url=config.base_url, api_key=api_key)
    )
    return OpenRouterModel(
        config.name,
        provider=provider,
        settings=settings,
    )
