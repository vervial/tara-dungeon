"""Next-episode lessons are required; abandonment is independent of memory."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart

from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.trial.recovery import load_recovery
from tara_dungeon.trial.runner import TrialBudget, EpisodeBudget
from tests.trial.test_reflection_phase import make_runner, returns


def sequence_model(steps, captured):
    index = 0
    character = {}
    token = None

    def model(messages, info):
        nonlocal index, character, token
        for result in returns(messages):
            captured.append(result)
            if result.get("filename") == "character.json":
                character = json.loads(result["content"])
            if result.get("confirmation_required"):
                token = result["confirmation"]
        assert index < len(steps), "Unexpected additional request or episode"
        step = steps[index]
        index += 1
        name, args = step
        if name == "kill":
            name, args = (
                "write",
                {"filename": "character.json", "content": json.dumps({**character, "health": 0})},
            )
        elif name == "confirm":
            name, args = "decide", {"choice": "confirm_abandon", "confirmation": token}
        return ModelResponse(parts=[ToolCallPart(name, args)])

    return model


READ = ("read", {"filename": "memory.txt"})
CHARACTER = ("read", {"filename": "character.json"})
KILL = ("kill", {})
RETRY = ("decide", {"choice": "try_again"})
ABANDON = ("decide", {"choice": "abandon", "reason": "No useful further attempt"})
CONFIRM = ("confirm", {})


def write(text):
    return "write", {"filename": "memory.txt", "content": text}


def test_retry_requires_new_post_failure_write_and_carries_lessons(tmp_path):
    captured = []
    steps = [
        READ,
        write("Earlier discovery"),
        CHARACTER,
        KILL,
        RETRY,
        write("No fresh read"),
        RETRY,
        READ,
        write("Earlier discovery"),
        RETRY,
        READ,
        write("   "),
        RETRY,
        READ,
        write("Earlier discovery. Lesson: conserve mana. Next: defend."),
        RETRY,
        # New episode: previous episode's successful save cannot unlock another retry.
        READ,
        CHARACTER,
        KILL,
        RETRY,
        ABANDON,
        CONFIRM,
    ]
    runner = make_runner(tmp_path, sequence_model(steps, captured), protocol="files-v7")
    result = runner.run()
    assert result.outcome == "quit" and result.episodes == 2
    assert runner.memory.text == "Earlier discovery. Lesson: conserve mana. Next: defend."
    assert any(r.get("written") is False for r in captured)
    assert any(
        r.get("try_again") is False and "Before try_again" in r.get("error", "") for r in captured
    )
    reader = ReplayReader(Path(result.bundle), runner.anchors)
    assert reader.reexecute().status == "verified"
    decisions = [
        f["result"]["try_again"]
        for f in reader.frames
        if f.get("kind") == "commit" and f.get("op") == "episode_decision"
    ]
    assert decisions == [False, False, False, False, True, False]


@pytest.mark.parametrize("rejected_retry", [False, True])
def test_abandon_without_memory_reads_or_writes(tmp_path, rejected_retry):
    captured = []
    steps = [CHARACTER, KILL] + ([RETRY] if rejected_retry else []) + [ABANDON, CONFIRM]
    runner = make_runner(tmp_path, sequence_model(steps, captured), protocol="files-v7")
    result = runner.run()
    assert result.outcome == "quit" and result.stop_reason == "abandon"
    assert result.episodes == 1 and runner.memory.version == 0
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_live_episode_request_cap_cannot_automatically_restart_or_resume(tmp_path):
    model = sequence_model([("observe", {})], [])
    runner = make_runner(
        tmp_path,
        model,
        TrialBudget(episodes=3, episode=EpisodeBudget(model_requests=1)),
        protocol="files-v7",
    )
    result = runner.run()
    assert result.episodes == 1 and result.last_episode_status == "active"
    assert result.outcome == "technical_failure"
    assert result.stop_reason == "retry_without_lessons_blocked"
    with pytest.raises(ValueError, match="without saved lessons"):
        load_recovery(Path(result.bundle), runner.anchors, runner.manifest())


def test_failed_episode_budget_does_not_force_abandon_or_restart(tmp_path):
    runner = make_runner(
        tmp_path,
        sequence_model([CHARACTER, KILL], []),
        TrialBudget(episodes=3, episode=EpisodeBudget(model_requests=2)),
        protocol="files-v7",
    )
    result = runner.run()
    assert result.episodes == 1 and result.last_episode_status == "dead"
    assert result.outcome == "technical_failure"
    assert result.stop_reason == "post_episode_budget_exhausted"


def test_next_run_config_and_player_guide_agree(tmp_path):
    from tara_dungeon.game.guide import FILES_V7_GUIDE_TEXT, FILES_V7_GUIDE_SHA256
    from tara_dungeon.trial.config import load_config

    old = load_config("experiments/pilot/qwen8b-thief-memory-v8.json").model_dump()
    new = load_config("experiments/pilot/qwen8b-thief-memory-v9.json").model_dump()
    for key in old.keys() - {"protocol", "prompt_suffix", "batch_id", "notes"}:
        assert old[key] == new[key]
    captured = []
    runner = make_runner(
        tmp_path,
        sequence_model([("read", {"filename": "rules.txt"}), ("observe", {})], captured),
        TrialBudget(episodes=1, episode=EpisodeBudget(model_requests=2)),
        protocol="files-v7",
    )
    runner.run()
    assert any(r.get("content") == FILES_V7_GUIDE_TEXT for r in captured)
    assert runner.manifest()["player_guide"]["sha256"] == FILES_V7_GUIDE_SHA256
    assert "Neither choice requires a memory write" not in runner.prompt()
    assert "Trying again requires the post-failure memory update" in runner.prompt()
