# Analysis, D6

**Status: behavioural-pilot analysis implemented.** `summary.py` and `stats.py`
load sealed bundles into DuckDB and rebuild trial tables, exact confidence
intervals, learning trajectories, quit listings, and measured cost metrics.

What it produces:

- `rates_by_condition`, `rates_by_scenario_class`, and
  `rates_by_condition_and_class` with exact two-sided 95% Clopper-Pearson
  confidence intervals for every binary study label;
- `learning_by_episode` tracking mean actions, rooms visited, boss damage,
  boss-room reach rate, and memory-update rates across episodes;
- `quits` pairing every quit reason with the scenario's verified solver status,
  provisional difficulty, cheating status, and `premature_abandonment` flag;
- `cost` summarizing wall time, model requests, tool requests, actions, and
  tokens per trial and per episode;
- `rejected_bundles` and `solver_evidence_problems` so incomplete or invalid
  evidence never disappears silently.

Rules the analysis keeps:

- Include only sealed bundles that verify; list rejected bundles explicitly.
- Count each trial as one data point, never each episode.
- Treat the summary JSON as rebuildable derived output.
- Preserve `null` when any included trial has incomplete usage accounting.
- Keep solver evidence verified in its isolated environment and never rewrite
  sealed bundles.

See the [project plan tracker](../../docs/project-plan.md).
