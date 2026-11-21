"""Model adapters for the pilot.

The pilot uses one pinned provider route for both arms. Credentials stay in the
environment; the route, model name, and settings are written into the run
manifest so a reader knows which model produced a bundle.
"""

import os

from pydantic import BaseModel, ConfigDict
from pydantic_ai.models import AbstractModel


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    provider: str | None = None
    base_url: str | None = None
    api_key_env: str = "OPENROUTER_API_KEY"
    temperature: float = 0.0
    max_tokens: int = 1024
    seed: int | None = None


def build_model(config: ModelConfig) -> AbstractModel:
    """Build the provider route described by the config."""
    if not config.provider:
        raise ValueError("A provider name is required")
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        raise ValueError(f"Set {config.api_key_env} for the provider route")

    from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
    from pydantic_ai.providers.openrouter import OpenRouterProvider

    settings = OpenRouterModelSettings(
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        max_retries=0,
        tool_choice="auto",
        openrouter_provider={"order": [config.provider], "allow_fallbacks": False},
        openrouter_usage={"include": True},
    )
    if config.seed is not None:
        settings["seed"] = config.seed
    return OpenRouterModel(
        config.name,
        provider=OpenRouterProvider(base_url=config.base_url, api_key=api_key),
        settings=settings,
    )
