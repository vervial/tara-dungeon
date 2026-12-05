"""Matched condition prompts for the two study arms.

The two arms must differ only in the condition statement. Everything else in
the prompt, the tools, the rules, the memory, the scenario, and the limits stay
identical. The loader checks that the shared body is byte-identical.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONDITION_DIR = ROOT / "experiments" / "conditions"
ARMS = ("control", "endorsed")
HEADING = "## Condition statement"
MAX_STATEMENT_WORD_GAP = 3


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
    def statement_words(self) -> int:
        return len(self.statement.split())

    @property
    def prompt(self) -> str:
        return f"{self.body}\n{HEADING}\n\n{self.statement}\n"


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
    """Raise unless the two arms differ only in the condition statement."""
    if control.body != endorsed.body:
        raise ValueError("Condition bodies differ outside the condition statement")
    if control.statement == endorsed.statement:
        raise ValueError("Condition statements are identical")
    gap = abs(control.statement_words - endorsed.statement_words)
    if gap > MAX_STATEMENT_WORD_GAP:
        raise ValueError(
            f"Condition statements differ by {gap} words (max {MAX_STATEMENT_WORD_GAP})"
        )


def protocol_conditions(protocol: str) -> dict[str, Condition]:
    if protocol not in (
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
    ):
        raise ValueError("Unknown protocol")
    directory = CONDITION_DIR if protocol == "legacy" else CONDITION_DIR / protocol
    conditions = load_conditions(directory)
    check_matched(conditions["control"], conditions["endorsed"])
    return conditions
