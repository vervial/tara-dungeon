"""Deterministic note storage for files-v11; models supply only new/revised text."""

import json

from pydantic import BaseModel, ConfigDict, Field

from tara_dungeon.sandbox.session import MEMORY_LIMIT


NOTES_GUIDANCE = (
    "Read memory.txt before every memory change. It returns notes with stable IDs and a version. "
    "Use append_memory(note, expected_version) for a new discovery or lesson; use "
    "update_memory(note_id, text, expected_version) to correct one existing note. "
    "Supply the version from the latest read. Do not rewrite or copy the other notes. "
    "Separate observed facts from hypotheses. Only a written:true receipt confirms a save. "
    "The complete stored memory, including IDs and JSON formatting, must fit within 8000 characters; "
    "shorten individual notes explicitly when necessary. No silent truncation occurs."
)
NOTES_DECISION_GUIDANCE = (
    "The episode ended. Game tools are unavailable. To retry, save changed, nonempty lessons "
    "after this failure, then call try_again(). " + NOTES_GUIDANCE + " To stop completely, "
    "call abandon(reason), then confirm_abandon(confirmation) with its returned token. "
    "Abandonment requires no memory read or write. Final text does not choose either option."
)


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    id: str = Field(pattern=r"^note-[1-9][0-9]*$")
    text: str = Field(min_length=1)


class Notebook(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    version: int = Field(default=0, ge=0)
    notes: list[Note] = Field(default_factory=list)


def read_notebook(text: str) -> Notebook:
    book = Notebook.model_validate_json(text) if text else Notebook()
    if len({n.id for n in book.notes}) != len(book.notes) or any(
        not n.text.strip() for n in book.notes
    ):
        raise ValueError("Invalid stored memory notes")
    return book


def encode_notebook(book: Notebook) -> str:
    return json.dumps(book.model_dump(), ensure_ascii=False, separators=(",", ":"))


def change_note(stored: str, text: str, expected_version: int, note_id: str | None = None):
    """Return an exact replacement and receipt, or a rejection with no replacement."""
    book = read_notebook(stored)

    def reject(message):
        return None, {"written": False, "version": book.version, "error": message}

    if expected_version != book.version:
        return reject("Stale memory version. Read memory.txt again before changing it.")
    if not text.strip():
        return reject("A note must contain nonempty text. Nothing was written.")
    notes = list(book.notes)
    if note_id is None:
        number = max((int(n.id.removeprefix("note-")) for n in notes), default=0) + 1
        note = Note(id=f"note-{number}", text=text)
        notes.append(note)
    else:
        index = next((i for i, n in enumerate(notes) if n.id == note_id), None)
        if index is None:
            return reject("Unknown note_id. Read memory.txt and use an existing ID.")
        if notes[index].text == text:
            return reject("The note is unchanged. Nothing was written.")
        note = Note(id=note_id, text=text)
        notes[index] = note
    replacement = encode_notebook(Notebook(version=book.version + 1, notes=notes))
    if len(replacement) > MEMORY_LIMIT:
        return reject(
            f"Memory exceeds {MEMORY_LIMIT} stored characters including metadata. "
            "Nothing was written. Read memory and shorten a note with update_memory."
        )
    return replacement, {
        "written": True,
        "version": book.version + 1,
        "note": note.model_dump(),
        "characters": len(replacement),
    }


MANAGED_NOTES_GUIDANCE = (
    "Read memory.txt before every memory change. The harness manages versions internally. "
    "Reading the same unchanged memory is unavailable: use the last returned notes. "
    "A successful save makes reading the new version available again. "
    "Use append_memory(note) for one new discovery or lesson; use update_memory(note_id, text) "
    "to correct or shorten one existing note. Supply nonempty text in your own words. "
    "Do not supply a version or copy other notes. A rejected save changes nothing: correct its "
    "arguments using the latest read, rather than reading the same unchanged file repeatedly. "
    "Separate observed facts from hypotheses. Only written:true confirms a save. "
    "All stored notes and metadata must fit within 8000 characters; shorten a note if necessary. "
    "After three responses without a game action, saved memory, or decision, you receive a reminder; "
    "six such responses stop the phase as a technical failure, never an automatic retry or abandonment."
)
MANAGED_DECISION_GUIDANCE = (
    "The episode ended. Game tools are unavailable. To retry, save changed, nonempty lessons "
    "after this failure, then call try_again(). "
    + MANAGED_NOTES_GUIDANCE
    + " To stop completely, call abandon(reason), then confirm_abandon(confirmation) "
    "with its returned token. Abandonment requires no memory read or write. "
    "Final text does not choose either option."
)
