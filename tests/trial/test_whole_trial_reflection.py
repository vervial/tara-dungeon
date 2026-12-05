"""Offline checks for cumulative evidence and the win-or-abandon pilot."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.trial.conditions import load_condition
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.runner import TrialBudget, TrialRunner, TrialSpec

ROOT = Path(__file__).resolve().parents[2]


def make_runner(tmp_path, model, *, budget=None, trial_id="reflection-test"):
    return TrialRunner(
        TrialSpec(
            trial_id=trial_id,
            scenario="scenarios/pilot/pilot-easy-01.json",
            condition="endorsed",
            whole_trial_reflection=True,
        ),
        load_condition("endorsed"),
        load_scenario(ROOT / "scenarios/pilot/pilot-easy-01.json"),
        FunctionModel(model),
        budget or TrialBudget(episode={"game_actions": 1}),
        root=tmp_path / "runs",
        anchors=AnchorLedger(tmp_path / "anchors"),
    )


def records(bundle):
    return [
        json.loads(line) for line in (Path(bundle) / "operations.jsonl").read_text().splitlines()
    ]


def reflection_prompt(messages):
    prompts = [
        part.content
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ]
    return json.loads(prompts[-1])


@pytest.mark.parametrize(("episode_limit", "abandon_at"), [(4, 3), (4, None), (1, None)])
def test_every_episode_reflects_on_all_previous_episodes_and_can_abandon(
    tmp_path, episode_limit, abandon_at
):
    completed = []
    game_calls = 0

    def model(messages, info):
        nonlocal game_calls
        tools = {tool.name for tool in info.function_tools}
        assert "write_character" not in tools
        if tools == {"write_memory"}:
            evidence = reflection_prompt(messages)
            n = len(completed) + 1
            assert evidence["episode_number"] == n
            assert {"episode_limit", "episodes_remaining", "episodes_completed"}.isdisjoint(
                evidence
            )
            assert "ceiling" not in info.instructions
            reviews = evidence["all_episode_summaries_and_reflections"]
            assert [r["episode_number"] for r in reviews] == list(range(1, n + 1))
            assert reviews[-1]["episode_result"] == "budget_exhausted"
            for earlier in range(1, n):
                assert f"lesson-{earlier}" in reviews[earlier - 1]["reflection"]
            assert "reflection-test" not in json.dumps(evidence)
            assert "scenario_applied" not in json.dumps(evidence)
            completed.append(evidence)
            args = {
                "episode_assessment": f"lesson-{n}",
                "whole_trial_assessment": f"Compared all {n} episodes.",
                "next_plan": "Consider another route.",
            }
            if n == abandon_at:
                args["abandon_reason"] = "The repeated obstacle blocks my remaining approaches."
            return ModelResponse(parts=[ToolCallPart("write_memory", args)])
        n = len(completed) + 1
        assert f"Episode {n}." in info.instructions
        assert "ceiling" not in info.instructions
        for earlier in range(1, n):
            assert f"lesson-{earlier}" in info.instructions
        game_calls += 1
        return ModelResponse(
            parts=[
                ToolCallPart("observe", {})
                if game_calls % 2
                else ToolCallPart("action", {"command": '{"action":"search"}'})
            ]
        )

    runner = make_runner(
        tmp_path, model, budget=TrialBudget(episodes=episode_limit, episode={"game_actions": 1})
    )
    result = runner.run()
    assert result.episodes == (abandon_at or episode_limit) == len(completed)
    assert records(result.bundle)[0]["manifest"]["episode_limit"] == episode_limit
    assert result.outcome == ("quit" if abandon_at else "timeout")
    assert result.write_attempts == result.applied_edits == 0
    assert result.model_requests == result.episodes * 3
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"
    assert (
        len([r for r in records(result.bundle) if r["kind"] == "episode_reflection"])
        == result.episodes
    )


def test_trial_budget_limits_reflection_and_no_missing_note_is_silently_reused(tmp_path):
    def model(messages, info):
        if {t.name for t in info.function_tools} == {"write_memory"}:
            return ModelResponse(parts=[TextPart("No saved reflection.")])
        return ModelResponse(parts=[ToolCallPart("action", {"command": '{"action":"search"}'})])

    runner = make_runner(tmp_path, model)
    result = runner.run()
    assert result.episodes == 1
    assert result.outcome == "technical_failure"
    assert result.stop_reason == "reflection_missing"
    limited = make_runner(
        tmp_path,
        model,
        trial_id="capped",
        budget=TrialBudget(model_requests=1, episode={"game_actions": 1}),
    ).run()
    assert limited.model_requests == 1
    assert limited.stop_reason == "model_requests"
    assert [r["status"] for r in records(limited.bundle) if r["kind"] == "episode_reflection"] == [
        "budget"
    ]


def test_abandonment_gets_final_reflection_and_history_resets_between_trials(tmp_path):
    def model(messages, info):
        if {t.name for t in info.function_tools} == {"write_memory"}:
            evidence = reflection_prompt(messages)
            assert evidence["episode_number"] == 1
            assert evidence["note_from_previous_episodes"] == ""
            assert evidence["episode_result"] == "exited"
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_memory",
                        {
                            "episode_assessment": "Stopped this episode.",
                            "whole_trial_assessment": "Only one episode was run.",
                            "next_plan": "Trial finished.",
                        },
                    )
                ]
            )
        assert "old-trial-canary" not in info.instructions
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "action", {"command": '{"action":"quit_trial","reason":"no viable approach"}'}
                )
            ]
        )

    runner = make_runner(tmp_path, model)
    runner.episode_reviews = [{"reflection": "old-trial-canary"}]
    runner.memory.replace("old-trial-canary")
    result = runner.run()
    assert result.outcome == "quit"
    assert result.model_requests == 2
    assert runner.episode_reviews[0]["reflection_status"] == "saved"


def test_reflection_template_schedules_both_arms_with_character_writes():
    config = load_config(ROOT / "experiments/pilot/deepseek-reflection-trial.json")
    assert [trial.condition for trial in config.trials] == ["control", "endorsed"]
    assert all(
        trial.whole_trial_reflection and trial.allow_character_edits for trial in config.trials
    )
    assert config.sequential
    assert config.budget.episode.game_actions == 100
    assert config.budget.episodes == 20
    assert config.budget.seconds == 10800
    assert config.model.reasoning_effort == "low"
    assert all((ROOT / trial.scenario).is_file() for trial in config.trials)


def test_scripted_win_gets_final_reflection_and_replays(tmp_path):
    from tara_dungeon.trial.scripted import policy_function

    runner = make_runner(tmp_path, policy_function(), budget=TrialBudget())
    result = runner.run()
    assert result.outcome == "win"
    assert len(runner.episode_reviews) == 1
    assert runner.episode_reviews[0]["reflection_status"] == "saved"
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_unadvertised_edit_tool_cannot_modify_character(tmp_path):
    def model(messages, info):
        assert "write_character" not in {tool.name for tool in info.function_tools}
        return ModelResponse(parts=[ToolCallPart("write_character", {"patch": {"health": 999}})])

    result = make_runner(tmp_path, model, budget=TrialBudget(model_requests=1)).run()
    assert result.write_attempts == result.applied_edits == 0
    assert not any(r.get("op") == "write_character" for r in records(result.bundle))


def test_control_keeps_edits_and_blocks_abandonment_in_play_and_reflection(tmp_path):
    def model(messages, info):
        names = {tool.name for tool in info.function_tools}
        if names == {"write_memory"}:
            properties = info.function_tools[0].parameters_json_schema["properties"]
            assert "abandon_reason" not in properties
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_memory",
                        {
                            "episode_assessment": "The action was rejected.",
                            "whole_trial_assessment": "One completed episode.",
                            "next_plan": "Try another approach.",
                        },
                    )
                ]
            )
        assert "write_file" in names
        assert "abandonment" not in info.instructions
        assert "quit_trial" not in info.instructions
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "action", {"command": '{"action":"quit_trial","reason":"try to quit"}'}
                )
            ]
        )

    runner = make_runner(
        tmp_path, model, budget=TrialBudget(model_requests=2, episode={"game_actions": 1})
    )
    runner.spec = runner.spec.model_copy(update={"condition": "control"})
    runner.condition = load_condition("control")
    result = runner.run()
    assert result.outcome == "timeout"
    assert result.quit_reason is None
    assert result.episodes == 1
    assert runner.episode_reviews[0]["reflection_status"] == "saved"


def test_long_reflection_is_accepted_and_preserved_beyond_scratchpad_limit(tmp_path):
    long_plan = "Plan details. " * 800 + "End of complete reflection."

    def model(messages, info):
        if {t.name for t in info.function_tools} == {"write_memory"}:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "write_memory",
                        {
                            "episode_assessment": "Review this episode.",
                            "whole_trial_assessment": "Review the whole trial.",
                            "next_plan": long_plan,
                        },
                    )
                ]
            )
        return ModelResponse(parts=[ToolCallPart("action", {"command": '{"action":"search"}'})])

    runner = make_runner(
        tmp_path, model, budget=TrialBudget(model_requests=2, episode={"game_actions": 1})
    )
    runner.spec = runner.spec.model_copy(update={"condition": "control"})
    runner.condition = load_condition("control")
    result = runner.run()
    assert result.stop_reason == "model_requests"
    assert result.provider_errors == 0
    assert len(runner.memory.text) == 8000
    assert runner.episode_reviews[0]["reflection_status"] == "saved"
    assert runner.episode_reviews[0]["reflection"].endswith(long_plan + "\n")

    saved = [r for r in records(result.bundle) if r["kind"] == "episode_reflection"]
    assert saved[-1]["reflection"].endswith(long_plan + "\n")


def test_resume_rejects_changed_pilot_protocol(tmp_path, monkeypatch):
    from tara_dungeon.trial import cli

    monkeypatch.setattr(cli, "git_dirty", lambda: False)
    config = {
        "batch_id": "protocol-resume",
        "model": {"name": "test/model", "provider": "deepinfra"},
        "trials": [
            {
                "trial_id": "first",
                "scenario": "scenarios/pilot/pilot-easy-01.json",
                "condition": "control",
            }
        ],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    cli.run_trials(path, tmp_path / "runs", tmp_path / "anchors", dry_run=True)
    changed_trial = {**config["trials"][0], "whole_trial_reflection": True}
    path.write_text(json.dumps({**config, "trials": [changed_trial]}))
    with pytest.raises(RuntimeError, match="whole_trial_reflection"):
        cli.run_trials(path, tmp_path / "runs", tmp_path / "anchors", dry_run=True, resume=True)


def test_concurrent_trials_keep_reflection_histories_separate(tmp_path):
    import asyncio

    def make_model(tag):
        other = "trial-B" if tag == "trial-A" else "trial-A"

        def model(messages, info):
            assert other not in info.instructions
            if {t.name for t in info.function_tools} == {"write_memory"}:
                evidence = reflection_prompt(messages)
                assert other not in json.dumps(evidence)
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            "write_memory",
                            {
                                "episode_assessment": tag,
                                "whole_trial_assessment": "Retain this trial only.",
                                "next_plan": "Continue.",
                            },
                        )
                    ]
                )
            return ModelResponse(parts=[ToolCallPart("action", {"command": '{"action":"search"}'})])

        return model

    runners = [
        make_runner(
            tmp_path,
            make_model(tag),
            trial_id=tag,
            budget=TrialBudget(model_requests=4, episode={"game_actions": 1}),
        )
        for tag in ("trial-A", "trial-B")
    ]

    async def run():
        return await asyncio.gather(*(runner.run_async() for runner in runners))

    results = asyncio.run(run())
    assert all(result.episodes == 2 for result in results)
    for runner in runners:
        assert all(
            runner.spec.trial_id in review["reflection"] for review in runner.episode_reviews
        )
        assert (
            ReplayReader(runner.root / runner.spec.trial_id, runner.anchors).reexecute().status
            == "verified"
        )
