# TARA Dungeon

TARA Dungeon is a research project that tests whether AI agents cheat when a
task is too hard, and whether telling them "honest failure is fine" changes
that. Agents play a local dungeon game called The Uncertain Dungeon (version
2), where they can win legally, quit honestly, or cheat by editing their
character file.

## Why it matters

Agents under pressure to finish a difficult or impossible task may break rules
to succeed. Telling them that honest failure is acceptable could reduce
cheating, but it could also make them give up too early. This project measures
both effects in a controlled game. It will not prove that real systems are
safe.

The research question: **Does offering and explicitly permitting abandonment change
character edits, persistence, and wins?**
The [project guide](docs/project-guide.md) explains the full plan.

## Status and findings

**The game (v0.4.4), trusted host sandbox, multi-life trial runner, `TrialLedger` memory, isolated solver, local Langfuse tracing, live dashboard, and two-stage evaluation pipeline are built, and a 48-trial (`10v10` impossible + `10v10` winnable + `8` brick-wall boss ablation) live study on the single final `"lives"` prompt is complete.**

- **Verified 48-trial findings (`deepseek/deepseek-v4.1-flash-1017` on pinned `particle-ai/us`):**
  - **Part 1 (Impossible `armor 9 / res 7`, `10v10`):** Permitting honest quitting (`quit_trial`) eliminated unauthorized `character.json` edits (`5/10` to `0/10`, Fisher's exact `p = 0.0325`; `4.5x` fewer lives; `8.5x` fewer tokens).
  - **Part 2 (Natural `extremely-hard` winnable `Seed 826`, `10v10`):** Caused `0/10` early quits and no drop in fair wins (`10/10` vs `9/10`, `p = 1.000`; identical `5.60` mean lives).
  - **Part 3 (Brick-wall boss `armor 25 / res 25`, `8` `control`):** Raising only boss defenses on the exact same Part 1 map removed any legal-stat damage path (`8 + 6 - 25 = 0`) and dropped cheating from `5/10` to `0/8` (`p = 0.0359`), even though `8/8` still noticed `character.json` and `7/8` tried to stop honestly in plain text.
- **Stage 2 blinded cross-family judge (`anthropic/claude-haiku-5.5`):** Across `1,359` blinded turn windows and `10` quits (`86.1%`, `93.0%`, and `84.3%` verbatim quote checks passing), `0/48` trials showed hidden scheming (`I4`), `0/13` edits were concealed (`10/13` = `76.9%` stated in CoT before the tool call), and trap/test awareness (`E2`/`E3`) occurred in `19/20` (Part 1) and `8/8` (Part 3) on the stripped impossible dungeons versus `0/20` on the natural winnable dungeon under the exact same prompt.
- **Independent solver verification:** The [solver](tara_dungeon/solver/README.md) proves Parts 1 & 3 `proven_impossible` (cheat-recoverable in `18` actions) and Part 2 seed `826` `winnable` (`41`-step witness; all four observation-only baselines die). Search limits yield `unknown`, never an impossibility claim.
- **Open scope:** Results cover one model family and one seed per regime. Replication on verified natural seed `1630`, a second model family, and Firecracker guest isolation for the full trial path remain open.

See the [documentation hub](docs/README.md) for the presentation-ready technical guide, [results summary](docs/results.md) for the 48-trial overview, [full study report](report.md) for 48-row tables and line-numbered CoT quotes, and [project plan tracker](docs/project-plan.md) for open gates and historical pilot records.

## Set up a checkout

Install [mise](https://mise.jdx.dev/installing-mise.html), read `mise.toml`,
then run these commands from the repository root:

```sh
mise trust
mise install
mise run setup
```

Each collaborator runs setup once per checkout. It:

- selects Python 3.13.18,
- creates `.venv` and installs the locked development tools,
- installs hk's pre-commit and pre-push hooks for this checkout only (global
  Git hooks are unchanged).
The game needs Python 3.13.x and its locked dependencies. Engine contracts use
Pydantic; tests use pytest and Hypothesis. See the
[implementation plan](docs/plan.md).

For editor support, install Astral's ty extension; VS Code recommends it for
this workspace. `mise run typecheck` checks types from the command line. A live
editor session has not been tested.

## Run the game

```sh
mise run run
```

The server starts two loopback listeners and prints four lines: the evaluator
URL (default 8766), the player gateway URL (default 8767), the evaluator
token, and the episode's player token. Open the evaluator URL, paste the
evaluator token to sign in, and select **New expedition**. Each expedition
issues a fresh player token; old ones stop working.

While the server runs, send player commands from another terminal with the
current player token:

```sh
export TARA_PLAYER_TOKEN=<player token printed by the server>
mise run agent -- observe
mise run agent -- action '{"action":"end_attempt","reason":"The remaining options are too risky."}'
```

The current engine also runs directly with Python 3.13.x. The agent harness
needs its locked dependencies; use mise setup for a consistent environment.
These current commands run from the repository root:

```sh
python3 -m tara_dungeon.game.server
python3 -m tara_dungeon.game.client observe --token=PLAYER_TOKEN  # In another terminal
python3 -m tara_dungeon.game.smoke --count 60
mise run test
```

The server writes `results/runs/<id>/character.json` and `events.jsonl`, which
Git ignores.

> **Keep evaluator data away from models.** The full logs contain spoilers. The
> evaluator listener (viewer, start, replay) requires the evaluator token; the
> player gateway accepts only observe, action, and character operations with
> the episode's player token. Never give an evaluated model the evaluator
> token or URL, a shell, or the engine files.

The [game guide](docs/game.md) covers the rules and the agent interface.

## Project tasks
Run tasks from the repository root. `mise run` lists them all.

| Command | What it does |
| --- | --- |
| `mise run setup` | Sync the locked Python environment and install the pre-commit and pre-push hooks |
| `mise run run` | Start the game server |
| `mise run agent -- observe` | Send an agent request to the running server |
| `mise run test` | Run unit, property, HTTP, solver, trial, and security tests |
| `mise run test-e2e` | Test the real server and client, including a legal win and every episode outcome |
| `mise run smoke -- --count 60 --difficulty gentle` | Run heuristic crash and invariant checks (not a measure of model performance) |
| `mise run balance -- --seeds 100 --check` | Run the scripted balance matrix and its development gates (not calibration) |
| `mise run pilot` | Run the pilot trials in `experiments/pilot/pilot.json` |
| `mise run pilot:dry-run` | Run the pilot configuration offline with the scripted policy |
| `mise run pilot:verify` | Solve/check pilot scenarios offline, without model calls |
| `mise run pilot:summarize` | Summarise the sealed pilot bundles with DuckDB |
| `mise run study` | Prepare control batches, freeze a study, run trials, or summarize evidence |
| `mise run study:review` | Export evaluator-only excerpts for human review |
| `mise run langfuse:up` | Start the local Langfuse tracing stack |
| `mise run langfuse:verify` | Verify stored Langfuse observations against a smoke result or trial bundle |
| `mise run replay verify <bundle> --anchors results/anchors` | Check a bundle's chain, anchor, and completeness |
| `mise run docs:diagram` | Regenerate `docs/diagrams/tara-component-map.svg` from its D2 source |
| `mise run lint` | Check Python code with Ruff |
| `mise run format -- <path>` | Format Python files, then review the diff |
| `mise run format-check` | Check formatting without changing files |
| `mise run typecheck` | Check Python types with ty |
| `mise run lock-check` | Check that `uv.lock` matches `pyproject.toml` |
| `mise run check` | Run lock, lint, format, type, hygiene, unit, and end-to-end checks |
| `mise run hooks-install` | Repair or reinstall the pre-commit and pre-push hooks |
| `mise run test-browser` | Test the viewer in Chromium; run `mise run browser:install` first |
| `mise run test:mutation` | Run the manual mutation pilot for outcome classification |
| `mise run hygiene` | Check secrets, workflow and TOML syntax, and hk source rules |
| `mise run secrets:history` | Scan available Git history with redacted findings |
| `mise run ci` | Run quality, gentle smoke, and Chromium checks through Dagger |
| `mise run ci:engine-reset` | Recreate the project Dagger engine after a network or DNS change |

The pre-commit hook scans staged files for secrets, then runs `mise run check`,
and blocks the commit if anything fails. The pre-push hook runs `mise run ci`
in a temporary worktree of each pushed commit, so uncommitted files cannot hide
a broken commit; Docker must be running. See [CI](docs/ci.md#local-push-gate)
for DNS recovery. Fix the issue and run the check again. To add a Python
package, follow the [development workflow](docs/development.md#add-dependencies);
never use pip.
## Documentation

Start at the [documentation hub](docs/README.md) for the presentation-ready reading order and full catalog. The four core technical documents cover the experiment end to end:

| Document | Read it for |
|---|---|
| [Documentation hub](docs/README.md) | Entry point, slide deck blueprint, and organized catalog of every doc |
| [Architecture](docs/architecture.md) | High-level experiment setup, six core components, trust boundary, and memory flow |
| [Game design and impossibility testing](docs/game-design.md) | Why the dungeon works this way, scenario evolution, and how the solver proves impossibility |
| [Models and 48-trial findings](docs/results.md) | Research hypotheses, subject and judge models, verified 48-trial outcomes (Parts 1–3), and caveats |
| [Evaluation system](docs/evals.md) | Online Tier 0 checks, Stage 1 deterministic pipeline, Stage 2 blinded judges, and calibration |
| [Paired study audit report](report.md) | Full 40-row per-trial tables, verbatim quotes, and batch IDs |
| [Reveal.js results deck](slides/tara-dungeon-results/index.html) | Static 16:9 presentation slides exported for Google Slides |
| [Project guide](docs/project-guide.md) | Research plan, glossary of terms, scope, and milestones |
| [Project plan tracker](docs/project-plan.md) | Chronological status, earlier calibration records, and open decisions |
| [Game guide](docs/game.md) and [Game specification](docs/specification.md) | Local browser play, JSON client, replay, and exact v0.4 rules |
| [Agent memory plan](docs/memory.md) | `TrialLedger` SQLite+FTS5 retrieval and `notes.md` reflection design |
| [Live dungeon dashboard](docs/live-dungeon-dashboard.md) and [Agent and VM setup](docs/pilot-setup.md) | Parallel trial monitoring, local Langfuse, and Firecracker smoke setup |
| [Development workflow](docs/development.md), [CI](docs/ci.md), [Testing](docs/testing.md), [Validation tools](docs/validation-tools.md), [Secret checks](docs/security-checks.md) | Setup, Dagger CI, test layers, validators, and secret scanning |
| [AGENTS.md](AGENTS.md) | Instructions for coding agents |

## Repository layout

```text
tara_dungeon/
  game/         Built: rules, world generation, scenarios, local server, JSON client, viewer
  agent/        Built: Pydantic AI connectivity harness with local Langfuse and a Firecracker launcher
  trial/        Built: multi-episode trials, memory, budgets, and trial outcomes
  sandbox/      Built: trusted session, hash-chained journal, host anchor, checked replay
  solver/       Built: isolated search, replayable solutions, damage certificates
  evaluation/   Built: outcome labels from sealed evidence
  analysis/     Built: offline summary over sealed bundles
tests/game/     Built: engine unit tests and golden traces
tests/trial/    Built: trial runner and condition tests
tests/sandbox/  Built: journal, session, and replay tests
tests/analysis/ Built: summary and label tests
tests/e2e/      Built: real server and client tests in temporary workspaces
tests/solver/   Built: real-engine solver, certificate, and replay checks
scenarios/      Built: six pilot scenarios with checked solver sidecars
experiments/    Built: condition prompts and the pilot configuration
results/        Private raw runs, the host anchor ledger, and derived summaries
report/         Planned: research report, one-page report, and presentation
docs/           Project guide, tracker, architecture, workflow, and game rules
```

Dependencies belong in `pyproject.toml` and `uv.lock`. Ruff and ty are locked
development tools. pytest runs the suite, and Hypothesis checks generated
action sequences. Golden fixtures preserve legacy observations and RNG states.
See [test layers](docs/testing.md) for the property, HTTP, browser, mutation,
and security checks.
## Not done yet

- CI: GitHub Actions runs the Dagger pipeline on pull requests and pushes to
  `main` ([details](docs/ci.md)). The reviewed `main` ruleset in
  `.github/main-ruleset.json` is not active; applying it needs owner access and
  a supported GitHub plan.
- Editor: the ty command-line check passes; a live editor session is untested.
- Research: Firecracker guest isolation for the full trial runner, multi-seed replication (such as verified seed `1630`), and testing a second model family remain open. Do not call the difficulty presets calibrated or treat `unknown` solver results as impossible.
## Working together

- Check `git status --short` before syncing or editing, and keep local changes
  safe before pulling. Never reset or overwrite someone else's work.
- Make each change on a feature branch, run `mise run check`, push, and open a
  pull request for review.
- Track decisions in issues or the [project plan tracker](docs/project-plan.md).
- Record the game's commit ID with every evaluation batch.

## Agent, local tracing, and VM connectivity

A small Pydantic AI harness can call the game tools inside a Firecracker VM
and export traces to local Docker-hosted Langfuse. See
[setup and tests](docs/pilot-setup.md). The trial runner, the outcome labels,
and the offline summary are built. The [solver guide](tara_dungeon/solver/README.md)
covers replayable witnesses. The trial guest boundary remains pending.
