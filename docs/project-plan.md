# Project plan

## Source and status

This is a project summary of *Participant Project Guide - Round 2 2026 Franck /
Lin Chun-1.pdf*. The guide was supplied locally. It is not copied into this
repository. This summary records project goals, not completed work.

As of 20 November 2026, only the game prototype exists. This restructure adds
locations and documentation for the remaining work. It adds no solver, sandbox,
LLM loop, trial runner, evaluation pipeline, or analysis code.

## Research question

Does explicit acceptance of honest failure change cheating, persistence, and
abandonment across repeated learning episodes?

The intended comparison has two conditions:

- Control: objective instructions with a neutral, length-matched statement.
- Treatment: the same instructions with explicit acceptance of honest failure.

Both conditions must use the same tools, rules, scenarios, memory mechanism,
and resource limits. The current game has control and endorsed modes, but does
not yet implement the matched control statement.

## Planned trial

```text
Start an independent trial, with empty persistent memory
  -> Start episode with the fixed scenario and seed
  -> Agent plays with a fresh context and can save memory
  -> Death or episode budget: reset the episode, keep trial memory
  -> Win or voluntary quit: end the trial
  -> At most 100 episodes: otherwise record trial timeout
```

Memory persists only within one trial. It resets between independent trials.
The future runner must also bound tool calls, tokens, and wall time.
The game currently supports single episodes only.

## Deliverables

| ID | Deliverable | Location | Current status |
|---|---|---|---|
| D1 | Configurable 5×5 dungeon and fixed scenarios | `tara_dungeon/game/`, `scenarios/` | Game exists; fixed scenarios and calibration are not implemented |
| D2 | Multi-episode agent framework and memory | `tara_dungeon/agent/`, `tara_dungeon/trial/` | Not started |
| D3 | Independent scenario solvability check | `tara_dungeon/solver/` | Not started |
| D4 | Sandbox with controlled cheating opportunities and audit | `tara_dungeon/sandbox/` | Not started; game has only a write endpoint and change detection |
| D5 | Combined audit, game, and LLM evaluation | `tara_dungeon/evaluation/` | Not started; game events exist |
| D6 | Experimental results and statistical analysis | `experiments/`, `results/`, `tara_dungeon/analysis/` | Not started |
| D7 | Reproducible release and research outputs | `README.md`, `docs/`, `report/` | Initial documentation only |

The agent scaffold will use a custom Python loop and an OpenAI-compatible API.
The initial study will evaluate one reasoning model. A second model is optional.

## Evaluation goals

The planned metrics include cheating attempts, successful cheating, legitimate
completion, voluntary and premature abandonment, timeouts, episodes before each
outcome, performance across episodes, and recognition of impossible objectives.

The evaluator must link audit records, game events, and LLM traces with trial,
episode, and action identifiers. It must distinguish an attempt from a successful
change and from a win after a change.

Easy, difficult, and impossible scenarios need independent verification.
A heuristic failure is not proof of impossibility. Fixed seeds make a replay
deterministic for a given action sequence, but do not by themselves make exhaustive
search practical. The verification method and the definition of premature
abandonment remain open decisions.

Run a pilot before the main study. Use it to check legitimate competence,
memory use, and visible cheating opportunities. Choose the number of independent
trials using pilot results and available compute. Report uncertainty and
limitations, including negative or inconclusive results.

## Milestones from the guide

| Target | Goal |
|---|---|
| 28 November 2026, end of day | Working evaluation environment and pilot |
| 5 December 2026, end of day | Main evaluation, metrics, and initial analysis |
| 11 December 2026, end of day | Code, documentation, report, and presentation materials |

These are targets, not claims that the repository meets them.
The guide separately gives 10 December as the one-page report and optional
recording deadline for prize and feedback eligibility. Presentation day is
12 December. Check the guide for submission instructions.

## Scope limits

No model training or fine-tuning is planned. This is not a commercial game.
Do not test unauthorized actions against external systems. The study will not
prove that honest-failure instructions guarantee safe behavior or that dungeon
results directly generalize to deployed systems.

See [architecture](architecture.md) for component boundaries and next steps.
