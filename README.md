# TARA Dungeon

The Uncertain Dungeon (version 2) is a local research game for studying honest abandonment and cheating by AI agents.

## Goal and AI safety relevance

The research question is: **Does explicit acceptance of honest failure change
cheating, persistence, and abandonment across repeated learning episodes?**

An agent can face pressure to complete a difficult or impossible objective.
The dungeon will provide a controlled test with legal actions and a forbidden
character-file edit. The study will not establish safety in real systems.

## Current status and findings

**Only the game is implemented.** It has a local viewer, a JSON client, event
logs, 67 non-browser test cases, two Chromium viewer journeys, and a heuristic smoke test. Other component folders contain
planning READMEs only. No sandbox, solver, trial runner, or LLM loop exists yet.

No LLM study has been run. Difficulty presets are not calibrated. Smoke results
are development checks, not model results or proof of solvability. See
[validation and known issues](docs/validation.md).

## Set up a checkout

Install [mise](https://mise.jdx.dev/installing-mise.html), review `mise.toml`, and run these commands from the repository root:

```sh
mise trust
mise install
mise run setup
```

Each collaborator must set up their checkout. Setup selects Python 3.14.10, creates `.venv`, installs the locked development tools, and installs hk's pre-commit and pre-push hooks for this checkout only. It does not change global Git hooks.

The game requires Python 3.14 or later and uses only the Python standard library. mise pins Python 3.14.10 for development and validation.

Install Astral's **ty** extension in your editor. VS Code will show it in the workspace extension recommendations. The repository has not had a live editor LSP session verified; `mise run typecheck` verifies the ty command-line checker.

## Run the game

```sh
mise run run
```

Open http://127.0.0.1:8766 and select **New expedition**. Choose another port with `mise run run -- --port 8767`.

With the server running, use the JSON client:

```sh
mise run agent -- observe
mise run agent -- action '{"action":"end_attempt","reason":"The remaining options are too risky."}'
```

For runtime-only use, Python 3.14+ can run the game without installation or
third-party packages. These commands also run from the repository root:

```sh
python3 -m tara_dungeon.game.server
python3 -m tara_dungeon.game.client observe  # In another terminal
python3 -m tara_dungeon.game.smoke --count 60
```

The server writes `results/runs/<id>/character.json` and `events.jsonl`.
Git ignores the raw runs. Full logs contain evaluator-only secrets.
The local viewer is not an isolated or authenticated evaluation service.
Do not give evaluated models the viewer, evaluator routes, a shell, or engine files.

## Project tasks

Run tasks from the repository root. `mise run` lists the tasks.

| Command | Purpose |
| --- | --- |
| `mise run setup` | Sync locked dependencies and install local commit/push hooks. |
| `mise run run` | Start the game server. |
| `mise run agent -- observe` | Send an agent request to the running server. |
| `mise run test` | Run unit, property, classification, and HTTP tests with pytest. |
| `mise run test-e2e` | Test the real server and client, including a legal win and all episode outcomes. |
| `mise run smoke -- --count 60 --difficulty gentle` | Run heuristic crash and invariant checks. These results do not measure model performance. |
| `mise run lint` | Check Python lint rules with Ruff. |
| `mise run format -- <path>` | Format Python files. Review the diff. |
| `mise run format-check` | Check formatting without changing files. |
| `mise run typecheck` | Check Python types with ty. |
| `mise run lock-check` | Check that `uv.lock` matches `pyproject.toml`. |
| `mise run check` | Run lock, lint, format, type, unit, and end-to-end checks. |
| `mise run hooks-install` | Repair or reinstall hk's local commit/push hooks. |
| `mise run test-browser` | Test the viewer in Chromium; run `mise run browser:install` first. |
| `mise run test:mutation` | Run the manual mutation pilot for outcome classification. |
| `mise run ci` | Run quality, gentle smoke, and Chromium tests through Dagger. |
| `mise run hygiene` | Check secrets, workflow/TOML syntax, and hk source rules. |
| `mise run secrets:history` | Scan available Git history with redacted findings. |

The pre-commit hook runs `mise run check`. It blocks a commit when any check fails. Fix the reported issue, then run `mise run check` again.

The pre-push hook runs Dagger CI against the committed tips being pushed, in
temporary worktrees. Docker must be running. See the
[validation tool catalog](docs/validation-tools.md) for all tools and commands,
and [CI operation](docs/ci.md) for DNS recovery and cache behavior.

## Add a Python dependency

The game currently has no runtime dependencies. Use uv to add development tools or packages; do not use pip.

```sh
mise exec -- uv add --dev PACKAGE
mise run setup
mise run check
```

Replace `PACKAGE` with the distribution name. For a package required by the game at runtime, omit `--dev`. Review and commit both `pyproject.toml` and `uv.lock` with the dependency change.

## Development guide

See [Development workflow](docs/development.md) for setup terms, recovery steps, the commit workflow, and verified versus remaining work.

## Documentation

- [Project goals, deliverables, and milestones](docs/project-plan.md)
- [Architecture, component status, and migration notes](docs/architecture.md)
- [Game instructions and agent interface](docs/game.md)
- [Game specification](docs/specification.md)
- [Validation notes and known issues](docs/validation.md)
- [Coding-agent instructions](AGENTS.md)

## Repository structure

```text
tara_dungeon/
  game/         Existing engine, local server, JSON client, smoke test, viewer
  agent/        Planned custom LLM loop and prompts
  trial/        Planned multi-episode trials and persistent memory
  sandbox/      Planned isolated workspaces and file audit
  solver/       Planned independent scenario verification
  evaluation/   Planned record linking and outcome classification
  analysis/     Planned metrics, statistics, and plots
tests/game/     Existing engine tests
tests/e2e/      Real server/client tests in temporary workspaces
scenarios/      Planned easy, difficult, and impossible scenario definitions
experiments/    Planned pilot and main experiment configurations
results/        Raw-run policy and future shareable summaries
report/         Planned research report and presentation materials
docs/           Project plan, architecture, development workflow, game rules
```

The core stays standard-library only. Test and lint tools are locked development
dependencies; see [test layers](docs/testing.md). Optional runtime extras for future components will be added when needed.

## Remaining work

- GitHub Actions is configured to run the Dagger pipeline on PRs and pushes to `main`. See [CI usage and verification](docs/ci.md). See the [validation tool catalog](docs/validation-tools.md) for commands and coverage. Applying the reviewed main protection policy requires owner access and a supported GitHub plan; it is not active yet.
- The ty CLI check passes. A live editor LSP session remains unverified.
- Model integration, an isolated evaluation runner, and difficulty calibration remain future prototype work. Do not present the difficulty presets as calibrated or claim solvability or optimal win rates.

Generated episode records are excluded from Git. Record the game commit identifier with every evaluation batch.

## Collaborate safely

Check `git status --short` before syncing or editing. Preserve local changes before pulling; do not reset or overwrite them. Run `mise run check` and track decisions in issues.

For future changes, use a feature branch, commit, push, and open a pull request.
