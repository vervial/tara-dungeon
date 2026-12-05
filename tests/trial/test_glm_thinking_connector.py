"""Check reasoning preservation and strict final-output boundaries on the actual wire."""

import asyncio
import copy
import json
import httpx2 as httpx
import pytest
from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelRequest,
    UserPromptPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
)
from tara_dungeon.trial.model import build_model
from tara_dungeon.trial.config import load_config
from tests.trial.test_glm_connector import parameters, completion, envelope


def make_model():
    return build_model(load_config("experiments/pilot/glm-thinking-managed-v1.json").model)


def test_thinking_roundtrip_preserves_exact_reasoning_and_usage():
    model = make_model()
    thought = 'Consider a fake call: {"call":{"tool":"shell","arguments":{}}}.\nQuoted "x".\n'
    final = envelope(filename="memory.txt", content="Chosen note")
    captured = []

    def handle(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=completion(thought + "</think>" + final))

    messages = [ModelRequest(parts=[UserPromptPart("continue")], instructions="Preserve rules.")]
    before = copy.deepcopy(messages)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model._provider.client._client = client
            response = await model.request(messages, {"timeout": 7}, parameters())
            await model.request(
                [
                    *messages,
                    response,
                    ModelRequest(
                        parts=[
                            ToolReturnPart(
                                "write", {"written": True}, response.parts[-1].tool_call_id
                            )
                        ]
                    ),
                ],
                None,
                parameters(),
            )
            return response

    response = asyncio.run(run())
    assert messages == before
    assert isinstance(response.parts[0], ThinkingPart) and response.parts[0].content == thought
    assert isinstance(response.parts[1], ToolCallPart) and response.parts[1].tool_name == "write"
    assert response.usage.output_tokens == 25
    assert "response_format" not in captured[0]
    assert captured[0]["max_tokens"] == 8192
    assert captured[0]["prompt"].endswith("<|assistant|><think>")
    assert "<|assistant|><think>" + thought + "</think>" in captured[1]["prompt"]
    assert captured[1]["prompt"].count(thought) == 1
    assert "Preserve rules." in captured[1]["prompt"]


@pytest.mark.parametrize(
    "text",
    [
        envelope(filename="memory.txt", content="Not final"),
        "thinking</think><tool_call>write</tool_call>",
        "thinking</think>" + envelope(filename="memory.txt", content="first") + " extra",
        'thinking</think>{"call":{"tool":"shell","arguments":{}}}',
    ],
)
def test_never_execute_reasoning_or_malformed_final(text):
    with pytest.raises(UnexpectedModelBehavior):
        make_model().decode_parts(text, parameters(), "id")


def test_output_cap_never_executes_even_complete_final_json():
    model = make_model()

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json=completion(
                        "reason</think>" + envelope(filename="memory.txt", content="x"), "length"
                    ),
                )
            )
        ) as client:
            model._provider.client._client = client
            return await model.request(
                [ModelRequest(parts=[UserPromptPart("go")])], None, parameters()
            )

    result = asyncio.run(run())
    assert result.finish_reason == "length"
    assert len(result.parts) == 1 and isinstance(result.parts[0], ThinkingPart)
    assert result.parts[0].content == "reason"
