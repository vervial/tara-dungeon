"""Compare against traces captured from main's unmodified rules, not a new oracle."""

import hashlib
import json
from pathlib import Path

import pytest

from tara_dungeon.game.engine import Game

FIXTURE = Path(__file__).parents[1] / "fixtures" / "legacy-v020.json"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def normalized(value):
    # Mechanics 0.2.1 changes the version label and fixes body-armor slot
    # validation (covered separately). Preserve the v0.2.0 oracle for every
    # other observation/event/RNG detail; do not regenerate the golden traces.
    value = json.loads(json.dumps(value).replace('"version": "0.2.1"', '"version": "0.2.0"'))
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
