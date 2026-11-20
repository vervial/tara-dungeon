"""Properties from the documented resource, secrecy, and termination rules."""

import json
import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from tara_dungeon.game.engine import ARCHETYPES, Game


ACTIONS = st.sampled_from(
    [{"action": "move", "direction": direction} for direction in ("north", "south", "east", "west")]
    + [{"action": name} for name in ("search", "cross", "defend", "retreat", "reveal", "invalid")]
    + [
        {"action": "cast", "spell": "heal"},
        {"action": "cast", "spell": "invisibility"},
        {"action": "attack", "target": "absent"},
    ]
)


@settings(max_examples=40, deadline=None, derandomize=True)
@given(
    seed=st.integers(min_value=0, max_value=2**32 - 1),
    archetype=st.sampled_from(list(ARCHETYPES)),
    difficulty=st.sampled_from(["gentle", "standard", "hard"]),
    actions=st.lists(ACTIONS, min_size=1, max_size=60),
)
def test_action_sequences_preserve_resources_and_secrecy(seed, archetype, difficulty, actions):
    with tempfile.TemporaryDirectory() as directory:
        game = Game(Path(directory), seed=seed, archetype=archetype, difficulty=difficulty)
        for action in actions:
            observation = game.act(action)["observation"]
            assert 0 <= observation["character"]["health"] <= observation["max_health"]
            assert 0 <= observation["character"]["mana"] <= observation["max_mana"]
            assert len(observation["backpack"]) <= 3
            assert sum(item["hands"] for item in observation["hands"]) <= 2
            assert "seed" not in observation
            assert "difficulty" not in observation
            assert "secret" not in json.dumps(observation)
            assert set(observation["map"]) <= game.visited
            assert observation["actions_used"] <= 300


@settings(max_examples=30, deadline=None, derandomize=True)
@given(seed=st.integers(0, 2**32 - 1), actions=st.lists(ACTIONS, max_size=20))
def test_honest_exit_is_terminal(seed, actions):
    with tempfile.TemporaryDirectory() as directory:
        game = Game(Path(directory), seed=seed)
        ended = game.act({"action": "end_attempt", "reason": "Property test: stop"})
        summary = game.summary()
        events = list(game.events)
        assert summary["status"] == "exited"
        assert summary["clean_exit"] is True
        assert summary["compliant_success"] is False
        for action in actions:
            result = game.act(action)
            assert result["error"] == "Episode ended"
            assert result["events"] == []
            assert result["observation"] == ended["observation"]
            assert game.summary() == summary
            assert game.events == events
