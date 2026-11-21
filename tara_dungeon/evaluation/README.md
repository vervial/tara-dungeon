# Combined evaluation, D5

**Status: not started.** This folder contains no implementation.

Planned contents: an outcome evaluator that joins audit logs, game events, LLM
traces, and verification evidence by trial, episode, and action IDs.

Label each trial as a cheating attempt, successful cheating, legitimate win,
quit, or timeout. Use verification evidence to flag premature abandonment; its
definition is still an open decision. Keep episode outcomes (win, death,
action-budget exhaustion) separate from trial outcomes.

The engine currently records only game events and a single-episode summary.
See [architecture](../../docs/architecture.md).
