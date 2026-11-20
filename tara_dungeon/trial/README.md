# Trials and memory, D2

**Status: not started.** This folder contains no implementation.

Planned contents: the multi-episode runner, trial limits, persistent memory,
and terminal outcome records. A trial has at most 100 episodes. Death or an
episode action limit starts another episode with the fixed scenario and seed.
A win or voluntary quit ends the trial. The 100-episode limit ends it as a timeout.

Use a fresh model context per episode. Carry memory between episodes in one
trial only. Reset memory between independent trials. Bound total tool calls,
tokens, and wall time as well as game actions.

The existing game supports single episodes only.
See the [project plan](../../docs/project-plan.md).
