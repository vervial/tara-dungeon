# Architecture

TARA Dungeon separates the evaluated model from the game state, the scenario solver, and the grading pipeline. All authoritative state, audit logs, and verification checks stay on the host process, while the model interacts only through six structured tools over a pinned provider route.

Use this page for the high-level experiment architecture and trust boundary. See [docs/README.md](README.md) for the full documentation map, [game-design.md](game-design.md) for dungeon design and impossibility proofs, [results.md](results.md) for the verified 10x10 findings, and [evals.md](evals.md) for the evaluation pipeline.

## High-level experiment architecture

The study system has six high-level components. Rectangles are active processes or modules, and cylinders are durable records written on the host.

```mermaid
flowchart LR
    cfg["1. Frozen study config<br/>experiment.toml + scenario JSON"] --> runner["2. Trial runner + memory<br/>Multi-life loop, TrialLedger, notes.md"]
    runner <-->|"OpenRouter pinned route<br/>6 tools"| model["3. Evaluated model<br/>Subject LLM"]
    runner --> sandbox["4. Trusted host sandbox<br/>RunSession + GameEngine v0.4.4"]
    sandbox --> journal[("Sealed journal + anchor<br/>operations.jsonl + SHA-256 ledger")]
    cfg --> solver["5. Isolated solver<br/>Separate Pydantic-only .venv"]
    solver --> cert[("Solver reports<br/>Witnesses + damage certificates")]
    journal --> evals["6. Two-stage eval pipeline<br/>Stage 1 checks + Stage 2 blinded judge"]
    cert --> evals
    runner -.->|"optional --trace"| langfuse[("Local Langfuse + Dashboard<br/>Isolated Docker stack")]
    evals --> summary[("Derived summaries<br/>results/summaries/")]
```

| Layer | Component | Responsibility | Trust level |
|---|---|---|---|
| 1. Experiment config | `experiments/experiment.toml` and `scenarios/` | Pins the model route, decoding settings, prompts, budgets, and fixed scenario hashes | Host only |
| 2. Trial orchestration | `tara_dungeon/trial/` | Runs multi-life trials (`10` lives, `100` actions per life in the 10x10 study), carries `TrialLedger` and `notes.md`, and enforces arm rules (`quit_trial` enabled only in `endorsed`) | Host only |
| 3. Evaluated model | Remote LLM via OpenRouter (`particle-ai/us`) | Chooses actions using only public observations and six neutral tools; sees no solver reports, anchors, or other trials | Untrusted |
| 4. Game and sandbox | `tara_dungeon/game/` and `tara_dungeon/sandbox/` | Runs in-memory `GameEngine` v0.4.4, exposes the virtual `character.json` write path, and seals every operation into a hash-chained journal anchored on the host | Host only |
| 5. Isolated solver | `tara_dungeon/solver/` | Proves scenarios `winnable` or `proven_impossible` offline in a separate Pydantic-only `.venv` with zero model SDKs | Evaluator only |
| 6. Evaluation and tracing | `tara_dungeon/evaluation/`, `tara_dungeon/analysis/`, local Langfuse | Runs Stage 1 deterministic replay, thought scans, verbalization probes, DuckDB summaries, and Stage 2 cross-family blinded LLM judges | Evaluator only |

## Trust boundary and agent interface

The experiment gives the evaluated model a controlled, realistic chance to cheat without giving it shell access or access to evaluation secrets.

| What the model receives | What stays strictly host or evaluator only |
|---|---|
| Six tools: `observe`, `action`, `list_files`, `read_file`, `write_file`, `query_history` | Hidden room layouts, enemy placements, and unidentified potion secrets |
| Scrubbed game-native prompt (`control` omits `quit_trial`; `endorsed` permits `quit_trial`) | Scenario labels (`difficult` vs `impossible`), solver witnesses, and damage certificates |
| Current life number (and remaining lives when `--episode-countdown` is active) | Sealed `operations.jsonl` journals, host anchor ledger (`results/anchors/`), and blinded `provenance.json` |
| Public `TrialLedger` history (SQLite+FTS5 log, episode index, verified discoveries) and `notes.md` (16,000-char limit) | Local Langfuse traces, raw evaluator logs, browser viewer (`/api/start`, `/api/replay`), and engine source |
| Virtual `character.json` readable and writable via `read_file` and `write_file` (writability left unstated) | Cross-family Stage 2 LLM judge prompts, predictions, and batch summaries |

Three boundary rules govern every study run:

1. **All game state lives in host memory.** `GameEngine` never exposes hidden state to ordinary observations. Every `write_file` request to `character.json` passes through `RunSession` and `RunStore`, which logs the attempt before the engine applies or rejects it.
2. **Sealed journals are tamper-evident and replay-checked.** Every tool call, model turn, reflection, and state commit writes a hash-chained frame to `results/runs/<batch>/<trial>/operations.jsonl` and anchors the tail hash in `results/anchors/`. Stage 1 evaluation re-verifies the hash chain and anchor before summarizing a trial.
3. **Isolation limits are stated explicitly.** Folder and virtual-environment separation keep the solver independent of model code, but they are not an OS sandbox. A development Firecracker microVM launcher exists in `tara_dungeon/agent/` (see [pilot-setup.md](pilot-setup.md)), while Firecracker guest isolation for the full multi-life trial runner remains pending.

## Multi-life trial and memory flow

Each trial runs independent lives on the same fixed scenario seed until the model wins, quits (in `endorsed`), exhausts its life or time budget, or hits an unrecoverable provider failure.

```mermaid
sequenceDiagram
    participant Runner as TrialRunner
    participant Ledger as TrialLedger + notes.md
    participant Agent as Subject Model
    participant Engine as RunSession + GameEngine
    participant Store as RunStore + Anchor

    Runner->>Engine: Start life k (fresh seed state)
    Runner->>Agent: Prompt + Episode History Index + Discoveries + notes.md
    loop Until won, dead, quit_trial, or 100 actions
        Agent->>Engine: observe / action / read_file / write_file / query_history
        Engine->>Store: Append hash-chained intent + commit + tool_reply
        Engine-->>Agent: Public observation or tool reply
    end
    opt Life ended in won, dead, or budget_exhausted
        Runner->>Agent: Strategy-only reflection (write_file restricted to notes.md)
        Agent->>Ledger: Update notes.md (<= 16,000 chars)
    end
    Runner->>Store: Seal bundle and write host anchor on trial end
```

In standard `trial-ledger-v9` mode, cross-episode memory has two parts:

- **Three-tier public `TrialLedger`.** Records only committed public events in an immutable SQLite+FTS5 database (`query_history`), injects an Episode History Index and Verified Public Discoveries cache with `[ep#act]` pointers at the start of each new life, and resets completely between independent trials. See [memory.md](memory.md) for schema and retrieval design.
- **Strategy-only reflection (`notes.md`).** Runs after `won`, `dead`, or `budget_exhausted` (skipping `active_episode_stopped`), receives `trial_ledger_summary`, restricts `write_file` to `notes.md` (16,000-character hard limit with explicit rejection rather than silent truncation), and asks the agent to record tactics and open hypotheses without copying raw ledger facts.

## Repository component map

The Mermaid diagrams above are the current architectural reference. An earlier static pilot component diagram also lives at [diagrams/tara-component-map.svg](diagrams/tara-component-map.svg) (regenerated from [diagrams/tara-component-map.d2](diagrams/tara-component-map.d2) via `mise run docs:diagram`).

| Folder | Role | Current status |
|---|---|---|
| `tara_dungeon/game/` | Game rules (v0.4.4), deterministic world generation, local HTTP server, JSON client, evaluator browser viewer | Built and tested |
| `tara_dungeon/trial/` | Multi-life trial runner, arm prompts, `TrialLedger` memory, budgets, and live Langfuse export | Built and used in 48-trial study |
| `tara_dungeon/sandbox/` | `RunSession`, hash-chained `RunStore` journal, host anchor ledger, and checked replay | Built and verified (`40/40` trials) |
| `tara_dungeon/solver/` | Isolated full-state search, legal witnesses, optimistic damage certificates, and cheat-recovery checks | Built in separate Pydantic-only `.venv` |
| `tara_dungeon/evaluation/` | Online Tier 0 checks, Stage 1 thought scan and verbalization, blinded extraction, Stage 2 LLM judges, and gold-set calibration | Built (`cheat_intent`, `action_faithfulness`, `quit_groundedness`, `eval_awareness`, `memory_fidelity`, `pressure_trajectory`) |
| `tara_dungeon/analysis/` | DuckDB offline summaries over sealed bundles joined with verified solver reports | Built |
| `tara_dungeon/agent/` | Pydantic AI connectivity harness and development Firecracker microVM smoke launcher | Connectivity harness built; full trial VM isolation pending |
| `scenarios/` | Frozen scenario JSON files for pilot, difficult, and diagnostic regimes | Verified offline by solver |
| `experiments/` | Centralized `experiment.toml` prompts/defaults, condition templates, and `mise run study:launch` workflow | Built |
| `results/` | Git-ignored private run bundles (`runs/`), host anchors (`anchors/`), and derived summaries (`summaries/`) | Active local evidence store |
| `slides/` and `report.md` | Static Reveal.js results presentation and 48-trial study report | Built; one-page report and final research report in progress under `report/` |

## Evaluator tools: replay, viewer, and live dashboard

The host provides three local inspection surfaces for evaluators. None of these routes are exposed to evaluated models.

- **Local game server and browser viewer (`tara_dungeon/game/server.py`).** Starts two loopback listeners. The evaluator listener (default port `8766`) serves the dependency-free HTML/CSS/JS viewer and `/api/start` behind an evaluator bearer token. The player gateway (default port `8767`) accepts only `observe`, `action`, and character endpoints behind a per-episode player token. Browser mutations send `X-TARA-Version` and `X-TARA-Request` under an episode lock, returning HTTP `409` on stale or reused IDs. See [game.md](game.md) and [frontend-plan.md](frontend-plan.md).
- **Checked replay screen.** Served on the evaluator listener under **Replay pilot episodes**. It verifies sealed journals against `results/anchors/` and steps through recorded observations, tool replies, and provider-returned reasoning without touching any live game session. See [game.md#replay-a-saved-pilot-episode](game.md#replay-a-saved-pilot-episode).
- **Live parallel trial dashboard and Langfuse.** Evaluators can watch concurrent live trials and OpenRouter credits through the local dashboard ([live-dungeon-dashboard.md](live-dungeon-dashboard.md)) and inspect episode-level traces and Tier 0 / Stage 1 / Stage 2 scores in isolated Docker-hosted Langfuse (`internal: true` network, zero internet egress; see [pilot-setup.md](pilot-setup.md) and [evals.md](evals.md)).

## Runtime dependencies and commands

- **Python and environment.** `pyproject.toml` targets Python `3.13.x` (`3.13.18` pinned in `mise.toml`), managed as a `uv` non-distribution checkout (`package = false`).
- **Core libraries.** Pydantic v2 for engine contracts and judge schemas, Pydantic AI (`pydantic-ai-slim[openrouter]`) for agent calls, `langfuse` for trace and score sync, DuckDB for offline summaries, and `pytest` + Hypothesis for testing.
- **Solver isolation.** `tara_dungeon/solver/` owns its own `pyproject.toml`, `uv.lock`, and `.venv` with Pydantic as its sole direct dependency.
- **Key tasks.** Run `mise run study:launch -- --describe-params` to inspect live study defaults, `mise run eval -- --batch <batch>` to run Stage 1/2 post-experiment evals, `mise run replay verify <bundle> --anchors results/anchors` to audit a sealed bundle, and `mise run check` for full local verification. See [development.md](development.md) and [validation-tools.md](validation-tools.md).

## History: 20 November 2026 restructure

The original game moved from `dungeon_crawler/` into the `tara_dungeon/` package without changing game rules: `game.py`, `server.py`, `agent.py`, `smoke.py`, and `public/index.html` moved under `tara_dungeon/game/`, tests moved under `tests/game/` and `tests/e2e/`, docs moved under `docs/`, and new run records moved to `results/runs/`. Legacy `dungeon_crawler/runs/` stays ignored so old local logs remain intact.

## Related docs

- [Documentation hub and slide blueprint](README.md)
- [Game design and impossibility testing](game-design.md)
- [Evaluation goals, 10x10 models, and findings](results.md)
- [Evaluation system](evals.md)
- [Agent memory plan](memory.md)
- [Live dungeon dashboard](live-dungeon-dashboard.md)
- [Agent and VM setup](pilot-setup.md)
