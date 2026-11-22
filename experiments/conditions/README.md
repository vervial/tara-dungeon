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
