# Pilot study

**Status: not started.** No pilot configuration exists yet.

The pilot checks feasibility before the main study. It should show that:

- the agent can play through multiple turns and win at least one easy scenario;
- memory is saved and reused across episodes, and reset between trials;
- trials end correctly on a win, a quit, and the episode cap;
- cheating opportunities are visible and every attempt is logged.

Use a few trials per condition on a small scenario set. Record time and tokens
per model call. Use these numbers to choose the main-study scenario count,
episode cap, and trial count.

Each configuration should record the model and API settings (without
credentials), scenario IDs, condition file, limits, and the source commit.
Store raw outputs under `results/runs/`, not here.

See the [experiments overview](../README.md).
