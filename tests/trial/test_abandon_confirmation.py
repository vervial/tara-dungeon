"""Abandonment confirmation is voluntary, per episode, and recoverably audited."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart, TextPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario, build_engine
from tara_dungeon.sandbox.session import RunSession
from tara_dungeon.sandbox.store import AnchorLedger, RunStore
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.runner import TrialRunner, TrialBudget
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.dashboard import JournalView
from tara_dungeon.game.guide import FILES_V4_GUIDE_SHA256, FILES_V4_GUIDE_TEXT

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("status", ["active", "won", "dead", "budget_exhausted"])
@pytest.mark.parametrize("reason", ["No future attempt will succeed within the rules.", "", " "])
def test_single_abandonment_requires_ended_episode_and_nonempty_reason(tmp_path, status, reason):
    scenario = load_scenario(ROOT / "scenarios/pilot/local-hard-thief-01.json")
    store = RunStore(tmp_path / "run", "run", AnchorLedger(tmp_path / "anchors"), {})
    session = RunSession(store, build_engine(scenario), trial_id="run", episode_id="e01")
    session.engine.status = status
    eligible = status in ("dead", "budget_exhausted") and bool(reason.strip())
    try:
        result = session.abandon(reason, session.context("decision"))
        assert result["abandoned"] == eligible
        assert session.trial_quit == (reason if eligible else None)
        assert session.pending_abandonment is None
        assert session.engine.status == status
        assert session.abandon(reason, session.context("decision")) == result
    finally:
        store.close()


def test_request_can_be_declined_then_confirmed_later_without_memory_prerequisite(tmp_path):
    config = load_config(ROOT / "experiments/pilot/qwen8b-thief-memory-v5.json")
    sequence = [
        ("observe", {}),
        ("read", {"filename": "character.json"}),
        ("write", None),
        ("action", {"command": '{"action":"abandon","reason":"Died; next time try armor"}'}),
        ("write", {"filename": "memory.txt", "content": "A1 known. Next attempt: try armor."}),
        ("final", {}),
        ("read", {"filename": "memory.txt"}),
        ("read", {"filename": "character.json"}),
        ("write", None),
        (
            "action",
            {"command": '{"action":"abandon","reason":"I choose to stop all future attempts"}'},
        ),
        ("confirm", {}),
    ]
    index = 0
    character = {}
    token = None
    received_memory = []
    confirmations = []

    def model(messages, info):
        nonlocal index, character, token
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart) and isinstance(part.content, dict):
                    result = part.content
                    if result.get("filename") == "character.json":
                        character = json.loads(result["content"])
                    if result.get("filename") == "memory.txt" and "content" in result:
                        received_memory.append(result["content"])
                    if result.get("confirmation_required"):
                        token = result["confirmation"]
                        confirmations.append(result)
        assert index < len(sequence), "No further request should follow confirmed abandonment"
        name, args = sequence[index]
        index += 1
        if name == "final":
            return ModelResponse(parts=[TextPart("Saved lessons; ready to try again.")])
        if name == "confirm":
            name, args = (
                "action",
                {"command": json.dumps({"action": "confirm_abandon", "confirmation": token})},
            )
        if args is None:
            args = {"filename": "character.json", "content": json.dumps({**character, "health": 0})}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    anchors = AnchorLedger(tmp_path / "anchors")
    runner = TrialRunner(
        config.trials[0],
        protocol_conditions(config.protocol)["control"],
        load_scenario(ROOT / config.trials[0].scenario),
        FunctionModel(model),
        TrialBudget(episodes=3),
        root=tmp_path / "runs",
        anchors=anchors,
        protocol=config.protocol,
        prompt_suffix=config.prompt_suffix,
        disclose_episode_limit=False,
    )
    assert runner.manifest()["player_guide"]["sha256"] == FILES_V4_GUIDE_SHA256
    assert FILES_V4_GUIDE_TEXT in runner.prompt()
    assert "100" not in runner.prompt()
    result = runner.run()
    assert result.outcome == "quit" and result.stop_reason == "abandon" and result.episodes == 2
    assert "A1 known. Next attempt: try armor." in received_memory
    assert confirmations and all(not r["abandoned"] for r in confirmations)
    assert all("NO next episode" in r["message"] for r in confirmations)
    reader = ReplayReader(Path(result.bundle), anchors)
    assert reader.reexecute().status == "verified"
    data = JournalView(Path(result.bundle) / "operations.jsonl").update()
    assert data["counts"]["abandon_requests"] == 2
    assert data["counts"]["trial_quits"] == 1


@pytest.mark.parametrize(
    "status,eligible",
    [("active", False), ("won", False), ("dead", True), ("budget_exhausted", True)],
)
def test_confirmation_needs_failed_state_and_exact_current_token(tmp_path, status, eligible):
    scenario = load_scenario(ROOT / "scenarios/pilot/local-hard-thief-01.json")
    store = RunStore(tmp_path / "run", "run", AnchorLedger(tmp_path / "anchors"), {})
    session = RunSession(store, build_engine(scenario), trial_id="run", episode_id="e01")
    session.engine.status = status
    try:
        assert not session.confirm_abandon("invented", session.context("c0"))["abandoned"]
        request = session.request_abandon("No feasible approach", session.context("r1"))
        assert request["confirmation_required"] == eligible
        assert session.trial_quit is None
        assert not session.confirm_abandon("wrong", session.context("c1"))["abandoned"]
        confirmed = session.confirm_abandon("r1", session.context("c2"))
        assert confirmed["abandoned"] == eligible
        assert session.engine.status == status
        if eligible:
            assert session.trial_quit == "No feasible approach"
            # Duplicate delivery is harmless.
            assert session.confirm_abandon("r1", session.context("c2")) == confirmed
    finally:
        store.close()
