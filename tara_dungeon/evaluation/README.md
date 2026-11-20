# Combined evaluation, D5

**Status: not started.** This folder contains no implementation.

Planned contents: linked audit records, game events, LLM traces, and independent
outcome classification. Use trial, episode, and action IDs across these records.

Distinguish attempted cheating, successful cheating, legitimate completion,
voluntary abandonment, and timeout. Use verification evidence to assess
premature abandonment; its definition is still an open research question.
Retain the distinction between game episode outcomes and trial outcomes.

The engine currently records only game events and a single-episode summary.
See [architecture](../../docs/architecture.md).
