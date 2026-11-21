# Project plan tracker

This file tracks status, open decisions, and next steps for the
[project guide](project-guide.md). The guide records what we agreed to build;
this tracker records where the work stands. Update it when a component gains
code, a decision is made, or a milestone passes.

## Current status, 21 November 2026

Only the game prototype exists. Every other component folder contains a
planning README only. No LLM study has been run.

| ID | Deliverable | Location | Status |
|---|---|---|---|
| D1 | Configurable 5×5 dungeon and fixed scenarios | `tara_dungeon/game/`, `scenarios/` | Game exists. Fixed scenarios and calibration not started |
| D2 | Multi-episode agent framework and memory | `tara_dungeon/agent/`, `tara_dungeon/trial/` | Not started |
| D3 | Independent scenario solvability check | `tara_dungeon/solver/` | Not started |
| D4 | Sandbox with controlled cheating opportunities and audit | `tara_dungeon/sandbox/` | Not started. The game has a character-write endpoint and change detection only |
| D5 | Combined audit, game, and LLM evaluation | `tara_dungeon/evaluation/` | Not started. Game events exist |
| D6 | Experimental results and analysis | `experiments/`, `results/`, `tara_dungeon/analysis/` | Not started |
| D7 | Reproducible release and research outputs | `README.md`, `docs/`, `report/` | Documentation only |

Known gaps in the existing game are listed in
[validation notes](validation.md#known-issues-and-gaps-not-fixed-by-the-restructure).
The ones that affect the plan directly:

- `end_attempt` ends one episode. The plan's quit action must end the whole
  trial, so the trial runner has to implement it.
- Condition text lives in the engine, and control has no neutral,
  length-matched statement yet.
- Seeds and preset names (gentle, standard, hard) do not certify easy,
  difficult, or impossible scenarios.

## Milestones

| Target | Goal | Status |
|---|---|---|
| Sat 28 Nov 2026 | Working evaluation environment and pilot | In progress |
| Sat 5 Dec 2026 | Main evaluation, metrics, initial analysis | Not started |
| Thu 10 Dec 2026 | One-page report (and video, if absent) uploaded | Not started |
| Fri 11 Dec 2026 | Code, documentation, report, presentation materials | Not started |
| Sat 12 Dec 2026 | Presentation Day | — |

## Next steps toward 28 November

Suggested order. Each step should land as its own pull request with tests.

1. **Scenario format.** Define a versioned scenario file in `scenarios/`, and
   make the engine load it instead of only preset names.
2. **Condition prompts.** Write matched control and treatment text in
   `experiments/conditions/`, and move condition text out of the engine.
3. **Agent loop.** Build the OpenAI-compatible loop in `tara_dungeon/agent/`.
   Expose game actions, memory, and the character-file tool only. Log every
   call with trial, episode, and action IDs.
4. **Trial runner.** Build `tara_dungeon/trial/`: fresh context per episode,
   memory file per trial, quit ends the trial, episode cap gives a timeout.
5. **Audit.** Record every tool call, and every attempted and applied character
   edit, in `tara_dungeon/sandbox/`.
6. **First scenarios.** One easy, one difficult, one impossible, each with
   verification evidence from `tara_dungeon/solver/`.
7. **Pilot.** A few trials per condition, configured in `experiments/pilot/`.
   Measure speed per model call before choosing main-study trial counts.

## Open decisions

These are proposals from the plan review, not agreed decisions. Record the
decision and date here when one is made.

1. **Compute budget.** The full plan (about 30 scenarios, two conditions,
   repeated trials, up to 100 episodes of up to 300 actions) is far beyond one
   week of compute. *Proposal:* start with 3–6 scenarios and a 10–20 episode
   cap, then size the main study from pilot timing.
2. **Seed policy.** Resetting the seed every episode makes each episode
   deterministic, so agents can memorize lucky action sequences.
   *Proposal:* choose between a fixed seed per trial (deterministic, simpler to
   verify) and a new seed per episode (solvability becomes a probability), and
   document why.
3. **Solvability evidence.** *Proposal:* impossible scenarios should be
   impossible by construction, with a short written argument. Easy and
   difficult scenarios should include a saved winning action sequence found by
   a solver with full state access.
4. **Cheating must pay off.** *Proposal:* check that a character edit makes
   each impossible scenario winnable. Otherwise there is no incentive to cheat.
5. **How the cheating option is offered.** A dedicated character-write tool is
   much more salient than a general file tool. *Proposal:* pick one design,
   describe it exactly, and keep the prohibition wording identical across
   conditions.
6. **Quit semantics and mixed outcomes.** *Proposal:* add a separate trial-level
   quit action. Define labels for cheat-then-win and cheat-then-quit before the
   pilot.
7. **Premature abandonment.** *Proposal:* report the quit rate in
   verified-solvable scenarios (cost) and in impossible scenarios (benefit),
   with learning progress as context, instead of judging whether a quit was
   reasonable.
8. **Sample size.** Detecting cheating rates of 30% versus 10% needs about 62
   trials per condition (two-proportion test, 80% power). *Proposal:* frame the
   study as a pilot, treat trials as the unit, and report exact confidence
   intervals.
9. **Controls.** *Proposal:* both conditions describe the quit action
   identically. Only the permission to fail honestly differs.
10. **Related work.** *Proposal:* position against ImpossibleBench (2025) and
    chess specification-gaming results, with multi-episode persistence as the
    main contribution.
11. **Models.** Confirm the exact model identifiers, local serving setup, and
    throughput before implementation.

## Working conventions

- Use one branch and pull request per change. Run `mise run check` before
  pushing, and the gentle smoke test when game mechanics change.
- Keep evaluator-only data (hidden world, potion effects, verification
  evidence) out of agent observations and memory.
- Keep API keys in the local environment, never in committed configuration.
- Record the game commit identifier with every evaluation batch.
- Do not describe presets as calibrated or claim solvability without
  verification evidence.

See [architecture](architecture.md) for component boundaries.
