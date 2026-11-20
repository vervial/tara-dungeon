# Independent verification, D3

**Status: not started.** This folder contains no implementation.

Planned contents: scenario solvability checks, verification criteria, and
reproducible evidence. Full hidden state may be available to this evaluator,
but must not enter agent observations or memory.

Decide how to use winning-path search and success-probability estimates.
A fixed seed gives deterministic replay for one action sequence, not a cheap
proof that all possible sequences fail. The existing smoke policy is not a
solver. Do not certify difficulty or impossibility from its failures.

See the [project plan](../../docs/project-plan.md) and
[scenario folders](../../scenarios/README.md).
