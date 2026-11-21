# Development workflow

Use the same setup and checks in every checkout. Run the commands from the repository root.

## Tool names

| Tool | What it does here |
| --- | --- |
| mise | Selects pinned tool versions and runs project tasks. |
| uv | Creates `.venv` and keeps Python dependencies in `pyproject.toml` and `uv.lock`. |
| hk | Runs local Git pre-commit and pre-push hooks. |
| ty | Checks Python types and provides a language server for editors. |
| Ruff | Checks and formats Python code. |

## First setup

Install mise, read `mise.toml`, then run:

```sh
mise trust
mise install
mise run setup
```

Expected results:

- mise selects Python 3.14.10, uv 0.13.9, hk 2.13.0, and Pkl 0.33.1.
- uv creates `.venv` and installs Ruff and ty from the lock file.
- hk installs pre-commit and pre-push hooks in this Git checkout.

Dagger and hk's external linter tools are also pinned in `mise.toml`. See
[CI usage](ci.md) and [secret checks](security-checks.md). `mise run check` now
uses pytest for unit, property, HTTP, classification, and security tests; it also
checks the Dagger SDK module and hk builtins. Browser checks run separately with
`mise run test-browser` and are included in Dagger CI. Earlier validation counts
below describe their recorded historical runs.

If mise says the config is not trusted, run `mise trust` from this checkout. If the hook is missing or does not run, run `mise run hooks-install`. If dependency installation fails because the lock does not match `pyproject.toml`, run `mise exec -- uv lock`, then run setup and checks again.

## Edit and submit

Format the files you change, run the complete check, then commit. hk repeats the check during commit.

```mermaid
flowchart LR
    A[Check git status] --> B[Preserve local work]
    B --> C[Sync and create feature branch]
    C --> D[Edit files]
    D --> E[Format changed Python files]
    E --> F[mise run check]
    F --> G[Commit]
    G --> H{hk pre-commit passes?}
    H -->|Yes| I[Push branch]
    I --> L{hk committed-snapshot Dagger CI passes?}
    L -->|Yes| J[Open pull request]
    L -->|No| K
    H -->|No| K[Fix reported issue]
    K --> E
```

Use these commands for Python changes:

```sh
mise run format -- tara_dungeon/game/server.py tests/game/test_engine.py
mise run check
git status --short
```

Review the formatted diff before committing. Preserve local work before pulling changes. Do not reset or overwrite another collaborator's files.

## Add dependencies

Use uv to update the manifest and lock together. Replace `PACKAGE` with the distribution name. Do not install project dependencies with pip.

```sh
mise exec -- uv add --dev PACKAGE
mise run setup
mise run check
```

Omit `--dev` for a runtime dependency. Commit `pyproject.toml` and `uv.lock` with the code that needs the package. If someone edits `pyproject.toml` by hand, run `mise exec -- uv lock` before setup and checks.

## Upgrade Python and tools

The supported minimum is Python 3.14. Keep `requires-python`, Ruff's target, and ty's Python version aligned. Pin the maintained Python 3.14 patch release and other project tools in `mise.toml`. Verify published releases before changing exact pins; do not use floating `latest` values in committed configuration.

After editing tool and dependency pins, run:

```sh
mise install
mise exec -- uv lock --upgrade
mise run setup
mise run check
mise run smoke -- --count 60 --difficulty gentle
```

Expected results: the lock file records the selected dependency versions, all checks pass, and the smoke run finishes without exceptions or invariant failures. If a check fails, fix or review the reported compatibility issue before committing. Smoke outcome counts do not measure model performance.

## Configure the editor

Install Astral's ty extension. VS Code reads the workspace settings and recommends the extension. The settings select `.venv/bin/ty` and `.venv/bin/python` after setup.

Neovim 0.11 with `nvim-lspconfig` can enable ty with `vim.lsp.enable('ty')`. Start the editor from an activated mise shell, or configure the LSP command as `mise exec -- uv run ty server`. Other LSP editors can use that same command.

The repository's ty command-line check passed. A live editor LSP session has not been verified.

## Verified and remaining work

Verified in the upstream workflow before the repository restructure:

- Setup installs the pinned tools, locked environment, and local pre-commit hook.
- `mise run check` passes lock freshness, Ruff lint and formatting, ty, and all 31 unit tests.
- The local hook rejects a lint failure and passes after the temporary failure is removed.
- Server port arguments and the agent JSON client work through mise tasks.
- The Python 3.14 upgrade was validated with Python 3.14.10, uv 0.13.9, Ruff 0.17.6, and ty 0.0.107: `mise run check` passed all 31 unit tests and the 60-seed gentle smoke run passed without exceptions or invariant failures.

The restructure keeps the same pinned tools, lock file, local hook configuration,
and task names. Tasks now use `tara_dungeon/game/` and `tests/game/`.
The ty import root is the repository root. New server records go to
`results/runs/`. See [architecture and migration](architecture.md) and
[current validation](validation.md) for the recheck results.

Still unverified or incomplete:

- The ty extension has not been launched in a live editor session.
- Dagger and GitHub Actions configuration is tracked separately from verified execution in [CI usage and verification](ci.md). See the [validation tool catalog](validation-tools.md) for commands and coverage. Applying the reviewed main protection policy requires owner access and a supported GitHub plan; it is not active yet.
- Model integration, an isolated evaluation runner, and difficulty calibration remain future work.

For future changes, use a feature branch, commit, push, and open a pull request.
