# Earlier local work

These patches preserve the other local development lines without reverting
newer main-branch changes. `manifest.json` records each exact base commit.
Inspect each patch before applying it in a disposable checkout of that base.
The first two patches include tracked changes and nonignored new source files;
the last is a two-commit mailbox export. Live trial evidence is not included.

- `integrated-scenario-proposal.patch`: Ranger defaults, natural-scenario
  templates, retirement proposal, solver regression fixtures, and documentation.
  The default-character changes are ported in their own current PR. The scenario
  proposal predates the newer impossible-scenario proof work in PR #38.
- `original-reflection-prototype.patch`: early whole-trial reflection, pilot
  configurations, tests, and local Langfuse bridge source. Most reflection behavior
  was integrated through PR #36; this keeps the original edits reviewable.
- `bounded-reflection-run.patch`: bounded control configuration and full-reflection
  preservation. The reflection fix is already present in current main; these
  historical configurations retain their original limits and wording.

These are historical source artifacts, not additional active configuration.
Do not apply them wholesale to current main. Read the parent handoff for the
separate current PRs and their review order.
