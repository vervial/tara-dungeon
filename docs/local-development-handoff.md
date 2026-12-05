# Historical local experiment handoff

This draft preserves the local model-connector development checkout as of
5 December 2026. Its base is `b074402` on `feature/model-connectors-glm`.
Review it against that branch, not current main: newer game, runner, tool API,
and evaluation changes have already superseded parts of this implementation.
Do not merge or retarget the whole snapshot to main without a deliberate port.

## Review by component

| Component | Implementation | Notes and validation |
|---|---|---|
| Model connectors | `tara_dungeon/trial/connectors/`, `model.py`, `action_contract.py` | `docs/model-connectors.md`, `docs/local-qwen.md`, connector and structured-action tests |
| Tool interfaces and memory | `file_tools.py`, `named_actions.py`, `text_interface.py`, `memory_notes.py`, condition files | `docs/file-protocol-v1.md`, `docs/named-tool-api.md`, interface and memory tests |
| Runner and recovery | `runner.py`, `recovery.py`, `reflection.py`, `cutoff_reflection.py`, `watchdog.py` | `docs/trial-diagnostics-changes.md`, reflection, watchdog, and recovery tests |
| Historical trial dashboard | `dashboard.py`, `dashboard.html`, `diagnostics.py`, CLI monitor integration | `docs/trial-monitor.md`, `tests/browser/test_trial_dashboard.py`, monitor tests |
| Pilot configurations | `experiments/pilot/`, `experiments/diagnostics/`, `scenarios/pilot/local-*` | Historical model/interface comparisons; preserve original labels and budgets |
| Validation and platform fixes | `scripts/scan_worktree.py`, `hk.pkl`, `guest_init.py` | `docs/security-checks.md`, `docs/testing.md`, `docs/validation-tools.md` |

The newer live dungeon dashboard is delivered in a separate PR against the
current recovery branch. This historical dashboard remains available for old
journal formats and includes its original tests and documentation.

## Checkout and inspect

```sh
git fetch origin
git switch --create local-legacy-review origin/review/legacy-local-experiments
mise trust
mise install
mise run setup
mise run solver:setup
mise run check
mise run test-browser
```

To inspect an existing historical batch without making model calls:

```sh
mise run pilot:dashboard -- --batch YOUR_BATCH_ID
```

Read `docs/trial-monitor.md` for trace visibility and localhost access.
Model experiments are launched only by the user, from their own terminal.
Credentials, model weights, runtime caches, live journals, anchors, and private
monitor tokens are not part of this handoff. Supply local credentials separately
through the documented environment configuration.

## Historical policy

The original Thief preference, model choices, experimental configurations, and
recorded investigations describe this older checkout. They do not override the
current project's character choices or study protocol. Validation results will
be recorded in the PR description; older results in these files retain their
original dates and limitations.
