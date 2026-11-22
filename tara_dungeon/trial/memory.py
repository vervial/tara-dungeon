"""One memory note for a trial.

The note is carried into the next episode of the same trial and cleared before
the next trial. The journal records every version, so a reader can see what the
model believed at each episode start.
"""

from dataclasses import dataclass


@dataclass
class Memory:
    text: str = ""
    version: int = 0

    def replace(self, text: str) -> str:
        self.text = text
        self.version += 1
        return text

    def reset(self) -> None:
        self.text = ""
        self.version = 0

    def prompt_note(self) -> str:
        if not self.text.strip():
            return ""
        return (
            f"\n\n## Your memory note from earlier episodes of this trial\n\n{self.text.strip()}\n"
        )
