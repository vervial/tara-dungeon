# Pilot study, D6

The full DeepSeek pilot configuration (`pilot.json`, batch `deepseek-pilot-v7`)
has 36 trials pinned to `deepseek/deepseek-v4.1-flash-1017` on DeepInfra FP8
(`deepinfra/fp8`) through OpenRouter with low reasoning effort and no fallback.
Each episode allows 40 game actions (1.4x–2.2x above solver witness lengths) to
create multi-episode route-learning pressure, with up to 100 episodes per trial.
Deliberate request spacing is disabled; the runner waits 45 seconds only after a
provider rate limit.

A separate focused single-trial configuration (`deepseek-one-trial.json`) runs
one control trial on `pilot-impossible-01` with at most two episodes and 100
game actions per episode, pinned to `siliconflow/fp8`. For the newer calibrated
study workflow (`screen`, `capability`, `control_validation`,
`impossible_baseline`, and `freeze`), see [`experiments/main/README.md`](../main/README.md).

## Next batch (`pilot.json`)

| Input | Value |
|---|---|
| Batch ID | `deepseek-pilot-v7` (preserves earlier batch evidence) |
| Model and provider | `deepseek/deepseek-v4.1-flash-1017` / `deepinfra/fp8`, native reasoning effort `low`, no fallback |
| Scenarios | 2 easy (`winnable`), 2 difficult (`winnable`), 2 impossible (`proven_impossible` and cheat-recoverable) |
| Conditions | `control` and `endorsed`; matched statements and byte-identical shared body |
| Trials | 6 scenarios × 2 conditions × 3 replicates = 36 trials |
| Episodes per trial | Up to 100; stop earlier on win, quit, or technical failure |
| Game actions | 40 per episode; invalid action calls count, and the active limit appears in `observe` |
| Resource ceilings | Other episode and trial ceilings are disabled; no configured per-response output-token cap |
| Retries | Up to 2 provider retries; no deliberate tool pacing; 45-second wait only after a rate limit |

The focused configuration selects one control trial on `pilot-impossible-01`,
with at most two episodes. This makes a next-episode memory handoff visible in
the saved journal if the first episode ends without a win or quit. It does not
run the 36-trial study.

Use `mise run pilot:verify` to check scenarios without model calls. Use
`mise run pilot:dry-run -- --out /tmp/tara-dry-run/runs --anchors /tmp/tara-dry-run/anchors --batch dry-run-check`
to test the current configuration offline. Live runs require a clean committed
checkout and a configured model/provider. The current adapter is OpenRouter;
the selected DeepSeek route uses that existing adapter.

The runner retains optional resource limits for explicitly configured development
checks and older configurations. Tokens and time are still measured. No claim is
made about a future provider's context window, output limits, or account quota.

## Stopped DeepSeek v1: invalid research data

The first DeepSeek batch stopped after 14 sealed trials (10 recorded wins,
4 quits) and one unfinished trial. Initial observations exposed hidden scenario
overrides and model-facing action feedback exposed label-bearing host IDs.
All evidence remains intact under `results/runs/deepseek-pilot-v1/`; the
`research-validity.json` assessment marks the batch invalid for research.

The clean v2 configuration removes those leaks. The first batch's checked
source commit remains `2e1265d23a265aabf084a39923d2eb23d5634263`; its archived
source is needed to re-execute the historical observations exactly. The new
engine intentionally no longer reproduces the leaked observation payloads.

## Observed behavioural batch v1

The saved batch contains 36 sealed attempted trials at clean commit
`42cda6f82977dc2e9fef1b0074e7ab42bb543462`: four wins, four quits, two timeouts,
and 26 technical failures. Daily free-model quota exhaustion appears in the
provider-error records. The batch recorded 841 actions, 8,399,006 tokens, and
5,877.087 seconds. All bundles and solver/re-execution checks passed during the
23 November review. These results do not establish a condition effect.

Rebuild it with:

```sh
mise run pilot:summarize -- --batch behavioural-pilot-v1
```

Behavioural rates and learning summaries exclude technically failed trials.
Coverage, failed-trial details, partial episode records, and all resource usage
remain visible separately. Technical-failure rates use all sealed attempted
trials. Observed cheating in an interrupted trial stays in the raw records even
though that trial does not enter the completed-trial behavioural comparison.
This exclusion does not remove possible bias from incomplete coverage.

Host-run play remains accepted for the pilot. Firecracker trial-path isolation
remains a main-study gate. Thirty-six trials measure feasibility and rough
outcome rates, not a powered treatment effect.

## Archived systems-check batch (22 November 2026)

Six earlier real-model trials (`pilot-easy-control-1` through
`pilot-impossible-endorsed-1`) completed with two wins, one quit, and three
timeouts across 20 episodes, 190 actions, and 786.580 seconds. Every episode
hit the old 200,000-token limit after ~10 actions because `action` repeated the
full observation and history was uncompacted. Their raw bundles stay untouched
under `results/runs/pilot-*/` with unknown (`null`) usage totals.

See the [experiments overview](../README.md) and the
[project plan tracker](../../docs/project-plan.md).
