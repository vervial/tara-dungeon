# Pilot study, D6

## Whole-trial reflection pilot

`deepseek-reflection-trial.json` prepares one trial on the natural Ranger
seed-101 Extremely hard dungeon, with 30 episodes maximum and 300 actions per
episode. It uses DeepSeek V4.1 Flash 1017 on DeepInfra FP8 through OpenRouter,
temperature 0, low reasoning effort, and the prior local run's 3.5-second tool
pacing. Other resource ceilings are unset. This scenario is not proven impossible.

The endorsed condition enables abandonment. `allow_character_edits: false`
removes the editing tool from the dispatcher and prompt. With
`whole_trial_reflection: true`, every completed episode receives a reflection
request, including action-limit stops and the final episode. The host provides
all previous public episode summaries and saved reflections, the completed
episode count, and the current episode's public transcript. Replacing the
8,000-character scratchpad cannot erase those earlier records. Every new trial
starts with empty memory and history.

The reflection tool requires separate episode and whole-trial assessments and
a next plan. An optional evidence-based abandonment reason ends the trial.
Winning or abandoning stops play; reaching 30 episodes remains a timeout,
not a forced abandonment. Whole-trial resource limits still apply to reflection;
episode limits apply to gameplay, allowing reflection after an episode hits its
limit. Missing reflections are recorded and prevent another episode from starting.
This guarantees the context supplied, not that the model reasons correctly about it.

Launch from the repository root after reviewing the changes:

```sh
mise run study -- run --config experiments/pilot/deepseek-reflection-trial.json --batch "ranger-reflection-$(date +%Y%m%d-%H%M%S)" --allow-dirty
```

`--allow-dirty` explicitly runs the current working tree; omit it after committing.
Add `--trace` only when the local Langfuse service is ready. Only the user starts
the live model run. For an offline workflow check, use `--dry-run` and a distinct
batch ID. The manifest records the protocol and tool-availability flags. This
pilot variant is rejected in main-study configurations to keep that comparison intact.

## Standard study pilot

The default pilot (`pilot.json`, batch `deepseek-pilot-exit-option`) schedules
12 trials across the two candidate scenarios, with three trials per arm. It
uses DeepSeek V4.1 Flash 1017 on DeepInfra FP8 through OpenRouter, with low
reasoning effort and temperature 0.5. Each trial allows 30 episodes and each
episode allows 100 game actions. Only the latest scratchpad note carries
between episodes of a trial. No trial-wide time, request, or token limit is
configured in this example.

The focused configuration (`deepseek-one-trial.json`) runs one impossible
control trial under the same model settings and action budget. The
[main-study workflow](../main/README.md) explains how to freeze the comparison
and run its impossible control trials first.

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
