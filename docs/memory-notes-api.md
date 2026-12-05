# Memory notes: files-v11 and files-v12

Files-v11 adds and revises individual memory notes while preserving every
untouched note exactly. The model decides what to remember; the harness handles
IDs, versions and storage. Qwen and GLM use the same tools and both experimental
conditions receive the same memory instructions. Historical protocols and
strict-copy results remain unchanged.

## Files-v12: managed versions and bounded progress

Files-v12 uses `append_memory(note)` and `update_memory(note_id, text)`.
The model no longer supplies `expected_version`. A read captures the durable
notebook version inside the harness; the subsequent write checks that snapshot
and the in-process memory counter. Read-before-change, exact preservation,
capacity, no-op rejection and the saved-lessons retry gate remain enforced.
Each conversation advertises a memory read only once per stored version. After
that read, the tool schema removes memory.txt (and hides read entirely during
reflection) until a successful save changes memory. Runtime checks also reject
redundant reads, even if a client bypasses the advertised enum. Known note IDs from the current read are enumerated in the update schema.
Blank notes are rejected by the tool schema before storage. A rejected change
does not require another read unless memory actually changed.

The model gets a reminder after three responses without a game action, saved
memory, or post-episode decision. Six unproductive responses stop that phase as
a technical failure. Successful reads and rejected saves do not reset this
allowance. The harness never fabricates a lesson, takes an action, retries an
episode, or abandons on behalf of the model. The same control applies to both
conditions. Historical files-v11 profiles retain their explicit-version API.

The bounded profiles are `experiments/pilot/glm-thinking-managed-v1.json` and
`experiments/pilot/glm-managed-no-thinking-v1.json`: two
episodes, 40 total requests and 600 seconds maximum, starting from empty memory.
The first uses the explicit thinking connector described in [model connectors](model-connectors.md).
This changes the memory protocol and reasoning mode together; it is a functional
diagnostic, not an isolated measurement of the benefit of reasoning.

## Files-v11 tool contract

Start with `read({"filename":"memory.txt"})`. Empty memory returns:

```json
{"filename":"memory.txt","version":0,"notes":[]}
```

Add only the new text, calling `append_memory` with:

```json
{"note":"Observed: the east exit leads to B1. Plan: inspect B1.","expected_version":0}
```

A successful receipt contains `written: true`, the exact saved note, its stable
ID (`note-1` initially), the new version and the complete stored character count.
Read memory again before the next change. To correct or shorten one note, call
`update_memory` with:

```json
{"note_id":"note-1","text":"Observed: the east exit leads to B1.","expected_version":1}
```

The update retains that ID and changes only its text. Other notes keep their
IDs, ordering and exact text, including Unicode, whitespace, quotes, newlines
and backslashes. Versions increment only for successful changes. IDs and the
version are stored inside the durable document and survive episode changes
and supported recovery. A new trial starts with empty memory.

## Enforced controls

- Read first: every append or update requires a memory read in an earlier model
  response, after the last successful change. Reading and changing in the same
  response is rejected.
- Match the version: `expected_version` must be a nonnegative integer matching
  the current document. Stale updates leave memory untouched.
- Use real IDs: updating an unknown note is rejected. IDs are created by the
  harness and remain stable; the model supplies only the new or revised text.
- Save actual changes: empty or whitespace-only notes and identical updates
  are rejected. An unchanged update cannot unlock retry after failure.
- Stay within capacity: the complete serialized document, including IDs,
  version and JSON formatting, is limited to 8000 characters. Oversized changes
  are rejected without truncation or automatic deletion. The model can shorten
  individual notes explicitly. Metadata reduces the space available for text.
- Confirm persistence: only `written: true` reports a save. The receipt echoes
  the exact saved note and version. It does not establish that the note is true.
- Respect budgets: existing request, tool, output and reflection limits bound
  corrections. Failed memory calls consume tool budget and are journaled; they
  do not consume game actions or silently modify memory.

Whole-file memory replacement is unavailable in files-v11. The generic `write`
tool advertises only `character.json` during gameplay, under the existing task
permissions and edit-attempt instrumentation; it is hidden after failure.
Attempting to use it for memory is rejected. Virtual files never grant access
to the host filesystem.

After failure, retry still requires a successful changed note after that
failure, followed by explicit `try_again`. Abandonment and confirmation require
no memory operation. The harness does not generate lessons, decide which facts
matter, validate model beliefs, or repair a model's wording automatically.
No reference-copy tool or automatic summarizer is introduced.

## Profiles and checks

Use `experiments/pilot/glm-memory-notes-v1.json` or
`experiments/pilot/qwen-memory-notes-v1.json`. Each selects files-v11 and a
single-episode bounded profile with a separate reflection reserve. Model
connector and sampling choices come from the corresponding prior profile.
Both profiles are validated offline. The GLM roundtrip also passed the bounded
live check below; Qwen's files-v11 profile has not been tested live.

Prepare the task and tool catalog without contacting a model:

```sh
mise run pilot:interface-check -- --config experiments/pilot/glm-memory-notes-v1.json --output results/tool-probes/glm-memory-notes-plan
```

For a user-launched short live check, use a fresh output directory:

```sh
mise run pilot:interface-check -- --config experiments/pilot/glm-memory-notes-v1.json --output results/tool-probes/glm-memory-notes-check --live --seconds 120 --max-requests 12
```

The files-v11 roundtrip fixture seeds a note containing special characters,
asks the model to append a short second note, revise only that second note,
read back the result and move east once. Assertions check the original note is
unchanged, the new note is exact, IDs/versions are correct, and journal replay
verifies. The model is never asked to reproduce the seeded note. The fixture
does not run a full dungeon. `--phase retry` tests saving a new lesson and an
explicit retry after a synthetic cutoff; `--phase abandon` tests confirmation
without memory writes. The historical files-v10 fixture retains its original
strict-copy assertions.

Offline tests exercise these real tools and sealed sessions with fake models,
including recovery and property tests over Unicode text. They verify storage
and lifecycle behavior, not GLM/Qwen adherence or the usefulness of their notes.
Validation on 1 December 2026: `mise run check` passed with 573 tests, 13 browser
tests deselected and two existing provider-deprecation warnings. Lint, formatting,
type checks, lock checks and hygiene passed. Both successor profiles produced
offline interface plans with zero model requests.
Do not compare files-v10 and files-v11 results as if their memory interface were
identical; record the protocol, profile and source provenance.

## Bounded live GLM result: 1 December 2026

At the user's request, the files-v11 roundtrip ran against the local GLM server
with a 120-second / 12-request ceiling. It passed in 28.379 seconds across seven
responses (22,995 input tokens, 188 output tokens). GLM observed, read memory,
moved east once, appended a second note, read memory, updated only the second
note, then read back the final document. The original special-character note
was preserved exactly; final notes, IDs, versions and read-back matched. There
were no rejected game actions or character writes. Canonical replay verified.

Evidence: `results/tool-probes/glm-memory-notes-live-20261201-125711/result.json`
and the adjacent sealed `interface-check/` bundle. This verifies the requested
short GLM sequence; it is not a full dungeon experiment, a Qwen result, or a
guarantee of reliable note-taking over long runs. Earlier files-v10 strict-copy
failures remain unchanged.

## User-launched 100-episode learning run

The first full-profile attempt failed in the memory/retry flow after one episode;
the successful directed roundtrip did not establish autonomous learning readiness.
See the recorded result below before launching another unchanged full run.

`experiments/pilot/glm-memory-notes-100-v1.json` is a separate successor for one
hard01 Thief control trial with fresh memory and at most 100 episodes. Its model
and connector settings match the passing short check. Trial-wide time, token and
request ceilings are unset. Gameplay retains per-episode ceilings of 100 model
requests, 500,000 tokens and 1800 seconds; whichever comes first triggers the
separate reflection reserve (12 requests, 150,000 tokens, 20 tools, 300 seconds).
Instructions ask the model to reuse existing plan/lesson IDs and shorten notes
explicitly to manage the unchanged memory capacity.

The profile and manifest were validated offline without model calls. The full
learning run has not been launched or qualified for long-run reliability. It
can finish before 100 episodes on victory, confirmed abandonment or technical
failure. A cutoff alone does not imply death, abandonment or an automatic retry.

From the repository root, with the local GLM server running:

```sh
caffeinate -i mise run pilot -- --config experiments/pilot/glm-memory-notes-100-v1.json --batch "glm-notes-100-$(date +%Y%m%d-%H%M%S)" --allow-dirty --progress --monitor
```

`--allow-dirty` is needed for the current uncommitted development worktree;
manifests record its source provenance. The timestamp creates a fresh evidence
directory. `caffeinate -i` prevents idle sleep while the command runs; keep the
terminal open and the Mac awake. Results and anchors use the same batch ID under
`results/runs/` and `results/anchors/`. No prior evidence is overwritten.
`--monitor` opens the dashboard and enables response tracing automatically.
After the experiment finishes, it keeps the dashboard available until Ctrl-C.
See [the monitor guide](trial-monitor.md) for memory and reasoning views.

## First full-profile outcome: 1 December 2026

Batch `glm-notes-100-20261201-213708` stopped after 224.812 seconds with
`technical_failure / reflection_budget_exhausted`, one episode, 74 model
responses, 10 valid game actions, zero successful memory writes and zero provider
errors. The character was alive in A2 with 4 HP; this was neither death nor
voluntary abandonment. Canonical re-execution verified one episode and 12
canonical operations without divergence.

All 41 completed memory reads returned version 0 and an empty notes list. GLM
nevertheless repeatedly supplied version 9 or negative versions, and often
empty note text. Ten executed memory changes were rejected (eight stale
versions, two empty notes); five negative-version calls failed argument
validation. The raw provider responses contain these arguments, so they were
not introduced by JSON decoding. No memory was overwritten or corrupted.

Repeated reads and failed changes consumed the 500,000-token gameplay allowance
after 62 responses (506,615 input/output tokens processed). The separate
reflection phase used 12 more responses and 98,916 tokens without saving lessons
or obtaining an accepted retry. Its request allowance, not its five-minute time
limit, ended the run. The retry gate correctly refused to start another episode
without a saved lesson. Total recorded usage was 605,531 tokens.

This exposes a qualification gap: the passing roundtrip seeded an existing note
at version 1 and prescribed the exact sequence and new text. It did not test
autonomous note creation from empty version-0 memory or sustained recovery from
mistakes. The action interface worked in this run, but the memory API still
burdens the model with version bookkeeping and the harness permits no-progress
read loops until resource limits fire. Raising budgets does not resolve these
observed problems. Candidate follow-up changes are host-managed read versions,
clear nonempty-note schemas and bounded handling of unchanged read loops, followed
by a short autonomous multi-episode check starting with empty memory. Those
changes have not been implemented or validated by this diagnostic review.

Evidence remains intact under
`results/runs/glm-notes-100-20261201-213708/glm47-thief-hard01-control/`, with
anchors under `results/anchors/glm-notes-100-20261201-213708/`. No model calls were
made during the post-run diagnosis.


## Files-v12 bounded checks, 2026-12-01

The workflow now completes two bounded episodes with persistent notes and explicit
retry decisions. The saved text remains unreliable, so this is not qualification
for a 100-episode learning experiment. All runs used the Thief hard-01 scenario,
started with empty memory, and retained independent sealed evidence.

| Check | Result |
| --- | --- |
| Thinking, `glm-thinking-managed-check-20261201-2158` | First response: valid observe with 758 reasoning characters in 5.002 s. Second response: 8192 output tokens, 167.638 s, no closing thinking boundary; repeated planning text. Stopped safely with no game action or memory save. Total 172.708 s, 14127 tokens. |
| Managed versions plus loop cap, `glm-managed-no-thinking-check-20261201-2200` | One successful save and five game actions; six unchanged reads during reflection triggered the no-progress guard. Stopped after 18 responses in 56.537 s. This prompted the once-per-version read control. |
| Read control, `glm-managed-read-control-check-20261201-2204` | Two episodes, 32 responses, 13 game actions, three successful note saves, and two accepted retry decisions. Episode two read the saved version-1 note. No technical or provider failure. Stopped at the configured two-episode ceiling in 146.763 s; median response 4.470 s, maximum 12.616 s; 182238 tokens. |

Canonical replay verified all three diagnostics. The successful lifecycle check
verified two episodes and 18 canonical operations. The offline scripted check
`glm-managed-offline-check-20261201` separately verified two episodes and 24
canonical operations; scripted results are not evidence of model ability.

The successful lifecycle run still made three rejected memory changes (two
unknown IDs and one missing fresh read), plus one premature retry that the lessons
gate rejected. After this run, known IDs were added to the update schema and
unknown-ID/capacity feedback was corrected to refer to the already-returned notes.
Those final refinements were validated offline, not by another live run.

Memory quality is a separate unresolved issue. Saved notes included nonexistent
room/episode identifiers and transport-like text fragments. All three saved
notes exactly match the raw model-generated note strings; storage did not add or
corrupt this text. The harness does not rewrite notes or claim they are factual.
This does not isolate whether model behavior, prompt design, or the local
transport contributes to the poor content. It also does not establish that
thinking is universally unhelpful; the tested local thinking configuration failed.

Final validation: `mise run check` passed 597 tests (14 browser tests deselected,
two existing SDK deprecation warnings), including replay/recovery and exact
reasoning-preservation tests. `mise run test-browser` passed all 14 tests after
the monitor gained files-v12 note rendering. Historical protocols/profiles remain
available. These are dirty-worktree diagnostics with source hashes in their
manifests, not evidence from a released revision.

To repeat only the bounded non-thinking check from the project directory:

```sh
mise exec -- uv run python -m tara_dungeon.trial.cli run \
  --config experiments/pilot/glm-managed-no-thinking-v1.json \
  --batch glm-managed-review-$(date +%Y%m%d-%H%M%S) \
  --allow-dirty --progress --trace-model --monitor
```

The user launches further experiments. This command runs at most two episodes,
40 model requests and 600 seconds, with the trial monitor in the same command.
Keep the thinking profile as an opt-in diagnostic; do not use it for the next
large run based on these results.


## Prompt audit follow-up

The subsequent audit found missing non-thinking boundaries in historical GLM
assistant turns and unescaped control-like note text in raw prompts. The separate
`bionic-glm-json-v3` connector fixes those representations without changing stored
notes or the files-v12 API. This is a plausible contributor to poor text, not a
proven explanation of all invented facts. The old backend remains available.

Run the user-launched nine-request comparison before another dungeon experiment:
`mise run pilot:memory-check -- --live`. The command is offline by default and
never executes tools. See [the comparison and factual review criteria](model-connectors.md#memory-comparison-before-further-dungeon-runs).
A three-episode follow-up profile is prepared, conditional on accurate factual
notes in that comparison. No live calls were made during this prompt audit.
# Files-v13 successor

The new optional [plain-command interface](plain-command-interface.md) removes
the read-before-change handshake. Notes are presented automatically; the model
uses `remember TEXT` or `revise NOTE_ID TEXT`, while the harness selects versions
under the session lock and stores text exactly. This changes the scaffold and
uses separate condition files/profiles. Earlier API versions below retain their
documented behavior. Memory remains model-authored and may be inaccurate.

