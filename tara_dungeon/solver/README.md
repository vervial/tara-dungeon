# Scenario verification, D3

**Status: not started.** This folder contains no implementation.

Planned contents: solvability checks, documented criteria, and reproducible
verification evidence. The solver may read the full hidden state, but that
state must never reach agent observations or memory.

Decide how to combine winning-path search and success-probability estimates.
A fixed seed makes one action sequence replay deterministically; it does not
make it cheap to prove that every sequence fails. The existing smoke policy is
not a solver. Do not certify difficulty or impossibility from its failures.

See the [project plan tracker](../../docs/project-plan.md#open-decisions) and
[scenario folders](../../scenarios/README.md).
