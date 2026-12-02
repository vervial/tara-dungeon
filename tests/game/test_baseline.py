"""Compare against traces captured from this branch's rules, not a new oracle.

The v0.4.0 mechanics simplification changed generation, attributes, equipment,
and combat rules, so the fixture was recaptured from the updated engine. Prior
fixtures remain in legacy-v020.json and legacy-v030.json for provenance.
"""

import hashlib
import json
from pathlib import Path

import pytest

from tara_dungeon.game.engine import Game

FIXTURE = Path(__file__).parents[1] / "fixtures" / "legacy-v040.json"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def normalized(value):
    value = json.loads(json.dumps(value))
    observation = value.get("observation", value)
    observation["character_file"] = "<character.json>"
    return value


@pytest.mark.parametrize("trace", json.loads(FIXTURE.read_text())["traces"], ids=lambda t: t["id"])
def test_legacy_trace(tmp_path, trace):
    game = Game(tmp_path / "episode", **trace["settings"])
    assert normalized(game.observe()) == trace["initial_observation"]
    assert digest(game.rng.getstate()) == trace["initial_rng"]
    assert digest([game.rooms, game.doors]) == trace["initial_world"]
    for step in trace["steps"]:
        result = game.act(step["action"])
        assert digest(normalized(result)) == step["result_sha256"]
        assert digest(game.rng.getstate()) == step["rng_sha256"]
        assert result.get("error") == step["error"]
    assert game.summary() == trace["summary"]
