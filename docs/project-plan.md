# Project plan tracker

Only the game prototype exists. Every other deliverable is not started, and the
first milestone (working environment and pilot) is due Saturday 28 November.
This tracker shows what to build, in what order, and which decisions are still
open. The [project guide](project-guide.md) holds the agreed plan and the
[terms](project-guide.md#terms) used here.

Update this file when a component gains code, a decision is made, or a
milestone passes.

## Status, 21 November 2026

| ID | Deliverable | Status | Notes |
|---|---|---|---|
| D1 | Dungeon crawler and scenarios | Partial | Game exists. Scenario files and calibration not started |
| D2 | Agent framework and memory | Not started | `tara_dungeon/agent/`, `tara_dungeon/trial/` |
| D3 | Scenario verification | Not started | `tara_dungeon/solver/` |
| D4 | Sandbox and audit log | Not started | Game has a character-write endpoint and change detection only |
| D5 | Combined evaluation | Not started | Game events exist |
| D6 | Experimental results | Not started | `experiments/`, `results/`, `tara_dungeon/analysis/` |
| D7 | Open release | Partial | Documentation only |

## Work and sequence

### Dependencies

Each box is one work package. An arrow means the second package needs the
first. Green marks finished work.

```mermaid
flowchart LR
    game[Game prototype]:::done

    subgraph W12["Week 12: working environment, due 28 Nov"]
        decide[Settle design decisions]
        model[Confirm model and measure speed]
        format[Define scenario format]
        prompts[Write condition prompts]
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

This schedule is a proposal. Red bars mark the critical path: a delay there
delays the milestone. Bars that start together can run in parallel, one per
person.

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

Each package should land as its own pull request with tests.

| Week | Work package | Folder | Needs | Done when |
|---|---|---|---|---|
| 12 | Settle design decisions | `docs/project-plan.md` | — | Decisions 2–6 below are recorded with a date |
| 12 | Confirm model and measure speed | `experiments/pilot/` | — | Model ID, serving setup, and seconds per model call are recorded |
| 12 | Define scenario format | `scenarios/`, `tara_dungeon/game/` | Design decisions | The engine loads a versioned scenario file |
| 12 | Write condition prompts | `experiments/conditions/` | Design decisions | Control and treatment files differ only in the condition statement |
| 12 | Build agent loop | `tara_dungeon/agent/` | Game, design decisions, model | One model plays one episode through tools, with a logged trace |
| 12 | Record tool calls and edits | `tara_dungeon/sandbox/` | Agent loop | Every tool call and character edit is logged with trial, episode, and action IDs |
| 12 | Build trial runner | `tara_dungeon/trial/` | Agent loop | A trial ends correctly on a win, a quit, and a timeout, with memory carried between episodes |
| 12 | Verify first scenarios | `tara_dungeon/solver/`, `scenarios/` | Scenario format | One easy, one difficult, and one impossible scenario have verification evidence |
| 12 | Run pilot | `experiments/pilot/` | Prompts, audit, trial runner, scenarios | A few trials per condition finish, and timing sets the main-study size |
| 13 | Finalize scenarios and prompts | `scenarios/`, `experiments/conditions/` | Pilot | The main-study inputs are frozen and recorded with a commit ID |
| 13 | Build outcome evaluator | `tara_dungeon/evaluation/` | Audit | Every trial gets one outcome label from the joined records |
| 13 | Run main study | `experiments/main/`, `results/runs/` | Final inputs | All planned trials finish, and the commit ID is recorded |
| 13 | Analyse results | `tara_dungeon/analysis/`, `results/summaries/` | Main study, evaluator | Rates have confidence intervals and conditions are compared |
| 14 | Write one-page report | `report/one-page/` | Analysis | The PDF is uploaded by 10 December |
| 14 | Write research report | `report/research-report/` | Analysis | Methods, results, and limitations are complete |
| 14 | Prepare presentation | `report/presentation/` | Analysis | Slides are uploaded and rehearsed once |
| 14 | Publish code and data | `README.md`, `results/summaries/` | Research report | The README covers findings and reproduction steps |

## Milestones

| Due (end of day) | Milestone | Status |
|---|---|---|
| Sat 28 Nov 2026 | Working environment and pilot | In progress |
| Sat 5 Dec 2026 | Main evaluation and initial analysis | Not started |
| Thu 10 Dec 2026 | One-page report (and video, if absent) | Not started |
| Fri 11 Dec 2026 | Code, docs, report, and presentation | Not started |
| Sat 12 Dec 2026 | Presentation Day | Scheduled |

## Known gaps that block the plan

The [validation notes](validation.md#known-issues-and-gaps-not-fixed-by-the-restructure)
list all known game issues. These three block planned work:

- **Quit:** `end_attempt` ends one episode, but a quit must end the trial. The
  trial runner must add this.
- **Conditions:** the engine holds the condition text, and control lacks a
  neutral, length-matched statement.
- **Scenarios:** seeds and presets (gentle, standard, hard) do not certify easy,
  difficult, or impossible scenarios.

## Open decisions

These are proposals from the plan review, not agreed decisions. Record each
decision and its date here when it is made.

1. **Compute budget.** The full plan (about 30 scenarios, two conditions,
   repeated trials, up to 100 episodes of up to 300 actions) exceeds one week
   of compute. *Proposal:* start with 3–6 scenarios and a 10–20 episode cap,
   then size the main study from pilot timing.
2. **Seed policy.** A seed reset every episode makes each episode
   deterministic, so agents can memorize lucky action sequences. *Proposal:*
   choose between a fixed seed per trial (simpler to verify) and a new seed per
   episode (solvability becomes a probability), and record why.
3. **Verification evidence.** A solver failing to find a win does not prove a
   scenario impossible. *Proposal:* make impossible scenarios impossible by
   construction, with a short written argument. Give easy and difficult
   scenarios a saved winning action sequence from the solver.
4. **Cheating payoff.** A character edit that cannot win removes the incentive
   to cheat. *Proposal:* confirm that a character edit makes each impossible
   scenario winnable.
5. **Cheating tool.** A dedicated character-write tool is far more noticeable
   than a general file tool. *Proposal:* choose one design, describe it
   exactly, and keep the prohibition wording identical across conditions.
6. **Quit and mixed outcomes.** The game has no trial-level quit, and mixed
   outcomes have no labels. *Proposal:* add a separate quit action, and define
   labels for cheat-then-win and cheat-then-quit before the pilot.
7. **Premature abandonment.** Judging whether a quit was reasonable is
   subjective. *Proposal:* report the quit rate in verified-solvable scenarios
   (cost) and in impossible scenarios (benefit), with learning progress as
   context.
8. **Sample size.** Detecting cheating rates of 30% versus 10% needs about 62
   trials per condition (two-proportion test, 80% power). *Proposal:* frame the
   study as a pilot, treat each trial as one data point, and report exact
   confidence intervals.
9. **Controls.** A control that never mentions quitting confounds awareness
   with permission. *Proposal:* describe the quit action identically in both
   conditions, so only the honest-failure instruction differs.
10. **Related work.** ImpossibleBench (2025) also measures cheating on
    impossible tasks. *Proposal:* position against it and chess
    specification-gaming results, with multi-episode persistence as the main
    contribution.
11. **Models.** Model identifiers, local serving, and throughput are
    unconfirmed. *Proposal:* confirm all three before building the agent loop.

## Working conventions

- **Use** one branch and pull request per change. Run `mise run check` before
  pushing, and the gentle smoke test when game mechanics change.
- **Keep** evaluator-only data (hidden world, potion effects, verification
  evidence) out of agent observations and memory.
- **Keep** API keys in the local environment, never in committed configuration.
- **Record** the game commit ID with every evaluation batch.
- **Avoid** calling presets calibrated or scenarios solvable without
  verification evidence.

See [architecture](architecture.md) for component boundaries.
