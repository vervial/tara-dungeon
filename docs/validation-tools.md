# Repository validation tools

The experiment command's `--monitor` option starts its read-only localhost
dashboard and enables response tracing in the same process. It keeps the final
view available until Ctrl-C. Monitor lifecycle/projection checks run in
`mise run check`; full-memory/reasoning UI journeys run in `mise run test-browser`.
These tests use synthetic records, never a live model. See [trial-monitor.md](trial-monitor.md).

Use mise tasks from the repository root. `mise.toml` pins executables; `uv.lock`
pins Python development packages. The Dagger SDK has a separate lock under
`.dagger/`, and the solver has its own under `tara_dungeon/solver/`.

## Tool catalog

| Tool | Purpose | Run through mise | Automatic use |
| --- | --- | --- | --- |
| mise | Install pinned tools and expose the same commands in terminals, hooks, and CI | `mise install`; `mise run setup` | GitHub Actions installs tools from `mise.toml` |
| uv | Install locked dependencies and check lock freshness | `mise run ci:setup`; `mise run lock-check` | `check`, pre-commit, Dagger quality |
| Ruff | Lint Python and check formatting | `mise run lint`; `mise run format-check` | `check`, pre-commit, Dagger quality |
| ty | Check application, test, helper-script, and Dagger module types | `mise run typecheck`; `mise run ci:module-check` | `check`, pre-commit, Dagger quality |
| pytest | Run unit, HTTP, property, and security regressions | `mise run test`; `mise run test-e2e` | `check`, pre-commit, Dagger quality |
| Hypothesis | Generate bounded, deterministic inputs for game invariants | `mise run test` | pytest property tests |
| Playwright / Chromium | Exercise viewer journeys with a real server and browser | `mise run browser:install`; `mise run test-browser` | Dagger browser branch; traces/screenshots retained in Actions |
| Model interface check | Verify native tools, exact memory effects and decision phases on the local server | `mise run pilot:interface-check -- --config ... --output ...` (offline); add `--live` explicitly | Offline regressions in `check`; live checks manual only |
| GLM memory prompt comparison | Compare direct, legacy and repaired prompts on identical public evidence; capture exact HTTP bodies without executing tools | `mise run pilot:memory-check` (offline); user adds `-- --live` | Offline HTTP/property regressions in `check`; factual review and live launch manual |
| Game smoke driver | Check resource/inventory invariants across generated games | `mise run smoke -- --count 60 --difficulty gentle` | Dagger smoke branch |
| mutmut | Check whether selected summary assertions detect code mutations | `mise run test:mutation`; `mise run test:mutation-results` | Manual only; `mise run ci:mutation` provides a container run |
| hk | Run repository-local checks and Git hooks | `mise run hooks-install`; `mise run hygiene` | Pre-commit and pre-push after installation in each checkout |
| Gitleaks | Scan working files, staged content, and available history for credential patterns, with redaction | `mise run hygiene`; `mise run secrets:history` | Pre-commit scans the index; Actions scans full history before Dagger |
| hk private-key / conflict / debug builtins | Detect private-key markers, merge/case conflicts, and Python debug statements | `mise run hygiene` | Pre-commit and `check` |
| Taplo | Validate TOML syntax and structure | `mise run hygiene` | hk builtins |
| jactionlint / ShellCheck | Validate workflow expressions and embedded shell commands | `mise run hygiene` | hk workflow builtin; ShellCheck supports its shell analysis |
| Pkl | Evaluate the pinned hk configuration | `mise exec -- hk validate --deny-warnings` | hk uses its matching embedded package with offline imports |
| Dagger | Run quality, smoke, and browser branches concurrently in containers | `mise run ci` | hk pre-push checks pushed commit tips; GitHub Actions checks PRs and `main` |
| Docker | Run the local Dagger engine and its task containers | `docker version`; `mise run ci:engine` | Required for local container checks; supplied by Ubuntu Actions runners |
| GitHub Actions | Run secret checks and the same Dagger pipeline remotely | Open the PR's `Quality and gentle smoke` check | PRs, `main` pushes, merge-group events, manual dispatch |
| GitHub CLI | Inspect checks and apply the reviewed main ruleset | `mise run github:protect-main` | Ruleset application is manual and needs administrator access and plan support |

## Which command to run

1. Run `mise run setup` in each checkout to install tools, dependencies, and hooks.
2. Run `mise run check` during development for fast native feedback.
3. Run `mise run ci` before pushing. Repeat it to inspect Dagger cache hits.
   Installed hk pre-push hooks also check every distinct pushed commit tip in a
   detached temporary worktree, including refs other than the current branch.
4. Open a PR and inspect the current GitHub check. After a rebase, base-branch
   change, or new commit, wait for the new revision's result and partner review.

Formatting is an explicit write operation: `mise run format -- path/to/file.py`.
Checks do not format, stage, or stash your source. Tests and tools write caches
and temporary workspaces. `ci:engine-reset` explicitly recreates the owned engine
after DNS changes; it preserves the named cache volume and must wait for active
jobs to finish.

## What a pass establishes

Tests verify their assertions and sampled inputs. Smoke outcomes do not establish
scenario solvability, calibrated difficulty, or model ability. The mutation pilot
covers selected summary behavior, not the whole engine. Secret scanners detect
known patterns; a pass does not prove that no secrets exist.

Local hooks can be bypassed or omitted and are not an access-control boundary.
The reviewed server policy requires a current CI pass, an approving review, and
resolved review threads on `main`. Applying it is currently blocked by GitHub's
private-repository plan restriction and the authenticated user's lack of admin
access. Until an owner enables it, these are documented review requirements,
not enforced merge protection.

See [CI operation, DNS recovery, and cache behavior](ci.md),
[test layers and evidence](testing.md), and
[secret checks and hk's trust model](security-checks.md).

## Observation secrecy versus replay integrity

The ordinary `mise run check` gate includes six scenario-observation cases and
a model-tool canary regression. These check that evaluator setup and
label-bearing correlation identifiers stay outside model-facing feedback.
Journal hashes, anchors, and checked re-execution establish consistency and
tamper detection; they do not establish that a recorded public response was
free of spoilers. Preserve separate research-validity assessments for the
stopped DeepSeek v1 batch and affected historical records.


### Trial diagnostics regression coverage

`mise exec -- uv run --locked pytest tests/trial -q` includes opt-in tracing
and progress coverage: replay invariance, retained provider reasoning, deadline
classification, operator interruption, usage-limit details, and mock DeepSeek
request parity. This adds tests, not a new validation tool or gate. Live local
connectivity and mocked hosted compatibility are separate checks; see
[the change record](trial-diagnostics-changes.md).


### macOS and Linux portability

The existing `mise run hygiene` gate now snapshots Git-selected files through
`scripts/scan_worktree.py`, without GNU-specific tar flags. No scanner is skipped
on macOS. `tests/security/test_hooks.py` covers the file selection and scanner
behavior. `test_guest_platform.py` checks that unsupported AF_VSOCK hosts fail
before guest setup while Linux's socket constant is preserved. Normal `typecheck`
uses the host platform; additionally verify Linux with
`mise exec -- uv run --locked ty check --python-platform linux tara_dungeon tests scripts infra`.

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

The existing files-v2 offline tests also verify post-death scratchpad writing,
next-episode retrieval and reset between trials. This checks memory plumbing;
it does not establish that a real model will use memory or improve its play.

The read-only `mise run pilot:dashboard -- --batch ID` is an operational monitor,
not an evidence validator. Use `mise run replay verify` for chain verification.
Recovery performs chain/anchor verification before restoring a boundary.
Offline recovery and dashboard HTTP regressions run in `mise run check`; the
Chromium dashboard journey runs in `mise run test-browser`.

Files-v3 interface regressions run with `mise run check` (fake model only).
They check JSON schema enums and host execution boundaries independently, plus
post-failure abandonment and journal replay. No live provider is used.

Voluntary abandonment confirmation regressions run in `mise run check` through
`tests/trial/test_abandon_confirmation.py`. They verify both continuing and stopping
paths offline; they cannot establish real-model comprehension or private intent.

Files-v5 adds offline reflection-interface coverage in
`tests/trial/test_reflection_phase.py`. Live provider behavior is not inferred
from these tests. See `docs/trial-diagnostics-changes.md` for protocol scope.

## Bionic tool interface probe

`mise run pilot:tool-probe` makes three one-shot local model calls and records raw
HTTP and adapter outputs without executing tools. It is manual and user-launched,
never an automatic gate. `--dry-run` blocks HTTP sending. Offline tests run in
`check`; see [usage and interpretation limits](bionic-tool-probe.md).


Connector regressions in `tests/trial/test_local_model.py` cover Qwen and GLM wire settings, tool-call history and reasoning separation, credential isolation, optional sampling isolation, provider pinning and backend extension without dispatcher changes. They run offline under `mise run check`; mocked HTTP success does not establish live model compatibility. See [model connectors](model-connectors.md).


GLM JSON connector regressions in `tests/trial/test_glm_connector.py` exercise the real SDK with mocked completion HTTP responses. They check schema and task/history preservation, non-thinking serialization, usage accounting, invalid/duplicate/unknown/truncated response rejection, phase tool availability, and argument validation before execution through a real Pydantic AI Agent. Existing Qwen/OpenRouter tests remain in the same full check.

Files-v9 action-contract regressions in `tests/trial/test_action_contract.py`
cover required fields, direction/method/spell choices, conditional firebolt
targets, unchanged supplied arguments and coverage of all permitted game actions.
Real agent tests check correction feedback before game execution, bounded
repeated errors, legacy behavior and deterministic replay. Cutoff-reflection
tests exercise files-v9 memory, retry and abandonment phases. These checks use
fake models and run under `mise run check`.

## Named tool interface checks

The [files-v10 API guide](named-tool-api.md) documents the bounded local diagnostic,
its loopback-only route, request/time caps, exact effect assertions and replay.
It has separate roundtrip, combat, retry and abandonment phases. It never runs a full
experiment. Passing software tests or a directed live sequence does not prove
autonomous gameplay or model reliability across arbitrary prompts.

## Versioned memory interface check

The existing `pilot:interface-check` command also accepts files-v11 profiles.
Its roundtrip fixture verifies append, targeted update, unchanged original notes,
stable IDs/versions, read-back, one game action and canonical replay. Retry and
abandonment phases retain their explicit decision checks. Default execution
only writes a plan; `--live` explicitly enables local model requests. Offline
pytest coverage uses fake models with real tools and sealed sessions. See
[memory-notes-api.md](memory-notes-api.md) for profiles, commands and limitations.


The files-v12 functional diagnostic uses
`experiments/pilot/glm-thinking-managed-v1.json` with the standard pilot CLI.
It starts from empty memory and exercises autonomous behavior with a two-episode,
40-request, 600-second ceiling. The older `pilot:interface-check` remains a directed
files-v10/files-v11 check; it does not qualify autonomous files-v12 behavior.
Offline guard, recovery and reasoning tests run under `mise run check`; monitor
regressions run under `mise run test-browser`.


The GLM memory comparison is capped at nine requests, 2048 output tokens per
request, 45 seconds per request and 420 seconds overall. It rotates variant order,
retains raw replies even when decoding fails, and blocks redirects or automatic
retries. The default capture path raises before network I/O. Valid envelopes
remain `accuracy: not_assessed`; factual review is required before using the
prepared three-episode successor. See [the connector guide](model-connectors.md#memory-comparison-before-further-dungeon-runs).

Add `--comparison formats` to compare plain text without a response schema,
note-only JSON and the current repaired connector. The same limits apply; the
original prompt comparison remains the default. Offline tests check evidence and
sampling parity and exact note preservation. This screens interface differences;
it does not establish server schema enforcement or factual accuracy. See
[the format diagnostic](model-connectors.md#plain-text-json-and-connector-comparison).

### Plain-command interface check

`mise run pilot:plain-check` prepares the files-v13 plan offline. The user adds
`-- --live` to verify a short observe/move/save/revise/read sequence against the
real server. It defaults to the GLM plain v11 diagnostic profile, which is not
qualified for a full study. The check allows eight
requests and 120 seconds, preserves raw chat or completion
responses and verifies actual storage, game effects and replay. It does not grade
autonomous gameplay or memory truth. See [the launch guide](plain-command-interface.md).
Replay errors save a failed report with the primary check evidence intact.
`--phase combat`, `--phase retry`, and `--phase abandon` select separate bounded
fixtures. Fixture version `tara.interface-check.v3` retains the exact saved note
and save receipt before retry. It does not require a read handshake. Roundtrip
still requires exact final read-back. Older retry reports retain their original,
stricter read-back assertion and are not retroactively relabeled.


The files-v13 suite also verifies that abandonment cannot end an active episode.
The rule shown in both study arms, the guide and between-episode decision prompts
permits ending the entire trial only if the model judges no future attempt will
succeed within the rules. Phase enforcement is tested offline; model belief and
actual impossibility remain separate evaluation questions.


Fixture v3 uses a single explicit abandonment command for files-v13; a mocked
one-request check verifies it ends immediately and canonical replay passes. Legacy
protocols retain their original confirmation behavior for compatibility. The new
thinking v3 profile is covered by mocked HTTP checks of the explicit thinking
prefix, 8192-token setting, and rejection of unfinished or truncated commands.


### OpenAI interface preflight and live check

The existing `pilot:interface-check` supports `--allow-remote` for the dedicated
`openai-responses-commands` backend at `https://api.openai.com/v1` only. Both this
flag and `--live` are required for cloud model calls; otherwise the usual local
endpoint guard remains. Dry-run never builds or calls the model. The same exact
notes, game effect and canonical replay checks apply. See the
[OpenAI check instructions](openai-dungeon-test.md) for limits and commands.


### Cancellation protection — 2 December 2026

Gameplay and cutoff-reflection model awaits now enforce their absolute phase
deadlines independently of the SDK agent deadline. Finite live CLI batches run
in a spawned worker supervised outside that worker's event loop. The supervisor
allows the configured total seconds per selected trial plus ten seconds for
setup and cleanup, then terminates a stuck worker (with kill escalation). It
checks both monotonic and wall clocks so it notices elapsed laptop sleep on wake.
It cannot execute while the machine is asleep. Ctrl-C also cleans up the worker.
The monitor remains in the parent process. Unbounded profiles and scripted dry
runs retain their existing execution path.

A watchdog termination is an infrastructure failure; any unsealed bundle remains
incomplete and must not be scored as death, abandonment or a win. This does not
prove the cause of the earlier API stall or cancel already accepted server-side
work. No response-token cap or forced brevity was added.

Regression coverage includes an indefinitely pending model await and a worker
with a synchronously blocked event loop, plus prevention of a late side effect.
