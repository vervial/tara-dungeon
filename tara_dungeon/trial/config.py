"""Pilot configuration: the frozen inputs of one pilot batch."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .model import ModelConfig
from .runner import TrialBudget, TrialSpec

BATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_batch_id(value: str | None) -> str | None:
    if value is None:
        return None
    if not BATCH_ID_RE.fullmatch(value):
        raise ValueError(
            "batch_id must start with an alphanumeric character and use only "
            "letters, digits, '.', '_', or '-' (max 64 characters)"
        )
    return value


class PilotConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["tara.pilot.v1"] = "tara.pilot.v1"
    protocol: Literal[
        "legacy",
        "files-v1",
        "files-v2",
        "files-v3",
        "files-v4",
        "files-v5",
        "files-v6",
        "files-v7",
        "files-v8",
        "files-v9",
        "files-v10",
        "files-v11",
        "files-v12",
        "files-v13",
    ] = "legacy"
    batch_id: str | None = None
    model: ModelConfig
    budget: TrialBudget = TrialBudget()
    trials: list[TrialSpec]
    prompt_suffix: str = ""
    disclose_episode_limit: bool = True
    notes: str = ""

    @field_validator("batch_id")
    @classmethod
    def _check_batch_id(cls, value: str | None) -> str | None:
        return validate_batch_id(value)


def load_config(path) -> PilotConfig:
    return PilotConfig.model_validate(json.loads(Path(path).read_bytes()))
