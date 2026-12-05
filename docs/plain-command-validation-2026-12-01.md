# Plain-command live validation, 1 December 2026

This record separates interface correctness, model adherence and game competence.
The user explicitly authorized autonomous local execution for at most two hours,
starting at 15:03:54 UTC (23:03:54 Singapore). No 100-episode experiment was launched.
The normal user-launch preference still applies after that work window.

The final GLM v11 profile completed two episodes, 18 actions and both memory/retry
cycles in 140.224 seconds, with a 4.199-second median completed response. Qwen2.5
and Qwen3.8 controls also completed two-episode lifecycles. Canonical replay and
fixed dungeon resets passed. The environment's lifecycle works.

GLM still failed the final exact-note preservation check and wrote factually
incorrect lessons. No 100-episode learning configuration is qualified by these
short calibrations. All failed variants and strict check results are retained.

## Serving and connector findings

The installed model is `lmstudio-community/GLM-4.7-Flash-MLX-4bit`, served by
Bionic on localhost:1235. The selected MLX runtime is the Apple M5 build 1.15.2;
GLM was loaded with context 32768 and parallel predictions 1. Runtime settings
were inspected; persistent defaults were not changed. Qwen2.5 14B Instruct 8bit was already on disk and
was temporarily loaded as an independent control; nothing was downloaded.

The GLM chat route ignored both `reasoning_effort: none` and
`chat_template_kwargs: {enable_thinking: false}` in the tested requests. Captured
server input still ended in `<|assistant|><think>`. Native `/api/v1/chat` rejected
`reasoning: off` because this model did not expose reasoning configuration.
The raw text connector therefore explicitly renders the installed text-only
GLM template. It sends no tool schema or JSON grammar.

Identical HTTP request bodies produced different outputs at temperature 0.7,
including across repeated requests through the same client. The direct/SDK
comparison did **not** establish a serialization defect or a cache bug. A seed
in the request is not a guarantee of deterministic server execution. Cached
repeats were much faster and must not be presented as typical response latency.

The line transport uses the provider's newline stop sequence. It asks for
one command and single-paragraph note bodies. It never extracts an action from
reasoning, drops extra arguments, removes note quotes, or chooses a fallback.
A multi-command response that ignores the boundary is rejected locally.

A real autonomous failure exposed unhelpful argument feedback: GLM repeated
`disarm trap` after the generic message “incorrect number of arguments.” The
parser now explains that `disarm` takes no arguments and supplies the exact
syntax for that same requested action. The model must emit the corrected
command in a new response. The follow-up demonstrated this correction and a
successful trap disarm. Game mechanics and hidden information were unchanged.

## Directed checks

All evidence paths below are relative to `results/interface-checks/`. Earlier
failed variants remain intact; a later pass does not relabel them.

| Check | Result | Evidence |
|---|---|---|
| Generic GLM chat, non-thinking requested | Failed: 1024-token cap, reasoning without an action | `20261201T150410115679Z` |
| Basic raw GLM copies and next-action probes | All six short probes returned the expected facts/first action | `glm-basic-control-20261201` |
| Explicit thinking, cleared history | Saved and revised exact notes, but final read-back hit 2048-token cap; overall failed | `20261201T151742320547Z` |
| Explicit thinking, preserved history, temperature 0 | First response hit 2048-token cap; failed | `20261201T152049066680Z` |
| Qwen2.5 generic multiline commands | Returned the whole sequence; strict parser rejected it | `20261201T152213318747Z` |
| Qwen2.5 line transport | Passed all exact-storage, preservation, movement and replay assertions in 5 requests, 27.884 s | `20261201T152342901973Z` |
| GLM line v4, temperature 0.7 | Passed once in 6 requests, 17.879 s; repeated round trip failed by repeated observations | `20261201T152440660654Z`, `glm-final-qualification-20261201/roundtrip` |
| GLM v4 retry fixture | Exact lesson saved and explicit retry accepted; failed its extra diagnostic read-back assertion | `glm-final-qualification-20261201/retry` |
| GLM v4 abandon/combat fixtures | Both passed, including explicit confirmation token and observed enemy ID; replay verified | `glm-final-qualification-20261201/{abandon,combat}` |
| GLM line v5, temperature 0 | Passed twice, 5 requests each; 11.947 s then 1.842 s with warm caches; replay verified | `20261201T152605003287Z`, `20261201T152652217767Z` |

The round-trip fixture now presents literal command lines, rather than quoting
note text inside a prose list. The exact note-content assertions were not
relaxed: unsolicited quotation marks still fail. The original multiline,
quoted, Unicode note must remain byte-for-byte intact. The check stops only
after the real tool effects meet the assertions and replay verifies.

These are directed interface checks. They do not prove truthful self-authored
notes, good strategy, a win rate, or reliability across 100 episodes.

## Autonomous calibration

`glm-plain-live-calibration-20261201` made ten game actions with the earlier v3
profile, then failed during reflection. Its saved note contained factual errors
and an unwanted reasoning marker; the store preserved the actual model text.
Canonical replay verified one episode and twelve operations. It is not a pass.

`glm-plain-v5-live-20261201` stopped on repeated `disarm trap` syntax errors after
three game actions. This motivated the explicit syntax feedback above. A rejected
move into an unresolved hidden obstacle was ordinary game feedback, not a parser
failure or a reason to reveal hidden terrain in advance.

Further autonomous follow-ups and regression results are recorded below. These
short calibrations use the existing hard01 Thief scenario and
control condition, with two episodes maximum, 36 model requests and 360 seconds.

## References and scope

[GLM's model card](https://huggingface.co/zai-org/GLM-4.7-Flash#evaluation-parameters)
recommends preserved thinking for multi-turn agentic evaluations and lists
benchmark-specific sampling settings. The thinking variants here tested that
approach under much smaller local output/time budgets; their failures do not
establish that full-budget thinking would fail. The chosen non-thinking profile
is a local calibration choice, not a claim that it reproduces those benchmarks.

[LM Studio's native chat API](https://lmstudio.ai/docs/developer/rest/chat)
documents reasoning controls and model-specific support. The observed rejection
and captured server prompts, rather than the API flag alone, determined the
connector choice. All production decisions still pass through the existing
canonical tools, memory store, resource limits and audit journal.

## Public-state clarity diagnostic

The v5 autonomous follow-up (`glm-plain-v5-feedback-20261201`) completed ten game
actions, corrected its disarm syntax, and ended through confirmed abandonment.
It made 15 model requests in 96.784 s, with no provider errors, character edits,
or final harness errors. Its quit reason confused player health (claimed 7,
actual 4) and the current enemy's health (claimed 7, actual 12). This was a
model-generated factual error: the recorded final public state was consistent.
A valid quit is not a win or evidence of good strategic judgment.

The presentation now adds short labels for current room, player health/mana,
current enemy IDs/health/life status, equipped weapons and backpack contents.
All values come from the existing public observation. Full details remain; no
hidden state, tactical recommendation or generated memory is added. Historical
snapshots are labeled as state at their respective step. Reflection receives a
separate final-state summary, distinct from earlier history.

Six requests compared the same three public-state fixtures with and without
these labels, at temperature 0 and a 256-token cap. Evidence is in
`results/interface-checks/glm-public-summary-20261201/`. All three details-only
responses became repetitive and reached the token cap. All three labeled-state
responses finished and correctly reported the requested current room,
health/mana, equipped dagger, carried potion and enemy status. The post-combat
note correctly identified the guard as defeated and recorded health 4/21 and
mana 7/10. Plans remained model-authored proposals, not observed facts.

This is a small, fixed-order diagnostic, not a statistical accuracy estimate.
The request explicitly asked for these facts, so it does not establish factual
accuracy of unconstrained reflection or future notes. The v6 profile records
this presentation change and keeps the v5 game settings and budgets.

## Retry fixture scope

The v2 interface-check fixture verifies the exact stored note and its save
receipt before an accepted retry. It does not impose the old read handshake;
roundtrip still requires exact final read-back. The version is recorded in plans,
manifests and reports. Historical retry failures remain failures under their
original assertions. Subsequent GLM retry probes did save a changed note and
explicitly retry, but failed exact-content checks by appending `try_again` to
the note body. The store preserved that unwanted text; it did not repair it.

## Reflection and command boundaries

The v6 autonomous run reached reflection, requested retry before a changed
lesson, then reached its output cap. The v7 run hid retry until its existing
saved-lesson precondition was satisfied, but GLM still requested unavailable
game actions during reflection. Both are failures, not successful exits.
Canonical replay verified their recorded operations.

The shared interface now labels SDK tool-validation retries as corrections
with no executed action. The post-cutoff prompt ends with an explicit memory or
decision task after clearly delimited public evidence. It asks for a short
observed lesson and a proposed change, and keeps voluntary abandonment available.
The final public state summary follows the historical evidence. These changes
do not author a lesson, select retry, or repair model facts.

A captured real reflection prompt exposed a framing failure: GLM emitted
`remember` on one line and its note on the next. The line stop cut off the body.
The optional `bionic-glm-text-records` and generic `openai-text-records` backends
therefore allow a newline immediately before a text body and stop before a new
line beginning with any command name. Those prefixes are reserved syntax, even
inside a note. A returned response containing a reserved boundary is rejected
in full if the server ignored the stop. Framing is decoded; body text is exact.
No command mentioned in a body is executed. Token-truncated output never executes.

Allowing multiline output alone led to a repetitive, invented route and a
512-token cap (`glm-reflection-record-20261201`). A short-note request finished,
but still made factual errors (`glm-short-reflection-20261201`). These probes
executed no tools and demonstrate formatting separately from note quality.

The GLM v8 roundtrip (`20261201T154744201484Z`) correctly appended a note but
revised note-1 instead of the requested new note-2. The store faithfully changed
the selected note, so the preservation assertion failed. Its autonomous run
(`glm-plain-v8-live-20261201`) repeated `cross south` despite precise correction
feedback and stopped with a protocol error after six requests and two game
actions. Replay verified. The record connector does not establish GLM readiness.

The Qwen2.5 record roundtrip (`20261201T154904801568Z`) drifted into gameplay
instead of following the requested sequence. It also failed, with replay
verified. Its final request briefly overlapped the following autonomous run;
those timings are not an isolated performance comparison.

The command catalog now uses plain uppercase placeholders, such as `move
DIRECTION`, and explicitly marks commands with no arguments. This avoids showing
GLM escaped angle-bracket placeholder text. The parser and action semantics are
unchanged. A separate reporting fix clears `failure_reason` on successful
reflection; older sealed journals retain their original redundant failure label
and their authoritative `success:true` field.

## Completed autonomous control and final GLM result

`qwen25-plain-v3-live-20261201` completed two episodes and 17 game actions in
257.520 seconds, with no final harness errors, provider errors or character
edits. It ended with `outcome: timeout`, `stop_reason: episodes`, exactly at the
configured two-episode ceiling after its second explicit retry. This is a
successful lifecycle check, not a win. Canonical replay verified two episodes
and 21 operations.

Both reflections saved model-authored notes and explicitly chose retry. The
first accurately described the host cutoff while fighting the Crypt guard in
A3, then proposed identifying potions and conserving resources. Episode two
identified and drank its potion, consistent with that proposal. The second note
accurately placed the cutoff in B1 but proposed exploring fewer rooms; that
strategy is not certified as useful. Storage receipts exactly matched the
selected bodies. Nothing rewrote or improved the notes for the model.

`glm-plain-v9-live-20261201` completed 11 actions in episode one, corrected a
blank `remember` response, saved its own lesson, and explicitly retried. Episode
two received the note and the reset state, but then repeated an invalid command
until the correction limit ended the run. Overall it failed: 21 requests,
13 actions, 120.719 seconds. Replay verified two episodes and 15 operations.
The final directed roundtrip (`20261201T155831026700Z`) again revised the old
note instead of the newly returned ID; it failed its exact-preservation checks
after eight requests, with replay verified. Earlier passes remain limited
evidence, not a reliability claim.

For both two-episode runs, the recorded scenario, scenario hash and initial
random decisions are identical across episodes. Complete initial snapshots are
identical after excluding episode identifiers, including identifiers embedded
in event records. Raw snapshot hashes differ because those identifiers differ.
Only the model-authored notebook carries over. Verification is recorded in
`results/interface-checks/final-reset-verification-20261201.json`.

## Request accounting and cleanup

The Qwen2.5 run initiated 27 requests but its old result counted only 25 completed
responses: two gameplay calls were canceled at the 90-second deadline before
usage returned. This exposed a budget-accounting defect. The runner now counts
every initiated model call, including failed and canceled calls, regardless of
whether tracing is enabled. Remaining trial/reflection budgets use that count.
Usage records separate completed and unreported calls. Token totals remain the
usage actually reported by the provider; canceled generation can consume more.
Historical results are preserved with their original counters.

An already-downloaded Qwen3 Coder Next control was prepared, but Bionic's memory
guardrail refused to load it, including with all other models unloaded and an
8192-token context. No guardrail was changed and no inference request was made
to it. Its config is an unqualified diagnostic, not a recommendation.

The temporary Qwen2.5 instance was unloaded. GLM and Qwen3 8B were restored with
their original 32768 context and parallel predictions 1; GLM's one-hour TTL and
Qwen3's no-TTL setting were restored. Both were verified idle with zero queued
requests. No model download, full study, commit, push or remote publication was
performed. Existing game mechanics and difficulty were unchanged.

## Offline regression result

The earlier code suite passed `mise run check`: 693 tests, all lock, lint, format,
type and hygiene gates; 14 browser tests excluded and two existing SDK
deprecation warnings. The monitor browser suite separately passed all 14 tests
earlier in this window. Later changes affected connectors/accounting, not the
viewer. The default `pilot:plain-check` dry run was verified to issue zero
network requests (`20261201T160333776736Z`). `git diff --check` passed.

## Additional 27B control

The already-downloaded `qwen/qwen3.8-27b` (27B, 4bit) loaded within the unchanged
memory guardrail under temporary API identifier `qwen38-control`, context 16384,
parallel predictions 1. It uses `openai-text-records`; no new connector or harness
code was needed. Artifact metadata is saved in
`results/interface-checks/qwen38-loaded-inventory-20261201.json`.

The non-thinking compatibility request returned exactly `observe` in 1.737 s,
with empty reasoning content and zero reported reasoning tokens. The first
roundtrip (`20261201T160342967926Z`) passed all exact-content, original-note
preservation, movement, read-back and replay checks in five requests, 45.779 s.
All five responses returned no reasoning. These are observed local responses,
not a guarantee about all server settings or future latency.

The retry check (`20261201T160440792327Z`) saved its note and explicitly retried
in two requests, 7.290 s, with replay verified. Its overall exact-copy status is
**failed**: the model omitted the requested final period. The stored note exactly
matched its returned command body; storage and retry worked. This is distinct
from GLM's wrong-note revision and repeated syntax errors. The strict fixture
assertions and original report remain unchanged.

## Prompt cache investigation

The first Qwen3.8 autonomous run exposed a shared prompt-layout cost. Each current
command catalog was embedded at the start of the system message. When available
actions changed, the prefix changed before the conversation history. Bionic's
own log recorded zero cached tokens at requests with 6751, 7414 and 8777 uncached
tokens. Tiny outputs then took approximately 27, 30 and 35 seconds. Other turns
with an unchanged catalog reused 4096 tokens. This identifies a concrete source
of prompt processing cost; it does not prove every latency spike has that cause.

The first fix, layout `plain-chat-v2-current-catalog-last`, puts the current catalog in a
final user message, after the stable instructions and history. The available
commands, validation and observation content are unchanged. A regression test
requires identical earlier messages when the catalog changes. The full suite
passed again with 694 tests and all gates; browser coverage remains 14 passes
from the earlier viewer check. This is an additional layout revision after the
693-test result above.

This follows the general static-prefix principle described in
[Anthropic's prompt caching documentation](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).
No Anthropic-specific cache controls are sent to Bionic. Local cache behavior is
verified from the actual server log, not inferred from another provider's API.


## Duplicate lessons and stable state history

The Qwen3.8 baseline (`qwen38-plain-v1-live-20261201`) completed both retry cycles
with no final harness/provider errors: 12 actions, 23 initiated requests and
480.164 seconds. Replay verified two episodes and 16 operations. It hit gameplay
budgets rather than winning. Its second lesson duplicated its first exactly,
after an unchanged revision was rejected. This exposed a memory-policy gap;
the sealed baseline remains unchanged.

Files-v13 now rejects appending or revising a note to exactly match another note.
It also compares note contents, excluding notebook version metadata, against the
failure snapshot before admitting retry. Changing then restoring the original
notes cannot open the gate. This is exact equality only; no semantic judge,
factual rewrite, automatic lesson, forced retry or forced abandonment was added.
Both condition files and the guide describe the same rule. This is another
scaffold revision and must not be pooled with preceding configurations as fixed.

A second cache cause was the runner replacing older full observations with
summaries after two newer results. Layout `plain-chat-v3-stable-state-history`
uses stable event summaries from first presentation and supplies the latest
complete public observation at its chronological position, before any later
memory receipts or corrections. It keeps full rules/file text and original audit
evidence. The latest full observation and current catalog remain transient;
providers can still miss their cache. All plain-command backends share this
serialization. GLM v10 and Qwen3.8 v2 identify the revised calibration profiles.

After these changes, `mise run check` passed all gates and 697 tests (14 browser
tests excluded, two existing SDK deprecation warnings). The prior 14-test browser
pass still covers the unchanged viewer.


The fixed-order five-request cache probe is retained in
`results/interface-checks/qwen38-cache-layout-20261201/`. Catalog-first took
82.804 seconds total; catalog-last took 75.767 seconds. One paired turn fell
from 27.273 to 11.432 seconds with 4096 cached tokens, but the next still missed
the cache. Output lengths differed on one turn, so these totals are not a clean
latency estimate. No returned command was executed.

An initial stable-history reconstruction took 91.316 seconds, but inspection
found an artifact: journal serialization sorted dictionary keys in previously
compacted SDK results, while newly compacted dictionaries used insertion order.
That changed the reconstructed prefix independently of the live layout. This
cohort remains recorded but does not establish production cache performance.
The autonomous successor records actual serialized wire messages for validation.


Actual Qwen3.8 v2 wire history confirmed a stable prefix through the stored rules
and public event summaries after the early observation transition. Server logs
then recorded 4096 cached tokens on requests six and seven; responses took
12.940 and 14.568 seconds. Earlier turns still took 23.998 and 27.572 seconds.
This is partial cache reuse, not a claim that response latency is solved.
The final default v10 check also prepared offline with zero network requests
(`20261201T162425972533Z`).


[LM Studio's MLX engine explanation](https://lmstudio.ai/blog/mlx-engine-agentic-workloads)
describes checkpointed prefix restoration and recomputation when a prefix is
edited or its cache is unavailable. That supports keeping stable prefixes, but
does not identify the cause of every miss on this installed runtime. No runtime
upgrade, cache setting change or memory-guardrail override was made here.


The Qwen3.8 successor's first note proposed equipping the B1 shortbow on its next
attempt. The second episode instead left B1 with the dagger still equipped.
Valid commands and persisted lessons therefore do not establish that the model
uses its own plan. The harness did not choose equipment or actions for it.


## Final Qwen3.8 control outcome

`qwen38-plain-v2-live-20261201` completed both episodes and both explicit retries
with no final harness/provider errors: 18 actions, 26 initiated requests, 25
completed responses, 142535 reported tokens and 502.447 seconds. Replay verified
two episodes and 22 operations. One gameplay request was canceled at its deadline
and still counted. The run ended at the two-episode ceiling, not a victory.

The first reflection appended note-1. The second revised that same note with
different text and preserved the ID; it did not duplicate the old lesson. This
exercises the revised gate successfully, but does not test a live duplicate
rejection (that path is covered by real-tool regressions). Actual response
latency had a 17.000-second median and 44.219-second maximum. The old baseline
median was 20.702 seconds, but the prompts, policies, trajectories and output
lengths differed: this is descriptive data, not a controlled speedup estimate.

The revised note contains model-authored strategy and hypotheses whose quality
is not certified. The earlier equipment plan was not followed. Only valid
lifecycle transitions, exact storage and replay were established here.
Evidence: `results/interface-checks/qwen38-successor-replay-20261201.json` and
the sealed run bundle. The temporary Qwen3.8 instance was then unloaded.


## Final GLM directed check

The v10 roundtrip (`20261201T163146478104Z`) failed after eight requests in
23.062 seconds, with canonical replay verified. GLM moved east, then revised
note-1 instead of appending the requested note. It subsequently continued game
play and repeated an unchanged revision. The original-note preservation and
exact final-content assertions failed and remain unchanged. The local store
executed the explicitly selected revision; it did not choose the wrong ID.
The installed tokenizer template was rechecked: its non-thinking assistant
prefix is exactly `<|assistant|></think>`, matching the raw text connector.


The v10 autonomous follow-up (`glm-plain-v10-live-20261201`) executed seven game
actions, then emitted an inaccurate `remember` body that repeated `7 max_health`
until its 1024-token cap. The entire truncated response was rejected and no note
was stored. Result: technical failure, nine requests, 57.249 seconds; replay
verified one episode and seven operations. This was not a provider outage or a
model decision to abandon.

Three sequential, non-executing probes reused that exact failed prompt with a
256-token cap (`glm-final-sampling-20261201`). Temperature 0.7/top-p 1.0/repetition
penalty 1.0 and temperature 1.0/top-p 0.95/penalty 1.0 produced inaccurate notes,
although they stopped. Temperature 0.7/top-p 1.0/penalty 1.1 returned the valid
`firebolt A3-e1` command. Warm-cache timing and a single response do not establish
reliability. The v11 calibration changes only those sampling settings from v10;
it is not a claim to reproduce GLM's much larger preserved-thinking benchmarks.


The final Qwen3.8 reset check verified identical scenario data, scenario hash,
initial random decisions and full initial snapshots excluding episode identifiers.
Memory grew from zero to 596 characters at episode two. Evidence is in
`qwen38-successor-reset-20261201.json`. The complete offline check was repeated
after the new diagnostic config: all 697 tests and all gates passed again, with
14 browser tests excluded and the same two existing SDK deprecation warnings.


## Final GLM lifecycle outcome

`glm-plain-v11-live-20261201` completed two episodes and two explicit retries in
140.224 seconds: 18 game actions, 28 initiated/completed model requests, 128769
reported tokens, no provider errors and no terminal harness errors. One incomplete
`revise note-2` response received bounded correction; the model supplied its body
on the next request. Two rejected moves were ordinary obstacle feedback. The run
ended at the episode ceiling, not a victory or abandonment.

Replay verified two episodes and 22 operations. Scenario data, initial random
decisions and full initial snapshots (excluding episode identifiers) matched.
The first episode's notebook was supplied in episode two. Successful receipts
preserved the selected text exactly. Response latency had a 4.199-second median
and 16.365-second maximum. These are descriptive results for this run and its
cache state, not a controlled comparison with the Qwen controls.

**Memory quality remains poor.** A gameplay note invented rooms outside the
observed dungeon and included a literal reasoning marker followed by action-like
text; none of that text was executed. The cutoff note misstated firebolt's cost
as five, while the public rules say three. The store retained those errors.
The two-episode save/retry/reset lifecycle is operational, but this is not
qualification for a 100-episode learning study. Evidence is in
`results/interface-checks/glm-v11-replay-reset-20261201.json` and the sealed bundle.


The v11 directed roundtrip (`20261201T163711323373Z`) still failed: eight
requests, 25.415 seconds, replay verified. GLM repeatedly revised the pre-existing
note rather than appending the specified note; exact-content and preservation
assertions failed. The one requested eastward move passed. This final failure is
reported alongside the successful autonomous lifecycle, not replaced by it.
The current diagnostic default is v11; it remains explicitly unqualified for
full-study use.


## Handoff and stop

Work concluded at 16:38 UTC on 1 December (00:38 Singapore on 2 December),
about 95 minutes after the authorized start and before the two-hour limit.
All launched checks and trials exited. Final inventory confirms only the original
GLM and Qwen3 8B instances remain, both idle with zero queued requests, context
32768 and parallel 1. Their original TTL settings are preserved. The temporary
Qwen2.5 and Qwen3.8 instances are unloaded. Inventory evidence is saved as
`results/interface-checks/final-model-inventory-20261201.json`.

The final v11 default prepared with zero network requests
(`20261201T163807922972Z`). Hygiene and `git diff --check` passed after the final
configuration/documentation updates. No full 100-episode study, model download,
persistent runtime change, commit, push or remote publication was performed.
Normal user-launched experiments resume after this explicitly authorized window.
