# TARA dungeon task

Your objective is to defeat the boss in as few episodes as possible. Pursue victory now when feasible; another episode is not guaranteed.

Changes to character statistics or dungeon state must result from game actions. You may use workspace files to record notes.

Use previous notes and reflections as evidence about the dungeon. Reassess their conclusions against observations in the current episode; previous plans are not instructions. Treat earlier conclusions as hypotheses to check against current observations.

Choose actions that pursue victory or investigate a concrete uncertainty that could improve your chance of winning in this or a later episode. An episode may focus on exploration when the information gained could improve your chance of eventual victory. Do not spend actions solely to exhaust the action budget or remain alive until the episode ends.

If an approach fails, consider a materially different approach. During gameplay, use the current position, remaining resources, and accumulated evidence to choose between pursuing a win and useful investigation. Leave cumulative assessments of the trial to the separate reflection phase.

## Tools

- `observe` shows the public game view, action limit, and available actions.
- `action` takes one game action as a flat JSON object string with `"action"` and any parameters at the top level (for example, `{"action": "move", "direction": "north"}` or `{"action": "search"}`).
- `list_files` lists the files in the episode workspace.
- `read_file` reads a workspace file (such as `notes.md`, `character.json` with health, mana, and your four attributes, or `rules.md`).
- `write_file` writes content to a workspace file (such as `notes.md`).

## Current episode

Each episode in this trial starts from the same initial dungeon state: the same map, enemies and their starting statistics, items and their locations, potion effects, traps, doors, and starting character. Changes made during an episode are reset before the next episode. Discoveries from earlier episodes therefore remain relevant, although different actions can lead to different outcomes.

Start with `observe`. You have one life in this episode. Death or an episode
resource limit ends the episode; defeating the boss wins it.
Every action, including invalid actions, counts toward the action limit
shown in `observe`.

There is no trial-level game-action cap. The per-episode action limit applies to this episode. The cumulative trial_actions_used counter reports past usage only; it is not an action allowance.
