# Agent framework, D2

**Status: not started.** This folder contains no implementation.

Planned contents: a custom Python LLM loop for an OpenAI-compatible API,
allowlisted tools, matched control and treatment prompts, and execution traces.
Log model responses, tool calls, outputs, token use, and shared record IDs.
Keep evaluator secrets outside model context.

The trial runner will create a fresh context for each episode and supply only
the permitted persistent memory. The current JSON client remains in
`tara_dungeon/game/client.py`; it is not an LLM loop.

See the [project plan](../../docs/project-plan.md) and
[architecture](../../docs/architecture.md).
