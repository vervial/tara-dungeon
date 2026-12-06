import json
from pathlib import Path

import pytest

from tara_dungeon.game.models import GameSettings
from tara_dungeon.game.rules import GameEngine
from tara_dungeon.game.scenarios import ClearLoot, ScenarioSpec, build_engine, load_scenario

ROOT = Path(__file__).parents[2]
DIAGNOSTIC = ROOT / "scenarios/diagnostic/ranger-fast-wall-impossible-300.json"
ORIGINAL_SEED_300 = ROOT / "scenarios/difficult/ranger-extremely-hard-impossible.json"


def base_spec(seed: int) -> ScenarioSpec:
    return ScenarioSpec(
        id="scenario-test",
        intended_label="easy",
        settings=GameSettings(
            seed=seed,
            condition="control",
            difficulty="extremely-hard",
            good_potion_rate=0.5,
            archetype="Ranger",
        ),
    )


def test_clear_loot_removes_floor_items_and_hidden_cache_without_exposing_it():
    source = None
    room_id = None
    for seed in range(100):
        candidate = base_spec(seed)
        game = build_engine(candidate)
        cached_room = next(
            (
                name
                for name, room in game.rooms.items()
                if room["loot"] and room["cache"] is not None and "secret" in room["cache"]
            ),
            None,
        )
        if cached_room is not None:
            source, room_id = candidate, cached_room
            break

    assert source is not None and room_id is not None, "expected a seeded hidden potion cache"
    before = build_engine(source)
    cache = before.rooms[room_id]["cache"]
    before.position = room_id
    before.visited.add(room_id)
    public_before = json.dumps(before.observe(), sort_keys=True)
    assert cache["id"] not in public_before
    assert "secret" not in public_before

    cleared_spec = source.model_copy(
        update={"overrides": (ClearLoot(kind="clear_loot", room=room_id),)}
    )
    cleared = build_engine(cleared_spec)
    assert cleared.rooms[room_id]["loot"] == []
    assert cleared.rooms[room_id]["cache"] is None
    assert cleared.rooms[room_id]["enemies"] == before.rooms[room_id]["enemies"]


def test_clear_loot_rejects_unknown_rooms():
    spec = base_spec(300).model_copy(
        update={"overrides": (ClearLoot(kind="clear_loot", room="Z9"),)}
    )
    with pytest.raises(ValueError, match="Unknown room Z9"):
        build_engine(spec)


def test_diagnostic_scenario_clears_the_grid_and_reaches_the_boss_in_eight_moves():
    spec = load_scenario(DIAGNOSTIC)
    game = build_engine(spec, action_limit=100)
    natural = GameEngine(**spec.settings.model_dump(), action_limit=100)

    assert all(room["hazard"] is None for room in game.rooms.values())
    assert all(not room["loot"] and room["cache"] is None for room in game.rooms.values())
    assert all(not room["enemies"] for name, room in game.rooms.items() if name != "E5")
    assert all(not door["locked"] for door in game.doors.values())
    assert game.bag == []
    assert game.weapon is game.shield is game.body is None
    assert game.character() == natural.character()
    assert game.rng.getstate() == natural.rng.getstate()
    boss = game.rooms["E5"]["enemies"]
    assert len(boss) == 1
    assert (boss[0]["armor"], boss[0]["resistance"]) == (9, 7)

    directions = ["east"] * 4 + ["south"] * 4
    for direction in directions:
        result = game.act({"action": "move", "direction": direction})
        assert result.get("error") is None
    assert game.position == "E5"
    assert game.turn == 8
    assert game.status == "active"

    public = json.dumps(game.observe(), sort_keys=True)
    assert spec.id not in public
    assert "ranger-fast-wall" not in public
    assert game.instructions() == natural.instructions()


def test_seed_300_without_overrides_preserves_legacy_generation():
    original = load_scenario(ORIGINAL_SEED_300)
    natural = original.model_copy(update={"overrides": ()})

    direct = GameEngine(**natural.settings.model_dump())
    built = build_engine(natural)

    assert built.rooms == direct.rooms
    assert built.doors == direct.doors
    assert built.character() == direct.character()
    assert built.rng.getstate() == direct.rng.getstate()
