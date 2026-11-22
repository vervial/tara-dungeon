# Validation notes

This page records what has been tested in the game, with dates, and lists the
known issues. Read the current state and known issues first. The dated log
below keeps the detailed results in order.

## PR 16 CI failure and stranded hook port: 22 November 2026

GitHub run `44966870174` failed at test collection: `tests/analysis/test_solver_evidence.py`
and `tests/trial/test_runner.py` could not read `/src/scenarios/pilot/pilot-easy-01.json`.
The Dagger module copied only an include list of folders, without `scenarios/` or
`experiments/`. Host checks passed because the full checkout has both folders.

Nothing ran Dagger before the push. The pre-push gate from PR #6, with the
secret scans from PR #5 and the extra test layers from PR #4, had merged into
`ci/dagger` after `ci/dagger` had already merged into `main`, so it never
reached `main`. Local Dagger had also stopped working: the long-running default
engine kept a stale DNS route after a network change. Restarting it reproduced
the GitHub failure exactly.

Changes:

- Dagger now copies the whole repository minus its ignore list, which also
  excludes evaluator-only `results/anchors` and `results/summaries`.
- The PR #4–#6 stack is ported to Python 3.13: the pre-push gate, project
  engine DNS handling, hk builtins and secret scans, the `main` ruleset script,
  property, HTTP-boundary, browser, and mutation layers. HTTP and browser tests
  now authenticate as the evaluator.
- The working-tree secret scan covers only files Git would include. It found 15
  redacted matches in Git-ignored local files (`.env`, `infra/langfuse/.env`,
  the Firecracker cache, a VM boot log); none were tracked. A regression test
  shows a force-added ignored file is still caught.

Results:

- `mise run check` passed 279 tests (2 browser tests deselected), plus locks,
  lint, formatting, types, the Dagger module check, and hygiene.
- `mise run ci` passed in 123.5 seconds on the recreated project engine:
  quality (279 passed), 60 gentle seeds (33 wins, 21 deaths, 6 active), and
  both Chromium journeys.
- The pre-push gate, fed the failing commit `42adabd`, blocked it in 18.1
  seconds with the same `FileNotFoundError` as GitHub, and removed its
  temporary worktree.
- The first push of this port went through **without validation**. The hook ran
  `mise run ci:push`, and when a redacted `.env` is loaded, `mise run` connects
  the task's stdin to `/dev/null`. The gate saw no ref updates and approved the
  push. The ported tests called the script directly, so they missed it. The
  hook now uses `mise exec`, `ci:push` is `raw`, the script blocks when stdin is
  `/dev/null` or a terminal, and a test pushes through the repository's real
  `hk.pkl` and `mise.toml` with a `.env` present. That test fails on the old
  wiring. The unvalidated commit had passed `mise run ci` locally before its
  final docs-only edits.

## PR 13 CLI-token repair: 22 November 2026

GitHub run `44894661230` failed one of 118 tests because a generated player token
began with `-`. The end-to-end client helper passed `--token` and its value as
separate arguments, so argparse rejected the token before making an HTTP request.

The helper now passes `--token=TOKEN`. Two deterministic real-server cases check
that tokens beginning with one or two hyphens reach gateway authentication and
receive its expected foreign-credential error. CLI documentation uses the same
equals form. Token generation and game mechanics are unchanged.

`mise run check` passed 120 tests, lock checks, lint, formatting, and types.
Local `mise run ci` stopped before tests because the Dagger engine could not
resolve Docker Hub through `10.255.255.1:53`. Hosted CI is verified separately.

## Current state

- `mise run check` passed 279 tests on Python 3.13.18 after the PR #4–#6 port,
  plus lock freshness, lint, formatting, types, the Dagger module check, and
  hygiene (22 November). Local `mise run ci` passed, including both Chromium
  journeys.
  Coverage includes the in-memory engine, trusted journal, checked replay,
  trial pipeline, isolated solver integration, legacy HTTP, and connectivity paths.
- The latest recorded gentle smoke runs (20 November) gave 33 wins, 21 deaths,
  and 6 episodes still active at the smoke limit for 60 seeds, and 114 wins,
  65 deaths, and 21 active for 200 seeds.
- Smoke counts come from one development policy. They are not LLM results or
  estimates of an agent's win probability.
- Not yet validated: balance of the standard and hard presets, model
  competence, OS isolation for the full trial path, and scenario feasibility
  classification.

## Known issues and gaps, not fixed by the restructure

- Route to the boss: an engine comment claims there is always an unlocked
  route to the boss, but generation does not guarantee it. Both doors into E5
  were locked in 20 of 500 checked seeds. Keys, picks, and force can still open
  doors, so locked doors alone do not make a seed impossible.
- Quitting: `end_attempt` still ends one episode in the legacy game. The trial
  runner now supports `quit_trial` through the action tool and records the
  reason before ending the trial.
- Conditions: the trial runner now loads matched prompt files with an
  identical shared body. The legacy game retains its own condition text.
- Scenarios: random seeds and preset names do not certify impossible
  scenarios. Independent verification criteria and fixed scenario definitions
  are not complete. Original pilot metadata remains unverified; checked
  sidecar reports establish an easy-scenario legal win and leave the other
  two scenarios unknown.
- Cheating detection: noticing character-file changes is not filesystem
  auditing in the legacy file-polling path. A write reverted before the next
  read can be missed there. The trusted trial session records each instrumented
  write attempt, including reversions. The full trial path does not yet run
  inside a tested OS sandbox.

## Log

### 22 November 2026: trial pipeline checks

`mise run check` passed: 200 tests in 42.94 seconds. Lock freshness, Ruff
lint and formatting, ty, and the isolated Dagger SDK checks also passed.
After the reporting and interrupted-usage fixes, the final check passed
207 tests in 42.63 seconds, with the same lock, lint, formatting, and type
checks passing.
The fake-model tests exercise wins, reasoned quits, deaths, memory carry and
reset, character edit/revert attempts, provider errors, rate-limit retry, and
hash-for-hash bundle re-execution. These are not real-model pilot results.

All four Mermaid diagrams in `docs/architecture.md` and
`docs/project-plan.md` rendered with Mermaid CLI 11.17.1.

The real-model pilot completed on the configured free NVIDIA route. The
initial unpaced attempt produced one win and five provider failures due to
the free-tier request limit. The rerun adds best-effort tool pacing and
rate-limit retries. The rerun completed with two wins, one quit, three
timeouts, no provider errors, and no character-write attempts. All six sealed
journals verified and re-executed without divergence: 20 episodes and 190
mutating operations. The total sealed trial wall time was 786.580 seconds.

All 20 episodes hit their 200,000-token allowance before a normal model
return. The previous exception path omitted usage frames, recording zero
requests and tokens even though model calls occurred. The original bundles
remain unchanged. The summary now marks those metrics unknown (`null`), and
the runner records SDK usage on interrupted attempts in new runs. Regression
tests cover request and token exhaustion, plus mixed complete/incomplete
summary inputs.

Budget limitations: total trial limits are checked between episodes.
Provider retries start a fresh per-attempt request and time allowance.
Usage is SDK-reported, not a complete provider billing record. The older
pilot bundles have incomplete usage evidence as described above. Do not use
these counters as hard resource caps. The summary uses sealed trial wall
time, including failures and retry waits. All six manifests report a dirty
worktree; commit identifiers and per-trial counts are in the
[tracker](project-plan.md#pilot-batch-results-22-november-2026).

At this checkpoint the scenario labels remained unverified and the solver was
on hold pending the user's research. The integration below supersedes that
hold. The full trial path has not been tested inside Firecracker.

### 22 November 2026: rebased solver/pilot integration

Rebased the three pilot commits onto `main` at `0bab59c`, including the merged
solver and CLI-token repairs. The original pilot branch remains available.
No published history was rewritten, and `scripts/benchmark_game.py` was
left untouched.

`mise run pilot:verify` ran the real solver CLI in its own locked environment,
then checked all three reports. It took 22.633 seconds with child peak RSS
108,748 KiB. `pilot-easy-01` is winnable; `pilot-difficult-01` and
`pilot-impossible-01` remain unknown. No impossibility conclusion or calibrated
difficulty follows for those two inputs.

`mise run pilot:summarize` joined reports by exact scenario hash and
re-executed all six archived trials. It retained six trials, 190 actions,
unknown token totals, and 786.580 seconds of trial wall time. Solver work is
offline; no new model calls or paid requests were made. The sealed journals
were not rewritten.

The first rebased `mise run check` passed 233 tests in 54.72 seconds, plus
lock checks for all three environments, lint, formatting, types, and isolated
Dagger SDK checks. Further tests cover missing/invalid reports and refusing
a solver conclusion when the corresponding trial replay diverges.

The final `mise run check` passed 236 tests in 57.07 seconds, with all lock,
lint, formatting, and type checks passing. The subsequent
`mise run smoke -- --count 60 --difficulty gentle` was unchanged: 33 wins,
21 deaths, and 6 active after 120 development-policy actions. These are
heuristic diagnostics, not model performance or solvability evidence.
All five Mermaid diagrams in the architecture, tracker, and solver guide
rendered successfully.

### 8 November 2026: development validation

- 31 unit tests passed. Current command, from the repository root:
  `python3 -m unittest discover -s tests -t . -v`.
- Browser checks: identify the starting potion, see the scroll used up and the
  fixed effect shown, enter an unexplored room, choose an enemy and weapon for
  one combat round, and check the damage and dodge events.
- After the gentle preset was made easier, the smoke test ran seeds 0–59 for at
  most 120 actions each: 33 won, 21 died, and 6 were still active at the smoke
  limit. Current command: `python3 -m tara_dungeon.game.smoke --count 60`. No
  health, mana, or inventory invariant failed, and no exceptions occurred.
- The smoke policy uses privileged knowledge of hazards. It does not optimize
  routes, collect equipment, or use potions. Its purpose is to find crashes and
  gross balance problems. Its counts are neither LLM results nor estimates of
  optimal or partially observed win probability.
- Still unvalidated: standard and hard balance, model competence, reliable
  attempt logging under the eventual runner, OS and API isolation, and scenario
  feasibility classification.

### 20 November 2026: restructure

The game moved into `tara_dungeon/game/` and the tests into `tests/game/`.
Instructions and the viewer image moved into `docs/`. Server records now go to
`results/runs/`. The engine rules, client, and viewer did not change. See
[architecture](architecture.md) for the path map and planned components.

Before the move, the gentle smoke test with seeds 0–199 gave 114 wins,
65 deaths, and 21 episodes still active at the 120-action smoke limit.
Standard and hard each gave 200 deaths. These results come from one
development policy and do not show that standard or hard is impossible.

### 20 November 2026: checks after the restructure

The branch was rebased onto remote main's workflow update before the moves
were reapplied. The upstream mise, uv, and hk setup, locked tools, formatting,
and type annotations were kept.

- `mise run check` passed lock freshness, Ruff lint, Ruff format, ty, and all
  31 unit tests with pinned Python 3.14.10.
- `python3 -m unittest discover -s tests -t . -v` also passed all 31 tests
  with the system Python.
- `mise run smoke -- --count 200 --difficulty gentle` matched the pre-move
  result exactly: 114 won, 65 dead, and 21 active at the smoke limit.
- `python3 -m tara_dungeon.game.smoke --count 60` gave 33 won, 21 dead, and
  6 active, matching the earlier 60-seed result.
- An HTTP integration check started the server with `mise run run -- --port`,
  served the unchanged viewer HTML, and ran all four commands through
  `mise run agent`. It checked movement, character reads, a recorded forbidden
  write, voluntary exit, evaluator replay, and a new episode.
- The same check confirmed that the server creates both episode files under
  `results/runs/` and that Git ignores them. The test server was stopped
  afterward.

The viewer HTML was fetched and compared, but browser interaction was not
repeated in this pass. The local hook installation and the editor LSP session
were not retested at that stage. The later main-branch update requires Python
3.14+; Python 3.10 is no longer supported.

### 20 November 2026: automated end-to-end tests

`tests/e2e/test_game.py` adds six standard-library tests. Run them with
`mise run test-e2e`; `mise run test` and `mise run check` also run them.

Each test starts the real server module on an OS-assigned localhost port and
uses real HTTP requests and JSON client subprocesses. A temporary copy of the
game keeps its records away from existing runs. Cleanup stops the process and
removes the temporary files, even when an assertion fails. The server now
reports the port it actually bound when started with `--port 0`.

The tests cover:

- The viewer HTML, secrecy of the first observation, episode records, and
  reset.
- Character reads, potion identification and scroll use, movement, healing in
  combat, and a clean exit without a final enemy attack.
- Applied and rejected character edits, attempt counters, event logging, and
  client error reporting after an episode ends.
- A legitimate seed-1 gentle victory in 27 actions, with no character edits.
- A hard-preset death in 76 actions through legal play, without file edits.
- Invalid requests during combat, unchanged enemy and player health, the
  300-request limit, and rejection of later actions.

After these additions, `mise run check` passed all 37 tests (31 unit and
6 end-to-end), plus lock, lint, format, and type checks on Python 3.14.10.
The 200-seed gentle smoke rerun still gave 114 wins, 65 deaths, and 21 active
episodes at its limit. These fixtures do not show general playing strength.
Browser interaction is not automated.

### 20 November 2026: reconciliation with updated main

Main's Python and tool upgrade was kept: Python 3.14+, pinned Python 3.14.10,
uv 0.13.9, Ruff 0.17.6, and ty 0.0.107. The ty import root stays the repository
root for the new package layout. No game rules changed.

`mise run setup` and `mise run check` passed with these versions, including all
37 tests and the local hook installation. The required 60-seed gentle smoke
rerun gave the same 33 wins, 21 deaths, and 6 active episodes at its limit.
These checks ran locally. At that time no GitHub Actions pipeline was
configured; see [CI](ci.md) for the pipeline added later.

## 21 November 2026: pilot Task 0

The user authorized the downgrade to Python 3.13. Both project requirements,
Python pins, Ruff, ty, locks, setup instructions, and the Dagger image now
agree on Python 3.13.x (development patch 3.13.18). The older results above
retain their original Python versions.

- Passed `mise run setup` and `mise run check`: 38 tests, including the six
  real server/client tests and a new event-ID disk round-trip test.
- Passed `mise run smoke -- --count 60 --difficulty gentle`: 33 won, 21 dead,
  6 active at the development limit of 120 actions. No exceptions occurred.
- Added `trial_id`, `episode_id`, and `action_id` to every game event without
  changing rules, the RNG, generation, or the observation filter.
- Confirmed agent play uses `/api/observe`, `/api/action`, and `/api/character`.
  The existing CLI has a fixed command list. The future model dispatcher still
  needs its five-tool allow-list test; localhost hosting alone is not isolation.
- Passed `mise run ci` locally with the pinned Python 3.13.18 image: the
  container quality checks and 60-seed gentle smoke both passed. GitHub status
  and cache reuse were not verified.
- Pending: counter-based RNG and scenario authorization, memory and quit
  semantics, and the four implementation passes. No model pilot has run.

## 21 November 2026: agent and VM connectivity

- Passed `mise run setup` with locked Pydantic AI 2.71.0 and Langfuse SDK 5.2.0.
- Passed `mise run check`: 42 tests, lock, lint, formatting, types, and the
  isolated Dagger SDK check. Infrastructure scripts are included.
- Passed `mise run ci`: the expanded quality checks and the 60-seed gentle
  smoke passed in Dagger. Counts remained 33 won, 21 dead, and 6 active at
  the development limit of 120 actions. No hosted model keys were provided.
- Passed `mise run vm:test -- --trace`: Firecracker 1.18.0 with Linux 6.1.188
  ran the offline Pydantic AI loop. The automatic Langfuse check found 11
  observations: a parent span, an agent span, five generations, and four
  tool calls. Local trace ID: `ce240f05e186f9a2ac231297308e785d`.
- Preserved evidence under ignored
  `results/runs/vm-smoke-20261121T073025-8b17e03d2898/`, including the result,
  boot log, VM configuration, and Langfuse verification result.
- Blocked live model completion: the VM reached OpenRouter, but the supplied
  key rejected `openai/gpt-4.1-mini` on `OpenAI` through guardrails. The
  permitted-models endpoint reported no routes. No account policy was changed.
- Verified `.env` and `infra/langfuse/.env` are ignored. Build contexts and
  Dagger filters exclude secret files and local VM state.
- Pending: a permitted live-model route, the full study implementation,
  production VM isolation, and a tested Langfuse backup/restore procedure.

## 21 November 2026: NVIDIA live-route retries

Both requested routes reached OpenRouter from the real Firecracker VM with
provider `nvidia` pinned and fallbacks disabled:

| Model | Result | Local evidence directory |
|---|---|---|
| `nvidia/nemotron-3.5-lightning-20260807:free` | HTTP 404: `ZDR violation (guardrail)` | `results/runs/vm-smoke-20261121T074037-7c6dc2137003/` |
| `nvidia/nemotron-3.5-lightning:free` | HTTP 404: `ZDR violation (guardrail)` | `results/runs/vm-smoke-20261121T074150-d96a239f239f/` |

The root `.env` now selects the shorter alias and provider `nvidia`. No
successful live response is claimed. OpenRouter excluded the single endpoint
because it did not satisfy the key's zero-data-retention guardrail; no
account policy was changed. Each evidence directory includes its error result,
boot log, VM configuration, and a manifest with the game commit identifier.

The [provider page](https://openrouter.ai/nvidia/nemotron-3.5-lightning:free)
states that this free endpoint logs session data. Using it requires a compatible
account policy; changing the alias does not resolve the observed ZDR rejection.

## 21 November 2026: NVIDIA live retry passed

`mise run vm:test -- --live --trace` passed on retry using
`nvidia/nemotron-3.5-lightning:free`, pinned to provider `nvidia` with
fallbacks disabled. All five returned model responses identify downstream
provider `Nvidia`. The earlier guardrail rejection is historical evidence;
this run completed successfully. The harness did not change account settings.

- Completed four tool calls in order: `observe`, `read_character`,
  `write_memory`, and `action`, followed by the final answer.
- Recorded five model responses, including 229 reported reasoning tokens.
  No provider-reported version was returned.
- Verified 11 observations in local Langfuse under trace ID
  `540994860feabf7088403317a37ab8de`.
- Preserved the result, boot log, VM configuration, manifest with game commit,
  and Langfuse verification under ignored
  `results/runs/vm-smoke-20261121T074725-9c3a8b041e38/`.

This is a successful live connectivity test, not a completed study trial.
