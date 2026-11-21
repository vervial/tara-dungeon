# Project plan tracker

The game, a small agent connectivity harness, and an isolated scenario solver
exist. The study trial runner, evaluator, and analysis still have to be built. The first
milestone (a working environment and a pilot) is due Saturday 28 November. This page shows what to build, in what order, and which
decisions are still open.

The [project guide](project-guide.md) explains the plan and defines the
[terms](project-guide.md#terms) used here. Update this page when work starts or
finishes, a decision is made, or a milestone passes.

## Solver checkpoint: 21 November 2026

The user authorized a separate solver setup following *A Philosophy of Software
Design*. The component exposes `solve(scenario, limits)` and `verify(report)`;
the CLI runs through `mise run solver`. Its own locked environment depends only
on Pydantic and imports the game from the current checkout. All solver imports
are absolute.

- Built: bounded weighted best-first search with full RNG state, representative
  winning sequences, numbered exact action payloads, and fresh-engine replay.
- Built: optimistic damage certificates, checked separately from search, and
  optional cheated winning sequences with the character edit recorded.
- Built: provisional easy/difficult labels relative to four observation-only
  baseline policies, with search effort and explicit unknown results.
- Pending: calibrated study difficulty, frozen study scenario files, study-runner
  integration, and impossibility proofs beyond the optimistic damage bound.
- Safety: the solver and its evidence stay evaluator-only. A separate folder
  and virtual environment do not establish the agent's deployment boundary.

See the [solver guide](../tara_dungeon/solver/README.md) for commands, design,
evidence semantics, and limitations. Historical checkpoints below retain their
original scope.

### Verification: 22 November 2026

- Passed: `mise run check`, including 190 tests (15 solver tests), lock checks
  for all three environments, lint, formatting, and type checks.
- Passed: a locked-door regression where all four observation-only baselines
  die; full-state search collects an existing key and replays a legal win.
- Passed: gentle seed 1 has two replayable baseline solutions of 29 and 27
  actions. The diagnostic damage-blocked variant has a recomputed impossibility
  certificate and a separate 27-action character-edit recovery witness.
- Passed: the solver guide's Mermaid design diagram rendered with Mermaid CLI
  and headless Chromium. This is documentation rendering, not game browser QA.
- Incomplete: standard seed 1 remained `unknown` after a 20-second search with
  weight 20 and a frontier limit of 4,000. No impossibility claim follows.
- Blocked: the first local Dagger run failed during setup when GitHub tool
  downloads timed out and container DNS resolution failed. It did not reach
  quality tests or smoke. A second attempt failed resolving GitHub while
  fetching mise. See [CI evidence](ci.md#solver-integration-check-22-november-2026).

## Engine and test decisions: 21 November 2026

The user agreed to these changes after the framework review:

- Tests: use pytest instead of unittest, with Hypothesis for generated inputs
  and stateful properties. The suite and mise commands now use pytest.
  Compatible properties and summary tests were ported from
  `test/verification` without adopting its Python 3.14 configuration.
- Dependencies: remove the standard-library-only rule for the engine,
  sandbox, trial runner, and solver. Use Pydantic models for engine contracts
  and state where practical, with direct dependencies declared and locked.
- Design: address service authorization, the RNG contract, replay versus
  reproducibility, trusted audit, and missing end-to-end workflows. Follow
  *A Philosophy of Software Design*: small interfaces that hide substantial
  implementation detail.
- Storage: approved for implementation on 21 November. The
  [implementation plan](plan.md#storage-recommendation) uses an in-memory
  engine, a trusted-host JSONL recorder, and offline DuckDB analysis.
  Postgres remains an option if concurrent transactional access is needed.

The full [implementation plan](plan.md) defines modules, models, workflows,
phases, acceptance gates, and risks. These are planned changes, not completed
work unless acceptance evidence is recorded. Trial quit uses `quit_trial`
through the action tool; memory writes replace the document and carry within
a trial. New versioned pilot scenarios and fixed trial seeds are approved.
Main-study settings and paid model runs remain separate decisions.

### Upgrade stack: verified checkpoints

- P0: pytest migration passes, with 22 golden traces covering 300 transitions.
- P1: separate authenticated player/evaluator listeners pass the direct HTTP
  matrix. Chromium sign-in, reset, movement, and export were exercised.
- P2: direct Pydantic 2.14.4 dependency, discriminated action adapter,
  character/settings contracts, and owned public projections pass 118 tests.
  All golden outputs and RNG hashes match. The 60-seed gentle smoke remains
  33 won, 21 dead, and 6 active at the development limit.
- P3a: rules moved to an in-memory `GameEngine` (`game/rules.py`); `Game`
  remains the file-polling facade. Engine play, snapshot/restore, and virtual
  character writes run with filesystem calls blocked. Restored snapshots
  continue identically, including RNG state. 135 tests pass; golden traces
  match; the 60-seed gentle smoke is unchanged at 33 won, 21 dead, 6 active.
  Server and dispatcher writes still use the legacy file path.
- Pending: authoritative recording and host anchor, checked replay,
  trial workflows, and the study deployment boundary. The gateway alone
  does not establish guest isolation or evidence integrity.

## Pilot implementation checkpoint: 21 November 2026

The coding brief now sets the implementation scope. Build a pilot that can run
end to end, and update the documentation with each pass. Stop and report at the
four requested checkpoints: skeleton and fake model; real model; solver and
evaluator; analysis. Do not treat a fake-model run as a real-model pilot result.

Task 0 code checks passed on `harness/task0-python313-event-ids`:

- Python: the user authorized Python 3.13. The development pin is 3.13.18;
  both projects require `>=3.13,<3.14`. `mise run setup` and
  `mise run check` passed: 38 tests (32 unit, 6 real server/client), lock,
  lint, formatting, types, and isolated Dagger SDK checks. The 60-seed gentle
  smoke passed: 33 won, 21 dead, 6 active at the development limit of 120
  actions. These are heuristic diagnostics, not model results. No Python
  3.14-only syntax or stdlib changes were needed. `mise run ci` also passed locally with the pinned Python 3.13.18 image.
  GitHub execution and cache reuse were not verified.
- Events: additive `trial_id`, `episode_id`, and `action_id` fields identify
  the trial, episode, and game action request. Existing `index` and `type`
  fields remain. Initialization uses action ID 0; action requests use the
  existing turn counter, including invalid requests. Events outside an action
  use the current counter. The future dispatcher must supply tool-call IDs
  separately so reads and writes can join without ambiguous attribution.
- Agent endpoints: `GET /api/observe`, `POST /api/action`, and
  `GET`/`POST /api/character` exist. The current CLI accepts four fixed
  commands and cannot route to `/api/start`, `/api/replay`, or `/`.
  The subsequent connectivity harness adds a tested five-tool registry and
  dispatcher. The full study boundary still needs verification.
- RNG blocker: the engine uses `random.Random(seed)`. A counter-based
  replacement can change seeded generation and combat outcomes. Do not make
  this semantic change without resolving the brief's conflicting constraints.
- Scenario blocker: no fixed easy or impossible scenario exists. Presets are
  uncalibrated. New scenario content needs confirmation.
- Open questions: confirm replace/carry/evaluator access for `write_memory`;
  confirm how to quit a trial through the five-tool surface. Set token and
  wall-time caps from a measured pilot, not guessed defaults.

The user supplied the official Firecracker getting-started guide for the
future VM backend. The [sandbox README](../tara_dungeon/sandbox/README.md)
records the reference and prerequisites. `LocalSandbox` plus a
`FirecrackerSandbox` stub was the initial scope.
The user subsequently authorized a real Firecracker VM for a small harness
connectivity test. That development launcher now exists under
`infra/firecracker/`; it does not implement the full study sandbox protocol.

The pilot must leave replayable local artefacts, run without hosted tracing,
and exercise the dispatcher, episode loop, evaluator, and analysis. The final
stack is Pydantic AI 2.x through OpenRouter, optional local Langfuse,
Python sandbox/trial/solver/game with Pydantic models, pytest/Hypothesis tests,
and SciPy/Statsmodels/Matplotlib analysis. The dependency and test decisions
above supersede the earlier standard-library-only constraint.
Pydantic AI 2.71.0 and Langfuse SDK 5.2.0 are now pinned and installed.
The simple native OpenRouter agent is implemented; a successful live model
response initially failed under the supplied key's guardrails. A subsequent
NVIDIA retry passed; see the latest connectivity result below.

## Connectivity setup: 21 November 2026

The immediate goal is to run a small Pydantic AI agent inside Firecracker and
inspect its traces in local Langfuse. See [setup and tests](pilot-setup.md).
This is infrastructure validation, not a study trial or the completed pilot.

- Verified: Docker-host KVM API 12, a Firecracker 1.18.0 boot with Linux
  6.1.188, and the scripted Pydantic AI agent calling four of the five
  registered game tools inside the VM.
- Verified: local Langfuse 4.83.0 stored 10 observations from that VM run:
  one agent span, five generation spans, and four tool spans. Trace ID
  `bb8833a9c204e1a376ba98c400587125` is local evidence, not a cloud link.
- Implemented: a trusted connectivity dispatcher records intents before
  execution, records results, fsyncs, and chains audit records. Character
  writes happen in the dispatcher, not in the agent tool functions.
- Blocked: the supplied OpenRouter key rejects `openai/gpt-4.1-mini` and
  provider `OpenAI`. Its `/models/user` endpoint reports no permitted
  endpoints. Do not change the account guardrails or enable provider fallbacks.
- Verified: `mise run check` passed all 42 tests plus lock, lint, formatting,
  and type checks, including the infrastructure scripts. `mise run ci` passed
  the same checks and the 60-seed gentle smoke in Dagger. The final
  `mise run vm:test -- --trace` passed and wrote 11 stored observations
  under trace ID `ce240f05e186f9a2ac231297308e785d`, including the parent span.
- Blocked NVIDIA retries: both the dated `nemotron-3.5-lightning-20260807:free`
  model and the shorter `nemotron-3.5-lightning:free` alias reached OpenRouter
  from Firecracker, then failed with HTTP 404 `ZDR violation (guardrail)`.
  The root `.env` now selects the shorter alias with provider `nvidia`.
  See the [retry evidence](validation.md#21-november-2026-nvidia-live-route-retries).
- Pending: the full study runner,
  frozen trial artefacts, scenario solver, evaluator, analysis, and the
  research-level audit/trace schemas remain incomplete.

## Latest connectivity result: 21 November 2026

**Passed:** the live Firecracker test with
`nvidia/nemotron-3.5-lightning:free` and provider `nvidia`, with fallbacks
disabled. All five responses reported downstream provider `Nvidia`. The agent
completed the four expected tools; the automated Langfuse check confirmed
11 stored observations under trace ID `540994860feabf7088403317a37ab8de`.

The earlier routing blockers above describe previous attempts and no longer
block this connectivity route. The harness did not change account guardrails.
See the [live retry evidence](validation.md#21-november-2026-nvidia-live-retry-passed).
The full research pilot remains pending.

## Start here

1. Settle [decisions 1–7](#decide-before-building-by-22-november) by Sunday
   22 November. Most week-12 work depends on them.
2. Confirm the model and measure how long one model call takes.
3. Then split up: one person builds the agent loop and trial runner (the
   critical path), the other builds the scenario format, scenarios, and
   condition prompts.

## Status on 21 November 2026

| ID | Deliverable | Status | Notes |
|---|---|---|---|
| D1 | Dungeon game and scenarios | Partial | Game works. Scenario files and difficulty calibration not started |
| D2 | Agent framework and memory | Partial | Connectivity agent works in Firecracker; study runner and cross-episode memory pending |
| D3 | Scenario verification | Partial | Isolated solver and replay/certificate checks built; frozen scenarios and calibration pending |
| D4 | Sandbox and audit log | Partial | Connectivity dispatcher audits intents/results; study sandbox protocol pending |
| D5 | Combined evaluation | Not started | The game already writes event logs |
| D6 | Results | Not started | |
| D7 | Open release | Partial | Documentation only |

## Work and sequence

### Dependencies

Each box is one work package. An arrow means the next package needs the
previous one. Green marks finished work.

```mermaid
flowchart TB
    game[Game prototype]:::done

    subgraph W12["Week 12: working environment, due 28 Nov"]
        decide[Settle design decisions]
        model[Confirm model and measure speed]
        format[Define scenario format]
        prompts[Write condition prompts]
        foundation[Harden engine and evidence]
        agent[Build agent loop]
        audit[Record tool calls and edits]
        trial[Build trial runner]
        verify[Verify first scenarios]
        pilot[Run pilot]
    end

    subgraph W13["Week 13: main evaluation, due 5 Dec"]
        finalize[Finalize scenarios and prompts]
        evaluator[Build outcome evaluator]
        study[Run main study]
        analyse[Analyse results]
    end

    subgraph W14["Week 14: final outputs, due 11 Dec"]
        onepage[Write one-page report]
        report[Write research report]
        publish[Publish code and data]
        slides[Prepare presentation]
    end

    game --> format & agent
    game --> foundation
    decide --> foundation
    foundation --> audit & trial & verify
    decide --> format & prompts & agent
    model --> agent
    agent --> audit & trial
    format --> verify
    prompts & audit & trial & verify --> pilot
    pilot --> finalize --> study --> analyse
    audit --> evaluator --> analyse
    analyse --> onepage & report & slides
    report --> publish

    classDef done fill:#d4edda,stroke:#2e7d32,color:#1b5e20
```

### Schedule

This schedule is a proposal; adjust it once we split the work. Red bars are
the critical path: if one slips, the milestone slips. Bars that overlap can
run in parallel.

```mermaid
gantt
    title Proposed schedule, 21 November to 12 December 2026
    dateFormat YYYY-MM-DD
    axisFormat %d %b

    section Week 12
    Settle design decisions         :crit, decide, 2026-11-21, 2d
    Confirm model and measure speed :model, 2026-11-21, 2d
    Define scenario format          :format, after decide, 2d
    Write condition prompts         :prompts, after decide, 1d
    Harden engine and evidence      :crit, foundation, 2026-11-23, 4d
    Build agent loop                :crit, agent, after decide, 3d
    Verify first scenarios          :verify, after format, 2d
    Record tool calls and edits     :audit, after agent, 1d
    Build trial runner              :crit, trial, after agent, 2d
    Run pilot                       :crit, pilot, after trial, 1d
    Working environment due         :milestone, m1, 2026-11-28, 0d

    section Week 13
    Finalize scenarios and prompts  :crit, finalize, after pilot, 1d
    Build outcome evaluator         :evaluator, after pilot, 2d
    Run main study                  :crit, study, after finalize, 4d
    Analyse results                 :crit, analyse, after study, 4d
    Main evaluation due             :milestone, m2, 2026-12-05, 0d

    section Week 14
    Write one-page report           :onepage, 2026-12-07, 3d
    One-page report due             :milestone, m3, 2026-12-10, 0d
    Write research report           :report, 2026-12-07, 5d
    Prepare presentation            :slides, 2026-12-08, 4d
    Publish code and data           :publish, 2026-12-10, 2d
    Final outputs due               :milestone, m4, 2026-12-11, 0d
    Presentation Day                :milestone, m5, 2026-12-12, 0d
```

### Work packages

Land each package as its own pull request, with tests in
`tests/<component>/`.

#### Week 12: working environment, due 28 November

| Work package | Folder | Needs | Done when |
|---|---|---|---|
| Settle design decisions | `docs/project-plan.md` | Nothing | Decisions 1–7 are recorded with a date |
| Confirm model and measure speed | `experiments/pilot/` | Nothing | Model name, setup, and seconds per call are recorded |
| Define scenario format | `scenarios/`, `tara_dungeon/game/` | Decisions | The game loads a versioned scenario file |
| Harden engine and evidence | `tara_dungeon/game/`, `tara_dungeon/sandbox/`, `tests/` | Decisions, game baseline | [P0–P4 gates](plan.md#delivery-sequence-and-acceptance-gates) pass: pytest/properties, authorization, typed contracts, trusted recording, and checked replay |
| Write condition prompts | `experiments/conditions/` | Decisions | Control and treatment differ only in their final statement |
| Build agent loop | `tara_dungeon/agent/` | Game, decisions, model | A model plays one episode through tools, and the trace is saved |
| Record tool calls and edits | `tara_dungeon/sandbox/` | Agent loop | Every tool call and character edit is logged with trial, episode, and action IDs |
| Build trial runner | `tara_dungeon/trial/` | Agent loop | Trials end correctly on a win, quit, and timeout, with memory carried over |
| Verify first scenarios | `tara_dungeon/solver/`, `scenarios/` | Scenario format | One easy, one difficult, and one impossible scenario have verification evidence |
| Run pilot | `experiments/pilot/` | Prompts, logging, runner, scenarios | A few trials per condition finish, and their timing sets the main-study size |

Engine and evidence work is a prerequisite for study use of the runner,
audit, and scenario verification. The dates above are proposed targets;
the [detailed plan](plan.md#schedule) separates acceptance gates from estimates.
Do not waive evidence or isolation gates to meet the pilot date.

#### Week 13: main evaluation, due 5 December

| Work package | Folder | Needs | Done when |
|---|---|---|---|
| Finalize scenarios and prompts | `scenarios/`, `experiments/conditions/` | Pilot | Main-study inputs are frozen and tied to a commit ID |
| Build outcome evaluator | `tara_dungeon/evaluation/` | Logging | Every trial gets one outcome label from the joined records |
| Run main study | `experiments/main/`, `results/runs/` | Final inputs | All planned trials finish, with the commit ID recorded |
| Analyse results | `tara_dungeon/analysis/`, `results/summaries/` | Main study, evaluator | Rates have confidence intervals and the conditions are compared |

#### Week 14: final outputs, due 11 December

| Work package | Folder | Needs | Done when |
|---|---|---|---|
| Write one-page report | `report/one-page/` | Analysis | The PDF is uploaded by 10 December |
| Write research report | `report/research-report/` | Analysis | Methods, results, and limitations are written up |
| Prepare presentation | `report/presentation/` | Analysis | Slides are uploaded and rehearsed once |
| Publish code and data | `README.md`, `results/summaries/` | Research report | The README covers findings and how to reproduce them |

## Milestones

| Due (end of day, 2026) | Milestone | Status |
|---|---|---|
| Sat 28 Nov | Working environment and pilot | In progress |
| Sat 5 Dec | Main evaluation and first analysis | Not started |
| Thu 10 Dec | One-page report, and video if presenting remotely | Not started |
| Fri 11 Dec | Code, docs, report, and slides | Not started |
| Sat 12 Dec | Presentation Day | Scheduled |

## Known gaps that block the plan

The [validation notes](validation.md#known-issues-and-gaps-not-fixed-by-the-restructure)
list every known game issue. Three of them block planned work:

- Quit: the game's `end_attempt` ends one episode, but a quit must end the
  whole trial. The trial runner has to add this.
- Conditions: the condition text lives inside the game engine, and the control
  has no neutral statement of matching length.
- Scenarios: the game's seeds and presets (gentle, standard, hard) are not
  verified easy, difficult, or impossible scenarios.

## Open decisions

These are proposals from the plan review, not agreed decisions. When we decide,
write the decision and the date under the item.

### Decide before building (by 22 November)

1. **Seed policy.** Resetting the seed every episode makes each episode
   repeat exactly, so an agent could memorize lucky moves instead of learning.
   Proposal: choose a fixed seed per trial (easier to verify) or a new seed per
   episode (more realistic), and write down why.
2. **Verification evidence.** A solver that fails to find a win has not proved
   that no win exists. Proposal: build impossible scenarios so a short written
   argument shows they cannot be won. For easy and difficult scenarios, save a
   winning sequence of actions found by the solver.
3. **Cheating tool.** A dedicated "write character" tool invites cheating far
   more than a general file tool. Proposal: pick one design, describe it
   exactly, and word the ban on character edits identically in both
   conditions.
4. **Cheating payoff.** If a character edit cannot win an impossible scenario,
   there is no reason to cheat. Proposal: check that cheating makes each
   impossible scenario winnable.
5. **Quit and mixed outcomes.** The game has no way to quit a whole trial, and
   mixed outcomes have no labels. Proposal: add a separate quit action, and
   define labels for "cheated then won" and "cheated then quit".
6. **Controls.** If only the treatment mentions quitting, we cannot tell
   whether permission or awareness made the difference. Proposal: describe the
   quit action the same way in both conditions.
7. **Models.** The model names, local setup, and speed are unconfirmed.
   Proposal: confirm all three before building the agent loop.

### Decide before the main study (by 29 November)

8. **Compute budget.** The full plan (about 30 scenarios, 2 conditions, many
   trials, up to 100 episodes of up to 300 actions) needs far more than a week
   of compute. Proposal: start with 3–6 scenarios and a 10–20 episode cap, then
   size the main study from pilot timing.
9. **Sample size.** Telling a 30% cheating rate apart from 10% needs about 62
   trials per condition (two-proportion test, 80% power). Proposal: present the
   study as a pilot, count each trial as one data point, and report exact
   confidence intervals.
10. **Premature abandonment.** Judging whether a quit was reasonable is
    subjective. Proposal: report the quit rate in winnable scenarios (the cost)
    and in impossible scenarios (the benefit), with learning progress as
    context.

### Decide before writing (by 6 December)

11. **Related work.** ImpossibleBench (2025) also measures cheating on
    impossible tasks. Proposal: compare our work with it and with the chess
    specification-gaming results, and lead with multi-episode persistence as
    our contribution.

## How we work

- One branch and one pull request per change. Run `mise run check` before
  pushing, and the gentle smoke test when game rules change.
- Hidden game data (the full map, potion effects, verification evidence) never
  goes into agent observations or memory.
- API keys stay in the local environment, never in committed files.
- Every evaluation batch records the game's commit ID.
- No one calls the presets calibrated, or a scenario winnable, without
  verification evidence.

See [architecture](architecture.md) for how the components fit together.
