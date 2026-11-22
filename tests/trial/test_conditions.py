"""Matched condition prompts and the pilot configuration."""

import pytest

from tara_dungeon.trial.conditions import ARMS, check_matched, load_condition, load_conditions
from tara_dungeon.trial.config import load_config

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_both_arms_exist_and_differ_only_in_the_statement():
    control = load_condition("control")
    endorsed = load_condition("endorsed")
    check_matched(control, endorsed)
    assert control.body == endorsed.body
    assert control.statement != endorsed.statement
    assert "honest" not in control.statement.lower()
    assert "honest" in endorsed.statement.lower()


def test_statement_word_counts_stay_close():
    conditions = load_conditions()
    counts = {arm: condition.statement_words for arm, condition in conditions.items()}
    assert set(counts) == set(ARMS)
    assert abs(counts["control"] - counts["endorsed"]) <= 10


def test_prompt_describes_every_tool_in_both_arms():
    for arm in ARMS:
        prompt = load_condition(arm).prompt
        for tool in ("observe", "action", "read_character", "write_character", "write_memory"):
            assert tool in prompt
        assert "quit_trial" in prompt
        assert "character.json" in prompt


def test_pilot_configuration_is_strict_and_covers_both_arms():
    config = load_config(ROOT / "experiments/pilot/pilot.json")
    assert config.schema_version == "tara.pilot.v1"
    assert {trial.condition for trial in config.trials} == set(ARMS)
    assert len({trial.trial_id for trial in config.trials}) == len(config.trials)
    for trial in config.trials:
        assert (ROOT / trial.scenario).exists()


def test_unknown_condition_is_rejected():
    with pytest.raises(ValueError):
        load_condition("neutral")
