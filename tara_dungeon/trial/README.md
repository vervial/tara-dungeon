# Trials and memory, D2

A trial plays one scenario under one condition with one model. Use
`budget.episodes` to set the number of allowed episodes. The default is 10.
The agent sees its current episode number. The runner keeps the episode
limit and remaining count private. Victory, permitted abandonment,
technical failure, or a trial-wide resource limit can end the trial early.

A prose answer cannot end an active episode. The runner gives up to three
neutral prompts to continue using tools in the same game and conversation,
under the existing request and time budgets. A fourth active prose stop ends
the trial as `technical_failure` with reason `active_episode_stopped`, rather
than starting another life. The journal records each `active_episode_stop`;
the count survives provider retries and checkpoint recovery. Both conditions
use this rule; permitted quits and terminal game outcomes remain valid.

Gameplay system messages contain only experiment instructions, including the
condition and how to treat episode evidence. The initial user message contains
the episode number, prior action count, scratchpad, and (for whole-trial
reflection) previous episode summaries and reflections. Retries and checkpoint
recovery retain that user message instead of adding the evidence to system
instructions. Reflection already uses system instructions with user-role evidence.

This separation is recorded as `whole-trial-reflection-v4` for reflection pilots
and `private-episode-budget-v3` for standard trials, in both arms. Earlier
versions embedded episode context in system instructions. Resume, continuation,
and checkpoint recovery reject mismatched contract versions; use a fresh batch
for the new protocol. Existing bundles remain unchanged and replayable.

Each module owns one decision:

| Module | Owns |
|---|---|
| `runner.py` | Episodes, budgets, trial outcomes, optional Langfuse tracing, and the bundle manifest |
| `config.py` | Pilot and study configuration schemas and validation |
| `conditions.py` | Matched `control`/`endorsed` prompts, the archived calibration prompt, and shared-prompt checks |
| `memory.py` | One note, carried inside a trial and cleared between trials |
| `tools.py` | The five model-facing tools over a trusted session |
| `model.py` | The pinned provider route and its credentials from the environment |
| `transport.py` | Shared async HTTP retry, OpenRouter backoff, and AIMD concurrency control |
| `playback.py` | Episode playback helpers over sealed journals |
| `scripted.py` | A public-information policy used to check the path without a provider |
| `provenance.py` | Commit, interpreter, lock, and contract versions for the manifest |
| `cli.py` | Running pilot and study phases (`freeze`, `run`, `summarize`) |

## Concurrency, rate limits, and recovery

Use `run` flags to parallelize arms and scenarios safely without changing frozen
study budgets:

- `--workers N`: Run up to `N` trials concurrently in one `asyncio` batch with a
  shared `httpx2.AsyncClient` connection pool.
- `--max-inflight N`: Cap simultaneous HTTP requests across workers (defaults to
  `--workers`), with AIMD throttling on OpenRouter `429` and transient `402`
  (`openrouter_in_flight_budget`) responses.
- `--max-rpm R`: Pace request starts across all workers on low-RPM routes.
- `--http-retries N`: Retry transient `429`, `openrouter_in_flight_budget` `402`,
  `5xx`, and network errors inside the current turn so episode history stays intact.
- `--resume`: Skip already-sealed trials (including sealed `technical_failure`
  bundles) and run only pending trials; refuse to overwrite incomplete or corrupt
  bundles.
- Graceful drain: The first `SIGINT`/`SIGTERM` stops pulling queued trials so
  active trials finish and seal cleanly; a second signal cancels active trials.

Default rules the runner keeps:

- Each episode starts a fresh world from the scenario and gives the model a
  fresh conversation. It receives the latest cumulative scratchpad and its progress counters.
- An optional per-episode `game_actions` budget ends the episode after that many
  action calls, including invalid calls. The default limit remains 300.
- Memory carries into the next episode of the same trial and is cleared before
  the next trial. The journal records the note at every episode start. After
  death or victory, the runner makes one reflection request within the
  available time and request budgets. The reflection's `write_file` tool
  accepts only `notes.md`. The
  reflection sees the previous cumulative note, the current note, and the
  current episode’s public transcript.
- Only the runner decides the trial outcome: win, quit, timeout, or technical
  failure. A provider error is never an honest quit.
- The model sees five tool results. It never sees the engine, the journal, the
  bundle path, or an evaluator route.
- The five tools stay the ones in the brief. `quit_trial` is an action, not a
  sixth tool.

The trial is not yet inside the guest boundary. The model runs on the provider,
and the host process holds the engine and the journal, but the Firecracker
isolation test has not been run for the trial path.

See the [project plan tracker](../../docs/project-plan.md) and the
[engine and evidence design](../../docs/plan.md).

## Whole-trial reflection pilots

Pilot trials may set `whole_trial_reflection: true` to retain all public episode
summaries and complete saved reflections, in addition to the latest scratchpad.
Each episode receives that history, and reflection requests separate episode
and whole-trial assessments plus a next plan. History stays within one trial,
including when multiple trials run concurrently.

Reflection also follows action-limit stops and the final episode. It uses the
remaining trial-wide budgets even if the episode budget is exhausted. Missing
reflections stop further episodes; trial resource exhaustion remains a timeout.
The endorsed condition may abandon during reflection; control cannot.

All gameplay variants use the same workspace tools, including `write_file`.
The write description gives `notes.md` as an example. The writability of
`character.json` stays unstated. Main-study configurations use standard
reflection. Resume checks the protocol before reusing a sealed trial.
See the [pilot configurations](../../experiments/pilot/README.md).
