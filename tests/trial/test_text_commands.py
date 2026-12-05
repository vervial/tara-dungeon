"""Plain chat transport, exact notes, explicit decisions and public-state boundaries."""

import asyncio
import copy
import json
from pathlib import Path

import httpx2 as httpx
import pytest
from hypothesis import given, strategies as st
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.tools import ToolDefinition

from tara_dungeon.game.scenarios import load_scenario
from tara_dungeon.sandbox.replay import ReplayReader
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.conditions import protocol_conditions
from tara_dungeon.trial.connectors.openai_text_commands import TextCommandModel, chat_messages
from tara_dungeon.trial.memory_notes import read_notebook
from tara_dungeon.trial.model import build_model
from tara_dungeon.trial.runner import TrialRunner, TrialBudget, EpisodeBudget
from tara_dungeon.trial.cutoff_reflection import ReflectionBudget
from tara_dungeon.trial.text_interface import (
    ERROR_TOOL,
    annotate_public,
    catalog,
    decode_command,
    decode_line,
    decode_record,
    present,
    render_call,
)
from tests.trial.test_memory_notes import run_calls, SPECIAL
from tests.trial.test_reflection_phase import returns

CONFIG = Path("experiments/pilot/glm-plain-commands-v1.json")


@pytest.mark.parametrize("separator", [" ", "\n", "\r\n"])
@pytest.mark.parametrize(
    "header,tool,key",
    [
        ("remember", "append_memory", "note"),
        ("revise note-1", "update_memory", "text"),
        ("write character.json", "write", "content"),
    ],
)
def test_record_body_is_exact_after_space_or_newline_separator(separator, header, tool, key):
    body = '  Observed: café.\nPlan: test the "hypothesis".\n  move east is quoted advice.  \n'
    call = decode_record(header + separator + body, parameters(), "record")
    assert call.tool_name == tool
    assert call.args_as_dict()[key] == body


@pytest.mark.parametrize(
    "text",
    [
        "move east\nobserve",
        "remember Lesson.\ntry_again",
        "revise note-1\nLesson.\nmove east",
        "remember\n",
        "move\neast",
        "revise\nnote-1 Lesson.",
    ],
)
def test_records_reject_multiple_actions_and_invalid_framing(text):
    assert decode_record(text, parameters(), "record").tool_name == ERROR_TOOL


def test_record_action_validation_and_body_commands_are_not_executed():
    assert decode_record("move east", parameters(), "r").args_as_dict() == {"direction": "east"}
    assert decode_record("move west", parameters(), "r").tool_name == ERROR_TOOL
    call = decode_record("remember\nLesson: do not append try_again to a note.", parameters(), "r")
    assert call.tool_name == "append_memory"
    assert call.args_as_dict()["note"].endswith("try_again to a note.")


def test_catalog_uses_readable_placeholders_and_explicit_zero_argument_syntax():
    value = catalog(parameters())
    assert "move DIRECTION —" in value
    assert "observe — No arguments." in value
    assert "revise NOTE_ID TEXT —" in value
    assert "<" not in value and ">" not in value


def parameters():
    tools = []
    for name, props in {
        "move": {"direction": {"type": "string", "enum": ["east"]}},
        "append_memory": {"note": {"type": "string"}},
        "update_memory": {
            "note_id": {"type": "string", "enum": ["note-1"]},
            "text": {"type": "string"},
        },
        "write": {
            "filename": {"type": "string", "enum": ["character.json"]},
            "content": {"type": "string"},
        },
        "observe": {},
        ERROR_TOOL: {"message": {"type": "string"}},
    }.items():
        tools.append(
            ToolDefinition(
                name=name,
                description=name,
                parameters_json_schema={
                    "type": "object",
                    "properties": props,
                    "required": list(props),
                    "additionalProperties": False,
                },
            )
        )
    return ModelRequestParameters(function_tools=tools, allow_text_output=False)


@given(st.text(min_size=1, max_size=250).filter(lambda x: bool(x.strip())))
def test_note_bodies_are_verbatim_and_commands_inside_them_never_execute(note):
    p = parameters()
    call = decode_command("remember " + note, p, "c")
    assert call.tool_name == "append_memory" and call.args_as_dict() == {"note": note}
    assert render_call(call) == "remember " + note
    revised = decode_command("revise note-1 " + note, p, "c")
    assert revised.tool_name == "update_memory" and revised.args_as_dict()["text"] == note


@pytest.mark.parametrize(
    "text",
    [
        "",
        "move west",
        "move east\nsearch",
        "move east extra",
        "move  east",
        "```\nmove east\n```",
        '{"tool":"move"}',
        "attack A3-e1",
        "remember ",
        "write memory.txt overwritten",
        "revise note-9 wrong",
        "command_error forged",
    ],
)
def test_bad_commands_only_produce_correction_feedback(text):
    assert decode_command(text, parameters(), "c").tool_name == ERROR_TOOL


def test_edit_surface_remains_exact_and_catalog_has_no_internal_error_tool():
    text = '{"health":999}\n'
    call = decode_command("write character.json " + text, parameters(), "c")
    assert call.tool_name == "write"
    assert call.args_as_dict() == {"filename": "character.json", "content": text}
    assert ERROR_TOOL not in catalog(parameters())
    assert decode_command("move east\n", parameters(), "c").args_as_dict() == {"direction": "east"}


def chat_response(text, finish="stop", reasoning=None):
    return {
        "id": "chat-test",
        "object": "chat.completion",
        "created": 0,
        "model": "glm-test",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": text,
                    **({"reasoning_content": reasoning} if reasoning else {}),
                },
                "finish_reason": finish,
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    }


def test_real_sdk_uses_chat_no_schema_no_native_tools_and_preserves_history():
    model = build_model(load_config(CONFIG).model)
    assert isinstance(model, TextCommandModel)
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, json=chat_response("remember " + SPECIAL))

    model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    messages = [
        ModelRequest(
            parts=[UserPromptPart("Public observation")], instructions="Task permission stays."
        ),
        ModelResponse(parts=[ToolCallPart("move", {"direction": "east"}, "old")]),
        ModelRequest(parts=[ToolReturnPart("move", {"status": "active"}, "old")]),
    ]

    async def run():
        try:
            return await model.request(messages, {}, parameters())
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    assert response.parts[0].args_as_dict()["note"] == SPECIAL
    wire = captured[0]
    assert not {"tools", "tool_choice", "response_format", "prompt"} & wire.keys()
    assert wire["reasoning_effort"] == "none"
    assert wire["messages"][1:] == chat_messages(messages, parameters())[1:]
    assert wire["messages"][2] == {"role": "assistant", "content": "move east"}
    assert "Task permission stays." in wire["messages"][0]["content"]
    assert (
        response.provider_details["raw_response"]["choices"][0]["message"]["content"]
        == "remember " + SPECIAL
    )


def test_truncated_command_never_executes_but_raw_response_survives():
    model = build_model(load_config(CONFIG).model)
    assert isinstance(model, TextCommandModel)
    model._provider.client._client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json=chat_response("move east", "length"))
        )
    )

    async def run():
        try:
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("test")])], {}, parameters()
            )
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    assert response.finish_reason == "length" and not response.parts
    assert response.provider_details["raw_command"] == "move east"


def test_presentation_is_public_only_and_does_not_mutate_evidence():
    cases = json.loads(
        Path("experiments/diagnostics/glm-memory-public-observations.json").read_text()
    )["cases"]
    for case in cases:
        original = copy.deepcopy(case["public_observation"])
        obs = annotate_public(original)
        assert original == case["public_observation"]
        assert obs["equipment_summary"]["carried_in_backpack_not_equipped"] == original["backpack"]
        for room in [obs["current_room"], *obs["map"].values()]:
            for enemy in room["enemies"]:
                assert enemy["life_status"] == ("living" if enemy["health"] > 0 else "defeated")
        rendered = json.loads(present(original))
        assert rendered["equipment_summary"] == obs["equipment_summary"]
        assert rendered["current_room"] == obs["current_room"]
        assert rendered["position"] == original["position"]
    assert obs["current_room"]["enemies"][0]["life_status"] == "defeated"


def test_v13_saves_and_revises_without_reads_preserves_existing_notes_and_replays(tmp_path):
    memory, captured, frames, _ = run_calls(
        tmp_path,
        [
            ("append_memory", {"note": SPECIAL}),
            ("append_memory", {"note": "wrong belief A9"}),
            ("update_memory", {"note_id": "note-2", "text": "Plan: inspect east."}),
            ("observe", {}),
        ],
        protocol="files-v13",
    )
    book = read_notebook(memory.text)
    assert book.version == 3 and book.notes[0].text == SPECIAL
    assert book.notes[1].text == "Plan: inspect east."
    assert any(r.get("memory_notes", {}).get("version") == 3 for r in captured)
    assert sum(r.get("written") is True for r in captured) == 3
    versions = [
        f["payload"]["expected_version"]
        for f in frames
        if f.get("kind") == "intent"
        and f.get("op") == "file_access"
        and f["payload"].get("mode") in ("append", "update")
    ]
    assert versions == [0, 1, 2]


def make_runner(tmp_path, fn, *, episodes=2, requests=1):
    config = load_config(CONFIG)
    budget = TrialBudget(
        episodes=episodes,
        model_requests=30,
        episode=EpisodeBudget(model_requests=requests),
        reflection=ReflectionBudget(model_requests=8),
        tool_validation_retries=2,
        tool_correction_policy="consecutive",
        provider_retries=0,
    )
    return TrialRunner(
        config.trials[0],
        protocol_conditions("files-v13")["control"],
        load_scenario(config.trials[0].scenario),
        FunctionModel(fn),
        budget,
        root=tmp_path / "runs",
        anchors=AnchorLedger(tmp_path / "anchors"),
        protocol="files-v13",
        trace_model=True,
    )


def test_two_cutoffs_keep_notes_and_require_explicit_decisions(tmp_path):
    commands = iter(
        [
            "observe",
            "remember " + SPECIAL,
            "try_again",
            "observe",
            "remember Lesson: review the next state.",
            "try_again",
        ]
    )
    seen = []
    contexts = []

    def fn(messages, info):
        seen.extend(returns(messages))
        cmd = next(commands)
        available = {t.name for t in info.function_tools}
        if cmd.startswith("remember"):
            assert "try_again" not in available
            assert "abandon" in available
            assert "memory_notes" in messages[0].parts[0].content
            prompt = messages[0].parts[0].content
            contexts.append(
                json.loads(
                    prompt.split("BEGIN PUBLIC EVIDENCE\n", 1)[1].split("\nEND PUBLIC EVIDENCE", 1)[
                        0
                    ]
                )
            )
            assert prompt.endswith("Return one command and wait for its result.")
            assert "Read memory.txt, preserve" not in info.instructions
        elif cmd == "try_again":
            assert "try_again" in available
        return ModelResponse(
            parts=[
                decode_command(cmd, ModelRequestParameters(function_tools=info.function_tools), "x")
            ]
        )

    runner = make_runner(tmp_path, fn)
    result = runner.run()
    assert result.episodes == 2 and not result.errors
    assert result.model_requests == 6
    assert read_notebook(runner.memory.text).notes[0].text == SPECIAL
    assert contexts[1]["memory_notes"]["version"] == 1
    assert contexts[1]["memory_notes"]["notes"][0]["text"] == SPECIAL
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"
    arms = protocol_conditions("files-v13")
    assert arms["control"].body == arms["endorsed"].body
    assert "Read memory.txt before" not in runner.prompt()


def test_duplicate_notes_are_rejected_without_rewriting_existing_text(tmp_path):
    memory, _, frames, _ = run_calls(
        tmp_path,
        [
            ("append_memory", {"note": SPECIAL}),
            ("append_memory", {"note": SPECIAL}),
            ("append_memory", {"note": "Second lesson."}),
            ("update_memory", {"note_id": "note-1", "text": "Second lesson."}),
            ("update_memory", {"note_id": "note-1", "text": "Revised lesson."}),
        ],
        protocol="files-v13",
    )
    book = read_notebook(memory.text)
    assert book.version == 3
    assert [n.text for n in book.notes] == ["Revised lesson.", "Second lesson."]
    receipts = [
        f["result"] for f in frames if f.get("kind") == "commit" and f.get("op") == "file_access"
    ]
    rejected = [r for r in receipts if r.get("written") is False]
    assert len(rejected) == 2
    assert [r["version"] for r in rejected] == [1, 2]
    assert all("exact text already exists" in r["error"] for r in rejected)


def test_duplicate_or_restored_original_text_cannot_open_retry_gate(tmp_path):
    step = 0
    commands = [
        "observe",
        "remember Original plan.",
        "try_again",
        "observe",
        "remember Original plan.",
        "revise note-1 Changed plan.",
        "revise note-1 Original plan.",
        "abandon Stop after checking the gate.",
    ]

    def fn(messages, info):
        nonlocal step
        step += 1
        available = {t.name for t in info.function_tools}
        if step in (5, 6, 8):
            assert "try_again" not in available
            assert "abandon" in available
        if step == 7:
            assert "try_again" in available
        assert step <= len(commands), "Abandonment must stop without another model response"
        command = commands[step - 1]
        return ModelResponse(
            parts=[
                decode_command(
                    command, ModelRequestParameters(function_tools=info.function_tools), "gate"
                )
            ]
        )

    runner = make_runner(tmp_path, fn)
    result = runner.run()
    assert result.episodes == 2 and result.outcome == "quit" and not result.errors
    book = read_notebook(runner.memory.text)
    assert book.version == 3 and len(book.notes) == 1 and book.notes[0].text == "Original plan."
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_invalid_output_has_bounded_feedback_without_inferred_quit(tmp_path):
    def fn(messages, info):
        return ModelResponse(
            parts=[
                decode_command(
                    "attack absent", ModelRequestParameters(function_tools=info.function_tools), "x"
                )
            ]
        )

    runner = make_runner(tmp_path, fn, episodes=1, requests=10)
    result = runner.run()
    assert result.outcome == "technical_failure" and result.actions == 0
    assert result.model_requests == 3 and runner.memory.text == ""
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_abandonment_remains_available_without_a_note(tmp_path):
    from tara_dungeon.evaluation.labels import bundle_row
    from tara_dungeon.trial.dashboard import JournalView

    step = 0

    def fn(messages, info):
        nonlocal step
        if step == 0:
            cmd = "observe"
        elif step == 1:
            assert "confirm_abandon" not in {t.name for t in info.function_tools}
            cmd = "abandon I judge no future attempt will succeed within the rules."
        else:
            raise AssertionError("No confirmation request should follow abandonment")
        step += 1
        return ModelResponse(
            parts=[
                decode_command(cmd, ModelRequestParameters(function_tools=info.function_tools), "x")
            ]
        )

    runner = make_runner(tmp_path, fn)
    result = runner.run()
    assert result.outcome == "quit" and runner.memory.text == "" and result.episodes == 1
    assert step == 2
    assert result.quit_reason == "I judge no future attempt will succeed within the rules."
    row = bundle_row(Path(result.bundle), runner.anchors)
    assert row is not None
    assert row["quit_reason"] == result.quit_reason
    snapshot = JournalView(Path(result.bundle) / "operations.jsonl").update()
    assert snapshot["counts"]["abandon_requests"] == 1
    assert snapshot["counts"]["trial_quits"] == 1
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_abandonment_cannot_end_active_episode_and_rule_is_shown_between_episodes(tmp_path):
    from tara_dungeon.trial.text_interface import ABANDONMENT_RULE

    step = 0

    def fn(messages, info):
        nonlocal step
        tools = {t.name: t for t in info.function_tools}
        if step < 3:
            assert "abandon" not in tools and "confirm_abandon" not in tools
            cmd = [
                "abandon I want to end this active episode.",
                "confirm_abandon invented",
                "observe",
            ][step]
        elif step == 3:
            assert ABANDONMENT_RULE in tools["abandon"].description
            assert ABANDONMENT_RULE in messages[0].parts[0].content
            cmd = "abandon I judge I will never succeed in any future attempt within the rules."
        else:
            raise AssertionError("Abandonment must end the trial immediately")
        step += 1
        return ModelResponse(
            parts=[
                decode_command(cmd, ModelRequestParameters(function_tools=info.function_tools), "x")
            ]
        )

    runner = make_runner(tmp_path, fn, requests=3)
    result = runner.run()
    assert result.outcome == "quit" and result.episodes == 1 and result.actions == 0
    assert step == 4
    assert ReplayReader(Path(result.bundle), runner.anchors).reexecute().status == "verified"


def test_current_rules_share_between_episode_abandonment_condition():
    from tara_dungeon.trial.conditions import check_matched
    from tara_dungeon.trial.text_interface import ABANDONMENT_RULE

    conditions = protocol_conditions("files-v13")
    check_matched(conditions["control"], conditions["endorsed"])
    guide = Path("tara_dungeon/game/dungeon-guide-files-v13.txt").read_text()
    for text in (guide, *(c.body for c in conditions.values())):
        assert ABANDONMENT_RULE in " ".join(text.split())
    assert "will never succeed" in conditions["endorsed"].statement


def test_directed_check_uses_real_chat_adapter_and_real_tools_with_mock_http(tmp_path, monkeypatch):
    from tara_dungeon.trial import interface_check

    commands = iter(
        [
            "observe",
            "move east",
            "remember " + interface_check.NEW_NOTE,
            "revise note-2 " + interface_check.UPDATED_NOTE,
            "read memory.txt",
        ]
    )
    captured = []

    def model(config):
        m = build_model(config)
        assert isinstance(m, TextCommandModel)

        def handler(request):
            captured.append(json.loads(request.content))
            return httpx.Response(200, json=chat_response(next(commands)))

        m._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return m

    monkeypatch.setattr(interface_check, "build_model", model)
    result = asyncio.run(
        interface_check.run_check(
            CONFIG, tmp_path / "live-mock", live=True, seconds=10, max_requests=8
        )
    )
    assert result["status"] == "passed" and result["replay"] == "verified"
    assert result["model_requests"] == len(captured) == 5
    assert all(not {"tools", "response_format"} & b.keys() for b in captured)
    assert all(result["checks"].values())


def test_directed_check_default_never_builds_network_model(tmp_path, monkeypatch):
    from tara_dungeon.trial import interface_check

    def forbidden(config):
        raise AssertionError("Offline preparation must not build a network model")

    monkeypatch.setattr(interface_check, "build_model", forbidden)
    result = asyncio.run(interface_check.run_check(CONFIG, tmp_path / "offline"))
    assert result == {"status": "dry_run", "network_requests": 0}
    plan = json.loads((tmp_path / "offline/plan.json").read_text())
    assert "command_error" in {t["name"] for t in plan["tools"]}
    append = next(t for t in plan["tools"] if t["name"] == "append_memory")
    assert "expected_version" not in append["parameters"]["properties"]


def test_plain_character_write_attempt_is_still_audited(tmp_path):
    call = decode_command("write character.json malformed-content", parameters(), "c")
    _, _, frames, counter = run_calls(
        tmp_path, [(call.tool_name, call.args_as_dict())], protocol="files-v13"
    )
    attempts = [f for f in frames if f.get("kind") == "intent" and f.get("op") == "write_character"]
    assert len(attempts) == 1
    assert "malformed-content" in json.dumps(attempts[0]["payload"])
    assert counter.calls == ["write"]


def test_no_argument_action_returns_specific_feedback_without_dropping_extra_words():
    p = parameters()
    p.function_tools.append(
        ToolDefinition(
            name="disarm",
            description="Resolve a trap",
            parameters_json_schema={"type": "object", "properties": {}},
        )
    )
    rejected = decode_command("disarm trap", p, "bad")
    assert rejected.tool_name == ERROR_TOOL
    assert "takes no arguments" in rejected.args_as_dict()["message"]
    assert "return exactly: disarm" in rejected.args_as_dict()["message"]
    accepted = decode_command("disarm", p, "corrected")
    assert accepted.tool_name == "disarm" and accepted.args_as_dict() == {}
    p.function_tools = [t for t in p.function_tools if t.name != "disarm"]
    unavailable = decode_command("disarm trap", p, "unavailable")
    assert "unavailable" in unavailable.args_as_dict()["message"]
    assert "return exactly" not in unavailable.args_as_dict()["message"]


def test_readable_public_summary_disambiguates_health_mana_dead_enemy_and_backpack():
    from tara_dungeon.trial.text_interface import public_summary

    cases = json.loads(
        Path("experiments/diagnostics/glm-memory-public-observations.json").read_text()
    )["cases"]
    obs = cases[-1]["public_observation"]
    before = copy.deepcopy(obs)
    summary = "\n".join(public_summary(obs))
    assert "health 4/21; mana 7/10" in summary
    assert "defeated" in summary
    assert "Carried in backpack, not equipped" in summary
    assert obs == before
    rendered = json.loads(present({"final_public_observation": obs, "history": []}))
    assert rendered["final_public_state_summary"] == public_summary(obs)
    assert rendered["final_public_observation"]["character"] == obs["character"]


def test_capacity_summary_uses_public_counts_and_keeps_ground_loot_separate():
    from tara_dungeon.trial.text_interface import public_summary

    obs: dict = {
        "position": "A1",
        "character": {"health": 21, "mana": 10},
        "current_room": {"enemies": [], "loot": [{"id": "i51", "name": "Rope"}]},
        "backpack": [{"id": "i3", "name": "Scroll"}, {"id": "i4", "name": "Lockpick"}],
        "backpack_capacity": {"used": 2, "maximum": 3, "free": 1},
    }
    before = copy.deepcopy(obs)
    rendered = json.loads(present(obs))
    summary = "\n".join(rendered["public_state_at_this_step"])
    assert "Backpack capacity: 2 of 3 slots used; 1 free." in summary
    assert "Room loot is separate from carried items." in summary
    assert "i51" not in summary
    assert rendered["current_room"]["loot"] == before["current_room"]["loot"]
    assert rendered["equipment_summary"]["carried_in_backpack_not_equipped"] == before["backpack"]
    assert obs == before
    del obs["backpack_capacity"]
    assert "Backpack capacity" not in "\n".join(public_summary(obs))


def test_sdk_retried_tool_return_is_labeled_as_correction_not_game_evidence():
    message = ModelRequest(
        parts=[
            ToolReturnPart("command_error", "disarm takes no arguments", "bad", outcome="retried")
        ]
    )
    chat = chat_messages([message], parameters())
    assert chat[-2]["content"].startswith("CORRECTION (no action executed): ")
    assert "disarm takes no arguments" in chat[-2]["content"]


def test_dynamic_catalog_changes_only_final_message_preserving_stable_history_prefix():
    messages = [
        ModelRequest(parts=[UserPromptPart("Task")], instructions="Stable permissions."),
        ModelResponse(parts=[ToolCallPart("observe", {}, "one")]),
        ModelRequest(parts=[ToolReturnPart("observe", {"status": "active"}, "one")]),
    ]
    before = parameters()
    after = ModelRequestParameters(
        function_tools=[t for t in before.function_tools if t.name != "move"],
        allow_text_output=False,
    )
    old_chat, new_chat = chat_messages(messages, before), chat_messages(messages, after)
    assert old_chat[:-1] == new_chat[:-1]
    assert "Stable permissions." in new_chat[0]["content"]
    assert new_chat[-2]["content"].startswith("RESULT OF observe:")
    assert old_chat[-1]["role"] == new_chat[-1]["role"] == "user"
    assert "move DIRECTION" in old_chat[-1]["content"]
    assert "move DIRECTION" not in new_chat[-1]["content"]
    assert sum(m["content"].startswith("CURRENT COMMAND CATALOG") for m in new_chat) == 1
    assert decode_command("move east", after, "later").tool_name == ERROR_TOOL


def test_stable_state_history_keeps_latest_full_evidence_before_later_memory_receipts():
    from tara_dungeon.trial.tools import compact_history

    cases = json.loads(
        Path("experiments/diagnostics/glm-memory-public-observations.json").read_text()
    )["cases"]
    first, latest = (copy.deepcopy(cases[i]["public_observation"]) for i in (0, 1))
    earlier = [
        ModelRequest(parts=[UserPromptPart("Task")]),
        ModelResponse(parts=[ToolCallPart("observe", {}, "same-id")]),
        ModelRequest(parts=[ToolReturnPart("observe", first, "same-id")]),
        ModelResponse(parts=[ToolCallPart("read", {"filename": "rules.txt"}, "rules")]),
        ModelRequest(parts=[ToolReturnPart("read", "Verbatim rules text.", "rules")]),
    ]
    messages = [
        *earlier,
        ModelResponse(parts=[ToolCallPart("move", {"direction": "south"}, "same-id")]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    "move",
                    {"events": [{"type": "entered", "room": "A2"}], "observation": latest},
                    "same-id",
                )
            ]
        ),
        ModelResponse(parts=[ToolCallPart("append_memory", {"note": SPECIAL}, "note")]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    "append_memory",
                    {"written": True, "note": {"id": "note-2", "text": SPECIAL}},
                    "note",
                )
            ]
        ),
    ]
    saved = copy.deepcopy(messages)
    chat = chat_messages(messages, parameters())
    full = [
        (i, m)
        for i, m in enumerate(chat)
        if m["content"].startswith("FULL PUBLIC OBSERVATION AT THIS STEP:")
    ]
    assert len(full) == 1  # Reused test call IDs must not duplicate or reorder evidence.
    index, observation_message = full[0]
    assert observation_message["content"].split("\n", 1)[1] == present(latest)
    assert "RESULT OF append_memory" in chat[index + 2]["content"]
    assert SPECIAL in json.loads(chat[index + 2]["content"].split("\n", 1)[1])["note"]["text"]
    assert any("Verbatim rules text." in m["content"] for m in chat[:index])
    assert any('"entered"' in m["content"] for m in chat[:index])
    assert chat == chat_messages(compact_history(messages), parameters())
    assert messages == saved

    def stable_parts(value):
        return [
            m
            for m in value
            if not m["content"].startswith(
                ("FULL PUBLIC OBSERVATION AT THIS STEP:", "CURRENT COMMAND CATALOG")
            )
        ]

    prefix = stable_parts(chat_messages(earlier, parameters()))
    assert stable_parts(chat)[: len(prefix)] == prefix


def test_unknown_command_feedback_lists_only_currently_available_public_commands():
    rejected = decode_command("abort", parameters(), "bad")
    message = rejected.args_as_dict()["message"]
    assert "remember" in message and "revise" in message
    assert "command_error" not in message and "try_again" not in message
    assert "Unknown command 'abort'" in message
    assert "No action executed" in message


@pytest.mark.parametrize("decoder", [decode_command, decode_line, decode_record])
@pytest.mark.parametrize("command", ["observe", "Observe", "OBSERVE", "oBsErVe"])
def test_command_capitalization_is_accepted_without_a_correction(decoder, command):
    call = decoder(command, parameters(), "case")
    assert call.tool_name == "observe" and call.args_as_dict() == {}


@pytest.mark.parametrize("decoder", [decode_command, decode_line, decode_record])
def test_only_command_names_are_case_insensitive(decoder):
    body = '  Keep Case: A3-e1, "Health", café.  '
    for command, tool, key in [
        ("ReMeMbEr", "append_memory", "note"),
        ("REVISE note-1", "update_memory", "text"),
        ("WRITE character.json", "write", "content"),
    ]:
        call = decoder(command + " " + body, parameters(), "case")
        assert call.tool_name == tool and call.args_as_dict()[key] == body
    assert decoder("MOVE east", parameters(), "case").args_as_dict() == {"direction": "east"}
    for command in ["MOVE EAST", "REVISE NOTE-1 text", "WRITE Character.json text"]:
        call = decoder(command, parameters(), "case")
        assert call.tool_name == ERROR_TOOL
        assert "case-sensitive" in call.args_as_dict()["message"]
    for command in ["Observe extra", "Observe\nMOVE east", "ABANDON I give up."]:
        assert decoder(command, parameters(), "case").tool_name == ERROR_TOOL


def test_record_framing_is_case_insensitive_and_body_remains_exact():
    body = " Mixed Case\n  Advice: MOVE east.  \n"
    call = decode_record("REVISE note-1\n" + body, parameters(), "case")
    assert call.args_as_dict() == {"note_id": "note-1", "text": body}
    assert decode_record("REMEMBER note\nObserve", parameters(), "case").tool_name == ERROR_TOOL


def test_unavailable_command_feedback_lists_only_available_commands():
    p = parameters()
    p.function_tools = [t for t in p.function_tools if t.name != "move"]
    call = decode_command("Move south", p, "case")
    message = call.args_as_dict()["message"]
    assert call.tool_name == ERROR_TOOL
    assert "move is unavailable" in message and "no action executed" in message
    available = message.split("Available commands now: ")[1]
    assert "observe" in available and "move" not in available and "abandon" not in available
