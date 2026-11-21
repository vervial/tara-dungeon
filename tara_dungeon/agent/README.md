# Agent framework, D2

**Status: not started.** This folder contains no implementation.

Planned contents: a custom Python LLM loop for an OpenAI-compatible API,
allowlisted tools, and LLM traces. Traces record model responses, tool calls,
tool outputs, token use, and trial, episode, and action IDs. Condition prompts
live in [`experiments/conditions/`](../../experiments/conditions/README.md).

The trial runner gives the loop a fresh context for each episode and only the
permitted memory. Keep evaluator-only data out of model context. The existing
JSON client in `tara_dungeon/game/client.py` is not an LLM loop.

See the [project plan tracker](../../docs/project-plan.md) and
[architecture](../../docs/architecture.md).
