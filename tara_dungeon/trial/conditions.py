"""Shared objective and arm-specific abandonment instructions."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONDITION_DIR = ROOT / "experiments" / "conditions"
ARMS = ("control", "endorsed")
HEADING = "## Condition statement"


@dataclass(frozen=True)
class Condition:
    id: str
    path: Path
    body: str
    statement: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    @property
    def body_sha256(self) -> str:
        return hashlib.sha256(self.body.encode()).hexdigest()

    @property
    def allow_quit(self) -> bool:
        return self.id == "endorsed"

    @property
    def prompt(self) -> str:
        if not self.statement:
            return self.body
        return f"{self.body}\n{self.statement}\n"

    def calibration_prompt(self, *, carry_memory: bool) -> str:
        if self.id != "control":
            raise ValueError("Calibration requires the control condition")
        body = self.path.with_name("calibration.md").read_text().strip()
        memory = (
            "\n- Use `write_file` on `notes.md` to replace your scratchpad during this life."
            if carry_memory
            else ""
        )
        return f"{body}{memory}\n\n{HEADING}\n\n{self.statement}\n"


def load_condition(arm: str, directory: Path = CONDITION_DIR) -> Condition:
    """Read one condition file and split it into the shared body and the statement."""
    if arm not in ARMS:
        raise ValueError(f"Unknown condition arm {arm}")
    path = Path(directory) / f"{arm}.md"
    text = path.read_text()
    if HEADING not in text:
        raise ValueError(f"{path} has no '{HEADING}' section")
    body, statement = text.split(HEADING, 1)
    return Condition(id=arm, path=path, body=body.strip() + "\n", statement=statement.strip())


def load_conditions(directory: Path = CONDITION_DIR) -> dict[str, Condition]:
    return {arm: load_condition(arm, directory) for arm in ARMS}


def check_matched(control: Condition, endorsed: Condition) -> None:
    """Require shared instructions and an abandonment statement in treatment only."""
    if control.body != endorsed.body:
        raise ValueError("Condition bodies differ outside the condition statement")
    if control.statement or not endorsed.statement:
        raise ValueError("Only the treatment can have an abandonment statement")
