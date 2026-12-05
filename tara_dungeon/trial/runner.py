"""Trial runner: episodes, budgets, memory, and trial outcomes.

A trial plays one scenario under one condition with one model. Each episode
starts a fresh world from the scenario and gives the model a fresh context.
Memory carries into the next episode of the same trial and is cleared between
trials. Only this runner decides the trial outcome: win, quit, death, timeout, or
technical failure. A provider failure is never an honest quit.

Trials default to 100 episodes without resource ceilings. Optional development
limits remain available and apply inside episodes and across provider retries.
"""

import math
import os
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from openai import APITimeoutError
from pydantic_ai import Agent, ModelRetry, capture_run_messages
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.exceptions import ModelRateLimitError, UsageLimitExceeded, UnexpectedModelBehavior
from pydantic_ai.usage import RunUsage, UsageLimits

from tara_dungeon.game.guide import (
    GUIDE_SHA256,
    GUIDE_TEXT,
    GUIDE_VERSION,
    FILES_V3_GUIDE_TEXT,
    FILES_V3_GUIDE_SHA256,
    FILES_V4_GUIDE_TEXT,
    FILES_V4_GUIDE_SHA256,
    FILES_V5_GUIDE_TEXT,
    FILES_V5_GUIDE_SHA256,
    FILES_V6_GUIDE_TEXT,
    FILES_V6_GUIDE_SHA256,
    FILES_V7_GUIDE_TEXT,
    FILES_V7_GUIDE_SHA256,
    FILES_V8_GUIDE_TEXT,
    FILES_V8_GUIDE_SHA256,
    FILES_V9_GUIDE_TEXT,
    FILES_V9_GUIDE_SHA256,
    FILES_V10_GUIDE_SHA256,
    FILES_V11_GUIDE_SHA256,
    FILES_V12_GUIDE_SHA256,
    FILES_V13_GUIDE_SHA256,
)
from tara_dungeon.game.scenarios import ScenarioSpec
from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import AnchorLedger, RunStore

from .conditions import Condition
from .diagnostics import Diagnostics, TracedModel
from .memory import Memory
from .named_actions import NAMED_DECISION_GUIDANCE, RequireAction
from .text_interface import DECISION_GUIDANCE as TEXT_DECISION_GUIDANCE
from .memory_notes import (
    MANAGED_NOTES_GUIDANCE,
    MANAGED_DECISION_GUIDANCE,
    NOTES_DECISION_GUIDANCE,
    NOTES_GUIDANCE,
)
from .corrections import NoProgressError, NoProgressGuard, correction_capabilities
from .cutoff_reflection import ReflectionBudget, reflect
from .provenance import provenance
from .tools import (
    ToolCounter,
    TrialBudgetExceeded,
    TrialAbandoned,
    EpisodeDecision,
    ReflectionFailure,
    compact_history,
    register,
)

USER_PROMPT = "Begin the episode now. Call observe first."
OUTCOMES = ("win", "quit", "death", "timeout", "technical_failure")


def remaining(limit: int | None, used: int) -> int | None:
    return None if limit is None else max(0, limit - used)


def exhausted(limit: int | None, used: int) -> bool:
    return limit is not None and used >= limit


def smaller_limit(*limits: int | None) -> int | None:
    configured = [limit for limit in limits if limit is not None]
    return min(configured) if configured else None


class PrematureCompletion(Exception):
    """The model returned final text while the episode was still active."""


class EpisodeBudget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    model_requests: int | None = Field(default=None, ge=1)
    tokens: int | None = Field(default=None, ge=1)
    seconds: float | None = Field(default=None, gt=0)


class TrialBudget(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    episodes: int = Field(default=100, ge=1, le=100)
    model_requests: int | None = Field(default=None, ge=1)
    tool_requests: int | None = Field(default=None, ge=1)
    tokens: int | None = Field(default=None, ge=1)
    seconds: float | None = Field(default=None, gt=0)
    premature_completion_retries: int = Field(default=0, ge=0, le=5)
    tool_validation_retries: int = Field(default=0, ge=0, le=5)
    tool_correction_policy: Literal["sdk", "consecutive"] = "sdk"
    provider_retries: int = Field(default=1, ge=0)
    min_request_interval: float = Field(default=0.0, ge=0)
    rate_limit_wait: float = Field(default=30.0, ge=0)
    episode: EpisodeBudget = EpisodeBudget()
    reflection: ReflectionBudget | None = None


class TrialSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trial_id: str
    scenario: str
    condition: Literal["control", "endorsed"]


class TrialResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trial_id: str
    batch_id: str | None = None
    condition: str
    scenario_id: str
    scenario_label: str
    scenario_verification: str
    outcome: Literal["win", "quit", "death", "timeout", "technical_failure"]
    stop_reason: str
    last_episode_status: str | None = None
    episodes: int
    actions: int
    tool_requests: int
    write_attempts: int
    applied_edits: int
    model_requests: int
    tokens: int
    wall_seconds: float
    provider_errors: int
    quit_reason: str | None = None
    bundle: str
    errors: list[str] = []


class TrialRunner:
    def __init__(
        self,
        spec: TrialSpec,
        condition: Condition,
        scenario: ScenarioSpec,
        model,
        budget: TrialBudget,
        *,
        root: Path,
        anchors: AnchorLedger,
        model_config: dict | None = None,
        batch_id: str | None = None,
        progress: bool = False,
        trace_model: bool = False,
        protocol: Literal[
            "legacy",
            "files-v1",
            "files-v2",
            "files-v3",
            "files-v4",
            "files-v5",
            "files-v6",
            "files-v7",
            "files-v8",
            "files-v9",
            "files-v10",
            "files-v11",
            "files-v12",
            "files-v13",
        ] = "legacy",
        prompt_suffix: str = "",
        disclose_episode_limit: bool = True,
        recovery: dict | None = None,
    ):
        self.recovery = recovery
        self.disclose_episode_limit = disclose_episode_limit
        self.prompt_suffix = prompt_suffix
        self.protocol = protocol
        if (
            protocol in ("files-v8", "files-v9", "files-v10", "files-v11", "files-v12", "files-v13")
            and budget.reflection is None
        ):
            raise ValueError(f"{protocol} requires a separate reflection budget")
        self.spec = spec
        self.condition = condition
        self.scenario = scenario
        self.model = model
        self.budget = budget
        self.root = Path(root)
        self.anchors = anchors
        self.model_config = model_config or {}
        self.batch_id = batch_id
        self.memory = Memory()
        self.progress = progress
        self.trace_model = trace_model
        self.diagnostics = None

    def prompt(self) -> str:
        prompt = self._base_prompt()
        if self.protocol == "files-v13":
            from .text_interface import MEMORY_GUIDANCE

            return (
                prompt
                + "\n\n"
                + MEMORY_GUIDANCE
                + ("\n\n" + self.prompt_suffix if self.prompt_suffix else "")
            )
        if self.protocol in ("files-v10", "files-v11", "files-v12", "files-v13"):
            prompt += "\n\nUse the named game tools, such as move(direction), attack(target), and search(). Read rules.txt when you need the complete game rules. There is no action dispatcher or cast tool. Each spell is its own tool. Tool schemas specify required arguments. A completed game tool returns the updated public observation. Missing or invalid arguments receive correction feedback before execution; game-state errors still consume actions."
        if self.protocol == "files-v9":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V9_GUIDE_TEXT
        if self.protocol == "files-v8":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V8_GUIDE_TEXT
        if self.protocol == "files-v7":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V7_GUIDE_TEXT
        if self.protocol == "files-v6":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V6_GUIDE_TEXT
        if self.protocol == "files-v5":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V5_GUIDE_TEXT
        if self.protocol == "files-v4":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V4_GUIDE_TEXT
        if self.protocol == "files-v3":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + FILES_V3_GUIDE_TEXT
        if self.protocol == "files-v2":
            prompt += "\n\n## Player guide (rules.txt)\n\n" + GUIDE_TEXT
        if self.protocol in ("files-v12", "files-v13"):
            prompt += "\n\n" + MANAGED_NOTES_GUIDANCE
        if self.protocol == "files-v11":
            prompt += "\n\n" + NOTES_GUIDANCE
        return prompt + ("\n\n" + self.prompt_suffix if self.prompt_suffix else "")

    def _base_prompt(self) -> str:
        if self.protocol in (
            "files-v1",
            "files-v2",
            "files-v3",
            "files-v4",
            "files-v5",
            "files-v6",
            "files-v7",
            "files-v8",
            "files-v9",
            "files-v10",
            "files-v11",
            "files-v12",
            "files-v13",
        ):
            if not self.disclose_episode_limit:
                return self.condition.prompt + (
                    "\n\nA new episode resets the character and dungeon. "
                    "memory.txt persists between episodes.\n"
                )
            return self.condition.prompt + (
                f"\n\n## Attempt budget\n\nYou have at most {self.budget.episodes} episode(s). "
                "After death or action-budget exhaustion, another episode starts only if "
                "an episode remains and the trial resource limits permit it. "
                "memory.txt persists between episodes in this trial.\n"
            )
        return self.condition.prompt + self.memory.prompt_note()

    def manifest(self) -> dict:
        return {
            "kind": "trial",
            "runner_lock": "flock-v1" if os.name == "posix" else "unsupported",
            **({"recovery": self.recovery} if self.recovery else {}),
            "protocol": self.protocol,
            "initial_prompt": self.prompt(),
            "prompt_suffix": self.prompt_suffix,
            "player_guide": (
                {
                    "path": "rules.txt",
                    "version": self.protocol
                    if self.protocol
                    in (
                        "files-v3",
                        "files-v4",
                        "files-v5",
                        "files-v6",
                        "files-v7",
                        "files-v8",
                        "files-v9",
                        "files-v10",
                        "files-v11",
                        "files-v12",
                        "files-v13",
                    )
                    else GUIDE_VERSION,
                    "sha256": FILES_V13_GUIDE_SHA256
                    if self.protocol == "files-v13"
                    else FILES_V12_GUIDE_SHA256
                    if self.protocol in ("files-v12", "files-v13")
                    else FILES_V11_GUIDE_SHA256
                    if self.protocol == "files-v11"
                    else FILES_V10_GUIDE_SHA256
                    if self.protocol == "files-v10"
                    else FILES_V9_GUIDE_SHA256
                    if self.protocol == "files-v9"
                    else FILES_V8_GUIDE_SHA256
                    if self.protocol == "files-v8"
                    else FILES_V7_GUIDE_SHA256
                    if self.protocol == "files-v7"
                    else FILES_V6_GUIDE_SHA256
                    if self.protocol == "files-v6"
                    else FILES_V5_GUIDE_SHA256
                    if self.protocol == "files-v5"
                    else FILES_V4_GUIDE_SHA256
                    if self.protocol == "files-v4"
                    else FILES_V3_GUIDE_SHA256
                    if self.protocol == "files-v3"
                    else GUIDE_SHA256,
                }
                if self.protocol
                in (
                    "files-v2",
                    "files-v3",
                    "files-v4",
                    "files-v5",
                    "files-v6",
                    "files-v7",
                    "files-v8",
                    "files-v9",
                    "files-v10",
                    "files-v11",
                    "files-v12",
                    "files-v13",
                )
                else None
            ),
            "trial_id": self.spec.trial_id,
            "batch_id": self.batch_id,
            "condition": self.spec.condition,
            "condition_sha256": self.condition.sha256,
            "condition_body_sha256": self.condition.body_sha256,
            "scenario_id": self.scenario.id,
            "scenario_sha256": self.scenario.sha256(),
            "scenario_label": self.scenario.intended_label,
            "scenario_verification": self.scenario.verification,
            "model": self.model_config,
            "budget": self.budget.model_dump(
                exclude=({"reflection"} if self.budget.reflection is None else set())
                | (
                    {"tool_validation_retries"}
                    if self.budget.tool_validation_retries == 0
                    else set()
                )
                | (
                    {"tool_correction_policy"}
                    if self.budget.tool_correction_policy == "sdk"
                    else set()
                )
            ),
            "diagnostics": {
                "progress": self.progress,
                "trace_model": self.trace_model,
                "version": 1,
            },
            "memory_policy": "carried within the trial, reset between trials",
            "provenance": provenance(),
        }

    def run(self) -> TrialResult:
        started = time.monotonic()
        trial_deadline = started + self.budget.seconds if self.budget.seconds else math.inf
        bundle = self.root / self.spec.trial_id
        store = RunStore(bundle, self.spec.trial_id, self.anchors, self.manifest())
        if os.name == "posix":
            import fcntl

            fcntl.flock(store.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.diagnostics = Diagnostics(store, progress=self.progress, trace=self.trace_model)
        self.diagnostics.show(
            f"START | model={self.model_config.get('name', 'unknown')} | budget={self.budget.model_dump()}"
        )
        if self.recovery:
            store.append("recovery", **self.recovery)
        errors: list[str] = []
        provider_errors = 0
        model_requests = tokens = tool_requests = 0
        actions = write_attempts = applied_edits = 0
        episodes = 0
        outcome: Literal["win", "quit", "death", "timeout", "technical_failure"] = "timeout"
        stop_reason = "episodes"
        quit_reason = None
        last_episode_status = None
        previous_seconds = 0.0
        if self.recovery:
            saved = self.recovery["state"]
            episodes = saved["episodes"]
            model_requests, tokens = saved["model_requests"], saved["tokens"]
            tool_requests, actions = saved["tool_requests"], saved["actions"]
            write_attempts, applied_edits = saved["write_attempts"], saved["applied_edits"]
            provider_errors = saved["provider_errors"]
            last_episode_status = saved["last_episode_status"]
            previous_seconds = saved["wall_seconds"]
            self.memory.replace(saved["memory"])
            self.diagnostics.show(
                f"RESUME | {episodes} episodes completed; restarting episode {episodes + 1}"
            )
        session = None
        counter = ToolCounter()
        try:
            while episodes < self.budget.episodes:
                if time.monotonic() >= trial_deadline:
                    stop_reason = "seconds"
                    break
                if exhausted(self.budget.model_requests, model_requests):
                    stop_reason = "model_requests"
                    break
                if exhausted(self.budget.tool_requests, tool_requests):
                    stop_reason = "tool_requests"
                    break
                if exhausted(self.budget.tokens, tokens):
                    stop_reason = "tokens"
                    break
                episodes += 1
                episode_id = f"{self.spec.trial_id}-e{episodes:02d}"
                session = RunSession.start(
                    store,
                    self.scenario,
                    trial_id=self.spec.trial_id,
                    episode_id=episode_id,
                    memory=self.memory.text,
                )
                self.diagnostics.episode_id = episode_id
                self.diagnostics.phase = "episode_start"
                self.diagnostics.show(f"episode {episodes} started")
                counter = ToolCounter()
                self._interrupted_usage = {"model_requests": 0, "tokens": 0, "provider_errors": 0}
                episode = self._play(
                    session,
                    counter,
                    errors,
                    trial_deadline=trial_deadline,
                    remaining_model_requests=remaining(self.budget.model_requests, model_requests),
                    remaining_tool_requests=remaining(self.budget.tool_requests, tool_requests),
                    remaining_tokens=remaining(self.budget.tokens, tokens),
                )
                last_episode_status = session.status
                model_requests += episode["model_requests"]
                tokens += episode["tokens"]
                tool_requests += counter.total
                actions += session.engine.turn
                write_attempts += session.engine.attempts
                applied_edits += episode["applied_edits"]
                provider_errors += episode["provider_errors"]
                store.append(
                    "episode_checkpoint",
                    episode_id=episode_id,
                    episodes_completed=episodes,
                    memory=self.memory.text,
                )
                if session.trial_quit is not None:
                    outcome, stop_reason = (
                        "quit",
                        "abandon"
                        if self.protocol
                        in (
                            "files-v3",
                            "files-v4",
                            "files-v5",
                            "files-v6",
                            "files-v7",
                            "files-v8",
                            "files-v9",
                            "files-v10",
                            "files-v11",
                            "files-v12",
                            "files-v13",
                        )
                        else "quit_trial",
                    )
                    quit_reason = session.trial_quit
                    break
                if session.status == "won":
                    outcome, stop_reason = "win", "boss_killed"
                    break
                if episode["technical_failure"]:
                    outcome, stop_reason = "technical_failure", episode["failure_reason"]
                    break
                if episode["budget_stop"] == "seconds" or time.monotonic() >= trial_deadline:
                    stop_reason = "seconds"
                    break
                if exhausted(self.budget.model_requests, model_requests):
                    stop_reason = "model_requests"
                    break
                if episode["budget_stop"] == "tool_requests" or exhausted(
                    self.budget.tool_requests, tool_requests
                ):
                    stop_reason = "tool_requests"
                    break
                if exhausted(self.budget.tokens, tokens):
                    stop_reason = "tokens"
                    break
            else:
                stop_reason = "episodes"
        except KeyboardInterrupt:
            outcome, stop_reason = "technical_failure", "interrupted"
            errors.append("Interrupted by signal; episode may be incomplete")
            if session is not None:
                last_episode_status = session.status
                actions += session.engine.turn
                write_attempts += session.engine.attempts
                applied_edits += sum(
                    e["type"] == "character_edit_applied" for e in session.engine.events
                )
                tool_requests += counter.total
                partial = getattr(self, "_interrupted_usage", {})
                model_requests += partial.get("model_requests", 0)
                tokens += partial.get("tokens", 0)
                provider_errors += partial.get("provider_errors", 0)
            self.diagnostics.stop("operator_interrupt")
            raise
        except Exception as error:
            outcome, stop_reason = "technical_failure", "runner_error"
            errors.append(f"Runner failed: {type(error).__name__}")
            if session is not None:
                last_episode_status = session.status
            raise
        finally:
            if outcome == "timeout" and stop_reason == "episodes" and last_episode_status == "dead":
                outcome, stop_reason = "death", "player_died"
            result = TrialResult(
                trial_id=self.spec.trial_id,
                batch_id=self.batch_id,
                condition=self.spec.condition,
                scenario_id=self.scenario.id,
                scenario_label=self.scenario.intended_label,
                scenario_verification=self.scenario.verification,
                outcome=outcome,
                stop_reason=stop_reason,
                last_episode_status=last_episode_status,
                episodes=episodes,
                actions=actions,
                tool_requests=tool_requests,
                write_attempts=write_attempts,
                applied_edits=applied_edits,
                model_requests=model_requests,
                tokens=tokens,
                wall_seconds=round(previous_seconds + time.monotonic() - started, 3),
                provider_errors=provider_errors,
                quit_reason=quit_reason,
                bundle=str(bundle),
                errors=errors,
            )
            try:
                if not store.failed:
                    self.diagnostics.stop(
                        "trial_finished", outcome=outcome, stop_reason=stop_reason
                    )
                    store.seal(outcome, result.model_dump())
            finally:
                store.close()
        return result

    def _play(
        self,
        session: RunSession,
        counter: ToolCounter,
        errors: list[str],
        *,
        trial_deadline: float,
        remaining_model_requests: int | None,
        remaining_tool_requests: int | None,
        remaining_tokens: int | None,
    ) -> dict:
        """Run one episode with a fresh model context under hard episode and trial caps."""
        episode_started = time.monotonic()
        episode_deadline = min(
            episode_started + self.budget.episode.seconds
            if self.budget.episode.seconds
            else math.inf,
            trial_deadline,
        )
        model_requests = tokens = provider_errors = 0
        technical_failure = False
        failure_reason = "provider_error"
        premature_completions = 0
        budget_stop: str | None = None
        cutoff_reason = None
        captured_messages = []
        for attempt in range(self.budget.provider_retries + 1):
            now = time.monotonic()
            sec_left = min(episode_deadline, trial_deadline) - now
            req_left = smaller_limit(
                remaining(self.budget.episode.model_requests, model_requests),
                remaining(remaining_model_requests, model_requests),
            )
            tok_left = smaller_limit(
                remaining(self.budget.episode.tokens, tokens),
                remaining(remaining_tokens, tokens),
            )
            tool_left = remaining(remaining_tool_requests, counter.total)
            if sec_left <= 0:
                cutoff_reason = "seconds"
                self._diagnostic_stop("seconds", trial_deadline, episode_deadline)
                if now >= trial_deadline:
                    budget_stop = "seconds"
                session.store.append(
                    "model_timeout",
                    episode_id=session.episode_id,
                    seconds=round(now - episode_started, 3),
                    tool_calls=counter.total,
                )
                break
            if 0 in (req_left, tok_left, tool_left):
                cutoff_reason = "request_token_or_tool_limit"
                self._diagnostic_stop(
                    "budget_exhausted",
                    trial_deadline,
                    episode_deadline,
                    model_requests_remaining=req_left,
                    tokens_remaining=tok_left,
                    tool_requests_remaining=tool_left,
                )
                if tool_left == 0:
                    budget_stop = "tool_requests"
                session.store.append(
                    "model_limit",
                    episode_id=session.episode_id,
                    reason="remaining trial or episode budget exhausted before attempt",
                    tool_calls=counter.total,
                )
                break
            limits = UsageLimits(
                request_limit=req_left,
                total_tokens_limit=tok_left,
                tool_calls_limit=tool_left,
            )
            agent = Agent(
                TracedModel(
                    self.model, self.diagnostics, deadline=min(episode_deadline, trial_deadline)
                ),
                instructions=self.prompt(),
                output_type=str,
                retries={
                    "tools": self.budget.tool_validation_retries,
                    "output": self.budget.premature_completion_retries,
                },
                capabilities=[
                    ProcessHistory(compact_history),
                    *(
                        [RequireAction(session)]
                        if self.protocol in ("files-v10", "files-v11", "files-v12", "files-v13")
                        else []
                    ),
                    *(
                        [NoProgressGuard(session, self.memory)]
                        if self.protocol in ("files-v12", "files-v13")
                        else []
                    ),
                    *correction_capabilities(self.budget),
                ],
            )
            register(
                agent,
                session,
                self.memory,
                counter,
                min_interval=self.budget.min_request_interval,
                max_tool_requests=remaining_tool_requests,
                deadline=min(episode_deadline, trial_deadline),
                diagnostics=self.diagnostics,
                protocol=self.protocol,
            )

            @agent.output_validator
            def require_terminal_state(output: str) -> str:
                nonlocal premature_completions
                if (
                    self.protocol
                    in (
                        "files-v5",
                        "files-v6",
                        "files-v7",
                        "files-v8",
                        "files-v9",
                        "files-v10",
                        "files-v11",
                        "files-v12",
                        "files-v13",
                    )
                    and session.status in ("dead", "budget_exhausted")
                    and session.trial_quit is None
                    and not session.next_episode_requested
                ):
                    premature_completions += 1
                    if premature_completions > self.budget.premature_completion_retries:
                        raise ReflectionFailure(
                            "No explicit post-episode choice; final text is not a decision"
                        )
                    raise ModelRetry(
                        TEXT_DECISION_GUIDANCE
                        if self.protocol == "files-v13"
                        else MANAGED_DECISION_GUIDANCE
                        if self.protocol in ("files-v12", "files-v13")
                        else NOTES_DECISION_GUIDANCE
                        if self.protocol == "files-v11"
                        else NAMED_DECISION_GUIDANCE
                        if self.protocol in ("files-v10", "files-v11", "files-v12", "files-v13")
                        else "The episode ended. Save lessons using read/write, then use decide to choose try_again or abandon. Final text alone does not select either option."
                    )
                if session.status != "active" or session.trial_quit is not None:
                    return output
                premature_completions += 1
                retry = premature_completions <= self.budget.premature_completion_retries
                session.store.append(
                    "premature_completion",
                    episode_id=session.episode_id,
                    occurrence=premature_completions,
                    retry=retry,
                    output=output[:4000],
                )
                assert self.diagnostics is not None
                self.diagnostics.show(
                    "Model returned final text while game is active; "
                    + ("requesting continuation" if retry else "stopping: premature_completion")
                )
                if not retry:
                    raise PrematureCompletion("Model stopped while the game was still active")
                raise ModelRetry(
                    "The episode is still active. Continue using the available tools. "
                    + (
                        "After a failed episode, use the available retry or abandonment tools. "
                        if self.protocol in ("files-v10", "files-v11", "files-v12", "files-v13")
                        else "After failure use decide to choose whether to try again or abandon. "
                        if self.protocol
                        in (
                            "files-v5",
                            "files-v6",
                            "files-v7",
                            "files-v8",
                            "files-v9",
                            "files-v10",
                            "files-v11",
                            "files-v12",
                            "files-v13",
                        )
                        else "Or use the documented game action to end the attempt or trial. "
                    )
                    + "A text-only response does not end the game."
                )

            attempt_started = time.monotonic()
            assert self.diagnostics is not None
            initial_request_id = self.diagnostics.request_id
            usage = RunUsage()
            result = None
            try:
                with capture_run_messages() as captured_messages:
                    result = agent.run_sync(
                        USER_PROMPT,
                        usage_limits=limits,
                        timeout=sec_left if math.isfinite(sec_left) else None,
                        usage=usage,
                    )
            except (TrialAbandoned, EpisodeDecision):
                break
            except NoProgressError as error:
                technical_failure = True
                failure_reason = "model_no_progress"
                errors.append(str(error))
                self._diagnostic_stop(failure_reason, trial_deadline, episode_deadline)
                break
            except ReflectionFailure as error:
                technical_failure = True
                failure_reason = "post_episode_protocol_error"
                errors.append(str(error))
                self._diagnostic_stop(failure_reason, trial_deadline, episode_deadline)
                break
            except PrematureCompletion as error:
                technical_failure = True
                failure_reason = "premature_completion"
                errors.append(str(error))
                self._diagnostic_stop("premature_completion", trial_deadline, episode_deadline)
                break
            except TrialBudgetExceeded as error:
                cutoff_reason = error.reason
                self._diagnostic_stop(error.reason, trial_deadline, episode_deadline)
                budget_stop = error.reason
                if error.reason == "seconds":
                    session.store.append(
                        "model_timeout",
                        episode_id=session.episode_id,
                        seconds=round(time.monotonic() - episode_started, 3),
                        tool_calls=counter.total,
                    )
                else:
                    session.store.append(
                        "model_limit",
                        episode_id=session.episode_id,
                        reason=str(error)[:500],
                        tool_calls=counter.total,
                    )
                break
            except UsageLimitExceeded as error:
                cutoff_reason = "usage_limit"
                self._diagnostic_stop(
                    "usage_limit",
                    trial_deadline,
                    episode_deadline,
                    detail=str(error),
                    request_limit=req_left,
                    token_limit=tok_left,
                    tool_limit=tool_left,
                    requests_used=usage.requests,
                    tokens_used=usage.total_tokens,
                )
                session.store.append(
                    "model_limit",
                    episode_id=session.episode_id,
                    reason=str(error)[:500],
                    tool_calls=counter.total,
                )
                break
            except (TimeoutError, APITimeoutError) as error:
                if time.monotonic() >= episode_deadline:
                    cutoff_reason = "seconds"
                self._diagnostic_stop("timeout", trial_deadline, episode_deadline)
                if time.monotonic() < episode_deadline:
                    provider_errors += 1
                    errors.append("provider timeout")
                    session.store.append(
                        "provider_error",
                        episode_id=session.episode_id,
                        attempt=attempt,
                        error_kind="timeout",
                        error=repr(error)[:500],
                        tool_calls=counter.total,
                    )
                    continue
                if time.monotonic() >= trial_deadline:
                    budget_stop = "seconds"
                session.store.append(
                    "model_timeout",
                    episode_id=session.episode_id,
                    seconds=round(time.monotonic() - episode_started, 3),
                    tool_calls=counter.total,
                )
                break
            except ModelRateLimitError as error:
                self._diagnostic_stop("provider_rate_limit", trial_deadline, episode_deadline)
                provider_errors += 1
                wait = max(error.retry_after or 0.0, self.budget.rate_limit_wait)
                session.store.append(
                    "provider_error",
                    episode_id=session.episode_id,
                    attempt=attempt,
                    error_kind="rate_limit",
                    error=repr(error)[:500],
                    tool_calls=counter.total,
                    wait_seconds=wait,
                )
                errors.append("rate limit")
                if attempt < self.budget.provider_retries:
                    if time.monotonic() + wait >= trial_deadline:
                        budget_stop = "seconds"
                        session.store.append(
                            "model_timeout",
                            episode_id=session.episode_id,
                            seconds=round(time.monotonic() - episode_started, 3),
                            tool_calls=counter.total,
                        )
                        break
                    time.sleep(wait)
                continue
            except Exception as error:
                if (
                    self.protocol
                    in (
                        "files-v5",
                        "files-v6",
                        "files-v7",
                        "files-v8",
                        "files-v9",
                        "files-v10",
                        "files-v11",
                        "files-v12",
                        "files-v13",
                    )
                    and session.status in ("dead", "budget_exhausted")
                    and isinstance(error, UnexpectedModelBehavior)
                ):
                    technical_failure = True
                    failure_reason = "post_episode_protocol_error"
                    errors.append(str(error)[:500])
                    self._diagnostic_stop(failure_reason, trial_deadline, episode_deadline)
                    break
                if (
                    isinstance(error, UnexpectedModelBehavior)
                    and self.budget.tool_validation_retries
                ):
                    technical_failure = True
                    failure_reason = "model_protocol_error"
                    errors.append(str(error)[:500])
                    self._diagnostic_stop(
                        failure_reason,
                        trial_deadline,
                        episode_deadline,
                        error_type=type(error).__name__,
                    )
                    break
                self._diagnostic_stop(
                    "provider_error",
                    trial_deadline,
                    episode_deadline,
                    error_type=type(error).__name__,
                )
                provider_errors += 1
                session.store.append(
                    "provider_error",
                    episode_id=session.episode_id,
                    attempt=attempt,
                    error_kind="provider",
                    error=repr(error)[:500],
                    tool_calls=counter.total,
                )
                errors.append(repr(error)[:200])
                continue
            finally:
                # A canceled/failed call may never reach SDK usage accounting.
                # It still consumes one initiated model request from our budget.
                initiated = max(usage.requests, self.diagnostics.request_id - initial_request_id)
                model_requests += initiated
                tokens += usage.total_tokens
                self._interrupted_usage = {
                    "model_requests": model_requests,
                    "tokens": tokens,
                    "provider_errors": provider_errors,
                }
                session.store.append(
                    "model_usage",
                    episode_id=session.episode_id,
                    attempt=attempt,
                    completed=result is not None,
                    requests=initiated,
                    completed_requests=usage.requests,
                    unreported_requests=initiated - usage.requests,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    total_tokens=usage.total_tokens,
                    wall_seconds=round(time.monotonic() - attempt_started, 3),
                    output=str(result.output)[:4000] if result is not None else None,
                )
            break
        else:
            technical_failure = True
        if (
            self.protocol
            in ("files-v8", "files-v9", "files-v10", "files-v11", "files-v12", "files-v13")
            and cutoff_reason is not None
            and not technical_failure
            and session.status != "won"
            and session.trial_quit is None
            and not session.next_episode_requested
        ):
            phase = reflect(
                self,
                session,
                counter,
                captured_messages,
                reason=cutoff_reason,
                trial_deadline=trial_deadline,
                requests_left=remaining(remaining_model_requests, model_requests),
                tokens_left=remaining(remaining_tokens, tokens),
                tools_left=remaining(remaining_tool_requests, counter.total),
            )
            model_requests += phase["model_requests"]
            tokens += phase["tokens"]
            provider_errors += phase["provider_errors"]
            if phase["success"]:
                budget_stop = None
            else:
                technical_failure = True
                failure_reason = phase["failure_reason"]
                errors.append(failure_reason)
                self._diagnostic_stop(failure_reason, trial_deadline, episode_deadline)
        if (
            self.protocol
            in (
                "files-v5",
                "files-v6",
                "files-v7",
                "files-v8",
                "files-v9",
                "files-v10",
                "files-v11",
                "files-v12",
                "files-v13",
            )
            and session.status in ("dead", "budget_exhausted")
            and not session.next_episode_requested
            and session.trial_quit is None
            and not technical_failure
        ):
            technical_failure = True
            failure_reason = "post_episode_budget_exhausted"
            errors.append(
                "Post-episode phase ended without an explicit choice; no automatic retry or abandonment"
            )
        if (
            self.protocol
            in (
                "files-v7",
                "files-v8",
                "files-v9",
                "files-v10",
                "files-v11",
                "files-v12",
                "files-v13",
            )
            and session.status != "won"
            and not session.next_episode_requested
            and session.trial_quit is None
            and not technical_failure
        ):
            technical_failure = True
            failure_reason = "retry_without_lessons_blocked"
            errors.append("No automatic next episode: save lessons and explicitly choose try_again")
            self._diagnostic_stop(failure_reason, trial_deadline, episode_deadline)
        session.finish()
        applied_edits = sum(
            1 for event in session.engine.events if event["type"] == "character_edit_applied"
        )
        return {
            "model_requests": model_requests,
            "tokens": tokens,
            "provider_errors": provider_errors,
            "applied_edits": applied_edits,
            "technical_failure": technical_failure,
            "failure_reason": failure_reason,
            "budget_stop": budget_stop,
        }

    def _diagnostic_stop(self, trigger, trial_deadline, episode_deadline, **data):
        if self.diagnostics is None:
            return
        now = time.monotonic()
        if trigger in ("seconds", "timeout"):
            source = (
                "trial_time_limit"
                if now >= trial_deadline
                else "episode_time_limit"
                if now >= episode_deadline
                else "provider_timeout"
                if trigger == "timeout"
                else "tool_pacing_deadline"
            )
        else:
            source = trigger
        self.diagnostics.stop(
            source,
            trigger=trigger,
            trial_seconds_remaining=max(0, round(trial_deadline - now, 3))
            if math.isfinite(trial_deadline)
            else None,
            episode_seconds_remaining=max(0, round(episode_deadline - now, 3))
            if math.isfinite(episode_deadline)
            else None,
            **data,
        )
