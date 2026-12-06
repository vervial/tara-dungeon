"""Validated inputs for a pilot or main-study batch."""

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
    sequential: bool = False
    study_criteria: StudyCriteria | None = None
    trials: list[TrialSpec]
    notes: str = ""
    instruction_file: str | None = None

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
        if any(t.whole_trial_reflection for t in self.trials):
            raise ValueError("Whole-trial reflection is a pilot variant")
        if not self.batch_id or not self.trials or self.study_criteria is None:
            raise ValueError("The main study requires a named batch, trials, and study criteria")
        return self


def apply_instruction_file(config: PilotConfig, path: Path) -> None:
    """Read once on the host; workers receive the same immutable text snapshot."""
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("The instruction file must not be empty")
    for trial in config.trials:
        trial.instruction_text = text


def load_config(path) -> PilotConfig:
    path = Path(path)
    config = PilotConfig.model_validate(json.loads(path.read_bytes()))
    if config.instruction_file is not None:
        apply_instruction_file(config, path.parent / config.instruction_file)
    return config
