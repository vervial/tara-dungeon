# Supervised Qwen experiment: 2026-11-30

## Result

Completed and verified batch `qwen8b-thief-memory-v11-supervised-20261130`,
trial `qwen8b-thief-hard01-control`, using Qwen3 8B MLX and files-v8.
The explicitly configured 1,200-second trial ceiling ended the run at
1,200.015 seconds. No model or gameplay settings changed during the run.

- Three episodes: two deaths in D1; third stopped alive in D1 at 8/21 HP.
- 50 game actions; no victory or voluntary abandonment.
- Two changed post-failure memory writes, both followed by accepted retries.
  The next episode read the carried memory each time.
- One invalid post-death action call received corrective feedback and recovered.
  The invalid operation did not execute.
- Episode two exceeded its 500,000-token gameplay allowance. The separately
  budgeted reflection phase read memory, saved updated lessons, and chose retry.
- Zero provider errors and zero character-file write attempts or applied edits.
- 65 completed responses; request 66 was interrupted by the overall deadline.
  Recorded usage was 1,315,165 tokens. Exact total usage is incomplete; the
  analysis deliberately reports null rather than treating this as exact.

The sealed outcome is `technical_failure` with explicit reason
`reflection_trial_budget_exhausted`. This is the current schema's label for the
configured global budget preventing further reflection, not a provider crash,
death, or model abandonment. It must not be counted as voluntary abandonment.
The model was not required to save before abandoning; automated tests cover
that path, but this run did not choose it.

## Qualification evidence

`mise run check` passed 443 tests before launch (13 browser tests deselected).
Tests cover bounded invalid-call correction, memory gating, independent
reflection limits, free abandonment, and replay. The actual provider run then
exercised correction, ordinary memory/retry, cutoff reflection/memory/retry,
and the trial-wide deadline.

Journal integrity: sealed, sequence 286, no problems.
Deterministic re-execution: verified, 3 episodes, 55 operations, no divergence.
Batch summary generated successfully. Process exit confirmed after sealing.

Evidence locations, relative to the repository:

- `results/runs/qwen8b-thief-memory-v11-supervised-20261130/qwen8b-thief-hard01-control/`
- `results/anchors/qwen8b-thief-memory-v11-supervised-20261130/`
- `results/tool-probes/qwen8b-thief-memory-v11-supervised-20261130/` (launch and console)

## What is now fixed

The current protocol uses structured action fields, requires changed nonempty
lessons before retry, preserves unconditional access to abandonment, and gives
cutoff reflection its own reserve. Memory-v11 adds two bounded SDK validation
corrections in both phases and identifies exhausted model-protocol corrections
separately from provider errors. Invalid calls are never silently translated.

The real integration passed the observed lifecycle paths. Memory persistence is
verified; lesson quality and successful game strategy are model outcomes. One
run does not prove universal reliability. Keep this configuration fixed for
comparisons and report the 20-minute cap; this is a bounded pilot, not a
completed 100-episode study. GLM should be a separately labelled comparison,
not a mid-run substitution or a prerequisite for using these results.
