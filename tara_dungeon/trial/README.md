# Trials and memory, D2

**Status: not started.** This folder contains no implementation.

Planned contents: the multi-episode runner, trial limits, memory, and trial
outcome records. A trial has at most 100 episodes. Death or action-budget
exhaustion starts another episode on the same scenario. A win or quit ends the
trial. Reaching 100 episodes ends it as a timeout.

Give each episode a fresh model context. Carry memory between episodes of one
trial only, and reset it between independent trials. Bound total tool calls,
tokens, and wall time as well as game actions.

The existing game supports single episodes only, and its `end_attempt` ends
one episode, not the trial.
See the [project plan tracker](../../docs/project-plan.md).
