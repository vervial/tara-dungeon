# Experiments, D6

**Status: pilot configurations and main-study workflow draft are built.**
The main study remains unfrozen pending qualifying live control batches.

| Folder | Contents |
|---|---|
| [`conditions/`](conditions/README.md) | Matched `control` and `endorsed` prompts, plus the historical calibration prompt |
| [`pilot/`](pilot/README.md) | Standard and whole-trial reflection presets, plus archived pilot records |
| [`main/`](main/README.md) | Main-study template and freeze, run, summary, and review commands |

Each configuration records model settings, scenarios, conditions, and budgets.
The freeze records the commit ID. Keep tools, rules, memory, scenarios, and limits matched
across conditions. Keep API keys in the local environment.

Use the [operator and coding-agent runbook](run-experiment.md) to prepare and verify a run.
See the [project plan tracker](../docs/project-plan.md) for study status.

Run `mise run study -- options` to list the preset defaults and scenarios
with current checked solver reports. Run `mise run study -- prepare --help`
to see which settings you can pass to the configuration generator.
