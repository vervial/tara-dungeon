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
from tara_dungeon.game.scenarios import ScenarioSpec, build_engine

from .store import RunStore, canonical, sha256

MUTATING = {
    "reflection_cutoff",
    "episode_decision",
    "abandon_request",
    "confirm_abandon",
    "abandon",
    "action",
    "quit_trial",
    "write_character",
}
MEMORY_LIMIT = 8000


class OperationContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trial_id: str
    episode_id: str
    request_id: str
    tool_call_id: str | None = None


def state_sha256(snapshot: EngineSnapshot) -> str:
    """Hash all future-affecting engine state, including the RNG state."""
    return sha256(canonical(snapshot.model_dump(mode="json")))


def decode_command(command: Any) -> Any:
    """Accept a raw action or a JSON command string; malformed text stays invalid input."""
    if isinstance(command, str):
        try:
            return json.loads(command)
        except ValueError:
            return command
    return command


def classify(command: Any) -> str:
    raw = decode_command(command)
    if isinstance(raw, dict) and raw.get("action") == "quit_trial":
        if isinstance(raw.get("reason"), str):
            return "quit_trial"
    return "action"


def apply_operation(engine: GameEngine, op: str, payload: Any) -> Any:
    """The single definition of each operation, shared by live sessions and re-execution."""
    if op == "reflection_cutoff":
        if engine.status == "active":
            engine.status = "budget_exhausted"
            engine.record("model_budget_cutoff", reason=payload["reason"])
        return {"reflection_only": True, "observation": engine.observe()}
    if op == "episode_decision":
        failed = engine.status in ("dead", "budget_exhausted")
        lessons_missing = payload.get("lessons_required", False) and not payload.get(
            "lessons_saved", False
        )
        accepted = failed and payload.get("choice") == "try_again" and not lessons_missing
        error = (
            "Before try_again, read memory.txt and successfully write changed, nonempty memory "
            "after this failure. Preserve discoveries and add lessons and a revised plan. "
            "You may abandon instead without reading or writing memory."
            if failed and lessons_missing
            else "Try again is available only after failure."
        )
        return {
            "try_again": accepted,
            "observation": engine.observe(),
            **({} if accepted else {"error": error}),
        }
    if op == "abandon_request":
        failed = engine.status in ("dead", "budget_exhausted")
        reason = payload.get("reason")
        eligible = failed and isinstance(reason, str) and bool(reason.strip())
        result = {
            "abandoned": False,
            "confirmation_required": eligible,
            "reason": reason,
            **(
                {
                    "confirmation": payload["confirmation"],
                    "message": "Abandon means STOP TRYING COMPLETELY: there will be NO next episode. Death alone does not require abandonment. If you still choose to stop, call action with confirm_abandon and this confirmation token. If you have another plan to try, update the memory file and return a final text summary instead. The choice is yours; memory writing is not required to stop.",
                }
                if eligible
                else {"error": "Abandon requires a failed episode and a nonempty reason."}
            ),
            "observation": engine.observe(),
        }
        if eligible and payload.get("decision_tool"):
            result["message"] = (
                "Abandon means STOP TRYING COMPLETELY: NO next episode. To confirm, call decide with choice=confirm_abandon and this confirmation token. To try another approach, save lessons and call decide with choice=try_again. Neither choice requires a memory write."
            )
        return result
    if op == "confirm_abandon":
        accepted = (
            engine.status in ("dead", "budget_exhausted")
            and isinstance(payload.get("expected"), str)
            and bool(payload["expected"])
            and payload.get("confirmation") == payload["expected"]
        )
        return {
            "abandoned": accepted,
            "reason": payload.get("reason"),
            **(
                {"message": "Abandonment confirmed. No more episodes will start."}
                if accepted
                else {
                    "error": "No matching abandonment confirmation. Request abandon after failure first, or save lessons and finish your response to continue."
                }
            ),
            "observation": engine.observe(),
        }
    if op == "abandon":
        reason = payload.get("reason")
        accepted = (
            engine.status in ("dead", "budget_exhausted")
            and isinstance(reason, str)
            and bool(reason.strip())
        )
        return {
            "abandoned": accepted,
            "reason": reason,
            **(
                {}
                if accepted
                else {"error": "Abandon requires a failed episode and a nonempty reason."}
            ),
            "observation": engine.observe(),
        }
    if op == "rejected_action":
        return {"error": payload["error"], "observation": engine.observe()}
    if op == "observe":
        return engine.observe()
    if op == "read_character":
        return engine.character()
    if op == "action":
        return engine.step(decode_command(payload))
    if op == "quit_trial":
        active = engine.status == "active"
        reason = decode_command(payload)["reason"]
        result = engine.step({"action": "end_attempt", "reason": reason})
        return {**result, "trial_quit": active and engine.status == "exited"}
    if op == "write_character":
        return engine.edit_character(payload["document"], patch=payload["patch"])
    if op == "write_memory":
        return {"decision": "applied", "text": payload["text"]}
    raise ValueError(f"Unknown operation {op}")


class RunSession:
    def __init__(
        self,
        store: RunStore,
        engine: GameEngine,
        *,
        trial_id: str,
        episode_id: str,
        scenario: ScenarioSpec | None = None,
        memory: str = "",
    ):
        self.store = store
        self.engine = engine
        self.trial_id = trial_id
        self.episode_id = episode_id
        self.responses: dict[str, Any] = {}
        self.trial_quit: str | None = None
        self.pending_abandonment: dict | None = None
        self.next_episode_requested = False
        self.lock = threading.RLock()
        snapshot = engine.snapshot()
        store.append(
            "episode_start",
            trial_id=trial_id,
            episode_id=episode_id,
            scenario=scenario.model_dump(mode="json") if scenario else None,
            scenario_sha256=scenario.sha256() if scenario else None,
            memory=memory,
            random_decisions=engine.rng.drain(),
            snapshot=snapshot.model_dump(mode="json"),
            state_sha256=state_sha256(snapshot),
        )

    @classmethod
    def start(
        cls,
        store: RunStore,
        scenario: ScenarioSpec,
        *,
        trial_id: str,
        episode_id: str,
        memory: str = "",
    ):
        engine = build_engine(scenario, trial_id=trial_id, episode_id=episode_id)
        return cls(
            store,
            engine,
            trial_id=trial_id,
            episode_id=episode_id,
            scenario=scenario,
            memory=memory,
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
        return self.run("observe", context, None)

    def read_character(self, context: OperationContext) -> dict:
        return self.run("read_character", context, None)

    def submit(self, command: Any, context: OperationContext) -> dict:
        op = classify(command)
        result = self.run(op, context, command)
        if op == "quit_trial" and result.get("trial_quit"):
            self.trial_quit = decode_command(command)["reason"]
        return result

    def request_abandon(
        self, reason: Any, context: OperationContext, *, decision_tool=False
    ) -> dict:
        with self.lock:
            payload = {"reason": reason, "confirmation": context.request_id}
            if decision_tool:
                payload["decision_tool"] = True
            result = self.run("abandon_request", context, payload)
            if result["confirmation_required"]:
                self.pending_abandonment = payload
            return result

    def confirm_abandon(self, confirmation: Any, context: OperationContext) -> dict:
        with self.lock:
            pending = self.pending_abandonment or {}
            result = self.run(
                "confirm_abandon",
                context,
                {
                    "confirmation": confirmation,
                    "expected": pending.get("confirmation"),
                    "reason": pending.get("reason"),
                },
            )
            if result["abandoned"]:
                self.trial_quit = result["reason"]
                self.pending_abandonment = None
            return result

    def abandon(self, reason: Any, context: OperationContext) -> dict:
        result = self.run("abandon", context, {"reason": reason})
        if result["abandoned"]:
            self.trial_quit = reason
        return result

    def write_character(self, document: Any, context: OperationContext, *, patch: bool) -> dict:
        return self.run("write_character", context, {"document": document, "patch": patch})

    def write_memory(self, text: Any, context: OperationContext) -> dict:
        """Replace the trial memory note. Memory is trial state, not engine state."""
        if not isinstance(text, str):
            raise ValueError("Memory must be text")
        return self.run("write_memory", context, {"text": text[:MEMORY_LIMIT]})

    def run(self, op: str, context: OperationContext, payload: Any):
        with self.lock:
            if context.episode_id != self.episode_id or context.trial_id != self.trial_id:
                raise PermissionError("Operation context does not match this episode")
            if context.request_id in self.responses:
                return copy.deepcopy(self.responses[context.request_id])
            mutates = op in MUTATING
            target = GameEngine.from_snapshot(self.engine.snapshot()) if mutates else self.engine
            start = len(target.events)

            def evidence():
                result = apply_operation(target, op, payload)
                extra: dict[str, Any] = {"request_id": context.request_id}
                if mutates:
                    extra["events"] = target.events[start:]
                    extra["random_decisions"] = target.rng.drain()
                    extra["state_sha256"] = state_sha256(target.snapshot())
                    extra["status"] = target.status
                return result, extra

            result = self.store.operation(op, context.model_dump(), payload, evidence)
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
