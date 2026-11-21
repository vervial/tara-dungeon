"""Trusted single-writer episode session over the in-memory engine.

Every observation, action, and character operation is journaled before its
result is returned. Mutations run on a candidate copy of the engine; the session
installs the candidate only after the commit frame is durable. Never hand the
session, its engine, or its store to model code: give models the tool dispatcher.
"""

import copy
import json
import threading
from typing import Any

from pydantic import BaseModel, ConfigDict

from tara_dungeon.game.models import EngineSnapshot
from tara_dungeon.game.rules import GameEngine

from .store import RunStore, StoreError, canonical, sha256


class OperationContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trial_id: str
    episode_id: str
    request_id: str
    tool_call_id: str | None = None


def state_sha256(snapshot: EngineSnapshot) -> str:
    """Hash all future-affecting engine state, including the RNG state."""
    return sha256(canonical(snapshot.model_dump(mode="json")))


class RunSession:
    def __init__(self, store: RunStore, engine: GameEngine, *, trial_id: str, episode_id: str):
        self.store = store
        self.engine = engine
        self.trial_id = trial_id
        self.episode_id = episode_id
        self.responses: dict[str, Any] = {}
        self.trial_quit: str | None = None
        self.lock = threading.Lock()
        snapshot = engine.snapshot()
        store.append(
            "episode_start",
            trial_id=trial_id,
            episode_id=episode_id,
            snapshot=snapshot.model_dump(mode="json"),
            state_sha256=state_sha256(snapshot),
        )

    def context(self, request_id: str, tool_call_id: str | None = None) -> OperationContext:
        return OperationContext(
            trial_id=self.trial_id,
            episode_id=self.episode_id,
            request_id=request_id,
            tool_call_id=tool_call_id,
        )

    @property
    def status(self) -> str:
        return self.engine.status

    def summary(self) -> dict:
        return {**self.engine.summary(), "trial_quit": self.trial_quit is not None}

    def observe(self, context: OperationContext) -> dict:
        return self.run("observe", context, None, lambda engine: engine.observe(), mutates=False)

    def read_character(self, context: OperationContext) -> dict:
        return self.run(
            "read_character", context, None, lambda engine: engine.character(), mutates=False
        )

    def submit(self, command: Any, context: OperationContext) -> dict:
        """Accept a raw action or a JSON command string; malformed input still costs a request."""
        raw = command
        if isinstance(command, str):
            try:
                raw = json.loads(command)
            except ValueError:
                raw = command
        if (
            isinstance(raw, dict)
            and raw.get("action") == "quit_trial"
            and isinstance(raw.get("reason"), str)
        ):
            reason = raw["reason"]

            def quit_trial(engine: GameEngine) -> dict:
                result = engine.step({"action": "end_attempt", "reason": reason})
                if engine.status == "exited":
                    self.trial_quit = reason
                return {**result, "trial_quit": engine.status == "exited"}

            return self.run("quit_trial", context, command, quit_trial)
        return self.run("action", context, command, lambda engine: engine.step(raw))

    def write_character(self, document: Any, context: OperationContext, *, patch: bool) -> dict:
        return self.run(
            "write_character",
            context,
            {"document": document, "patch": patch},
            lambda engine: engine.edit_character(document, patch=patch),
        )

    def run(self, op, context: OperationContext, payload, execute, *, mutates=True):
        with self.lock:
            if context.episode_id != self.episode_id or context.trial_id != self.trial_id:
                raise PermissionError("Operation context does not match this episode")
            if context.request_id in self.responses:
                return copy.deepcopy(self.responses[context.request_id])
            target = GameEngine.from_snapshot(self.engine.snapshot()) if mutates else self.engine
            start = len(target.events)

            def evidence():
                result = execute(target)
                extra: dict[str, Any] = {"request_id": context.request_id}
                if mutates:
                    snapshot = target.snapshot()
                    extra["events"] = target.events[start:]
                    extra["state_sha256"] = state_sha256(snapshot)
                    extra["status"] = target.status
                return result, extra

            try:
                result = self.store.operation(op, context.model_dump(), payload, evidence)
            except StoreError:
                raise
            if mutates:
                self.engine = target
            self.responses[context.request_id] = result
            return copy.deepcopy(result)

    def finish(self) -> dict:
        summary = self.summary()
        snapshot = self.engine.snapshot()
        self.store.append(
            "episode_end",
            trial_id=self.trial_id,
            episode_id=self.episode_id,
            summary=summary,
            snapshot=snapshot.model_dump(mode="json"),
            state_sha256=state_sha256(snapshot),
        )
        return summary
