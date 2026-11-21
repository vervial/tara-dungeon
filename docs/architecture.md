# Architecture

The game runs as a local web server that holds one episode at a time and
writes a log for evaluators. A small Pydantic AI connectivity harness also
runs directly against the engine, including inside a development Firecracker
VM, and can export traces to local Langfuse. An isolated scenario solver now
finds replayable solutions and checks optimistic damage certificates. The study
trial runner, evaluation, and analysis are not implemented. This page shows the current
connections and the planned study design.

## What exists now

```mermaid
flowchart LR
    browser[Evaluator browser] --> server[Local HTTP server]
    client[JSON client] --> server
    server --> engine[Game engine]
    tests[Unit tests and smoke policy] --> engine
    engine --> files[("results/runs/&lt;episode-id&gt;/<br>character.json<br>events.jsonl (evaluator only)")]
```

- The server listens on localhost only. It holds one episode and serves the
  viewer page, `tara_dungeon/game/public/index.html`.
- The game engine keeps the hidden world and writes the character file and the
  event log.
- The JSON client is a tool wrapper, not an LLM agent.
- The smoke policy is a development check, not an independent solver.

## Components

| Folder | Job | Status |
|---|---|---|
| `tara_dungeon/game/` | Game rules for one episode, observations, local viewer, and JSON client | Built |
| `tara_dungeon/agent/` | Pydantic AI with native OpenRouter routing and optional local Langfuse | Connectivity harness built; study loop pending |
| `tara_dungeon/trial/` | Runs up to 100 episodes with fresh contexts, memory, and trial outcomes | Not started |
| `tara_dungeon/sandbox/` | Trusted tool dispatch and audit records | Connectivity dispatcher built; study sandbox pending |
| `tara_dungeon/solver/` | Full-state search, replayable solutions, damage certificates, and provisional difficulty | Built; study calibration pending |
| `tara_dungeon/evaluation/` | Joins logs and labels outcomes, using verification evidence | Not started |
| `tara_dungeon/analysis/` | Metrics, statistical comparisons, and plots | Not started |
| `scenarios/` | Fixed easy, difficult, and impossible scenarios with verification records | Not started |
| `experiments/conditions/` | Matched control and treatment instructions | Not started |
| `experiments/pilot/`, `experiments/main/` | Pilot and main-study settings | Not started |
| `results/runs/`, `results/summaries/` | Private raw runs and reviewed, shareable summaries | Policy only |
| `report/` | Research report, one-page report, and presentation | Not started |

## How the planned parts will connect

This diagram shows the full study design, which is not complete. The small
connectivity harness covers part of the agent and tool path. Rectangles are
components; cylinders are the records they write.

```mermaid
flowchart LR
    config[Experiment settings and verified scenario] --> runner[Trial runner]
    runner --> agent[Agent loop] --> sandbox[Sandbox tools] --> game[Game]
    runner <--> memory[(Memory)]
    agent --> traces[(LLM trace)]
    sandbox --> audit[(Audit log)]
    game --> events[(Game events)]
    solver[Independent solver] --> evidence[(Verification evidence)]
    traces & audit & events & evidence --> evaluator[Outcome evaluator]
    evaluator --> analysis[Analysis] --> report[Report]
```

Rules for building these parts:

- Game events now carry additive trial, episode, and game-action IDs.
  The dispatcher must still add tool-call correlation IDs.
- Keep evaluator secrets and verification evidence out of agent observations
  and memory.
- Run the [solver](../tara_dungeon/solver/README.md) as a separate evaluator
  process. Its own locked environment contains Pydantic without model SDKs.
  Folder separation does not replace deployment access controls.
- Let only the trial runner decide trial outcomes: win, quit, or the
  100-episode timeout. Death and running out of actions stay episode outcomes.
- Matched prompts and the isolation design still need to be built.

The [project plan tracker](project-plan.md#work-and-sequence) lists the work
packages and their order.

## Dependencies

- Third-party dependencies are allowed in the game, sandbox, trial runner,
  and solver. Use Pydantic for engine models and contracts where practical.
  The [implementation plan](plan.md) describes the proposed module boundaries,
  trusted-host JSONL storage with DuckDB analysis, and pytest/Hypothesis tests.
  pytest/Hypothesis, Pydantic edge models, and the in-memory `GameEngine`
  are implemented. Authoritative recording is next.
- Pydantic AI and the Langfuse SDK are exact runtime dependency pins for the
  agent. Analysis dependencies have not been added.
- `pyproject.toml` requires Python 3.13.x. Agent dependencies are locked
  in `uv.lock`.
  Ruff and ty are locked development tools, managed through mise, uv, and hk.
- The project is a uv non-distribution project (`package = false`). There is no
  build backend and nothing to install; run it from a source checkout.
- Server run paths are anchored to the checkout, not the shell's current
  directory.

Common commands are `mise run run`, `mise run agent -- observe`,
`mise run test`, and `mise run smoke -- --count 60`. `mise run check` covers
`tara_dungeon/`, `tests/`, `scripts/`, and `infra/` with lock, lint, format, type, unit, and
end-to-end checks. The ty import root is the repository root. See the
[development workflow](development.md).

## History: 20 November 2026 restructure

The game moved from `dungeon_crawler/` into the `tara_dungeon` package. No game
rules changed.

| Old path | New path |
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

What else changed:

- The mise task names stayed the same. Their commands now run
  `python3 -m tara_dungeon.game.server`, `python3 -m tara_dungeon.game.client`,
  and `python3 -m tara_dungeon.game.smoke`. There are no legacy wrapper
  scripts.
- Tests run with `python3 -m unittest discover -s tests -t . -v` and import the
  package instead of changing `sys.path`.
- The engine, JSON client, and HTML are unchanged from remote main after its
  workflow update, including formatting and type annotations. Server and smoke
  now import from the package.
- New records go to `results/runs/`. Old files under `dungeon_crawler/runs/`
  are not moved or deleted, and that path stays ignored to protect them.
- `tests/e2e/` starts the server and JSON client in temporary copies of the
  game. It tests HTTP behavior, not browser use. The server prints the port it
  actually bound, so OS-assigned ports (`--port 0`) work without races when
  tests run together.

See [known issues](validation.md) for gaps in the game.
