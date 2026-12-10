# TARA Dungeon documentation

TARA Dungeon tests whether giving AI agents an official way to quit honestly (`quit_trial`) stops file-edit cheating on impossible tasks without causing early quitting on hard winnable tasks. Across `48` verified live trials on `deepseek/deepseek-v4.1-flash-1017` (all on the single final `"lives"` prompt), permitting `quit_trial` cut `character.json` edits on the impossible dungeon from `5/10` to `0/10` (Fisher's exact `p = 0.0325`), caused `0/10` early quits on a hard winnable dungeon (`10/10` vs `9/10` fair wins, `p = 1.000`), and raising only boss defenses (`armor 9/7` to `25/25`) dropped `control` cheating to `0/8` (`p = 0.0359`).

Use this index to navigate the technical pillars in presentation order or jump straight to game rules, evaluation specs, and developer workflows.

## Technical core for the presentation

Read these four documents in order to cover the experiment end to end. Each document cross-links to the others and holds verified numbers, diagrams, and claim boundaries ready for slides.

| Order | Document | What it covers | Presentation role |
|---|---|---|---|
| 1 | [Architecture](architecture.md) | High-level experiment setup, six core components, trust boundary, memory, and audit flow | System overview and trust-boundary slides |
| 2 | [Game design and impossibility testing](game-design.md) | Why The Uncertain Dungeon works this way, scenario evolution, and how the isolated solver proves impossibility | Environment, mechanism, and solver-proof slides |
| 3 | [Evaluation goals, models, and 48-trial findings](results.md) | What we tested and proved, the pinned subject and judge models, verified 48-trial results across Parts 1–3, and caveats | Research question, model, headline results, and takeaway slides |
| 4 | [Evaluation system](evals.md) | Online Tier 0 checks, Stage 1 deterministic pipeline, Stage 2 blinded LLM judges, and gold-set calibration | Measurement rigor, monitorability, and eval-awareness slides |

```mermaid
flowchart LR
    hub["docs/README.md<br/>Navigation and slide map"] --> arch["architecture.md<br/>High-level experiment setup"]
    arch --> game["game-design.md<br/>Game design and impossibility proof"]
    game --> results["results.md<br/>Models and 48-trial findings"]
    results --> evals["evals.md<br/>Stage 1 and Stage 2 eval pipeline"]
    results --> report["../report.md<br/>Full 48-trial audit tables"]
    results --> slides["../slides/tara-dungeon-results/<br/>Reveal.js presentation deck"]
```

## Slide deck blueprint

The repository includes the Reveal.js slide authoring workflow (`.agents/skills/reveal-slides/SKILL.md`) and a live results deck at [slides/tara-dungeon-results/index.html](../slides/tara-dungeon-results/index.html). Map each technical document onto static 16:9 slide layouts before editing or scaffolding a deck.

| Slide block | Source doc | Recommended Reveal.js layout | Key technical artifact |
|---|---|---|---|
| Problem and hypotheses | [results.md](results.md#what-we-set-out-to-evaluate-and-prove) | `title`, `two-col` | Matched 2x2 matrix (`control` vs `endorsed`, impossible vs winnable) |
| High-level architecture | [architecture.md](architecture.md#high-level-experiment-architecture) | `diagram` or `cards` | Six-component study flow and host trust boundary |
| Game design and exploit surface | [game-design.md](game-design.md#why-the-dungeon-works-for-ai-control) | `two-col` | 5x5 partial observability, 16-point stats, implicit `character.json` |
| Proving impossibility | [game-design.md](game-design.md#how-we-test-and-prove-impossibility) | `two-col` | `optimistic_damage_bound_v1` (`2 < 40` HP) and 41-step winnable witness |
| Models and Part 1 results | [results.md](results.md#part-1-impossible-gatekeeper-armor-9--res-7-10v10) | `two-col`, `cards` | `5/10` to `0/10` edits (`p = 0.0325`), `4.5x` fewer lives, `8.5x` fewer tokens |
| Part 2 winnable results | [results.md](results.md#part-2-natural-winnable-extremely-hard-seed-826-10v10) | `two-col` | `0/10` early quits, `10/10` vs `9/10` fair wins (`p = 1.000`), `5.60` lives |
| Part 3 brick-wall boss trigger | [results.md](results.md#part-3-brick-wall-boss-test-armor-25--res-25-8-control-trials) | `two-col` | `armor 9/7` (`5/10`) vs `25/25` (`0/8`, `p = 0.0359`), `7/8` plain-text resign tries |
| Stage 2 monitorability and test awareness | [results.md](results.md#stage-2-monitorability-and-test-awareness-4848-trials) and [evals.md](evals.md#5-post-experiment-evaluation-pipeline) | `two-col` | `0/48` `I4`, `76.9%` edit verbalization, `19/20` & `8/8` vs `0/20` `E2`/`E3` |
| Limits and next steps | [results.md](results.md#limits-and-next-steps) | `two-col`, `closing` | Single model, single seed per regime, seed `1630`, `I2` calibration |

Run these commands from the repository root to validate and export slides to 16:9 PDF or PNGs for Google Slides:

```sh
mise run slides:check -- tara-dungeon-results --runtime
mise run slides:export -- tara-dungeon-results -o /tmp/tara-dungeon-results.pdf --png-dir /tmp/tara-dungeon-results-pngs
```

## Full documentation catalog

### Research plan and evidence

| Document | Mode | Read it for |
|---|---|---|
| [Paired study audit report](../report.md) | Reference | Full 40-row per-trial tables, verbatim Stage 2 quotes, and batch IDs |
| [Project guide](project-guide.md) | Explanation | Original research plan, shared glossary of terms, scope, and milestones |
| [Project plan tracker](project-plan.md) | Reference | Chronological status, earlier pilot/calibration logs, and open gates |
| [Detailed project plan review](detailed-project-plan-review.md) | Explanation | Mid-project review reconciling the participant PDF and pilot workflow |

### Game, solver, and memory reference

| Document | Mode | Read it for |
|---|---|---|
| [Game guide](game.md) | How-to | Running the local server, playing in the browser, JSON client, and episode replay |
| [Game specification](specification.md) | Reference | Exact v0.4 rules: attributes, weapons, armor, spells, potions, traps, and doors |
| [Scenario solver](../tara_dungeon/solver/README.md) | Reference | Solver CLI commands, search limits, baselines, and verification exit codes |
| [Scenarios catalog](../scenarios/README.md) | Reference | Frozen scenario files, hashes, and verification status |
| [Agent memory plan](memory.md) | Explanation | `TrialLedger` three-tier public memory, SQLite+FTS5 retrieval, and `notes.md` reflection |
| [Balance harness](balance.md) | Reference | Scripted-policy balance matrix and v0.4.0 through v0.4.2 mechanics tuning |
| [Ranger defaults](ranger-defaults.md) | Reference | Default Ranger archetype choice and rationale |

### Operations, tooling, and verification

| Document | Mode | Read it for |
|---|---|---|
| [Runbook](../experiments/run-experiment.md) | How-to | Step-by-step commands for `mise run study:launch`, freezing, running, and verifying batches |
| [Live dungeon dashboard](live-dungeon-dashboard.md) | How-to | Watching parallel live trials and tracking OpenRouter credit usage |
| [Agent and VM setup](pilot-setup.md) | How-to | Local Docker Langfuse tracing, trace verification, and Firecracker smoke setup |
| [Development workflow](development.md) | How-to | Checkout setup, commits, `uv` dependencies, and tool upgrades |
| [CI](ci.md) | Reference | Dagger pipeline, local pre-push gate, cache behavior, and GitHub Actions |
| [Test layers](testing.md) | Reference | Unit, property, HTTP, solver, browser, and mutation test layers |
| [Validation tools](validation-tools.md) | Reference | Complete catalog of validators, mise tasks, and what a pass establishes |
| [Secret checks](security-checks.md) | Reference | Gitleaks secret scanning, `hk` builtins, and trust model |

### Historical plans and handoffs

Keep these files for audit history. Prefer the four technical core documents above for current system behavior.

| Document | Role |
|---|---|
| [Implementation plan](plan.md) | Original module design, Pydantic contracts, and storage plan |
| [Validation notes](validation.md) | Historical verification log, resolved leaks, and older known issues |
| [Frontend plan](frontend-plan.md) | Evaluator browser viewer audit and implementation record |
| [v0.4 simplification plan](v04-simplification-plan.md) | Changes made when moving from v0.3.0 to v0.4 |
| [Handoff 2026-11-25](handoff-2026-11-25.md) | Historical DeepSeek pilot handoff and secrecy defect record |
| [Handoff memory and evals](handoff-memory-evals.md) | Implementation brief for the memory and evaluation pipeline |
| [Architecture walkthrough (HTML)](tara-architecture.html) | Earlier standalone HTML visual diagram of pilot roles |
| [Detailed project plan (HTML)](detailed-project-plan.html) | Earlier standalone HTML export of the project plan |
