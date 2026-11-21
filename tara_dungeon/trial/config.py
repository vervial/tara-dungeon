"""Pilot configuration: the frozen inputs of one pilot batch."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .model import ModelConfig
from .runner import TrialBudget, TrialSpec


class PilotConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["tara.pilot.v1"] = "tara.pilot.v1"
    model: ModelConfig
    budget: TrialBudget = TrialBudget()
    trials: list[TrialSpec]
    notes: str = ""


def load_config(path) -> PilotConfig:
    return PilotConfig.model_validate(json.loads(Path(path).read_bytes()))
