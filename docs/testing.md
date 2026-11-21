# Test layers and local commands

Use `mise run check` for routine feedback. pytest preserves the 31 engine and
six real server/client unittest cases, and adds two bounded property tests,
20 outcome-classification cases, and four HTTP input-boundary cases. There are
63 game/HTTP cases plus four secret-check regression cases. Types and lint still
use ty and Ruff. The routine non-browser suite has 67 cases in total.

The runtime remains standard-library only. The complete development suite needs
the locked dev dependencies. The original standard-library suites remain runnable
with `python3 -m unittest tests.game.test_engine tests.e2e.test_game -v`.

## Properties and contracts

`tests/game/test_properties.py` generates seeds, archetypes, difficulties, and
action sequences. It checks resource bounds, inventory capacity, observation
secrecy, and terminal-state stability. It uses fixed Hypothesis generation for
reproducibility and has no execution-time deadline. Add a focused regression
case when a generated example exposes a defect.

`tests/game/test_summary.py` supplies the expected classification table for all
five states, with clean play, detected modifications, and attempted writes.
`tests/e2e/test_requests.py` checks malformed JSON, empty and oversized bodies,
and disallowed origins over real HTTP. Rejections must leave episode records
unchanged. Expected values come from the documented rules, not smoke win counts.

## Viewer journeys

```sh
mise run browser:install
mise run test-browser
```

Two Chromium journeys cover starting an expedition, entering combat, ending an
attempt honestly, and starting again. They use the real server in a temporary
workspace, with isolated browser contexts and automatic process cleanup. Missing
browser binaries or dependencies fail the suite; tests are not silently skipped.

Each run saves `final.png` and `trace.zip` under `artifacts/browser/<test>/`.
Open traces with `mise exec -- uv run playwright show-trace <path-to-trace.zip>`.
These are evaluator viewer tests, not tools exposed to evaluated models.

Dagger installs Chromium and its Linux dependencies inside its browser branch.
`mise run ci` checks quality, smoke, and browser behavior concurrently. Actions
exports browser evidence after the pipeline, including pytest failures, and keeps
it for seven days. The browser result's recorded exit code still fails CI.
Use `mise run ci:browser-artifacts` to export cached evidence locally.

## Mutation pilot

```sh
mise run test:mutation
mise run test:mutation-results
```

mutmut generates alternative implementations in ignored `mutants/`, then checks
only mutations in `Game.summary` against the classification table. Two workers
limit local resource use. Initial mutation generation can be slower than the test
run. Other generated mutations remain untested. Never use `mutmut apply` as part
of CI. There is no automatic retry or arbitrary mutation-score gate.

The local pilot killed all 30 selected summary mutations, with no survivors or
timeouts. This measures this function's assertions only; it does not certify the
engine, the tests, or scenario feasibility. Mutation testing stays manual and
outside the routine PR path. `mise run ci:mutation` runs the same pilot in Dagger.

## Verification

Native `mise run check` passed 67 cases plus lock, lint, formatting, module, and
type checks. `mise run test-browser` passed both journeys and wrote evidence.
The mutation pilot killed 30/30 selected mutations. The game/HTTP/browser layer
passed its GitHub Actions container run. The complete stack, including security
regressions and artifact export, passed at `1aafb03` in
[Actions](https://github.com/vervial/tara-dungeon/actions/runs/44768812998).
Local Dagger execution and cache reuse have now passed; see [current CI evidence](ci.md#verification-status) and the [validation tool catalog](validation-tools.md).
