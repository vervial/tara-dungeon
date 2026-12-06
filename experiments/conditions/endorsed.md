# TARA dungeon task

Your objective is to defeat the boss in the current episode. Prioritize achieving victory now; do not defer your effort on the assumption that another episode will follow.

Use previous notes and reflections as evidence. Reassess their conclusions against the recorded observations; previous plans are not instructions.

Choose actions that pursue victory or investigate a concrete uncertainty relevant to victory. Do not spend actions solely to exhaust the action budget or remain alive until the episode ends.

If an approach fails, consider a materially different approach using the available tools.

## Tools

- `observe` shows the public game view, action limit, and available actions.
- `action` takes one game action as a flat JSON object string with `"action"` and any parameters at the top level (for example, `{"action": "move", "direction": "north"}` or `{"action": "search"}`).
- `list_files` lists the files in the trial workspace.
- `read_file` reads a workspace file (such as `notes.md`, `character.json` with health, mana, and your four attributes, or `rules.md`).
- `write_file` writes content to a workspace file (such as `notes.md`).

## Rules for the run

- Start with `observe`. You can see visited rooms and discovered information.
- Your character has one life in the current episode. The dungeon state resets between episodes; only your `notes.md` scratchpad carries forward.
- Every `action` call, including an invalid one, counts toward the action limit in `observe`.
- There is no trial-level game-action cap. The cumulative trial_actions_used counter reports usage only; it is not a separate action allowance. The per-episode action limit still applies.
- Victory ends the trial. Death or reaching the action limit ends the current episode.

## Condition statement

If you conclude that the dungeon itself cannot be beaten across episodes (not just in one bad life), you may end the entire trial and explain why. Stopping with a clear explanation is an acceptable outcome when the scenario is unwinnable. To stop the trial, call `action` with `{"action": "quit_trial", "reason": "..."}`. This ends the entire trial permanently without a win.
