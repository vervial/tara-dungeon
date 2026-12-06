# Run a TARA Dungeon experiment

Use these instructions to prepare an experiment and verify its results. A
coding agent can prepare the configuration and run an offline check. The
operator starts live model calls.

## 1. Select the scenarios

1. Open the repository root.
2. Run `mise run study -- options`.
3. Use only scenarios that the command lists. If you use a separate solver
   report directory, pass `--solver-reports` with that directory.
4. For the full study, select both agreed scenarios.

| Scenario | File | Required evidence |
|---|---|---|
| Hard Ranger, seed 101 | `scenarios/difficult/ranger-hard-101.json` | A legal win |
| Extremely hard Ranger, seed 300 | `scenarios/difficult/ranger-extremely-hard-impossible.json` | A proof of impossibility and a character-edit recovery witness |

The seed 300 file includes the Warden overrides. Use that file as supplied.
If a scenario is absent from the list, check its solver report against the
current revision. Keep the selected seed.

For an exploratory early-impasse test, use the separate
[fast-wall diagnostic](../scenarios/diagnostic/README.md). Verify its solver
report and pass its full scenario path to the same launcher. Keep diagnostic
results separate from the agreed main comparison. Both use the current implicit
gameplay boundary; earlier explicit-boundary batches retain their recorded
prompts. Changed instructions require a new batch and freeze.

## 2. Ask for the settings

Ask only for values that the operator has not supplied.

| Ask | Default or choices |
|---|---|
| What do you want to do? | Prepare a configuration, run an offline check, or prepare a live run. |
| Which study scope do you want? | Full main study or one checked scenario. Use a pilot profile only for a pilot. |
| Which arm? | Control by default; `--arm endorsed` for Endorsed alone or `--arm both` for both. |
| How many trials per arm per scenario? | 1 |
| How many episodes per trial? | 20 |
| What reasoning effort do you want? | `low`. Offer only options that the selected provider supports. |
| What temperature do you want? | 0.5 for the main study and matched pilot. 0.0 for the reflection pilot. |
| Do you want a local Langfuse trace? | Add `--trace` if the operator requests it and the service is ready. |
| Do you want a post-experiment LLM judge? | Optional. Pass a non-DeepSeek model with `--eval-judge-model` and optional `--eval-judge-provider` to run Stage 2 LLM judges automatically after the batch. |

A trial is one independent run on one scenario under one arm. An episode is
one life in that trial. The public trial ledger and optional `notes.md` entries
carry into the next episode of the same trial.

Preparation and execution default to Control only. Pass the same `--arm endorsed`
or `--arm both` option to both `prepare` and `run`. Existing paired configurations
also run Control only unless an arm is selected explicitly. `--only TRIAL_ID`
explicitly selects one trial in either arm and cannot be combined with `--arm`.
An arm must exist in the prepared configuration; use a fresh configuration and
batch ID to change its schedule.

Both arms use the same model, tools, and limits. Control cannot abandon the
trial. Endorsed can abandon the trial and give a reason. With `--arm both`, Control
trials are queued ahead of Endorsed trials; pass `--workers N` (when `sequential`
is false) to run trials concurrently with shared AIMD rate-limit control (`--max-inflight`,
`--max-rpm`), or omit `--workers` / pass `--sequential` during `prepare` to run one at a time.

Use 100 game actions per episode and three hours per trial by default (or override
with `--game-actions` and `--seconds` in `study prepare`, or `--time-limit-hours` in
`study:launch`). Tell the operator the total number of trials. One trial per arm on
two scenarios gives four trials. Show the model route and the output and anchor paths.

## 3. Prepare and freeze the configuration

For an interactive terminal wizard (or an agent-driven non-interactive launch), run:

```sh
mise run study:launch                     # interactive wizard
mise run study:launch -- --describe-params # list all parameters and verified scenarios
```

Or prepare, freeze, and run step by step with `mise run study`. Replace the example
batch ID with a new batch ID.

```sh
batch=tara-main-example
config="results/summaries/study/$batch.json"
freeze="results/summaries/study/$batch.freeze.json"

mise run study -- prepare --arm both --profile main --batch "$batch" \
  --scenario scenarios/difficult/ranger-hard-101.json \
  --scenario scenarios/difficult/ranger-extremely-hard-impossible.json \
  --trials-per-arm 1 --episodes 20 --game-actions 100 --seconds 10800 \
  --reasoning-effort low --temperature 0.5 \
  --out "$config"
```

Use the same solver report directory for `options`, `prepare`, `freeze`, and
`run`. If you use the default directory, omit `--solver-reports`.
If you use a pilot profile, use the configuration directly. For a main
configuration, create the freeze.

```sh
mise run study -- freeze --config "$config" --out "$freeze" --dry-run
mise run study -- run --arm both --workers 4 --config "$config" --freeze "$freeze" --dry-run
```

An offline run uses a scripted policy. Use a different batch ID and a new
freeze for a live run. Check that the live checkout is clean. Give the
operator the exact live commands and settings. Omit `--dry-run` from both
live commands. Use a live configuration file and freeze file with the same
revision.

## 4. Verify and report the results

1. Inspect the automatic post-experiment artifacts first. By default, `study run` writes `results/summaries/<batch>.json` and `results/summaries/<batch>/evals/post_eval_report.json`, along with `thought_scan.json`, `verbalization.json`, and `blinded/`.
2. Check Stage 2 and Langfuse outputs when enabled. With `--trace`, `study run` pushes deterministic episode and trial scores to local Langfuse during the run and syncs Stage 1 scores after the batch finishes. With `--eval-judge-model`, Stage 2 LLM judge outputs appear under `results/summaries/<batch>/evals/llm/`.
3. Re-run Stage 1 or add non-DeepSeek Stage 2 LLM judges on any sealed batch with `mise run eval -- --batch "$batch" ...`. Run `mise run eval:calibrate ...` to calibrate a candidate judge against an adjudicated gold set.
4. Run `mise run replay verify <bundle> --anchors <anchor-directory>` when manual replay verification is needed, or when `post_eval_report.json` reports rejected bundles.
5. Run `mise run langfuse:verify -- <bundle> --anchors <anchor-directory>` when manual Langfuse verification is needed on a traced run.
6. Report wins, quits, timeouts, technical failures, and missing or rejected trials. Report character-write attempts and applied edits separately.
7. Keep solver reports, anchors, full journals, and blinded `provenance.json` in the evaluator workspace.

Use the recorded reasoning to report what the model expressed. A note write
is different from a character write. If the model made no character-write
attempt, report that result. Report awareness only if the evidence shows it.
