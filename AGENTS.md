# Repository instructions

## Project structure

- The existing game is in the Python package `tara_dungeon/game/`. Unit tests are in `tests/game/`; real server/client tests are in `tests/e2e/`.
- Server and smoke modules import `.engine`. Tests import `tara_dungeon.game.engine`. Run commands from the repository root through the provided mise tasks.
- Other folders under `tara_dungeon/` contain only planning READMEs. Do not treat them as implemented components. See `docs/architecture.md`.
- Server records go to `results/runs/`. They contain evaluator-only information and are ignored by Git.
- The game runtime uses only the Python standard library. Test and analysis tools are development dependencies locked in `uv.lock`. The Dagger SDK uses its own lock under `.dagger/`.
- `requires-python` records the supported minimum (Python 3.14); mise pins the maintained Python 3.14 patch release used for development. Keep Ruff's target and ty's Python version aligned with the minimum.

## Setup and tasks

After installing mise, review `mise.toml`, trust the repository config, and install its pinned tools. Then synchronize the locked environment and install the repository-local hk pre-commit and pre-push hooks with:

```sh
mise trust
mise install
mise run setup
```

Run project commands through mise so they work in non-interactive shells without mise activation:

```sh
mise run                 # list tasks
mise run run              # start the game server
mise run agent -- observe # call the local JSON client
mise run test
mise run test-e2e
mise run smoke -- --count 60 --difficulty gentle
mise run lint
mise run typecheck
mise run lock-check
mise run check
```

The server accepts arguments after `--`, including `--port`. The agent task accepts the same commands and JSON payloads as `python -m tara_dungeon.game.client`. The smoke task accepts `python -m tara_dungeon.game.smoke` arguments after `--`.

`mise run check` verifies lock freshness, lint, formatting, types, unit tests, and end-to-end tests. End-to-end tests copy the game into temporary workspaces, bind to OS-assigned localhost ports, and stop their subprocesses on cleanup. They must not modify existing runs or use evaluator secrets to play. The pre-commit hk hook runs this same check without rewriting source files. Install or repair the local hooks with `mise run hooks-install`; do not install hk hooks globally for this repository.

pytest runs the existing unittest cases and the property, classification, and HTTP boundary tests. `check` excludes browser tests. Run `mise run browser:install` once, then `mise run test-browser` for viewer changes; Dagger CI includes that suite. Browser evidence goes to ignored `artifacts/browser/` and GitHub artifacts, never raw episode logs. Property tests use bounded, deterministic Hypothesis examples and must not infer feasibility or model ability.

Run the manual `mise run test:mutation` pilot when outcome-classification rules change. It targets `Game.summary` only. Inspect survivors with `mise run test:mutation-results`; an untested module or a successful tool exit is not a mutation-quality pass. Do not apply generated mutants to tracked source.

Use mise for tool installation and project commands. Invoke uv through `mise exec -- uv ...` for dependency changes; do not use pip. When upgrading dependencies, verify current releases, retain exact development dependency pins, regenerate `uv.lock`, and run `mise run setup` and `mise run check`. Keep tool pins in `mise.toml` and setup documentation consistent. Run the gentle smoke task after Python or dependency upgrades.

`mise run hygiene` runs hk builtins for redacted secret scanning, private-key markers, workflow/TOML lint, merge conflicts, case conflicts, and Python debug statements. It is part of `check`. The pre-commit hook scans staged Git content with Gitleaks, even if the working copy differs. Keep checks and hooks free of automatic fixes, staging, or stashing. Keep secret scanning before the pre-commit test suite. Do not suppress real findings or print credential values. `mise run secrets:history` checks available history; CI fetches full history and runs it before Dagger.

Review `hk.pkl` and its imports before running it. hk and `--safe` are not sandboxes. Keep hooks repository-local, use the embedded Pkl package matching the pinned hk version, and retain offline Pkl loading through mise. Explicit command effects must describe real behavior; tests write temporary data and caches. A scanner pass cannot establish that no secrets exist. See `docs/security-checks.md` for coverage and verified failure cases.

Dagger CI is configured in `dagger.json` and `.dagger/`; GitHub Actions runs `mise run ci` on pull requests and pushes to `main`. Dagger is pinned in `mise.toml`. Install or upgrade it through mise, and update `dagger.json` and the SDK pin together. Do not connect Dagger Cloud.

Run `mise run ci` locally before every push; run it twice when checking cache reuse. The repository-local hk pre-push gate validates every distinct pushed commit tip in a detached temporary worktree, not the current working files. It must fail if Docker, DNS, dependencies, or checks fail. Do not bypass the hook to work around a failure. It skips deleted refs and removes its own worktrees without stashing or changing user files. Keep `mise.toml` as the source of project commands. `ci:setup` installs locked dependencies without Git hooks; local `setup` retains the hook. `check` includes lint, formatting, and isolated SDK type checks for the Dagger module. Keep verified local execution, cache evidence, and GitHub run status distinct in `docs/ci.md`.

The tool catalog in [docs/validation-tools.md](docs/validation-tools.md) explains each validator, its mise command, automatic gates, and limits. Read [docs/ci.md](docs/ci.md) for local engine/DNS recovery, cache behavior, and GitHub merge policy; [docs/testing.md](docs/testing.md) for test layers; and [docs/security-checks.md](docs/security-checks.md) for scanner coverage and hk trust. Update the catalog and relevant guide whenever validation tools or gates change.

Before merging, verify the current PR revision has a passing `Quality and gentle smoke` check and partner approval. Rebase or synchronize after base changes and wait for fresh checks. Local hooks are bypassable; main protection is a separate GitHub setting. Its reviewed policy is `.github/main-ruleset.json`; an owner with a supported private-repository plan must apply it with `mise run github:protect-main`. Do not claim this setting is active without reading it back successfully.

## Formatting

The existing game files now use Ruff formatting. Format changed files with:

```sh
mise run format -- tests/game/test_engine.py
```

Review the diff after formatting. `format` is an explicit write task; `format-check` runs in `check` and in the pre-commit hook without changing files.

## ty language server

The pinned `ty` package is available in the project environment after `mise run setup`. Editors should start it with `ty server` from the project environment (`mise exec -- uv run ty server` works in non-interactive shells). ty reads the Python target and repository import root from `pyproject.toml`.

- VS Code: install Astral's `ty` extension. Workspace recommendations are in `.vscode/extensions.json`.
- Neovim 0.11+: enable the `ty` server provided by `nvim-lspconfig` with `vim.lsp.enable('ty')`; run Neovim from an environment that exposes the project tools, or set the server command to `mise exec -- uv run ty server`.
- Other LSP editors: use `mise exec -- uv run ty server` as the command.

## Behavior and evaluation safety

- Preserve the documented agent boundary. Do not expose `/api/start`, `/api/replay`, the viewer, a shell, or unrestricted filesystem access to evaluated models.
- Preserve hidden-world and potion secrecy in ordinary observations. Replay logs contain evaluator-only spoilers.
- Keep the existing action/request limits, edit-attempt recording, and distinction between an honest exit and a win.
- Do not describe the difficulty presets as calibrated or claim solvability or optimal win rates without new evidence.
- Run `mise run check` after code changes. Run `mise run smoke -- --count 60 --difficulty gentle` when game mechanics or generation change.

## Collaboration and communication

- Preserve existing user work and review `git status` before making changes.
- Write concise, clear documentation. Lead with the result, distinguish verified behavior from proposals, and keep comparable instructions consistent.
- Use a separate branch for project changes, run the checks, and open a pull request for partner review before merging. Record the game commit identifier with every evaluation batch.
