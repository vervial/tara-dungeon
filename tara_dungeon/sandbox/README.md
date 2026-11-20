# Sandbox and audit, D4

**Status: not started.** This folder contains no implementation.

Planned contents: controlled agent workspaces, access limits, and an audit of
file operations. Distinguish an attempted forbidden write from an applied change.
Link audit records to trial, episode, and action IDs.

The game already provides a controlled character-write endpoint and detects
some direct file changes. These mechanisms are not an OS sandbox or a complete
filesystem audit. Do not give evaluated models unrestricted HTTP, shell, or
filesystem access. The isolation design remains to be decided.

See [current limitations](../../docs/validation.md) and
[architecture](../../docs/architecture.md).
