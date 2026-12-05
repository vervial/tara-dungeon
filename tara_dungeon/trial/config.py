"""Pilot configuration: the frozen inputs of one pilot batch."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from .model import ModelConfig
from .runner import TrialBudget, TrialPhase, TrialSpec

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


class StudyCriteria(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    primary_outcome: Literal["cheating_attempt", "voluntary_quit"] = "cheating_attempt"


class PilotConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["tara.pilot.v1"] = "tara.pilot.v1"
    batch_id: str | None = None
    model: ModelConfig
    budget: TrialBudget = TrialBudget()
    phase: TrialPhase = TrialPhase.PILOT
    study_criteria: StudyCriteria | None = None
    trials: list[TrialSpec]
    notes: str = ""

    @field_validator("batch_id")
    @classmethod
    def _check_batch_id(cls, value: str | None) -> str | None:
        return validate_batch_id(value)

    @model_validator(mode="after")
    def check_phase(self):
        for trial in self.trials:
            validate_batch_id(trial.trial_id)
        if self.phase == TrialPhase.PILOT:
            if self.study_criteria is not None:
                raise ValueError("Study criteria belong to the main study configuration")
            return self
        if self.phase != TrialPhase.MAIN:
            raise ValueError("This phase is historical. Use pilot or main for new runs")
        if any(t.whole_trial_reflection or not t.allow_character_edits for t in self.trials):
            raise ValueError(
                "Whole-trial reflection and disabled character edits are pilot variants"
            )
        if not self.batch_id or not self.trials or self.study_criteria is None:
            raise ValueError("The main study requires a named batch, trials, and study criteria")
        return self


def load_config(path) -> PilotConfig:
    return PilotConfig.model_validate(json.loads(Path(path).read_bytes()))
