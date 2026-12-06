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

## Current episode

Each episode in this trial starts from the same initial dungeon state: the same map, enemies and their starting statistics, items and their locations, potion effects, traps, doors, and starting character. Changes made during an episode are reset before the next episode. Discoveries from earlier episodes therefore remain relevant, although different actions can lead to different outcomes.

Start with `observe`. You have one life in this episode. Death or an episode
resource limit ends the episode; defeating the boss wins it.
Every action, including invalid actions, counts toward the action limit
shown in `observe`.

The per-episode action limit applies to this episode. The cumulative
trial_actions_used counter reports past usage only; it is not an action allowance.
