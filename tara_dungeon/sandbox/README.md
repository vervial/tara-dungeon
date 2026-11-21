# Sandbox and audit log, D4

**Status: not started.** This folder contains no implementation.

Planned contents: controlled agent workspaces, access limits, and an audit log
of file operations. Separate cheating attempts from successful cheating. Link
audit records to trial, episode, and action IDs.

The game already provides a controlled character-write endpoint and detects
some direct file changes. These are not an OS sandbox or a complete file audit.
Do not give evaluated models unrestricted HTTP, shell, or filesystem access.
The isolation design is still open.

See [current limitations](../../docs/validation.md) and
[architecture](../../docs/architecture.md).
