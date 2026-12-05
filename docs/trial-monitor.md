# Dungeon trial monitor

Add `--monitor` to the experiment command to start and open its localhost
dashboard in the same process. The dashboard displays the complete saved memory
and any reasoning text returned by the model, in separate scrollable panels.
It reads the journal and never invokes a model or changes the game.

## Launch the 100-episode GLM run with its monitor

From the repository root, with the local model server running:

```sh
caffeinate -i mise run pilot -- --config experiments/pilot/glm-memory-notes-100-v1.json --batch "glm-notes-100-$(date +%Y%m%d-%H%M%S)" --allow-dirty --progress --monitor
```

The command chooses a free localhost port, prints the URL and opens the browser.
Use `--monitor-port 8765` if you need a fixed port. If opening the browser fails,
the URL remains usable. `--monitor` enables the existing `--trace-model` logging
automatically; it does not change the model's generation or thinking settings.
The current development worktree requires `--allow-dirty` and records source
provenance in its manifest. Use a fresh batch ID for every new run.

Keep the terminal open. Closing the browser tab does not interrupt the trial.
Ctrl-C while the experiment is running interrupts the experiment and closes
the monitor. After the experiment ends, the monitor stays available for review;
the terminal says when Ctrl-C will close only the monitor. Exceptions and
interruptions clean up the owned server. This mode requires no second terminal
and leaves no separate dashboard process running after exit.

For an existing or completed batch, the standalone command remains available:

```sh
mise run pilot:dashboard -- --batch YOUR_BATCH_ID
```

## Memory file

The memory panel is open by default and has its own bounded scroll area. All
saved text is present; it is not reduced to a preview. For files-v11, the default
view shows every note's ID and text, with the version and stored character count
above it. Choose **Exact saved file** to see the complete original serialized
document, including its JSON formatting. Older plain-text memory displays in
full too. Refreshes preserve your position while reading the same view.

## Model reasoning

The reasoning panel displays provider-returned thinking text from completed
responses. It follows the latest response by default; the selector lets you
review any of the latest 20 responses. Selecting an earlier response keeps it
selected during refresh. Its request number, episode and response duration are
shown, and an in-progress request is labelled separately. Each available text
is complete and scrollable. Earlier traced responses remain in the host journal.

The current `bionic-glm-json` profile uses non-thinking generation and normally
returns no reasoning. The panel states this explicitly. It also distinguishes
an empty returned reasoning field, a response still in progress, and a run that
did not record model traces. Final answers and tool calls are not relabelled as
reasoning; encrypted/signature fields and request prompts are not displayed.
These non-streaming connectors make reasoning available only after a response
completes, not token by token. The monitor does not reconstruct missing reasoning.

Memory and model text are rendered as plain text, so markup cannot execute in
the browser. The server retains its localhost/Host-header boundary and read-only
routes. The dashboard is an operational view, not evidence-chain verification.

## Validation

Offline regressions cover combined launch, automatic tracing, completed-run
review, error/interrupt cleanup, browser-open failure, full memory and returned
reasoning projection. Chromium tests cover readable/raw memory, scrolling,
position preservation, response selection, literal markup and desktop/mobile
layouts. Synthetic fixture screenshots are saved in
`artifacts/browser/trial-dashboard/`. No model experiment is needed to test the
monitor, and none was launched for these changes.

Validation on 1 December 2026: `mise run check` passed (579 tests; 14 browser
tests deselected; two existing provider-deprecation warnings). Separately,
`mise run test-browser` passed all 14 Chromium tests. Desktop and mobile
screenshots were visually inspected, and `git diff --check` passed.
