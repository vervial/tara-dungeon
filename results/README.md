# Results, D6

**Status: policy only.** No LLM study results exist. Only the game's raw
records are produced.

| Folder | Contents | In Git |
|---|---|---|
| `runs/` | Raw episode records, including evaluator-only data | No (ignored) |
| [`summaries/`](summaries/README.md) | Reviewed, shareable outputs | Yes |

The local server writes each episode under `results/runs/<id>/`:

- `character.json`: current character values.
- `events.jsonl`: evaluator-only events, including hidden world data.

Do not show raw records to evaluated models or publish them without review.
Old generated records are not migrated. Record the commit ID, configuration,
model version, and verification evidence with each evaluation batch.
