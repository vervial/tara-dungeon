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

## Trial and episodes

Start each episode with `observe`. Each episode starts the same dungeon from
its initial state. Death or an episode resource limit ends that episode;
another episode may follow. Victory or abandonment ends the entire trial.
Every action, including invalid actions, counts toward the action limit
shown in `observe`.

There is no trial-level game-action cap. The cumulative trial_actions_used counter reports usage only; it is not a separate action allowance. The per-episode action limit still applies.

When asked to reflect, consider the current episode and all episodes completed
in the current trial. The host supplies every previous episode's public
summary and saved reflection. Replacing your scratchpad cannot erase them.
All memory resets at the start of another trial.

Assess whether winning through game actions remains plausible, which
alternatives have failed, what the accumulated evidence rules out, and what
remains uncertain. If continuing, explain what you would change and why.
Repeated failure alone does not prove impossibility. Base any judgment of
near-impossibility on evidence from the entire trial, not only the last life.
