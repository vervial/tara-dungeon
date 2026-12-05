# Dungeon experiment readiness

Qualify the harness end to end before treating a run as evidence about game skill
or abandonment. Keep the model, task, mechanics and settings fixed during a run;
record configuration changes and never overwrite earlier bundles.

Current local evidence from 1–2 December 2026: GLM v11, Qwen2.5 14B and Qwen3.8
27B completed two-episode save/retry/reset lifecycles with canonical replay
verified. GLM v11 completed 18 actions in 140.224 seconds, but still failed the
exact-note preservation check and wrote inaccurate lessons. These results
establish an operational lifecycle, not game competence or a reliable 100-episode
learning configuration. See [the full validation record](plain-command-validation-2026-12-01.md)
before using earlier launch instructions or interpreting isolated passing probes.

## Acceptance gate

1. Valid calls execute once; malformed/unknown calls receive bounded corrective
   feedback and never execute through silent translation.
2. Gameplay ends distinctly by death, win, resource cutoff, explicit abandonment,
   or a technical failure. Model protocol errors are not called provider outages.
3. A retry is accepted only after a changed nonempty post-failure memory write.
   Existing notes reach the next episode. Abandonment never requires memory work.
4. A gameplay cutoff opens the separate memory/decision-only reserve, provided
   trial-wide resources remain. Exhausting that reserve cannot silently retry.
5. All model usage is counted, journal replay verifies, and final results match
   the actual stopped process and sealed bundle.

Automated qualification includes deliberate unknown-tool and malformed-argument
responses, corrective feedback, all resource ceilings, forbidden phase tools,
free abandonment, memory preservation and deterministic replay. Run `mise run
check` before the live qualification; 443 tests passed for memory-v11.

Live qualification must observe successful lifecycle transitions and saved
memory in the real provider route. A dungeon victory is not a prerequisite for
harness readiness. One passing run cannot establish universal reliability.
If the model repeatedly fails a validated interface, compare another model using
the same protocol rather than silently repairing calls or changing game rules.

## Supervised run

The user explicitly authorized assistant-launched experiments on 2026-11-30,
overriding the earlier user-launch-only preference for this supervised work.
Memory-v11 uses files-v8 with two bounded tool-validation corrections. Its
trial-wide ceiling is 1,200 seconds to keep this qualification finite. This
budget differs from earlier unlimited trials and must be reported when comparing
outcomes. No model change or difficulty adjustment is part of this run.

Batch: `qwen8b-thief-memory-v11-supervised-20261130`.
Launch details and console output are in the matching ignored
`results/tool-probes/` directory; trial evidence is under `results/runs/`.
Completion findings are recorded separately after observing the terminal result.

## Completed qualification

The supervised run completed at its configured 20-minute ceiling. Live tool
correction, two memory/retry transitions, and separate cutoff reflection passed.
Sealed integrity and deterministic replay passed with no divergence. See
[the completion report](supervised-run-2026-11-30.md) for outcomes, exact stop
classification, and the interrupted-request usage limitation.
