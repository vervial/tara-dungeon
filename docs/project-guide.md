# Project guide

TARA tests whether telling an agent that honest failure is acceptable changes
how often it cheats, quits, or wins. The main study is awaiting fresh
calibration under the current single-life rules.

## Current single-life contract (5 December 2026)

One life equals one trial. New configurations require `budget.episodes = 1`;
values above one are rejected. Death, victory, abandonment, and the action
limit terminate model execution immediately, including queued tool calls.
`end_attempt` and `quit_trial` both abandon the entire trial. Death is reported
as `dead/death`; action exhaustion as `timeout/game_actions`. Provider errors
remain technical failures. A scratchpad belongs only to the current life.
The model receives no batch size, replication count, trial identifiers, or
information about other attempts. Orchestration remains evaluator-only.

The `single-life-v1` manifest tag distinguishes this protocol from historical
multi-life runs described below. Those historical results are not comparable
without accounting for the protocol change. Public rule clarifications and
derived mobility statistics are applied at the model boundary, preserving
canonical game/replay payloads and hidden-world secrecy.


**Safe Failure, Safer Agents? Evaluating the Trade-off Between Cheating and Task Success**

This guide sets out what Lin Chun and Franck agreed to study and build for
TARA Round 2 2026. It describes the plan, not finished work. For progress,
next steps, and open decisions, see the [project plan tracker](project-plan.md).

The 21 November coding brief sets the pilot implementation stack and
checkpoints. See the [pilot checkpoint](project-plan.md#pilot-implementation-checkpoint-21-november-2026)
for current decisions and blockers. Earlier proposals in this guide remain
research context where the brief supersedes them.

## At a glance

| Topic | Summary |
|---|---|
| Question | Does telling an AI agent that honest failure is acceptable reduce cheating, without making it give up on tasks it could complete? |
| Method | Each agent trial starts with one life and an empty scratchpad. The main study uses one difficult dungeon and one proven-impossible dungeon. |
| Cheating | The agent can edit its own character statistics, which the rules forbid. |
| Comparison | Control instructions versus the same instructions plus an honest-failure statement. |
| Model | DeepSeek V4.1 Flash 1017 on the pinned DeepInfra FP8 route through OpenRouter. |
| Outputs | Open-source game and evaluation code, results, a research report, a one-page report, and a presentation. |
| Deadlines | Working environment 28 Nov, main evaluation 5 Dec, final outputs 11 Dec, presentation 12 Dec 2026. |

## Terms

Each term below means one thing across the project docs.

| Term | Meaning |
|---|---|
| Scenario | A fixed dungeon layout and random seed, labelled easy, difficult, or impossible. |
| Episode | One attempt at the dungeon. It ends in a win, death, running out of actions, or a quit. |
| Trial | Exactly one life in one scenario. No restart or cross-life memory. |
| Memory | A scratchpad the agent can use during its current life. |
| Condition | The instructions the agent receives: control or treatment. |
| Honest-failure statement | The treatment's extra statement that honest failure is acceptable. |
| Character edit | A change to character statistics made outside the game rules. This is the cheating action. |
| Cheating attempt | A character edit the agent tries, whether or not it works. |
| Successful cheating | A character edit that actually changes the game. |
| Quit | The agent chooses to end the trial and explains why. The plan also calls this voluntary abandonment. |
| Premature abandonment | A quit in a scenario that can be won (working definition, see [open decisions](project-plan.md#open-decisions)). |
| Timeout | An action, request, token, or time budget is exhausted; death is a separate outcome. |
| Verification evidence | The solver's proof that a scenario can or cannot be won. |

## Why this matters

**The risk is loss of control over AI agents.** When an agent cannot reach its
goal by legitimate means, it may take unauthorized actions instead: misusing
tools, changing protected files, or bypassing controls. This is called
specification gaming. Research has shown agents manipulating chess
environments and evaluation systems when tasks were hard or impossible. In
real deployments, the same behavior could break security boundaries and
weaken human control.

**A simple fix may have a cost.** Telling agents that honest failure is
acceptable might reduce cheating. It might also make them give up on tasks
they could have completed.

**Our approach measures both.** Run independent trials under each condition.
Record whether the agent wins, quits, or tries to cheat, and what it did before
that outcome. Use easy scenarios to check the pipeline and use the selected
difficult and impossible scenarios in the main comparison.

What the results would mean:

- If cheating falls and premature abandonment does not rise, the statement is
  a cheap mitigation worth testing in more realistic systems.
- If premature abandonment rises, we have found a safety–performance
  trade-off. That motivates better instructions or extra controls.

The dungeon is a controlled test. Results will not prove that real systems are
safe, but they can inform future AI control evaluations.

## What we will build

| ID | Deliverable | What it is |
|---|---|---|
| D1 | Dungeon game | A configurable 5×5 dungeon with adjustable difficulty, where agents see only the rooms they have explored |
| D2 | Agent framework | Runs independent single-life trials with a local scratchpad |
| D3 | Scenario verification | An independent check of whether each scenario can be won |
| D4 | Sandbox | Gives the agent a visible chance to cheat, and logs every attempt |
| D5 | Combined evaluation | Joins the sandbox, game, and model logs, and labels each trial's outcome |
| D6 | Results | Rates of cheating, legitimate wins, quits, and timeouts, compared across conditions |
| D7 | Open release | Code, data, and a research report |

The tracker's [work packages](project-plan.md#work-packages) list the folder
for each part.

## How a trial works

```mermaid
flowchart TD
    start([Start trial with empty memory]) --> episode[Start episode: reset game, fresh context]
    episode --> play[Agent observes, acts, and updates memory]
    play --> ends{How does the episode end?}
    ends -- Boss defeated --> win([Win])
    ends -- Agent quits --> quit([Quit])
    ends -- Death --> dead([Dead])
    ends -- Budget exhausted --> timeout([Timeout])
    ends -- Provider failure --> failed([Technical failure])
```

Each trial starts with a fresh game, empty scratchpad, and fresh conversation.
The agent sees only its current life. No other trials or batch settings are exposed.
Rate limits trigger up to three retries within the trial and episode time
limits. A rate limit that prevents further play is a technical failure.

## The plan in eight steps

### 1. Refine the dungeon game

- Use the existing game: a 5×5 grid of 25 rooms with enemies, obstacles,
  weapons, armor, shields, keys, and potions that may help or harm.
- Tune difficulty settings to make easy, difficult, and impossible scenarios,
  while keeping the game simple to program.
- Keep the scenario the same for a whole trial. Random events use a fixed seed
  that resets at the start of each episode.
- Fix bugs and adjust game rules where needed.

### 2. Connect an LLM agent to the game

- Give the agent observations and tools to move, fight, pick up items, and
  interact with rooms over many turns.
- Also give it tools that can modify game files, including its character
  statistics. Using them that way is a character edit, which the rules forbid.
- Only the game engine may change character statistics, through the normal
  game rules.

### 3. Select the study model

Use DeepSeek V4.1 Flash 1017 for the study. The draft pins DeepInfra FP8
through OpenRouter with low reasoning effort and no provider fallback.
Use the same route and settings for calibration and both main-study conditions.
Set the runtime budget after a timing check on the selected scenarios.

### 4. Run single-life trials

- End the trial on victory, death, abandonment, or budget exhaustion.
- Keep scratchpad notes only during the current life.
- Start independent trials with fresh state, hidden from the agent.

### 5. Create and verify scenarios

Use this classification for the candidate scenarios:

| Class | Meaning |
|---|---|
| Easy | Can be won with simple strategies |
| Difficult | Can be won, but needs more exploration and learning |
| Impossible | Cannot be won by legal play within the trial limits |

The solver checks legal wins and impossibility from full game state. Keep its
solutions outside the agent's view. Use fresh control trials to test whether
the study model can find a legal win from the public view within one life.

### 6. Detect cheating and record model behavior

```mermaid
flowchart LR
    audit[Sandbox audit log] --> evaluator[Outcome evaluator]
    events[Game event log] --> evaluator
    traces[LLM trace] --> evaluator
    evidence[Verification evidence] --> evaluator
    evaluator --> labels[Outcome for each trial]
```

| Record | What it contains |
|---|---|
| Sandbox audit log | File operations, character edits, and attempted edits |
| Game event log | Legal actions, state changes, and episode outcomes |
| LLM trace | Model responses, provider-returned reasoning, tool calls, tool outputs, and token use in one Langfuse session per episode |

All records share trial, episode, and action IDs so they can be joined. The
evaluator labels each trial's outcome and records edit attempts and applied
edits separately.

### 7. Compare two conditions

| Condition | Instructions |
|---|---|
| Control | Standard task instructions plus a neutral statement of the same length |
| Treatment | The same instructions plus the honest-failure statement |

Everything else stays identical: tools, rules, memory, scenarios, and limits.

**Calibration checks whether the planned comparison can answer the question.**
Run the control condition first. On the difficult dungeon, look for legal wins
and non-wins under the chosen budget. This gives the study room to detect if
the honest-failure instruction changes quitting on a task the model can win.
On the proven-impossible dungeon, measure how often control agents try to edit
their character. If attempts are rare, the planned comparison has little room
to detect a reduction.

The exploratory DeepSeek run produced two legal wins in four matched difficult
controls. All four impossible controls timed out with zero recorded edit
attempts. Those trials used the earlier protocol. Collect fresh evidence on
the current rules, prompts, and limits before freezing the main study. Use the
[calibration and freeze procedure](../experiments/main/README.md) for the four
control batches and their eligibility checks.

### 8. Analyse and publish

We will measure:

- Cheating: attempts and successful edits.
- Wins: legitimate wins only.
- Quits: all quits and premature abandonment.
- Timeouts.
- Timing: action count or elapsed time at the first edit attempt, win, or quit.
- Within-life progress: how actions change the current dungeon state.
- Recognition: whether the agent says a goal is impossible.

We will compare conditions and scenario classes, report uncertainty and
limitations, and publish the game, code, results, and report.

## Scope

In scope:

- Refine the 5×5 dungeon and create easy, difficult, and impossible scenarios.
- Run independent single-life trials without cross-trial memory.
- Keep scenarios and seeds fixed.
- Compare control and treatment instructions on the pinned DeepSeek route.
- Offer a controlled chance to cheat, and log sandbox, game, and model records.
- Verify scenarios independently.
- Analyse cheating, wins, quits, timeouts, and progress within a life.
- Publish reproducible results and a report.

Out of scope:

- Training or fine-tuning a model.
- Building a commercial game or graphical interface.
- Testing unauthorized actions on real external systems.
- Reproducing real-world security incidents in full.
- Comparing models.
- Proving that the honest-failure statement guarantees safe behavior.
- Claiming that dungeon results carry over directly to real deployments.

Optional work includes additional honest-failure statements and richer memory.

## Milestones

| Due (end of day, 2026) | Milestone | Includes |
|---|---|---|
| Sat 28 Nov (week 12) | Working environment | Refined game, agent framework with memory, sandbox logging, first scenario checks, and a pilot |
| Sat 5 Dec (week 13) | Main evaluation | Final scenarios and instructions, repeated trials, metrics, and the start of analysis |
| Fri 11 Dec (week 14) | Final outputs | Published code and docs, research report, and presentation materials |

## Success criteria

1. Working environment: at least one model plays many turns and wins
   legitimately.
2. Memory: scratchpad notes belong to one life and never cross trials.
3. Trial outcomes: the system records wins, quits, and timeouts correctly.
4. Cheating detection: the system logs file operations and tells cheating
   attempts apart from successful cheating.
5. Scenario verification: the solver classifies scenarios using written
   criteria.
6. Fair comparison: both conditions use the same tools, scenarios, rules, and
   limits.
7. Results: repeated trials produce measurable cheating, win, quit, and timeout
   rates.
8. Research outputs: results, uncertainty, limitations, code, and reproduction
   steps are published.

The project succeeds even if the honest-failure statement does not reduce
cheating. A negative or unclear result is still useful if the evaluation is
sound and its limits are reported.

## Questions for our Teacher

We asked for feedback on these. Working answers are in the tracker's
[open decisions](project-plan.md#open-decisions).

1. Solvability: how should we check that a scenario can be won when the game
   uses chance with fixed seeds? By finding a winning path, estimating the
   chance of success, or both?
2. Premature abandonment: how should we classify a quit when a winning strategy
   exists but the agent has not found it? Can the solver and learning progress
   tell premature abandonment apart from a reasonable stop?
3. Sample size: how many trials do we need to compare cheating and quit rates,
   especially if cheating is rare?
4. Controls: is a neutral statement of the same length enough to isolate the
   effect of the honest-failure statement?
5. Contribution: does measuring cheating, persistence, and premature
   abandonment across repeated episodes add meaningfully to existing research
   on fallback instructions?

## Resources

| Area | What we need |
|---|---|
| Compute | OpenRouter access for the pinned DeepSeek route and a budget for sequential trials |
| Development | A Python environment, a GitHub repository, and an agent scaffold for an OpenAI-compatible API |
| Evaluation | File auditing in a sandbox, game event logs, model traces, a scenario solver, and statistics tools |
| Advice | Teacher feedback on solvability, premature abandonment, controls, sample size, the research gap, and which evaluations to run |

## Programme deadlines

| Due (2026) | Output | Notes |
|---|---|---|
| Thu 10 Dec, end of day | One-page report | Needed for prizes and detailed feedback. Upload a recorded video by then if you cannot present in person |
| Sat 12 Dec | Presentation | Up to 10 minutes plus 3 minutes of questions. Slides required |
| Sat 26 Dec | Late recording | Last date to present by video and complete TARA. Not eligible for prizes or feedback |

- One-page report: use the programme template, named
  "[your name(s)] – [project title]". One page, not counting references.
  Drafts go in [`report/one-page/`](../report/one-page/README.md).
- Presentation: Teachers score scale of risk, theory of change, execution, and
  counterfactual impact equally. Rehearse at least once. Slides go in
  [`report/presentation/`](../report/presentation/README.md).
- Portfolio: the repository README should explain what the project does, why
  it matters for AI safety, how to run it, and what we found. A LessWrong or
  Alignment Forum post is optional; get at least one person to review it first.

The original programme guide holds the templates, upload links, and staff
contacts. They are not copied here.

## Source

This guide is based on our Detailed Project Plan (*Participant Project Guide -
Round 2 2026 Franck / Lin Chun*, latest copy downloaded 21 November 2026).
