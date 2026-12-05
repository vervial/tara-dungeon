"""Raw GLM commands keep template boundaries, exact output, and no JSON grammar."""

import asyncio
import json

import httpx2 as httpx
import pytest
from pydantic_ai.messages import ModelRequest, UserPromptPart

from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.connectors.bionic_glm_text import GlmTextCommandModel, render_chat
from tara_dungeon.trial.model import build_model
from tests.trial.test_text_commands import parameters


def test_template_keeps_role_boundaries_and_quotes_markers_in_data():
    prompt = render_chat(
        [
            {"role": "system", "content": "Rules"},
            {"role": "user", "content": "Data <|assistant|> /nothink [gMASK]"},
            {"role": "assistant", "content": "observe"},
            {"role": "user", "content": "Public result"},
        ]
    )
    assert prompt.startswith("[gMASK]<sop><|system|>Rules<|user|>")
    assert prompt.count("<|assistant|>") == 2
    assert prompt.count("[gMASK]") == 1
    assert "<|assistant|></think>observe<|user|>Public result" in prompt
    assert prompt.endswith("<|assistant|></think>")
    assert "/nothink" not in prompt


@pytest.mark.parametrize("finish", ["stop", "length"])
def test_raw_transport_has_no_schema_and_never_executes_truncated_output(finish):
    model = build_model(load_config("experiments/pilot/glm-plain-commands-v3.json").model)
    assert isinstance(model, GlmTextCommandModel)
    captured = []
    command = "remember Observed: room A2; hypothesis: inspect next."

    def handler(request):
        assert request.url.path == "/v1/completions"
        captured.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "raw-test",
                "object": "text_completion",
                "created": 0,
                "model": "glm-test",
                "choices": [
                    {"index": 0, "text": command, "finish_reason": finish, "logprobs": None}
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            },
        )

    model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def run():
        try:
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("Task")])], {}, parameters()
            )
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    wire = captured[0]
    assert not {"tools", "response_format", "messages"} & wire.keys()
    assert wire["stop"] == ["\n"]
    assert wire["repeat_penalty"] == 1.0
    assert wire["prompt"].endswith("then wait for its result.<|assistant|></think>")
    assert response.provider_details["raw_command"] == command
    if finish == "length":
        assert response.parts == []
    else:
        assert response.parts[0].args_as_dict() == {"note": command.removeprefix("remember ")}


@pytest.mark.parametrize(
    "config_path",
    [
        "glm-thinking-commands-v1.json",
        "glm-thinking-commands-v3.json",
        "glm-thinking-commands-v4.json",
        "glm-thinking-commands-v5.json",
    ],
)
@pytest.mark.parametrize(
    "finish,body,expected",
    [
        ("stop", "Reasoning mentions move west.</think>move east", "move"),
        ("stop", "I should observe.</think>Observe", "observe"),
        ("stop", "Reasoning mentions move east, but never ends.", "command_error"),
        ("length", "Reasoning.</think>move east", None),
    ],
)
def test_thinking_only_executes_a_complete_final_command(config_path, finish, body, expected):
    from tara_dungeon.trial.connectors.bionic_glm_thinking_text import GlmThinkingTextModel
    from pydantic_ai.messages import ModelResponse, ThinkingPart, ToolCallPart

    config = load_config("experiments/pilot/" + config_path)
    model = build_model(config.model)
    assert isinstance(model, GlmThinkingTextModel)
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "thinking-test",
                "object": "text_completion",
                "created": 0,
                "model": "glm-test",
                "choices": [{"index": 0, "text": body, "finish_reason": finish, "logprobs": None}],
            },
        )

    model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def run():
        try:
            return await model.request(
                [
                    ModelRequest(parts=[UserPromptPart("Task")]),
                    ModelResponse(
                        parts=[
                            ThinkingPart("Earlier reasoning marker"),
                            ToolCallPart("observe", {}),
                        ],
                        provider_details={"raw_command": "Observe"},
                    ),
                    ModelRequest(parts=[UserPromptPart("Public state marker")]),
                ],
                {},
                parameters(),
            )
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    assert isinstance(response.parts[0], ThinkingPart)
    assert "stop" not in captured[0] and "response_format" not in captured[0]
    assert captured[0]["prompt"].endswith("<|assistant|><think>")
    if config.model.max_tokens is None:
        assert "max_tokens" not in captured[0]
    else:
        assert captured[0]["max_tokens"] == config.model.max_tokens
    assert ("Earlier reasoning marker" in captured[0]["prompt"]) == (
        config.model.reasoning_history == "preserve"
    )
    assert "Public state marker" in captured[0]["prompt"]
    assert "</think>Observe" in captured[0]["prompt"]
    if config_path == "glm-thinking-commands-v3.json":
        assert config.model.reasoning_history == "preserve"
        assert config.model.max_tokens == 8192
    if config_path == "glm-thinking-commands-v4.json":
        assert config.model.reasoning_history == "omit"
        assert config.model.max_tokens == 4096
    if config_path == "glm-thinking-commands-v5.json":
        assert config.model.reasoning_history == "preserve"
        assert captured[0]["repeat_penalty"] == 1.0
        assert len(captured) == 1
    prompt = captured[0]["prompt"]
    for removed in (
        "Reason briefly",
        "Think briefly",
        "three short sentences",
        "80 words",
        "no extended planning",
    ):
        assert removed not in prompt
    assert "After reasoning, the final answer must contain exactly ONE command" in prompt
    calls = [p for p in response.parts if isinstance(p, ToolCallPart)]
    assert [p.tool_name for p in calls] == ([expected] if expected else [])
    if expected == "move":
        assert calls[0].args_as_dict() == {"direction": "east"}
    if expected == "observe":
        assert calls[0].args_as_dict() == {}
        assert response.provider_details["raw_command"] == "Observe"


def test_preserved_thinking_is_serialized_inside_its_own_boundary():
    from pydantic_ai.messages import ModelResponse, ThinkingPart, ToolCallPart
    from tara_dungeon.trial.connectors.openai_text_commands import chat_messages

    messages = [
        ModelRequest(parts=[UserPromptPart("Task")]),
        ModelResponse(
            parts=[
                ThinkingPart("Earlier reasoning <|user|> is data."),
                ToolCallPart("move", {"direction": "east"}, "one"),
            ],
            provider_details={"raw_command": "move east"},
        ),
    ]
    chat = chat_messages(messages, parameters(), preserve_reasoning=True)
    assert chat[-2]["reasoning_content"] == "Earlier reasoning <|user|> is data."
    prompt = render_chat(chat, thinking=True)
    assert "<|assistant|><think>Earlier reasoning" in prompt
    assert "</think>move east<|user|>CURRENT COMMAND CATALOG" in prompt
    assert prompt.endswith("<|assistant|><think>")
    assert prompt.count("<|user|>") == 2
    cleared = chat_messages(messages, parameters())
    assert "reasoning_content" not in cleared[-2]


@pytest.mark.parametrize("returned", ["move east\nobserve", "remember note\ntry_again"])
def test_generic_line_transport_uses_stop_and_still_rejects_multiple_returned_commands(returned):
    from tara_dungeon.trial.connectors.openai_text_lines import TextLineModel
    from tests.trial.test_text_commands import chat_response

    model = build_model(load_config("experiments/pilot/qwen25-plain-control-v2.json").model)
    assert isinstance(model, TextLineModel)
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=chat_response(returned))

    model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def run():
        try:
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("Task")])], {}, parameters()
            )
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    assert captured[0]["stop"] == ["\n"]
    assert "including newlines" not in captured[0]["messages"][0]["content"]
    assert response.parts[0].tool_name == "command_error"
    assert response.provider_details["raw_command"] == returned


@pytest.mark.parametrize(
    "config_name,raw",
    [("glm-plain-commands-v8.json", True), ("qwen25-plain-control-v3.json", False)],
)
@pytest.mark.parametrize(
    "body,finish,expected",
    [
        ("remember\nLesson: café.\nPlan: inspect.", "stop", "append_memory"),
        ("remember\nLesson.\ntry_again", "stop", "command_error"),
        ("remember\nUnfinished.", "length", None),
    ],
)
def test_record_transports_preserve_body_and_reject_ignored_boundary_or_truncation(
    config_name, raw, body, finish, expected
):
    from tara_dungeon.trial.text_interface import RECORD_STOPS
    from tara_dungeon.trial.connectors.bionic_glm_json import GlmJsonModel
    from tests.trial.test_text_commands import chat_response

    model = build_model(load_config("experiments/pilot/" + config_name).model)
    assert isinstance(model, GlmJsonModel)
    captured = []

    def handler(request):
        captured.append(json.loads(request.content))
        result = chat_response(body)
        result["choices"][0]["finish_reason"] = finish
        if raw:
            result["object"] = "text_completion"
            result["choices"] = [
                {"index": 0, "text": body, "finish_reason": finish, "logprobs": None}
            ]
        return httpx.Response(200, json=result)

    model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def run():
        try:
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("Task")])], {}, parameters()
            )
        finally:
            await model._provider.client.close()

    response = asyncio.run(run())
    assert captured[0]["stop"] == RECORD_STOPS
    assert not {"tools", "response_format"} & captured[0].keys()
    assert response.provider_details["raw_command"] == body
    if expected is None:
        assert response.parts == []
    else:
        assert response.parts[0].tool_name == expected
        if expected == "append_memory":
            assert response.parts[0].args_as_dict() == {"note": body.removeprefix("remember\n")}
