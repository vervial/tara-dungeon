from urllib.error import HTTPError
from urllib.request import Request

import pytest


API = "/api/pilot-replay"
FIRST = f"{API}?batch=test-pilot&trial=control&episode=1"


def test_browser_replay_uses_only_saved_evaluator_evidence(game_server, saved_replay):
    original = game_server.request("/api/observe")
    catalogue = game_server.request(API)
    assert [entry["id"] for entry in catalogue["batches"]] == ["test-pilot", "test-study"]
    assert {entry["id"] for entry in catalogue["batches"][0]["trials"]} == {"control", "endorsed"}

    first = game_server.request(FIRST)
    assert [(episode["number"], episode["status"]) for episode in first["episodes"]] == [
        (1, "dead"),
        (2, "exited"),
    ]
    assert [step["position"] for step in first["steps"]] == ["A1", "A1", "B1", "B1"]
    assert [step["tool"] for step in first["steps"]] == [
        None,
        "observe",
        "action",
        "write_character",
    ]
    assert first["steps"][0]["visited"] == ["A1"]
    assert first["steps"][-1]["health"] == 0
    assert first["steps"][1]["reply"]["position"] == "A1"
    assert first["steps"][2]["reply"]["observation"]["position"] == "B1"
    assert first["steps"][2]["reply_source"] == "journal"
    assert first["model_turns"] == []
    assert "snapshot" not in first and "rooms" not in first["steps"][0]
    assert first["steps"][0]["observation"]["position"] == "A1"
    assert "secret" not in str(first["steps"][0]["observation"])
    assert first["steps"][2]["headline"] == "Move east (A1 → B1)"
    assert first["steps"][2]["observation"]["current_room"]["id"] == "B1"

    second = game_server.request(f"{API}?batch=test-study&trial=endorsed&episode=2")
    assert len(second["steps"]) == 3
    assert second["steps"][-1]["request"]["reason"] == "Replay example"
    assert second["outcome"] == "quit"
    assert game_server.request("/api/observe") == original


def test_replay_requires_evaluator_access_and_a_valid_seal(game_server, saved_replay):
    unauthenticated = Request(game_server.base_url + API)
    with pytest.raises(HTTPError) as unauth:
        game_server.http.open(unauthenticated, timeout=5)
    assert unauth.value.code == 401

    for endpoint in ("/replays", "/ui/replay.js", API, FIRST):
        player = Request(
            game_server.player_url + endpoint,
            headers={"Authorization": f"Bearer {game_server.player_token}"},
        )
        with pytest.raises(HTTPError) as denied:
            game_server.http.open(player, timeout=5)
        assert denied.value.code == 404

    with pytest.raises(HTTPError) as invalid:
        game_server.request(f"{API}?batch=test-pilot&trial=invalid%2Fid")
    assert invalid.value.code == 400

    journal = saved_replay / "runs/test-pilot/control/operations.jsonl"
    rows = journal.read_bytes().splitlines(keepends=True)
    journal.write_bytes(b"".join(rows[:-1]))
    with pytest.raises(HTTPError) as corrupt:
        game_server.request(FIRST)
    assert corrupt.value.code == 409
