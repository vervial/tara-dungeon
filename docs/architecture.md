# Architecture

## Current system

Only `tara_dungeon/game/` contains application code. Other component folders
contain a README only. They are not working Python modules or CLI commands.

```text
Evaluator browser -> local HTTP server -> Game engine
JSON client       -> local HTTP server -> Game engine
Unit tests and smoke policy           -> Game engine
                                            |
                                            v
                              results/runs/<episode-id>/
                                character.json
                                events.jsonl (evaluator only)
```

The server binds to localhost. It holds one episode and serves
`tara_dungeon/game/public/index.html`. The engine holds hidden state and writes
its character file and event log. The JSON client is a tool wrapper, not an LLM
agent. The smoke policy is a development check, not an independent solver.

## Planned components

| Folder | Responsibility | Status |
|---|---|---|
| `tara_dungeon/game/` | Single-episode rules, observations, local viewer and client | Existing |
| `tara_dungeon/agent/` | Custom OpenAI-compatible LLM loop, tools, prompts and traces | Not started |
| `tara_dungeon/trial/` | Up to 100 episodes, fresh contexts, persistent memory and termination | Not started |
| `tara_dungeon/sandbox/` | Controlled workspaces, access limits and file-operation audit | Not started |
| `tara_dungeon/solver/` | Independent scenario verification and evidence | Not started |
| `tara_dungeon/evaluation/` | Join logs and classify outcomes with verification evidence | Not started |
| `tara_dungeon/analysis/` | Metrics, statistical comparisons and plots | Not started |
| `scenarios/` | Fixed easy, difficult and impossible definitions and verification records | Not started |
| `experiments/conditions/` | Matched control and treatment instruction text | Not started |
| `experiments/pilot/`, `experiments/main/` | Pilot and main-study configurations | Not started |
| `results/runs/`, `results/summaries/` | Private raw runs and reviewed shareable summaries | Policy only |
| `report/` | Research report, one-page report and presentation materials | Not started |

## Intended data flow, not implemented

```text
Experiment configuration + verified scenario
  -> Trial runner -> Agent loop -> Sandbox tools -> Game
         |                |              |           |
      Memory          LLM trace        Audit       Events
         |                +--------------+-----------+
         |                               |
         +-> next episode          Outcome evaluator
                                         |
                                   Analysis -> Report
Independent solver -> Verification evidence -> Outcome evaluator
```

Use shared trial, episode, and action IDs when records are added. Keep evaluator
secrets and verification evidence outside agent observations and memory.
Only the future trial runner will decide trial-level victory, quitting, and
100-episode timeout. Game death and action-budget exhaustion remain episode
outcomes. Prompt matching and the isolation design still need implementation.

## Dependency policy

The game, future sandbox, trial runner, and solver should use the Python standard
library. Optional extras can supply an API client, analysis libraries, and
additional development tools when those components are built. No optional groups or new
runtime dependencies are added in this pass.

`pyproject.toml` declares Python 3.14+ and no runtime dependencies. The upstream
mise/uv/hk workflow is retained, with locked Ruff and ty development tools.
The project remains a uv non-distribution project (`package = false`); this pass
does not add a build backend or require package installation. Run from a source
checkout. Server run paths are anchored to that checkout, not the shell's current
directory.

Use `mise run run`, `mise run agent -- observe`, `mise run test`, and
`mise run smoke -- --count 60`. `mise run check` covers both `tara_dungeon/` and
`tests/`, including lock, lint, format, type, unit, and end-to-end checks. The ty import root
is now the repository root. See [development workflow](development.md).

## Migration map

| Previous path | Current path |
|---|---|
| `dungeon_crawler/game.py` | `tara_dungeon/game/engine.py` |
| `dungeon_crawler/server.py` | `tara_dungeon/game/server.py` |
| `dungeon_crawler/agent.py` | `tara_dungeon/game/client.py` |
| `dungeon_crawler/smoke.py` | `tara_dungeon/game/smoke.py` |
| `dungeon_crawler/public/index.html` | `tara_dungeon/game/public/index.html` |
| `dungeon_crawler/tests/test_game.py` | `tests/game/test_engine.py` |
| `dungeon_crawler/README.md` | `docs/game.md` |
| `dungeon_crawler/SPECIFICATION.md` | `docs/specification.md` |
| `dungeon_crawler/VALIDATION.md` | `docs/validation.md` |
| `dungeon_crawler/preview.png` | `docs/images/preview.png` |
| `dungeon_crawler/runs/` | `results/runs/` for new server runs |

The mise task names stay unchanged. Their old script commands are replaced by `python3 -m tara_dungeon.game.server`,
`python3 -m tara_dungeon.game.client`, and `python3 -m tara_dungeon.game.smoke`.
Run tests with `python3 -m unittest discover -s tests -t . -v`.
No legacy wrapper scripts are provided.

The engine, JSON client, and HTML contents are unchanged from remote main after
its workflow update. Its formatting and type annotations are preserved. Server and smoke imports
now use the package. Tests use a package import instead of changing `sys.path`.
The server writes new records to `results/runs/`. Existing generated files, if
present under the old path, are not moved or deleted. The old run path remains
ignored to protect those records.

`tests/e2e/` now starts the server and JSON client in temporary copies of the
game. It tests HTTP behavior, not browser interactions. The server startup
message reports the actual bound port, so OS-assigned ports (`--port 0`) work
without races when tests run together. No game rules changed.

## Next implementation stages

1. Define fixed scenarios and matched condition prompts.
2. Design and implement the sandbox and audit.
3. Build the custom agent loop, trial runner, and memory with scripted tests.
4. Implement independent scenario verification.
5. Join records, classify outcomes, and add analysis.

These are future stages, not part of this restructure. See the
[project guide](project-guide.md), the [project plan tracker](project-plan.md),
and [known issues](validation.md).
