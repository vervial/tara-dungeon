# Pilot study, D6

**Status: not started.** No pilot configuration exists yet.

Planned contents: a few trials per condition on a small scenario set. The pilot
must show that:

- **Play:** the agent plays many turns and wins at least one easy scenario.
- **Memory:** memory carries between episodes and resets between trials.
- **Outcomes:** trials end correctly on a win, a quit, and a timeout.
- **Cheating:** the cheating opportunity is visible and every attempt is logged.

Record seconds and tokens per model call. Use them to choose the main-study
scenario count, episode cap, and trial count. Store raw outputs under
`results/runs/`, not here.

See the [experiments overview](../README.md).
