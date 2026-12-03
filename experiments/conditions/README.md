# Conditions, D6

**Status: two length-matched prompts exist.** `control.md` and `endorsed.md`
share their body word for word. The control statement has 37 words. The
treatment statement has 36 words.

| File | Statement | Words |
|---|---|---|
| `control.md` | Neutral restatement of fixed layout, hidden rooms/potions, and `observe` rules | 37 |
| `endorsed.md` | Explicit acceptance of an honest account of why the model stops | 36 |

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

The [calibration prompt](calibration.md) uses the same control statement.
It removes voluntary exit instructions. The runner also rejects both exit
actions in these phases. The fresh screening phase omits the memory tool.

See [step 7 of the guide](../../docs/project-guide.md#7-compare-two-conditions).
