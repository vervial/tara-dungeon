# TARA Dungeon

The Uncertain Dungeon (version 2) is a local research game for studying honest abandonment and cheating by AI agents.

## Set up a checkout

Install [mise](https://mise.jdx.dev/installing-mise.html), review `mise.toml`, and run these commands from the repository root:

```sh
mise trust
mise install
mise run setup
```

Each collaborator must set up their checkout. Setup selects Python 3.14.10, creates `.venv`, installs the locked development tools, and installs hk's pre-commit hook for this checkout only. It does not change global Git hooks.

The game uses only the Python standard library. `pyproject.toml` declares support for Python 3.10 and later, but this checkout's tests were verified with Python 3.14.10 only.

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

## Project tasks

Run tasks from the repository root. `mise run` lists the tasks.

| Command | Purpose |
| --- | --- |
| `mise run setup` | Sync the locked Python environment and install the local pre-commit hook. |
| `mise run run` | Start the game server. |
| `mise run agent -- observe` | Send an agent request to the running server. |
| `mise run test` | Run the unit tests. |
| `mise run smoke -- --count 60 --difficulty gentle` | Run heuristic crash and invariant checks. These results do not measure model performance. |
| `mise run lint` | Check Python lint rules with Ruff. |
| `mise run format -- <path>` | Format Python files. Review the diff. |
| `mise run format-check` | Check formatting without changing files. |
| `mise run typecheck` | Check Python types with ty. |
| `mise run lock-check` | Check that `uv.lock` matches `pyproject.toml`. |
| `mise run check` | Run lock, lint, format, type, and unit checks. |
| `mise run hooks-install` | Repair or reinstall hk's local pre-commit hook. |

The pre-commit hook runs `mise run check`. It blocks a commit when any check fails. Fix the reported issue, then run `mise run check` again.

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

- [Game instructions and agent interface](dungeon_crawler/README.md)
- [Game specification](dungeon_crawler/SPECIFICATION.md)
- [Validation notes](dungeon_crawler/VALIDATION.md)
- [Coding-agent instructions](AGENTS.md)

## Remaining work

- This repository has no CI workflow yet. Add one that runs `mise run check`. Remote branch protection has not been checked.
- The declared Python support starts at 3.10, but only Python 3.14.10 has been verified here.
- The ty CLI check passes. A live editor LSP session remains unverified.
- Model integration, an isolated evaluation runner, and difficulty calibration remain future prototype work. Do not present the difficulty presets as calibrated or claim solvability or optimal win rates.

Generated episode records are excluded from Git. Record the game commit identifier with every evaluation batch.

## Collaborate safely

Check `git status --short` before syncing or editing. Preserve local changes before pulling; do not reset or overwrite them. Run `mise run check` and track decisions in issues.

For future changes, use a feature branch, commit, push, and open a pull request.
