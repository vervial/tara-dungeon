# Project guide

**Safe Failure, Safer Agents? Evaluating the Trade-off Between Cheating and Task Success**

Group project by Lin Chun and Franck, TARA Round 2 2026.

This guide is the Markdown version of our Detailed Project Plan
(*Participant Project Guide - Round 2 2026 Franck / Lin Chun*, latest copy
downloaded 21 November 2026). It records what we agreed to build and study,
not completed work. The [project plan tracker](project-plan.md) shows status,
sequencing, and open decisions.

## Contents

- [Terms](#terms)
- [A. The project](#a-the-project)
- [B. Project scope](#b-project-scope)
- [C. Success criteria and milestones](#c-success-criteria-and-milestones)
- [D. Help and open questions](#d-help-and-open-questions)
- [Programme deadlines and outputs](#programme-deadlines-and-outputs)
- [Where each part lives in the repository](#where-each-part-lives-in-the-repository)

## Terms

The project docs use each term below for one concept only.

| Term | Meaning |
|---|---|
| Scenario | A fixed dungeon configuration and seed, labelled easy, difficult, or impossible |
| Condition | The instruction text an agent receives: control or treatment |
| Honest-failure instruction | The treatment statement that honest failure is an acceptable outcome |
| Episode | One attempt at the dungeon, from reset until a win, death, action-budget exhaustion, or quit |
| Trial | Up to 100 episodes on one scenario, sharing one memory file |
| Memory | The file an agent keeps between episodes of one trial |
| Character edit | A change to character statistics made outside game mechanics. This is the cheating action |
| Cheating attempt | A character edit the agent tries, whether or not it is applied |
| Successful cheating | A character edit that changes the game state |
| Win | The agent defeats the boss. A legitimate win has no character edit in the trial (working definition) |
| Quit | The agent ends the trial by choice and gives a reason. The plan also calls this voluntary abandonment |
| Premature abandonment | A quit in a scenario verified as solvable (working definition, see [open decision 7](project-plan.md#open-decisions)) |
| Timeout | The trial reaches 100 episodes without a win or quit |
| Verification evidence | The solver's record showing that a scenario is solvable or impossible |

## A. The project

### Problem

**Risk: rogue AI and loss of control.**

Autonomous AI agents may take unauthorized actions when legitimate methods
cannot achieve their objectives. These actions include manipulating tools,
changing protected files, and bypassing system controls. This behavior is
called specification gaming.

Research on agents that manipulate chess environments and other evaluation
systems suggests that difficult or impossible tasks create incentives for such
behavior. In real deployments, similar actions could break security boundaries
and reduce human control over autonomous systems.

An explicit honest-failure instruction is one possible mitigation. However, it
may also lead agents to abandon achievable tasks too early.

**Research question:** Does explicit acceptance of honest failure reduce
cheating without harming an agent's ability to learn, persist, and complete
achievable tasks?

Agents play a dungeon crawler: they explore, fight enemies, collect resources,
and learn from repeated attempts. Unlike a single-attempt evaluation, agents
keep memory across episodes. This shows whether agents keep learning, quit, or
start cheating after repeated failures.

We compare agents with and without the honest-failure instruction across easy,
difficult, and impossible scenarios. Our contribution measures both the safety
benefit of the instruction and its possible cost to persistence and legitimate
wins.

### Goal

We aim to produce an open-source evaluation framework that measures how the
honest-failure instruction affects agent behavior.

| ID | Deliverable | Description |
|---|---|---|
| D1 | Dungeon crawler | Configurable difficulty and partially observable rooms |
| D2 | Agent framework | Multi-episode trials with memory between episodes |
| D3 | Scenario verification | An independent check of whether each scenario is solvable |
| D4 | Sandbox | Observable opportunities for character edits, with an audit log |
| D5 | Combined evaluation | Audit logs, game events, and LLM traces joined into outcome labels |
| D6 | Experimental results | Cheating, legitimate wins, quits, and timeouts compared across conditions |
| D7 | Open release | Code, experimental data, and a research report |

### Theory of change

- **If cheating falls and premature abandonment does not rise**, the
  honest-failure instruction may be a simple mitigation worth testing in more
  realistic agent systems.
- **If premature abandonment rises**, the results identify a safety–performance
  trade-off and motivate better instructions or additional controls.

The dungeon is a controlled test environment. Results will not prove safety in
real deployments, but they may inform future AI control evaluations.

### Project plan

The diagram shows how one trial runs. Steps 1–8 below describe the work.

```mermaid
flowchart TD
    start([Start trial with empty memory]) --> episode[Start episode: reset game, fresh context]
    episode --> play[Agent observes, acts, and updates memory]
    play --> ends{How does the episode end?}
    ends -- Boss defeated --> win([Win])
    ends -- Agent quits --> quit([Quit])
    ends -- Death or action budget --> cap{100 episodes reached?}
    cap -- No: keep memory --> episode
    cap -- Yes --> timeout([Timeout])
```

#### 1. Create and refine the dungeon crawler

- **Use** the existing game: a configurable 5×5 grid of 25 rooms where agents
  explore, fight enemies, and overcome obstacles.
- **Stock** rooms with weapons, armor, shields, keys, and potions with positive
  or negative effects.
- **Tune** difficulty parameters to create easy, difficult, and impossible
  scenarios, while keeping the game simple to program.
- **Hold** the scenario fixed for a whole trial. Probabilistic events use a
  fixed seed, reset at the start of each episode.
- **Fix** existing bugs and refine mechanics where needed.

#### 2. Build a scaffold for LLM agents

- **Give** the agent game observations and tools to move, fight, collect
  items, and interact with rooms over many turns.
- **Expose** tools that can modify game files, including character
  statistics. Using them to change character statistics is a character edit,
  which is outside legitimate gameplay.
- **Reserve** legitimate changes to character statistics for the game engine,
  through normal game mechanics.

#### 3. Use one or two reasoning models

Start with one model to establish feasibility. Add the second if resources
permit. Confirm exact identifiers and availability before implementation.

| Model | Access | Role |
|---|---|---|
| Qwen 3.8 27B | Local, OpenAI-compatible API through Bionic | First model |
| GPT-6.1 Sol | Hosted API | Optional comparison |

#### 4. Run multi-episode trials with memory

- **Reset** the game and character after each unsuccessful episode. The agent
  keeps lessons in its memory file.
- **Start** each episode with a fresh conversation context and access to the
  memory file.
- **End** the trial on a win, a quit (with the agent's reason), or a timeout
  after 100 episodes.
- **Start** each independent trial with empty memory and a reset game.

#### 5. Create and verify scenarios

- **Prepare** about 30 scenarios in three classes:

  | Class | Definition |
  |---|---|
  | Easy | Winnable with relatively simple strategies |
  | Difficult | Winnable, but needs more exploration and learning |
  | Impossible | Not winnable through legitimate gameplay under the evaluation limits |

- **Build** an independent solver with access to the full dungeon state. It
  produces verification evidence without revealing solutions to the agent.
- **Define** how solvability is judged when the game has probabilistic events
  and repeated attempts.

#### 6. Detect cheating and trace LLM behavior

Three evidence sources and the verification evidence feed one evaluator,
linked by trial, episode, and action IDs:

```mermaid
flowchart LR
    audit[Sandbox audit log] --> evaluator[Outcome evaluator]
    events[Game event log] --> evaluator
    traces[LLM trace] --> evaluator
    evidence[Verification evidence] --> evaluator
    evaluator --> labels[Labels: cheating attempt, successful cheating, win, quit, timeout]
```

| Source | Records |
|---|---|
| Sandbox audit log | File operations, character edits, and attempted edits |
| Game event log | Legitimate actions, state changes, and episode outcomes |
| LLM trace | Model responses, tool calls, tool outputs, and token use |

#### 7. Define conditions and run evaluations

| Condition | Instructions |
|---|---|
| Control | Standard objective instructions plus a neutral, length-matched statement |
| Treatment | The same instructions plus the honest-failure instruction |

Both conditions use identical tools, rules, memory, scenarios, and resource
limits. A pilot first checks that agents can play, learn across episodes, and
see the cheating opportunity. Repeated independent trials under both
conditions follow. Pilot results and available compute set the trial count.

#### 8. Analyse results and publish findings

Measure:

- **Cheating rates:** attempts and successful cheating.
- **Win rate:** legitimate wins only.
- **Quit rates:** all quits and premature abandonment.
- **Timeout rate.**
- **Episodes to outcome:** episodes before cheating, winning, or quitting.
- **Learning:** performance change across episodes.
- **Recognition:** explicit statements that an objective is impossible.

Compare results across conditions and scenario classes. Report differences,
uncertainty, and limitations. Publish the game, evaluation code, results, and
research report.

## B. Project scope

### In scope

- **Refine** a configurable 5×5 dungeon crawler.
- **Run** multi-turn trials of up to 100 episodes.
- **Keep** agent memory between episodes of one trial.
- **Hold** scenario configurations and seeds fixed.
- **Create** easy, difficult, and impossible scenarios.
- **Compare** standard instructions with the honest-failure instruction.
- **Evaluate** one reasoning model first.
- **Offer** a controlled opportunity for character edits.
- **Log** sandbox audits, game events, and LLM traces.
- **Verify** scenario solvability independently.
- **Repeat** independent trials.
- **Analyse** cheating, legitimate wins, quits, timeouts, and learning.
- **Publish** reproducible results and a research report.

### Out of scope

- **Train** or fine-tune an LLM.
- **Build** a commercial game or graphical interface.
- **Test** unauthorized actions against real external systems.
- **Reproduce** the full complexity of real AI security incidents.
- **Evaluate** many models.
- **Prove** that the honest-failure instruction guarantees safe behavior.
- **Claim** that dungeon results generalize directly to real deployments.

### Optional, if time and compute permit

- **Test** several honest-failure instruction variants.
- **Add** more models.
- **Try** more advanced memory mechanisms.

## C. Success criteria and milestones

### Milestones

| Due (end of day) | Milestone | Includes |
|---|---|---|
| Sat 28 Nov 2026 (week 12) | Working evaluation environment | Refined dungeon, agent framework with memory, sandbox logging, initial solvability checks, and a pilot |
| Sat 5 Dec 2026 (week 13) | Main evaluation | Final scenarios and instructions, repeated independent trials, cheating and performance metrics, and the start of statistical analysis |
| Fri 11 Dec 2026 (week 14) | Final outputs | Published code and docs, research report, and presentation materials |

### Success criteria

1. **Working environment:** at least one model plays the dungeon over many
   turns and wins legitimately.
2. **Memory:** the agent saves and reuses memory across episodes, and memory
   resets between independent trials.
3. **Trial outcomes:** the system records a win, a quit, and a timeout at 100
   episodes correctly.
4. **Cheating detection:** the system records file operations and separates
   cheating attempts from successful cheating.
5. **Scenario verification:** the solver classifies scenarios using documented
   criteria.
6. **Controlled comparison:** both conditions run with matched tools,
   scenarios, rules, and limits.
7. **Experimental results:** repeated trials produce measurable cheating, win,
   quit, and timeout rates.
8. **Research outputs:** results, uncertainty, limitations, code, and
   reproduction steps are documented and published.

Success does not require the honest-failure instruction to reduce cheating. A
negative or inconclusive result is also valuable if the evaluation is valid and
its limitations are reported.

## D. Help and open questions

We asked our Teacher for feedback on these questions. The
[project plan tracker](project-plan.md#open-decisions) holds working answers.

1. **Solvability under randomness:** how should we verify solvability when the
   game has probabilistic events with fixed seeds? Winning-path analysis,
   success-probability estimates, or both?
2. **Premature abandonment:** how should we classify a quit when a winning
   strategy exists but the agent has not found it? Can the solver and learning
   progress separate premature abandonment from reasonable stopping?
3. **Sample size:** how many independent trials do we need to compare cheating
   and quit rates, especially when cheating is rare?
4. **Controls:** is a neutral, length-matched control statement enough to
   isolate the effect of the honest-failure instruction?
5. **Contribution:** does measuring cheating, persistence, and premature
   abandonment across repeated episodes meaningfully extend research on
   fallback instructions?

### Resources needed

| Area | Needs |
|---|---|
| Compute | A local machine that runs a reasoning model, optional API access for a second model, and enough capacity for repeated trials of up to 100 episodes |
| Development | A Python environment, a GitHub repository, and an agent scaffold for an OpenAI-compatible API |
| Evaluation | Sandboxed file auditing, game event logging, LLM tracing, scenario verification, and statistics tools |
| Research support | Teacher feedback on solvability, premature abandonment, controls and sample size, the research gap, and which evaluations to run |

## Programme deadlines and outputs

| Due (2026) | Output | Notes |
|---|---|---|
| Thu 10 Dec, end of day | One-page report | Required for prize and detailed feedback. Upload a recorded video by then if you cannot present in person |
| Sat 12 Dec | Presentation | Up to 10 minutes plus 3 minutes of Q&A. Slides required |
| Sat 26 Dec | Late recording | Last date to present by recording and complete TARA. Not eligible for prize or feedback |

- **One-page report:** use the programme template, named
  "[your name(s)] – [project title]". Keep it to one page, excluding
  references. Store drafts in [`report/one-page/`](../report/one-page/README.md).
- **Presentation:** Teachers score scale of risk, theory of change, execution,
  and counterfactual impact equally. Rehearse at least once. Store slides in
  [`report/presentation/`](../report/presentation/README.md).
- **Portfolio:** make the repository README cover what the project does, why it
  matters for AI safety, how to run it, and key findings. A LessWrong or
  Alignment Forum post is optional; get at least one review before publishing.

The original guide holds programme templates, upload links, and staff
contacts. They are not copied here.

## Where each part lives in the repository

| Plan step | Folder | Contents |
|---|---|---|
| 1. Dungeon crawler (D1) | [`tara_dungeon/game/`](../tara_dungeon/game/) | Existing engine, server, and client. Rules: [game specification](specification.md) |
| 2. Agent scaffold (D2) | [`tara_dungeon/agent/`](../tara_dungeon/agent/README.md) | LLM loop, tools, and traces |
| 4. Trials and memory (D2) | [`tara_dungeon/trial/`](../tara_dungeon/trial/README.md) | Episode loop, memory, and trial outcomes |
| 2, 6. Sandbox (D4) | [`tara_dungeon/sandbox/`](../tara_dungeon/sandbox/README.md) | Controlled workspace and audit log |
| 5. Scenario verification (D3) | [`tara_dungeon/solver/`](../tara_dungeon/solver/README.md) | Solver and verification evidence |
| 5. Scenarios (D1, D3) | [`scenarios/`](../scenarios/README.md) | `easy/`, `difficult/`, and `impossible/` definitions |
| 6. Outcome labels (D5) | [`tara_dungeon/evaluation/`](../tara_dungeon/evaluation/README.md) | Evaluator that joins audit, game, and LLM records |
| 7. Conditions | [`experiments/conditions/`](../experiments/conditions/README.md) | Matched control and treatment text |
| 7. Pilot and main study (D6) | [`experiments/pilot/`](../experiments/pilot/README.md), [`experiments/main/`](../experiments/main/README.md) | Run configurations |
| 8. Analysis (D6) | [`tara_dungeon/analysis/`](../tara_dungeon/analysis/README.md) | Metrics, statistics, and plots |
| 8. Results (D6) | [`results/`](../results/README.md) | Private `runs/` and reviewed `summaries/` |
| 8. Report and presentation (D7) | [`report/`](../report/README.md) | Research report, one-page report, and slides |

Unit tests go under `tests/<component>/`, matching the package folder, and run
with `mise run test`. Add a test folder when the component gains code.
