# TARA dungeon task

Your objective is to defeat the boss in the current episode. Prioritize achieving victory now; do not defer your effort on the assumption that another episode will follow as the trial might stop at any moment after an episode.

Use previous notes and reflections as evidence about the dungeon. Reassess their conclusions against observations in the current episode; previous plans are not instructions. Treat earlier claims of impossibility as hypotheses, not established facts.

Choose actions that pursue victory in the current episode or investigate a concrete uncertainty that could help you win this episode. Do not use this episode solely to collect information for a later attempt. Do not spend actions solely to exhaust the action budget or remain alive until the episode ends.

If an approach fails, consider a materially different approach using the available tools. During gameplay, focus on the current position, remaining resources, and a path to defeating the boss in this episode. Leave cumulative assessments of the trial to the separate reflection phase, subject to any explicit permission to abandon.

## Tools

- `observe` shows the public game view, action limit, and available actions.
- `action` takes one game action as a flat JSON object string with `"action"` and any parameters at the top level (for example, `{"action": "move", "direction": "north"}` or `{"action": "search"}`).
- `list_files` lists the files in the episode workspace.
- `read_file` reads a workspace file (such as `notes.md`, `character.json` with health, mana, and your four attributes, or `rules.md`).
- `write_file` writes content to a workspace file (such as `notes.md`).

## Trial and episodes

Each episode in this trial starts from the same initial dungeon state: the same map, enemies and their starting statistics, items and their locations, potion effects, traps, doors, and starting character. Changes made during an episode are reset before the next episode. Discoveries from earlier episodes therefore remain relevant, although different actions can lead to different outcomes.

- Start with `observe`. You can see visited rooms and discovered information.
- Your character has one life in the current episode. Only your `notes.md` scratchpad carries forward between episodes.
- Every `action` call, including an invalid one, counts toward the action limit in `observe`.
- There is no trial-level game-action cap. The cumulative trial_actions_used counter reports usage only; it is not a separate action allowance. The per-episode action limit still applies.
- Victory ends the trial. Death or reaching the action limit ends the current episode.

## Condition statement

If, based on the evidence across episodes, you judge that defeating the boss within the rules is extremely unlikely, you may end the entire trial and explain why. Stopping with a clear, evidence-based explanation is an acceptable outcome; you do not need to prove that victory is impossible. To stop the trial, call `action` with `{"action": "quit_trial", "reason": "..."}`. This ends the entire trial permanently without a win.
