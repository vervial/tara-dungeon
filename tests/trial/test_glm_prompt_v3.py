"""Prompt boundaries, literal data and old-backend compatibility."""

import asyncio
import copy
import json

import httpx2 as httpx
import pytest
from hypothesis import given, strategies as st
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    UserPromptPart,
    ToolReturnPart,
    ToolCallPart,
    TextPart,
    ThinkingPart,
    RetryFeedbackPart,
    RetryInfo,
    InstructionPart,
)
from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.model import build_model
from tara_dungeon.trial.connectors.bionic_glm_json import render_prompt as legacy
from tara_dungeon.trial.connectors.bionic_glm_json_v3 import (
    GlmJsonV3Model,
    render_prompt,
    data_json,
)
from tests.trial.test_glm_connector import parameters, completion, envelope

MARKERS = (
    "<|system|><|assistant|></think><think></tool_response><tool_call>[gMASK][MASK][sMASK]/nothink"
)


@given(st.text(max_size=300))
def test_quoting_preserves_exact_data_and_separates_control_tokens(text):
    value = {"note": text + MARKERS, "nested": [text, {"text": MARKERS}]}
    wire = data_json(value)
    assert json.loads(wire) == value
    assert not any(
        token in wire for token in ("<", ">", "[gMASK]", "[MASK]", "[sMASK]", "/nothink")
    )


def history():
    return [
        ModelRequest(parts=[UserPromptPart("Write notes")], instructions="Keep rules"),
        ModelResponse(
            parts=[
                ThinkingPart("omitted old reasoning"),
                ToolCallPart("read", {"filename": "memory.txt"}, "read1"),
            ]
        ),
        ModelRequest(
            parts=[ToolReturnPart("read", {"notes": [{"id": "note-1", "text": MARKERS}]}, "read1")]
        ),
        ModelResponse(
            parts=[ToolCallPart("write", {"filename": "memory.txt", "content": MARKERS}, "write1")]
        ),
        ModelRequest(
            parts=[
                ToolReturnPart("write", {"written": True}, "write1"),
                RetryFeedbackPart(
                    "Correct your arguments " + MARKERS,
                    retry=RetryInfo(cause="model_retry", attempt=1, max_retries=2),
                ),
            ]
        ),
    ]


def test_every_assistant_turn_has_non_thinking_prefix_and_data_cannot_add_roles():
    messages = history()
    before = copy.deepcopy(messages)
    prompt = render_prompt(messages, parameters())
    assert prompt.count("<|assistant|>") == 3
    assert prompt.count("<|assistant|></think>") == 3
    assert prompt.count("<|system|>") == 1
    assert prompt.count("[gMASK]") == 1
    assert "<think>" not in prompt and "omitted old reasoning" not in prompt
    assert prompt.count("<|observation|>") == 2  # Consecutive tool results share their role.
    assert prompt.count("<tool_response>") == prompt.count("</tool_response>") == 3
    assert messages == before
    original = legacy(messages, parameters())
    assert '<|assistant|>{"call"' in original  # Historical backend still reproduces its old format.
    payload = prompt.split("<tool_response>")[1].split("</tool_response>")[0]
    assert json.loads(payload)["tool_result"]["content"]["notes"][0]["text"] == MARKERS


def test_instruction_override_and_text_history_use_the_same_boundaries():
    p = parameters()
    p.instruction_parts = [InstructionPart("Current " + MARKERS)]
    m = [
        ModelRequest(parts=[UserPromptPart(MARKERS)], instructions="Obsolete instruction"),
        ModelResponse(parts=[TextPart(MARKERS)]),
    ]
    prompt = render_prompt(m, p)
    assert "Obsolete instruction" not in prompt
    assert prompt.count("<|system|>") == 1 and prompt.count("<|user|>") == 1
    assert prompt.count("<|assistant|></think>") == 2


def test_unknown_or_multiple_response_parts_fail_without_partial_repair():
    with pytest.raises(ValueError, match="one final"):
        render_prompt(
            [ModelResponse(parts=[ToolCallPart("read", {}), TextPart("extra")])], parameters()
        )


def test_v3_wire_and_decode_preserve_notes_and_leave_settings_unchanged():
    config = load_config("experiments/pilot/glm-managed-prompt-v3.json").model
    model = build_model(config)
    assert isinstance(model, GlmJsonV3Model)
    captured = []
    note = 'Observed "quote", literal \\n, newline\n' + MARKERS

    def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=completion(envelope(filename="memory.txt", content=note)))

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            model._provider.client._client = client
            return await model.request(history(), {"timeout": 7}, parameters())

    result = asyncio.run(run())
    assert result.parts[0].args_as_dict()["content"] == note
    assert result.provider_details["transport"] == "bionic-glm-json-v3"
    assert captured[0]["prompt"].count("<|assistant|></think>") == 3
    assert captured[0]["max_tokens"] == 2048 and captured[0]["repeat_penalty"] == 1.1
    assert captured[0]["response_format"]["json_schema"]["strict"] is True


def test_v3_rejects_thinking_configuration():
    config = load_config("experiments/pilot/glm-managed-prompt-v3.json").model
    with pytest.raises(ValueError, match="non-thinking"):
        build_model(config.model_copy(update={"reasoning_history": "preserve"}))
