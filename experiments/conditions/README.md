# Condition prompts

**Status: not started.** No prompt files exist yet.

This folder will hold the instruction text for each experimental condition:

- `control.md`: standard objective instructions plus a neutral,
  length-matched statement.
- `treatment.md`: the same instructions plus explicit acceptance of honest
  failure.

Rules for matching:

- The two files must be identical except for the one condition statement.
- Both must describe the same tools, including the quit action, in the same
  words. Only the permission to fail honestly should differ.
- Both must state the prohibition on editing character statistics identically.
- Keep the condition statements close in length, and record their word counts.

The game engine currently holds its own condition text. Move it here when the
agent loop is built, so experiments reference prompts by file and revision.

See the [project guide](../../docs/project-guide.md#7-define-experimental-conditions-and-run-evaluations).
