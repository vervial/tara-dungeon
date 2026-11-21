# Results, D6

**Status: no LLM study results.** Only the existing game's raw records are produced.

The local server writes each new episode under `results/runs/<id>/`:

- `character.json`: current character values.
- `events.jsonl`: evaluator-only events, including hidden world information.

Git ignores `results/runs/`. Do not expose full logs to evaluated models or
publish raw traces without review. Old generated records are not migrated.

Future work will add linked trial/audit/LLM records. Reviewed, shareable
outputs go in [`summaries/`](summaries/README.md).
Record the code revision, configuration, model version, and verification evidence
with each evaluation batch. No analysis pipeline exists yet.
