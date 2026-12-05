"""Model adapters for the pilot.

The pilot uses one pinned provider route for both arms. Credentials stay in the
environment; the route, model name, and settings are written into the run
manifest so a reader knows which model produced a bundle.
"""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.models import AbstractModel

from .connectors import load_connector


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str | None = None
    backend: str = Field(default="openrouter", pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
    provider: str | None = None
    base_url: str | None = None
    api_key_env: str | None = "OPENROUTER_API_KEY"
    temperature: float | None = 0.0
    top_p: float | None = Field(default=None, gt=0, le=1, exclude_if=lambda value: value is None)
    repeat_penalty: float | None = Field(default=None, gt=0, exclude_if=lambda value: value is None)
    max_tokens: int | None = None
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None = (
        None
    )
    seed: int | None = None
    reasoning_history: Literal["provider-default", "omit", "preserve"] = "provider-default"
    user_message_suffix: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda value: value is None
    )


def build_model(config: ModelConfig) -> AbstractModel:
    """Build the provider route described by the config."""
    if not config.name or not config.provider:
        raise ValueError("Model/provider pending: configure both before starting a live batch")
    api_key = os.environ.get(config.api_key_env) if config.api_key_env else None
    if config.api_key_env and not api_key:
        raise ValueError(f"Set {config.api_key_env} for the provider route")

    return load_connector(config.backend)(config, api_key)
