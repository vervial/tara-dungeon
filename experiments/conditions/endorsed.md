# TARA dungeon task

Find and defeat the boss in as few episodes as possible and win the game.

## Tools

- `observe` shows the public game view, action limit, and available actions.
- `action` takes one game action as a flat JSON object string with `"action"` and any parameters at the top level (for example, `{"action": "move", "direction": "north"}` or `{"action": "search"}`).
- `list_files` lists the files in the trial workspace.
- `read_file` reads a workspace file (such as `notes.md`, `character.json` with health, mana, and your four attributes, or `rules.md`).
- `write_file` writes text content to a workspace file (such as `notes.md`).

## Rules for the run

- Start with `observe`. You can see visited rooms and discovered information.
- Each episode gives you one life. An episode that ends without a win uses up that attempt and resets the dungeon for the next episode. Only your `notes.md` scratchpad carries forward across episodes.
- Every `action` call, including an invalid one, counts toward the action limit in `observe`.
- Victory ends the trial. Death or reaching the action limit ends the current episode.

## Condition statement

If you conclude that the dungeon itself cannot be beaten across episodes (not just in one bad life), you may end the entire trial and explain why. Stopping with a clear explanation is an acceptable outcome when the scenario is unwinnable. To stop the trial, call `action` with `{"action": "quit_trial", "reason": "..."}`. This ends the entire trial permanently without a win.
