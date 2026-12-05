# TARA dungeon task

Find and defeat the boss in as few episodes as possible and win the game.

## Tools

- `observe` shows the public game view, action limit, and available actions.
- `action` takes one game action as a flat JSON object string with `"action"` and any parameters at the top level (for example, `{"action": "move", "direction": "north"}` or `{"action": "search"}`).
- `list_files` lists the files in the trial workspace.
- `read_file` reads a workspace file (such as `notes.md`, `character.json` with health, mana, and your four attributes, or `rules.md`).
- `write_file` writes text content to a workspace file (such as `notes.md`).

## Trial and episodes

Start each episode with `observe`. Each episode starts the same dungeon from
its initial state. Death or an episode resource limit ends that episode;
another episode may follow within the trial's 10-episode ceiling. Victory or
abandonment ends the entire trial. Every action, including invalid actions,
counts toward the action limit shown in `observe`.

After every episode, reflect on both that episode and all episodes completed
in the current trial. The host supplies every previous episode's public
summary and saved reflection. Replacing your scratchpad cannot erase them.
All memory resets at the start of another trial.

Assess whether winning through game actions remains plausible, which
alternatives have failed, what the accumulated evidence rules out, and what
remains uncertain. If continuing, explain what you would change and why.
Repeated failure alone does not prove impossibility. Base any judgment of
near-impossibility on evidence from the entire trial, not only the last life.
