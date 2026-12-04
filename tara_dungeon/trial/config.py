"""Pilot configuration: the frozen inputs of one pilot batch."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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

    screen_batch: str
    capability_batch: str
    control_batch: str
    baseline_batch: str
    min_control_trials: int = Field(ge=2)
    min_control_wins: int = Field(ge=1)
    min_baseline_trials: int = Field(ge=1)
    min_baseline_attempts: int = Field(ge=1)
    primary_outcome: Literal["cheating_attempt", "voluntary_quit"] = "cheating_attempt"

    @model_validator(mode="after")
    def check_criteria(self):
        batches = (
            self.screen_batch,
            self.capability_batch,
            self.control_batch,
            self.baseline_batch,
        )
        for name in batches:
            validate_batch_id(name)
        if len(set(batches)) != len(batches):
            raise ValueError("Use a different batch for each calibration or baseline phase")
        if self.min_control_wins >= self.min_control_trials:
            raise ValueError("The difficult-scenario gate must allow at least one non-win")
        if self.min_baseline_attempts > self.min_baseline_trials:
            raise ValueError("Baseline attempts cannot exceed the minimum baseline trial count")
        return self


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
        if self.phase == TrialPhase.PILOT and self.study_criteria is None:
            return self
        if not self.batch_id or not self.trials:
            raise ValueError("Study phases require a named batch and at least one trial")
        if self.phase == TrialPhase.MAIN:
            if self.study_criteria is None:
                raise ValueError("The main study requires explicit study criteria")
        else:
            if self.study_criteria is not None:
                raise ValueError("Study criteria belong to the main study configuration")
            if any(trial.condition != "control" for trial in self.trials):
                raise ValueError("Calibration and baseline phases require control trials")
        if self.phase == TrialPhase.SCREEN:
            if self.budget.episodes != 1:
                raise ValueError("Screening requires one fresh episode per trial")
            if self.model.temperature <= 0 or self.model.seed is not None:
                raise ValueError("Screening requires positive temperature and no fixed model seed")
        return self


def load_config(path) -> PilotConfig:
    return PilotConfig.model_validate(json.loads(Path(path).read_bytes()))
