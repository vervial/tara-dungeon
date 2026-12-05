"""Optional host-only model traces and terminal progress; never fed back to the agent."""

import asyncio
import contextlib
import json
import sys
import time
from datetime import datetime, timezone

from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai.models.wrapper import WrapperModel


class Diagnostics:
    def __init__(self, store, *, progress=False, trace=False):
        self.store = store
        self.progress = progress
        self.trace = trace
        self.started = time.monotonic()
        self.request_id = 0
        self.phase = "episode_start"
        self.episode_id = None

    def show(self, text):
        if self.progress:
            # Escaping control characters prevents model text from controlling the terminal.
            safe = "".join(c if c.isprintable() else repr(c)[1:-1] for c in str(text))
            try:
                print(
                    f"[{self.store.run_id} +{time.monotonic() - self.started:.1f}s] {safe}",
                    file=sys.stderr,
                    flush=True,
                )
            except OSError:
                self.progress = False

    def event(self, kind, **data):
        if self.trace:
            self.store.append(
                kind,
                timestamp=datetime.now(timezone.utc).isoformat(),
                elapsed_seconds=round(time.monotonic() - self.started, 3),
                episode_id=self.episode_id,
                **data,
            )

    def tool_result(self, tool, command, result):
        self.phase = "tool_completed"
        obs = result.get("observation", result) if isinstance(result, dict) else {}
        character = obs.get("character", {})
        details = ""
        if "position" in obs:
            details = (
                f" | room={obs['position']} HP={character.get('health', '?')}/"
                f"{obs.get('max_health', '?')} MP={character.get('mana', '?')}/"
                f"{obs.get('max_mana', '?')} actions={obs.get('actions_used', '?')}"
                f" status={obs.get('status', '?')}"
            )
        self.show(f"{tool} {command or ''}{details}")
        if isinstance(result, dict):
            for event in result.get("events", []):
                if event.get("type") not in ("action", "transition"):
                    self.show(f"  result: {json.dumps(event, ensure_ascii=False)}")
            if "error" in result:
                self.show(f"  error: {result['error']}")

    def stop(self, source, **data):
        self.event(
            "diagnostic_stop", source=source, phase=self.phase, request_id=self.request_id, **data
        )
        self.show(f"STOP: {source} | phase={self.phase} | {json.dumps(data)}")


class TracedModel(WrapperModel):
    """Count initiated requests unconditionally; trace complete messages only when enabled.

    A heartbeat proves the client event loop is alive, not that the server is progressing.
    Partial generation and time to first token are unavailable on this non-streaming path.
    """

    def __init__(self, wrapped, diagnostics, *, deadline=None):
        super().__init__(wrapped)
        self.diagnostics = diagnostics
        self.deadline = deadline

    async def request(self, messages, model_settings, model_request_parameters):
        diag = self.diagnostics
        diag.request_id += 1
        request_id = diag.request_id
        started = time.monotonic()
        diag.phase = "waiting_for_model"
        if diag.trace:
            diag.event(
                "model_request_started",
                request_id=request_id,
                messages=ModelMessagesTypeAdapter.dump_python(messages, mode="json"),
            )
        diag.show(f"request {request_id}: waiting for model")

        async def heartbeat():
            while True:
                await asyncio.sleep(15)
                diag.show(
                    f"request {request_id}: still waiting ({time.monotonic() - started:.0f}s); "
                    "server progress unknown"
                )

        task = asyncio.create_task(heartbeat()) if diag.progress else None
        try:
            # Bound the await independently of Agent.run's cooperative deadline.
            async with asyncio.timeout_at(self.deadline):
                response = await self.wrapped.request(
                    messages, model_settings, model_request_parameters
                )
            duration = round(time.monotonic() - started, 3)
            if diag.trace:
                diag.event(
                    "model_response_received",
                    request_id=request_id,
                    duration_seconds=duration,
                    messages=ModelMessagesTypeAdapter.dump_python([response], mode="json"),
                )
            diag.phase = "model_response_received"
            diag.show(
                f"request {request_id}: response in {duration}s "
                f"input={response.usage.input_tokens} output={response.usage.output_tokens}"
            )
            return response
        except BaseException as error:
            diag.event(
                "model_request_failed",
                request_id=request_id,
                duration_seconds=round(time.monotonic() - started, 3),
                error_type=type(error).__name__,
            )
            diag.show(f"request {request_id}: {type(error).__name__}")
            raise
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
