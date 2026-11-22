# Analysis, D6

**Status: pilot summary implemented.** `summary.py` loads sealed bundles into
DuckDB tables and returns the counts a reader checks first.

What it produces:

- one row per sealed trial, with the condition, the scenario, the outcome, the
  actions, the tool requests, the write attempts, the applied edits, the model
  requests, the tokens, and the wall time;
- outcomes by condition and by scenario class;
- the rejected bundles, so an incomplete run is visible instead of missing.

Rules the analysis keeps:

- Only sealed bundles that verify reach the tables. The rest are listed as
  rejected.
- Each trial is one data point. Episodes are not separate data points.
- The summary is derived. Rebuild it from the journals at any time.
- Missing interrupted-run usage stays unknown (`null`), not zero. A token
  total is unknown if any included trial lacks complete usage frames.
- Solver reports are optional sidecars. `pilot:summarize` checks the default
  `results/runs/solver/pilot/` directory and includes `solver_status`,
  `solver_difficulty`, and the checked report hash. Invalid evidence is
  reported in `solver_evidence_problems`, not accepted as a conclusion.

Still missing: uncertainty intervals, learning curves across episodes, and the
comparison between conditions with enough trials to support a claim. The pilot
batch is too small for any of that, and the summary reports counts only.

See the [project plan tracker](../../docs/project-plan.md).
