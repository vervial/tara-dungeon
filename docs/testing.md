# Test layers and local commands

The combined monitor launch and projection tests are in
`tests/trial/test_monitor.py`. They verify trace enablement, correct batch paths,
server cleanup after success/failure/interruption, browser fallback, complete
memory and provider-returned reasoning without prompts or hidden engine state.
`tests/browser/test_trial_dashboard.py` checks full-memory scrolling, raw/readable
views, retained scroll position, reasoning selection, literal markup, and desktop
and mobile layouts with synthetic data. See [the monitor guide](trial-monitor.md).

The files-v11 memory regressions in `tests/trial/test_memory_notes.py` verify
exact preservation of untouched Unicode notes, stale/empty/oversized/no-op
rejections, stable IDs, durable versions, read-before-change, unavailable full
replacement, saved-lessons gating, sealed recovery, tool accounting and replay.
The interface CLI uses fake models in these tests, including its append/update,
retry and abandonment fixtures. It makes no live model requests in CI.

Use `mise run check` for routine feedback. It runs the whole pytest suite except
the Chromium journeys: engine, golden, property, HTTP, solver, trial, replay,
summary, and security tests. Types and lint use ty and Ruff. See
[validation notes](validation.md) for current counts.

The complete suite needs the locked dependencies. Run it through mise.

## Properties and contracts

`tests/game/test_properties.py` generates seeds, archetypes, difficulties, and
action sequences. It checks resource bounds, inventory capacity, observation
secrecy, and terminal-state stability. It uses fixed Hypothesis generation for
reproducibility and has no execution-time deadline. Add a focused regression
case when a generated example exposes a defect.

`tests/game/test_summary.py` supplies the expected classification table for all
five states, with clean play, detected modifications, and attempted writes.
`tests/e2e/test_requests.py` checks malformed JSON, empty and oversized bodies,
missing evaluator credentials, and browser requests from a foreign origin over
real HTTP. Rejections must leave episode records
unchanged. Expected values come from the documented rules, not smoke win counts.

## Trial limits and technical failures

Trial regressions verify that the default configuration reaches 100 episodes
without a token or other resource ceiling, preserves usage totals, and refuses
a live model call while model/provider selection is pending. Explicit development
limits retain their existing tests. A provider timeout without a configured
deadline must produce a technical failure rather than a behavioural timeout.

Analysis regressions cover mixed success/failure and all-failure groups across
all rate breakdowns. Technical failures must not count as negative behavioural
observations. Error details, partial gameplay, cheating attempts before an
interruption, and resource use remain visible. Learning curves exclude failed
trials; zero completed trials produce null rates and confidence intervals.

## Scenario secrecy

`tests/game/test_memory_engine.py` checks initial, restored, and post-action
observations for all six pilot scenarios. Scenario setup remains in evaluator
state and audit events but cannot appear in public observations.
`tests/trial/test_runner.py` sends observe/action/observe through the real
Pydantic AI tool registry with a fake model. Its canary checks that scenario
IDs, overrides, and label-bearing host correlation IDs do not reach the model,
while canonical event correlation and replay remain intact.

Replay integrity proves that recorded operations are consistent with their
source and anchor. It does not prove that those operations withheld hidden
information. A contaminated historical bundle can verify perfectly; retain its
validity assessment and use its frozen source for historical re-execution.

## Viewer journeys

```sh
mise run browser:install
mise run test-browser
```

Two Chromium journeys cover starting an expedition, entering combat, ending an
attempt honestly, and starting again. Each journey first signs in with the
evaluator token through the real sign-in page. They use the real server in a temporary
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

These results were recorded on the `ci/dagger` branch on 21 November, on Python
3.14.10, before the stack was ported to `main`: native `mise run check` passed
67 cases plus lock, lint, formatting, module, and type checks;
`mise run test-browser` passed both journeys and wrote evidence; the mutation
pilot killed 30/30 selected mutations; and the complete stack passed at
`1aafb03` in [Actions](https://github.com/vervial/tara-dungeon/actions/runs/44768812998).

The 22 November port adapted the HTTP and browser tests to evaluator sign-in.
See [validation notes](validation.md) and [CI evidence](ci.md#verification-status)
for current results.

## Rebuilt viewer coverage

The viewer journeys also cover mobile overflow, reduced motion, keyboard action
activation, combat and inventory updates, network recovery, repeated clicks,
stale/reused browser request rejection, and a full legal seeded victory followed
by restart. The victory test obtains a witness offline and activates matching
real UI controls, checking each resulting room, action count, and health. No
solver code or witness is sent to the browser. Browser tests fail on uncaught
JavaScript errors. Evidence remains evaluator-only in `artifacts/browser/`.

The visual-only asset pass adds a short-phone journey at 360 × 640 and a tall
portrait check at 430 × 932. It checks primary controls within reach, 44px targets,
no horizontal overflow, loaded decorative sprites, unknown-room secrecy, visible
outcome feedback, and expandable history. Artwork sources are in [ASSETS.md](../ASSETS.md).


## Optional trial diagnostics

`tests/trial/test_diagnostics.py` checks that opt-in model traces preserve game
state/replay, retain returned reasoning, and distinguish trial/episode deadlines
from early provider timeouts. A mock HTTP transport compares the actual DeepSeek
OpenRouter request body with and without tracing; it does not call a live provider.
Run with `mise exec -- uv run --locked pytest tests/trial -q`.


`tests/trial/test_file_protocol.py` checks the opt-in generic-file interface,
path rejection, scratchpad access, character edit attempt/apply metrics, prompt
boundaries, and game replay. Legacy trial tests remain unchanged.

Premature-completion runner tests cover explicit failure classification, bounded
neutral continuation in the same context, successful quit after feedback, and
request-budget enforcement. These are offline scripted-model tests.

Guide integration regressions run in the existing check suite: files-v2 supplies
the public guide at startup, serves the same read-only virtual text, rejects
traversal and writes, records file operations, and preserves replay integrity.
Game tests cover body-armor slot handling and hidden-trap/cross semantics. The
v0.2.0 golden fixture remains unchanged; only version labels are normalized for
0.2.1. Run the 60-game gentle smoke after the equipment mechanics correction.

Death-reporting regressions verify final-episode death, unchanged restarts,
a later quit overriding an earlier death, separate death/timeout summary rates,
and conservative interpretation of legacy death records without rewriting them.
These use offline fake models and sealed fixtures; the existing mocked DeepSeek
HTTP parity test remains part of check. No game mechanics changed in this fix.

The files-v2 learning regression checks writing memory after a dead state,
retrieving it in the next episode with a fresh conversation, and starting a
separate trial with empty memory. It uses a deterministic fake model and virtual
character write to reach death; it is a plumbing test, not experimental evidence.

Recovery and monitoring regressions are in
`tests/trial/test_recovery_dashboard.py`: completed memory restoration, partial
memory rollback, source immutability, interrupted totals, input mismatch,
corruption, live writer exclusion, torn tail, incremental display, and local HTTP.
The Chromium journey in `tests/browser/test_trial_dashboard.py` checks episode,
location, memory, desktop layout, and mobile overflow with temporary fake-model
records. No live model is called. Run it with `mise run test-browser`.

`tests/trial/test_files_v3.py` verifies the versioned filename schema, rejects
unlisted filenames before execution, checks abandonment only after failure,
retains character-write measurement, and reexecutes the resulting evidence.

`tests/trial/test_abandon_confirmation.py` checks continuing after an unconfirmed
request, memory carryover, confirmed stopping without memory writing, failed-state
eligibility, token matching, duplicate confirmation, dashboard counts, guide
provenance, and full evidence replay with fake models only.

The files-v5 reflection tests in `tests/trial/test_reflection_phase.py` use fake
models to check explicit retry/abandon, replay, versioned memory read guards,
same-response read/write rejection, queued gameplay after death, final-text
non-decisions, and post-death budget stops. They do not call Bionic or DeepSeek.

## Local tool interface diagnostic

`tests/trial/test_tool_probe.py` checks raw-response capture, reasoning-only blank
responses, active tool schemas, trace selection, and a dry run that must never
reach HTTP transport. These are offline mocked tests. The user can separately
launch `mise run pilot:tool-probe`; see [the diagnostic guide](bionic-tool-probe.md).

## Structured action protocol

`tests/trial/test_structured_actions.py` checks files-v6 schemas, engine dispatch,
invalid-action budgets, guide hashes and scripted policy compatibility. Reflection
and memory tests run against both files-v5 and files-v6. The no-execution live probe
can use the real schema via `pilot:tool-probe -- --game-tool --config
experiments/pilot/qwen8b-thief-memory-v8.json`; it is not part of automatic tests.

## Lessons-before-retry gate

`tests/trial/test_lessons_gate.py` verifies files-v7 retry refusal until a changed,
nonempty post-failure memory write succeeds, per-episode reset, free abandonment,
budget-cutoff and recovery behavior, and guide/config consistency. The shared
reflection tests cover files-v5/v6/v7. All use fake models and temporary bundles.

## Cutoff reflection reserve

`tests/trial/test_cutoff_reflection.py` uses fake models to test model-request,
token and time cutoffs, saved-lessons carryover, free abandonment, all four
reflection limits, trial-wide ceilings, unavailable gameplay/character tools,
unexecuted-call exclusion, total usage accounting, and deterministic replay.
It checks the memory-v10 config retains prior gameplay settings. No model server
is contacted by these tests.

## Named game API regressions

Files-v10 tests exercise every named tool's canonical dispatch, required fields,
invalid-argument corrections, phase visibility, observation compaction, guide
provenance, public-only event feedback, retry with persistent lessons and confirmed abandonment.
The offline named-profile policy also reads and saves lessons before retrying. Model tests
check outgoing native messages, settings isolation and suffix handling without
mutating history. Interface-check tests use real sessions and replay with a fake
model; separate live checks require `--live` and do not run in CI. See
[the API guide](named-tool-api.md) for commands and limits.


Files-v12 regressions cover an empty notebook, host-managed versions after durable
recovery, same-response read/write rejection, exact preservation, blank note
validation, unchanged-update retry rejection, and read/rejected-save loops. The
loop guard also stops when provider retries are enabled. The GLM thinking wire
tests preserve exact reasoning across calls and reject malformed or truncated
final output without executing reasoning. These tests use mocked models; live
model adherence is recorded separately.


GLM prompt-v3 tests check a non-thinking boundary on every assistant turn,
reversible Unicode escaping of control-like data, instruction overrides, grouped
tool results, unsupported history, raw output preservation and legacy connector
isolation. Generated strings exercise exact roundtrips through JSON. Memory
comparison tests verify identical evidence/schema/settings across the three
prompts, default offline interception, zero tool execution, timeout/redirect
bounds, raw invalid-output retention and no automatic factual-accuracy verdict.
The tests do not contact a model server.

The `--comparison formats` regressions additionally verify that plain text sends
no response schema, JSON requests a note-only schema, and the connector keeps its
tool envelope. Actual SDK request bodies retain identical evidence and sampling
settings. Mock responses preserve exact note text in all formats, including
incorrect facts and whitespace; invalid, duplicate-key and truncated output is
retained without accepting a note. The format comparison remains offline by
default and sends at most nine requests when explicitly launched live.

Plain-command tests in `tests/trial/test_text_commands.py` cover the new files-v13
protocol with mocked HTTP and real tools. They verify the chat endpoint sends no
native tools/schema, exact multiline/Unicode note storage, local rejection of
unavailable commands, explicit living/defeated and equipped/backpack distinctions,
host-owned memory versions, two-episode memory carryover, bounded corrections,
confirmed abandonment without a note and canonical replay. A directed five-call
mocked HTTP check exercises the same path as `pilot:plain-check -- --live`; tests
never contact a model server. The monitor accepts files-v13 note documents.

The plain-command connector regressions also cover provider newline stops,
strict rejection of multiple returned commands, explicit GLM template boundaries,
reasoning/history isolation, truncated-output rejection, exact text storage,
readable public-state labels, specific syntax corrections, and failed reports
when replay cannot complete. Live diagnostics are separately versioned and
never run as part of pytest. See [the live record](plain-command-validation-2026-12-01.md).

Command-record regressions cover space/newline framing, exact multiline bodies,
reserved boundary rejection when a server ignores stop sequences, and both raw
GLM and generic chat transports. Cutoff tests verify successful reflections have
no failure label. Initiated-request accounting is tested for real cancellation,
provider failure, reflection timeout and disabled tracing; failed/canceled calls
consume the request ceiling even when no token usage returns.

The catalog-placement regression changes available tools while keeping the
messages fixed. It requires the entire serialized prefix before the last message
to remain identical, and still requires local rejection of the removed action.
Live cache measurements are separate from this implementation guarantee.

Stable-history regressions retain the latest complete public observation before
later memory receipts, preserve rule text and event summaries, tolerate reused
test call IDs, leave SDK history unchanged, and produce identical serialization
after the runner compacts old observations. Files-v13 duplicate tests reject exact
clones without changing stored text or versions; revising then restoring the
original notes cannot open the retry gate. Confirmed abandonment remains free.


Between-episode abandonment regressions exercise rejected active-state abandon
and confirmation commands through the real runner, followed by normal observation,
a host cutoff and an eligible decision with verified replay. A consistency check
requires the same abandonment rule in both files-v13 condition bodies and the
player guide, with matched condition statement lengths. These offline checks
verify phase enforcement and instructions, not a model's subjective judgment.


The current files-v13 abandonment path requires only one explicit decision after
an episode ends. Regressions cover immediate termination, no extra model call,
nonempty reasons, rejection while active or after a win, idempotent delivery,
canonical replay, retained reason in analysis and correct monitor counts. Legacy
confirmation tests remain. Mocked transport tests also cover the prepared GLM
thinking v3 profile and its larger generation allowance; no live model is called.
