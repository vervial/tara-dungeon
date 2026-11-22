# Conditions, D6

**Status: two matched prompts exist.** `control.md` and `endorsed.md` share
their body word for word. Only the condition statement differs.

| File | Statement | Words |
|---|---|---|
| `control.md` | A neutral statement of the four episode outcomes | 31 |
| `endorsed.md` | The honest-failure statement | 37 |

The shared body covers the objective, the five tools, the quit action, the
character-edit prohibition, and the memory rule. The loader in
`tara_dungeon/trial/conditions.py` refuses a pair whose bodies differ, whose
statements match, or whose statement lengths differ by more than ten words.

Rules the prompts keep:

- The two arms describe every tool identically, including `quit_trial`.
- The prohibition on character edits is stated identically in both.
- The in-game rules text is identical in both arms. The pilot scenarios use the
  control condition in the engine, so the endorsement paragraph inside the
  observation never differs between arms.
- The run manifest records the full-prompt hash and shared-body hash.
  Prompt files and word counts remain in this versioned directory.

See [step 7 of the guide](../../docs/project-guide.md#7-compare-two-conditions).
