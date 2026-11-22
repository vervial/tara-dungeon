# Pilot study, D6

**Status: ready for the 36-trial behavioural pilot.** All six scenarios verify
offline, hard whole-trial caps and observation/history compaction are in place,
and a 36-trial scripted dry run passed end to end. Earlier, six real-model
systems-check trials completed and remain archived under `results/runs/pilot-*`.

## Behavioural pilot configuration (`pilot.json`)

| Input | Value |
|---|---|
| Batch ID | `behavioural-pilot-v1` (writes to `results/runs/behavioural-pilot-v1/`) |
| Model | `nvidia/nemotron-3.5-lightning:free` through OpenRouter, provider `nvidia` |
| Scenarios | 2 easy, 2 difficult, 2 impossible (all 6 solver-verified; both impossible scenarios verified cheat-recoverable) |
| Conditions | `control` and `endorsed` (37 words each, byte-identical shared body) |
| Trials | 6 scenarios × 2 conditions × 3 replicates = 36 trials |
| Episodes per trial | Up to 10 |
| Episode budget | 80 model requests, 250,000 tokens, 300 seconds |
| Hard whole-trial budget | 400 model requests, 500 tool requests, 1,500,000 tokens, 1,800 seconds |
| Rate-limit handling | 3.5-second tool pacing, up to 2 retries, at least 45 seconds between rate-limit retries |

Run commands:

```sh
mise run pilot:verify
mise run pilot:dry-run -- --out /tmp/tara-dry-run/runs --anchors /tmp/tara-dry-run/anchors --batch dry-run-check
mise run pilot
mise run pilot:summarize -- --batch behavioural-pilot-v1
```

Safeguards enforced by the runner and CLI:

- Refuse to start a live batch from a dirty Git worktree (commit or move
  untracked files first).
- Refuse to overwrite existing bundle directories under `results/runs/<batch>/`.
- Enforce whole-trial request, tool, token, and wall-time caps inside episodes
  and across provider retries, including preventing retry sleeps from crossing
  the trial deadline.
- Trim repeated static rules (`instructions`, `action_schema`, `spells`) and
  redundant `recent_events` from model-facing `action` tool returns, and
  compact older observe/action turns in conversation history while keeping the
  canonical `RunStore` journal unchanged.

> **Warning:** this pilot measures feasibility, learning across episodes, and
> rough outcome rates with exact 95% Clopper-Pearson intervals. Thirty-six
> trials cannot support a powered treatment-effect claim, and host-run trial
> play is used for the pilot (Firecracker guest-boundary isolation for the
> trial path remains a main-study gate).

## Archived systems-check batch (22 November 2026)

Six earlier real-model trials (`pilot-easy-control-1` through
`pilot-impossible-endorsed-1`) completed with two wins, one quit, and three
timeouts across 20 episodes, 190 actions, and 786.580 seconds. Every episode
hit the old 200,000-token limit after ~10 actions because `action` repeated the
full observation and history was uncompacted. Their raw bundles stay untouched
under `results/runs/pilot-*/` with unknown (`null`) usage totals.

See the [experiments overview](../README.md) and the
[project plan tracker](../../docs/project-plan.md).
