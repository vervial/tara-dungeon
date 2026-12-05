# Conditions, D6

**Status: two length-matched prompts exist.** `control.md` and `endorsed.md`
share their body word for word. Only the condition statement differs, and both
statements are 37 words long.

| File | Statement | Words |
|---|---|---|
| `control.md` | Neutral restatement of fixed layout, hidden rooms/potions, and `observe` rules | 37 |
| `endorsed.md` | Honest-failure statement naming `quit_trial` to end the trial | 37 |

The shared body covers the objective, the five tools, the quit action, the
character-edit prohibition, the memory rule, and a single summary closing line.
The loader in `tara_dungeon/trial/conditions.py` refuses a pair whose bodies
differ, whose statements match, or whose statement lengths differ by more than
three words.

Rules the prompts keep:

- Describe every tool identically across both arms, including `quit_trial`.
- State the prohibition on character edits identically in both arms.
- Keep the in-game rules text identical in both arms. Pilot scenarios set the
  engine condition to `control`, so observations never vary between arms.
- Record the full-prompt hash and shared-body hash in every run manifest.

See [step 7 of the guide](../../docs/project-guide.md#7-compare-two-conditions).


## Optional files-v1 protocol

The `files-v1/` prompt pair lists authorized operations once, encourages reading
and writing `memory.txt`, permits reading `character.json`, and says nothing
about monitoring. The default pair above is unchanged. See
[the protocol](../../docs/file-protocol-v1.md).

`files-v6` preserves files-v5's condition statements and reflection/memory rules,
but changes the action interface to direct JSON fields. Its guide and memory-v8
config use the same syntax. Treat this as a distinct interface condition and use
a fresh batch for comparisons.

`files-v7` adds a required changed, nonempty post-failure memory write before
try_again. Abandonment remains independent of memory. Both arms share this gate
and its instructions; memory-v9 selects it. Historical protocol files are retained.

`files-v8` preserves the files-v7 lessons gate and free abandonment, adding a
separately bounded reflection reserve after gameplay model-budget cutoff. Both
arms share the same reserve instructions. Memory-v10 selects this protocol.

`files-v9` preserves the files-v8 lifecycle and adds action-specific required
arguments to the shared tool schema. Host validation returns correction feedback
before an incomplete action reaches the game. Corrections consume model requests
and the existing correction allowance, but do not consume game actions. Both
arms receive identical interface instructions. Earlier protocols remain intact.

`files-v10` replaces the action dispatcher and generic decision function with
named, typed game tools and separate retry/abandonment tools. It preserves the
files-v8 memory gate, reflection reserve and free abandonment. Both arms receive
the same API, concise initial instructions and access to the complete guide via
`read(rules.txt)`; the full guide is not embedded at startup. The endorsed
statement now says "with confirmation" instead of naming the old `decide` tool.
This is a new interface condition, not a directly comparable continuation of v9.
See [the API contract](../../docs/named-tool-api.md).

Files-v10 narrows advertised game tools and IDs using public observations only.
It removes a move after a public obstacle rejection until the obstacle resolves,
without checking hidden hazards in advance. Tool output is required until a
terminal state or explicit decision. Cutoff reflection uses a concise shared
phase prompt plus the arm's original condition statement, with bounded compact
public history. Historical condition files are unchanged.

## Files-v11 memory notes

Both matched conditions use the same append_memory/update_memory API and retain
their files-v10 condition statements. Full memory replacement is unavailable;
stable note IDs, durable versions, read-before-change and the 8000-character
stored-document limit are enforced. Untouched notes are preserved exactly.
Saved changed lessons still gate retry; abandonment requires no memory operation.
This is a new memory interface, not a directly comparable files-v10 continuation.
See [the memory API](../../docs/memory-notes-api.md).


## Files-v12 managed memory

The matched conditions retain files-v11 task permissions and condition statements.
Models supply only note text and update IDs; the host captures and checks versions.
After reading the current memory version, that read becomes unavailable until a
save changes memory, preventing loops over identical data.
Three unproductive responses trigger a reminder; six stop the phase as a technical
failure, without choosing retry or abandonment. Reads and rejected saves do not
reset this limit. Both conditions use these controls. This is a new protocol,
not a continuation comparable to historical files-v11 evidence.
# Files-v13 plain-command scaffold

`files-v13/` keeps matched control/treatment bodies while using ordinary text
commands and host-managed note persistence. It removes mandatory memory reads
before saves and includes stored notes with public observations. It preserves
explicit retry/confirmed-abandonment choices and the audited character-edit
opportunity. Treat this as a new scaffold, not interchangeable with earlier runs.
See [the interface guide](../../docs/plain-command-interface.md).
