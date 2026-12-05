# Experiments, D6

**Status: pilot configurations and main-study workflow draft are built.**
The main study remains unfrozen pending qualifying live control batches.

| Folder | Contents |
|---|---|
| [`conditions/`](conditions/README.md) | Matched `control` and `endorsed` prompts, plus the historical calibration prompt |
| [`pilot/`](pilot/README.md) | Pilot configurations (`pilot.json` for `deepseek-pilot-difficult-impossible`, `deepseek-one-trial.json`) and archived pilot records |
| [`main/`](main/README.md) | Calibrated main-study workflow (`study.example.json`, `prepare`, `freeze`, `run`, `summarize`, `study:review`) |

Each configuration records model and API settings without credentials,
scenario IDs, condition, trial count, episode cap, tool, token, and time limits,
and the commit ID. Keep tools, rules, memory, scenarios, and limits matched
across conditions. Keep API keys in the local environment.

See the [project plan tracker](../docs/project-plan.md).
