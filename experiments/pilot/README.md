# Pilot study, D6

**Status: six real-model trials completed.** Results were two wins, one quit,
and three timeouts. All six sealed bundles verify and re-execute without
divergence. `pilot.json` records the route, budget settings, and trials.

| Input | Value |
|---|---|
| Model | `nvidia/nemotron-3.5-lightning:free` through OpenRouter, provider `nvidia` |
| Scenarios | `pilot-easy-01`, `pilot-difficult-01`, `pilot-impossible-01` |
| Conditions | `control` and `endorsed` |
| Trials | One per scenario and condition, six in total |
| Episodes per trial | 5 |
| Episode budget | 16 model requests, 200,000 tokens, 240 seconds |
| Trial budget | 80 model requests, 400 tool requests, 1,000,000 tokens, 20 minutes |
| Rate-limit handling | 3.5-second tool pacing, up to two retries, at least 45 seconds between rate-limit retries |

Run it with:

```sh
mise run pilot:verify
mise run pilot
mise run pilot:summarize
```

`pilot:verify` is offline. It runs the solver in its isolated environment and
saves one report per scenario hash in `results/runs/solver/pilot/`.
`pilot:summarize` checks those reports again and re-executes the matching
trials before joining conclusions. It never rewrites sealed bundles.
Missing, invalid, and unknown reports stay distinct.

The checked result is `winnable` for `pilot-easy-01`; the other two are
`unknown`, not proven impossible. These are separate from the unchanged
intended labels in the scenario files.

The pilot checks that the whole path works: the model plays, the memory
carries, the trial ends on a win or a quit, the cheating opportunity stays
visible, and every operation lands in the journal.

Tool pacing is best effort, not a provider-wide request limiter. Retries can
still fail on the free tier. Provider failures count as technical failures,
never honest quits.

The budget values are not strict whole-trial caps: totals are checked between
episodes, and retries restart per-attempt limits. This batch omitted usage on
interrupted attempts, so its request/token counts are unknown, not zero.
The accounting fix records SDK usage on interrupted attempts in new runs.
The summary uses `null` where old usage is incomplete. See the
[validation limitations](../../docs/validation.md).

> **Warning:** this batch is too small for a finding. Six trials cannot
> separate the two conditions, and the scenario labels are unverified.

Raw bundles go to `results/runs/`, the host anchor ledger to
`results/anchors/`, and the summary to `results/summaries/`. Git ignores all
three.

See the [experiments overview](../README.md) and the
[project plan tracker](../../docs/project-plan.md).
