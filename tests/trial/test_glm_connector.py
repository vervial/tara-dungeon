"""GLM transport must preserve tools, fail closed, and leave other models unchanged."""

import asyncio
import copy
import json

import httpx2 as httpx
import pytest
from pydantic_ai import Agent, UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.tools import ToolDefinition

from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.connectors.bionic_glm_json import GlmJsonModel, decode, render_prompt
from tara_dungeon.trial.model import build_model


def parameters():
    return ModelRequestParameters(
        function_tools=[
            ToolDefinition(
                name="write",
                description="Write a permitted virtual file.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string", "enum": ["memory.txt"]},
                        "content": {"type": "string"},
                    },
                    "required": ["filename", "content"],
                    "additionalProperties": False,
                },
            )
        ]
    )


def envelope(**args):
    return json.dumps({"call": {"tool": "write", "arguments": args}})


def make_model():
    model = build_model(load_config("experiments/pilot/glm47-thief-json-v2.json").model)
    assert isinstance(model, GlmJsonModel)
    return model


def completion(text, finish="stop"):
    return {
        "id": "completion-test",
        "object": "text_completion",
        "created": 0,
        "model": "glm-4.7-flash-mlx",
        "choices": [{"index": 0, "text": text, "finish_reason": finish, "logprobs": None}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 25, "total_tokens": 125},
    }


def test_glm_wire_preserves_task_history_schema_and_response_usage():
    model = make_model()
    captured = []
    text = envelope(filename="memory.txt", content='Quoted "note"\nSecond line')

    def handle(request):
        captured.append(
            (str(request.url), json.loads(request.content), request.extensions.get("timeout"))
        )
        return httpx.Response(200, json=completion(text))

    messages = [
        ModelRequest(parts=[UserPromptPart("Continue")], instructions="Keep all game rules."),
        ModelResponse(
            parts=[
                ThinkingPart("PRIVATE OLD THINKING"),
                ToolCallPart("read", {"filename": "memory.txt"}, "r1"),
            ]
        ),
        ModelRequest(
            parts=[ToolReturnPart("read", "old notes", "r1")], instructions="Keep all game rules."
        ),
    ]
    before = copy.deepcopy(messages)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model._provider.client._client = client
            return await model.request(messages, {"timeout": 7}, parameters())

    result = asyncio.run(run())
    url, wire, timeouts = captured[0]
    assert timeouts is not None and timeouts["read"] == 7
    assert url.endswith("/v1/completions")
    assert "tools" not in wire and "messages" not in wire
    assert wire["prompt"].endswith("<|assistant|></think>")
    assert "Keep all game rules." in wire["prompt"] and "old notes" in wire["prompt"]
    assert "PRIVATE OLD THINKING" not in wire["prompt"]
    assert wire["repeat_penalty"] == 1.1
    branches = wire["response_format"]["json_schema"]["schema"]["properties"]["call"]["anyOf"]
    assert (
        branches[0]["properties"]["arguments"]
        == parameters().function_tools[0].parameters_json_schema
    )
    assert messages == before
    call = result.parts[0]
    assert isinstance(call, ToolCallPart)
    assert call.args_as_dict() == {
        "filename": "memory.txt",
        "content": 'Quoted "note"\nSecond line',
    }
    assert result.usage.input_tokens == 100 and result.usage.output_tokens == 25
    assert result.provider_details["raw_completion"] == text


@pytest.mark.parametrize(
    "bad",
    [
        '<think>{"call":{"tool":"write","arguments":{}}}</think>',
        '{"call":{"tool":"shell","arguments":{}}}',
        '{"call":{"tool":"write","arguments":"{}"}}',
        '{"call":{"tool":"write","arguments":{}},"extra":1}',
        '{"call":{"tool":"write","tool":"read","arguments":{}}}',
        '{"call":{"tool":"write","arguments":{}}} trailing',
        '{"call":{"tool":"write","arguments":',
    ],
)
def test_invalid_output_never_becomes_a_tool_call(bad):
    with pytest.raises(UnexpectedModelBehavior):
        decode(bad, parameters(), "id")


def test_truncated_complete_json_is_not_executed():
    model = make_model()

    def handle(request):
        return httpx.Response(
            200, json=completion(envelope(filename="memory.txt", content="note"), "length")
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model._provider.client._client = client
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("write")])], None, parameters()
            )

    result = asyncio.run(run())
    assert result.finish_reason == "length" and result.parts == []
    assert result.usage.output_tokens == 25


def test_text_and_phase_boundaries_are_preserved():
    assert isinstance(decode('{"call":{"text":"done"}}', parameters(), "id"), TextPart)
    p = ModelRequestParameters(function_tools=[], allow_text_output=False)
    with pytest.raises(UnexpectedModelBehavior):
        decode(envelope(filename="memory.txt", content="note"), p, "id")
    with pytest.raises(UnexpectedModelBehavior):
        decode('{"call":{"text":"done"}}', p, "id")
    p = parameters()
    p.instruction_parts = []
    prompt = render_prompt([ModelRequest(parts=[UserPromptPart("new")], instructions="OLD")], p)
    assert "OLD" not in prompt
    p.allow_text_output = False
    prompt = render_prompt([ModelRequest(parts=[UserPromptPart("new")])], p)
    assert "Final text is unavailable" in prompt
    assert "To send final text" not in prompt


def test_tool_result_objects_are_not_encoded_as_json_strings_inside_json():
    content = {"filename": "memory.txt", "content": 'Two lines\nA "quote" and \\ slash.'}
    prompt = render_prompt(
        [ModelRequest(parts=[ToolReturnPart("read", content, "r1")])], parameters()
    )
    raw = prompt.split("<|observation|><tool_response>", 1)[1].split("</tool_response>", 1)[0]
    assert json.loads(raw)["tool_result"]["content"] == content


def test_harness_still_validates_arguments_before_tool_execution():
    model = make_model()
    executed = []
    requests = []
    responses = [
        envelope(filename="memory.txt", content=17),
        envelope(filename="memory.txt", content="valid note"),
        json.dumps({"call": {"text": "done"}}),
    ]

    def handle(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=completion(responses[len(requests) - 1]))

    agent = Agent(model, retries=1)

    @agent.tool_plain
    def write(filename: str, content: str) -> str:
        executed.append((filename, content))
        return "saved"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model._provider.client._client = client
            return await agent.run("Save a note")

    result = asyncio.run(run())
    assert result.output == "done"
    assert executed == [("memory.txt", "valid note")]
    assert len(requests) == 3
