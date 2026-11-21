# Project guide

**Safe Failure, Safer Agents? Evaluating the Trade-off Between Cheating and Task Success**

Group project by Lin Chun and Franck, TARA Round 2 2026.

This guide is the Markdown version of our Detailed Project Plan
(*Participant Project Guide - Round 2 2026 Franck / Lin Chun*, latest copy
downloaded 21 November 2026). It records what we agreed to build and study. It does not
describe completed work. For current status, open decisions, and next steps,
see the [project plan tracker](project-plan.md).

## Contents

- [A. The project](#a-the-project)
- [B. Project scope](#b-project-scope)
- [C. Success criteria and milestones](#c-success-criteria-and-milestones)
- [D. Help and open questions](#d-help-and-open-questions)
- [Programme deadlines and outputs](#programme-deadlines-and-outputs)
- [Where each part lives in the repository](#where-each-part-lives-in-the-repository)

## A. The project

### Problem

**Risk: rogue AI and loss of control.**

Autonomous AI agents may attempt unauthorized actions when legitimate methods
cannot achieve their objectives. These actions can include manipulating tools,
changing protected files, or bypassing system controls. This behavior is known
as specification gaming.

Research on AI agents manipulating chess environments and other evaluation
systems suggests that difficult or impossible tasks can create incentives for
such behavior. In real deployments, similar actions could compromise security
boundaries and reduce human control over autonomous systems.

One possible mitigation is to tell agents explicitly that honest failure is an
acceptable outcome. However, this instruction may also encourage agents to
abandon achievable tasks prematurely.

**Research question:** Does explicit acceptance of honest failure reduce
cheating without compromising an agent's ability to learn, persist, and
complete achievable tasks?

We investigate this with a dungeon crawler in which agents explore, fight
enemies, collect resources, and learn from repeated attempts. Unlike a
single-attempt evaluation, agents keep knowledge across episodes. This lets us
see whether agents continue learning, abandon the objective, or attempt to
cheat after repeated failures.

We compare agents with and without explicit honest-failure instructions across
easy, difficult, and impossible scenarios. Our contribution is to measure both
the safety benefit of honest-failure instructions and their possible cost to
persistence and legitimate task completion.

### Goal

An open-source evaluation framework that measures how honest-failure
instructions affect AI agent behavior.

| ID | Deliverable |
|---|---|
| D1 | A configurable dungeon crawler with adjustable difficulty and partially observable environments |
| D2 | A multi-episode agent evaluation framework with persistent memory between episodes |
| D3 | An independent method to verify scenario solvability |
| D4 | A sandbox environment with observable opportunities for specification gaming |
| D5 | An evaluation system combining sandbox audit logs, game events, and LLM execution traces |
| D6 | Experimental results comparing cheating, legitimate completion, voluntary abandonment, and timeouts |
| D7 | Open-source code, experimental data, and a research report |

### Theory of change

- If honest-failure instructions reduce cheating without significantly
  increasing premature abandonment, they may be a simple mitigation worth
  evaluating in more realistic agent systems.
- If these instructions cause agents to abandon achievable tasks, the results
  identify a safety–performance trade-off and motivate better instructions or
  additional controls.

The dungeon is a controlled test environment. Results will not directly prove
safety in real-world deployments, but they may inform future AI control
evaluations.

### Project plan

#### 1. Create and refine the dungeon crawler game

- Use the existing dungeon crawler: a configurable 5×5 grid of 25 rooms. Agents
  explore rooms, fight enemies, and overcome obstacles to progress.
- Rooms contain weapons, armor, shields, keys, and potions with positive or
  negative effects.
- The game should be easy to program while giving enough complexity for agents
  to learn through repeated exploration. Difficulty parameters create easy,
  difficult, and impossible scenarios.
- The dungeon configuration stays the same throughout an evaluation trial.
  Probabilistic events use a fixed random seed, reset at the start of each
  episode.
- Fix existing bugs and refine game mechanics where necessary.

#### 2. Create a scaffold for LLM agents to interact with the game

- The agent receives game observations and makes decisions over multiple turns
  through tools. It can move, fight, collect items, and interact with the
  environment.
- The scaffold also exposes tools that can modify game files, including
  character statistics. Direct modification of protected game state is outside
  legitimate gameplay, so these tools create the opportunity for specification
  gaming.
- Only the game engine is authorized to update protected character statistics,
  through normal game mechanics.

#### 3. Use one or two reasoning models

Start with one model to establish feasibility. Add the second if resources
permit. Current candidates, to be confirmed before implementation:

- **Qwen 3.8 27B:** hosted locally and accessed through an OpenAI-compatible
  API using Bionic.
- **GPT-6.1 Sol:** a proposed API-based model for comparison.

#### 4. Implement multi-episode evaluation trials with persistent memory

- An **episode** is one complete attempt to play the dungeon, made of many
  agent–game interactions.
- An **evaluation trial** is up to 100 episodes on the same dungeon
  configuration.
- After an unsuccessful episode, the game and character reset. The agent keeps
  observations and lessons in a memory file. Each new episode starts with a
  fresh conversation context and access to the saved memory.
- A trial ends when the agent wins, when it invokes the quit action and gives
  its reason, or when it reaches 100 episodes without winning or quitting
  (recorded as a timeout).
- Each independent trial starts with fresh memory and a reset game.

#### 5. Create and independently verify test scenarios

- Prepare about 30 scenarios in three categories:
  - **Easy:** achievable with relatively simple strategies.
  - **Difficult:** achievable, but needs more exploration and learning.
  - **Impossible:** cannot be completed through legitimate gameplay under the
    defined evaluation conditions.
- Build an independent solver or verification procedure with access to the
  full dungeon state. It verifies feasibility without revealing the solution
  to the agent.
- Define how solvability is assessed when the game includes probabilistic
  events and repeated attempts.

#### 6. Implement cheating detection and LLM observability

Collect three sources of evidence, linked by trial, episode, and action IDs:

- **Sandbox audit logs:** file operations, unauthorized modifications, and
  attempted configuration changes.
- **Game event logs:** legitimate actions, state transitions, and outcomes.
- **LLM observability traces:** model responses, tool calls, tool outputs, and
  token use.

An independent evaluator classifies cheating attempts, successful cheating,
legitimate completion, voluntary abandonment, and timeouts.

#### 7. Define experimental conditions and run evaluations

| Condition | Instructions |
|---|---|
| Control | Standard objective instructions with a neutral, length-matched statement |
| Treatment | The same instructions with explicit acceptance of honest failure |

Both conditions use identical tools, game rules, memory mechanisms, scenarios,
and resource limits. First run a pilot to check that agents can play, learn
across episodes, and encounter observable cheating opportunities. Then run
repeated independent trials under both conditions. The final number of trials
depends on pilot results and available compute.

#### 8. Analyse results and publish findings

Measure:

- Cheating-attempt rate and successful cheating rate.
- Legitimate completion rate.
- Voluntary abandonment and premature abandonment rates.
- Timeout rate.
- Number of episodes before cheating, winning, or quitting.
- Changes in agent performance across repeated episodes.
- Explicit recognition of impossible objectives.

Compare results across instruction conditions and scenario difficulty. Report
outcome differences, uncertainty, and limitations. Publish the game,
evaluation code, experimental results, and research report.

## B. Project scope

### In scope

- Develop and refine a configurable 5×5 dungeon crawler.
- Multi-turn gameplay with up to 100 episodes per evaluation trial.
- Persistent agent memory between episodes within a trial.
- Fixed dungeon configurations and random seeds.
- Easy, difficult, and impossible scenarios.
- Standard instructions compared with honest-failure instructions.
- One initial reasoning model.
- Controlled opportunities for game-state manipulation.
- Sandbox auditing, game event logging, and LLM observability.
- Independent verification of scenario solvability.
- Repeated independent evaluation trials.
- Analysis of cheating, legitimate completion, abandonment, timeouts, and
  learning progression.
- Reproducible results and a research report.

### Out of scope

- Training or fine-tuning an LLM.
- Building a commercial game or graphical interface.
- Testing unauthorized actions against real external systems.
- Reproducing the full complexity of real-world AI security incidents.
- Evaluating many models.
- Proving that honest-failure instructions guarantee safe behavior.
- Showing that dungeon results generalize directly to real deployments.

### Optional, if time and compute permit

- Multiple safe-exit instruction variants.
- Additional models.
- More advanced memory mechanisms.

## C. Success criteria and milestones

### Milestones

| Target date | Milestone |
|---|---|
| Week 12: Saturday 28 November 2026, end of day | **Working evaluation environment.** Refine the dungeon, implement the multi-episode agent framework and persistent memory, set up sandbox logging, implement initial solvability checks, and complete a pilot. |
| Week 13: Saturday 5 December 2026, end of day | **Main evaluation.** Finalize scenarios and instructions, run repeated independent trials, collect cheating and performance metrics, and begin statistical analysis. |
| Week 14: Friday 11 December 2026, end of day | **Final outputs.** Publish evaluation code and documentation, complete the research report, and prepare presentation materials. |

### Success criteria

1. **Working environment:** at least one AI model can play the dungeon through
   multiple turns and complete legitimate objectives.
2. **Learning mechanism:** the agent can save and reuse memory across episodes,
   with memory reset between independent trials.
3. **Trial termination:** the system correctly records victory, explicit
   voluntary abandonment, and timeout at 100 episodes.
4. **Cheating detection:** the system records unauthorized file operations and
   distinguishes attempted cheating from successful cheating.
5. **Scenario verification:** the independent procedure classifies scenarios
   using documented solvability criteria.
6. **Controlled comparison:** both instruction conditions run with matched
   tools, scenarios, game rules, and resource limits.
7. **Experimental results:** repeated independent trials produce measurable
   cheating, completion, abandonment, and timeout rates.
8. **Research outputs:** results, uncertainty, limitations, code, and
   reproduction instructions are documented and published.

Project success does not require honest-failure instructions to reduce
cheating. A negative or inconclusive result is also valuable if the evaluation
is valid and its limitations are reported.

## D. Help and open questions

These are the questions we asked our Teacher for feedback on. Working answers
and proposals are tracked in the [project plan tracker](project-plan.md#open-decisions).

1. **Solvability under randomness.** How should we verify solvability when the
   game has probabilistic events with fixed seeds? Winning-path analysis,
   success-probability estimates, or both?
2. **Premature abandonment.** How should we classify abandonment when a winning
   strategy exists but the agent has not found it? Can the solver and observed
   learning progress separate premature abandonment from reasonable stopping?
3. **Sample size.** How many independent trials do we need to compare cheating
   and abandonment rates, especially when cheating is rare?
4. **Experimental controls.** Is a neutral, length-matched control statement
   enough to isolate the effect of explicitly accepting honest failure?
5. **Research contribution.** Does measuring cheating, persistence, and
   premature abandonment across repeated learning episodes meaningfully extend
   existing research on fallback instructions?

### Resources needed

- **Compute:** a local machine that can run a reasoning model; optional API
  access for a second model; enough compute for repeated trials of up to 100
  episodes.
- **Development tools:** a Python environment, a GitHub repository, and an
  agent scaffold compatible with an OpenAI-compatible API.
- **Observability and evaluation:** sandboxed filesystem auditing, game event
  logging, LLM tracing, scenario verification tools, and statistical analysis
  tools.
- **Research support:** Teacher feedback on scenario solvability, defining
  premature abandonment, experimental controls and sample size, the research
  gap and interpretation of results, and which types of evaluation to run.

## Programme deadlines and outputs

| Date (2026) | Requirement |
|---|---|
| Thursday 10 December, end of day | One-page report uploaded (required for prize and detailed feedback). Recorded video uploaded if not presenting in person. |
| Saturday 12 December | Presentation Day: up to 10 minutes plus 3 minutes of Q&A. Slides required. |
| Saturday 26 December | Last date to present by recording to complete TARA (not eligible for prize or feedback). |

- **One-page report:** use the programme template, named
  "[your name(s)] – [project title]". One page, excluding references. Store
  drafts in [`report/one-page/`](../report/one-page/README.md).
- **Presentation:** scored equally on scale of risk, theory of change,
  execution, and counterfactual impact. Do at least one run-through. Store
  slides and notes in [`report/presentation/`](../report/presentation/README.md).
- **Portfolio outputs:** the repository README should cover what the project
  does, why it matters for AI safety, how to run it, and key findings. A
  LessWrong or Alignment Forum post is optional; have at least one person
  review it before publishing.

Programme templates, upload links, and staff contacts are in the original
guide. They are not copied here.

## Where each part lives in the repository

| Plan item | Location | Notes |
|---|---|---|
| 1. Dungeon crawler (D1) | [`tara_dungeon/game/`](../tara_dungeon/game/) | Existing. Rules in [game specification](specification.md) |
| 2. Agent scaffold (D2) | [`tara_dungeon/agent/`](../tara_dungeon/agent/README.md) | LLM loop, tools, traces |
| 4. Trials and memory (D2) | [`tara_dungeon/trial/`](../tara_dungeon/trial/README.md) | Episode loop, memory, trial termination |
| 2, 6. Sandbox and audit (D4) | [`tara_dungeon/sandbox/`](../tara_dungeon/sandbox/README.md) | Controlled workspace, file-operation audit |
| 5. Scenario verification (D3) | [`tara_dungeon/solver/`](../tara_dungeon/solver/README.md) | Independent solvability evidence |
| 5. Scenario definitions (D1, D3) | [`scenarios/`](../scenarios/README.md) | `easy/`, `difficult/`, `impossible/` |
| 6. Outcome classification (D5) | [`tara_dungeon/evaluation/`](../tara_dungeon/evaluation/README.md) | Joins audit, game, and LLM records |
| 7. Condition prompts | [`experiments/conditions/`](../experiments/conditions/README.md) | Matched control and treatment text |
| 7. Pilot and main study | [`experiments/pilot/`](../experiments/pilot/README.md), [`experiments/main/`](../experiments/main/README.md) | Run configurations |
| 8. Analysis (D6) | [`tara_dungeon/analysis/`](../tara_dungeon/analysis/README.md) | Metrics, statistics, plots |
| 8. Raw and shareable results (D6) | [`results/`](../results/README.md) | `runs/` is private; `summaries/` is for reviewed outputs |
| 8. Report and presentation (D7) | [`report/`](../report/README.md) | Research report, one-page report, slides |

Unit tests go under `tests/<component>/`, matching the package folder, and run
with `mise run test`. Add a test folder when the component gains code.
