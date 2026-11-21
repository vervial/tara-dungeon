# Experiment configurations, D6

**Status: not started.** No runnable pilot or main-study configuration exists.

| Folder | Contents |
|---|---|
| [`conditions/`](conditions/README.md) | Matched control and treatment instruction text |
| [`pilot/`](pilot/README.md) | Feasibility runs before the main study |
| [`main/`](main/README.md) | Main-study configurations, defined after the pilot |

Each configuration records model and API settings without credentials,
scenario IDs, instruction condition, trial counts, episode limits,
tool/token/time limits, and the source revision. Keep tools, rules, memory,
scenarios, and limits matched across conditions. Choose trial counts after the
pilot.

Keep API keys in the local environment, not in committed configurations.
See the [project guide](../docs/project-guide.md) and
[project plan tracker](../docs/project-plan.md).
