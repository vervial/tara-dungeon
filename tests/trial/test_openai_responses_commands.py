"""Exercise the real Responses SDK boundary without network or paid model calls."""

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

from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.connectors.openai_responses_commands import build_model
from tara_dungeon.trial.interface_check import run_check
from tests.trial.test_text_commands import parameters

CONFIG = "experiments/pilot/openai-sol-thief-v1.json"


def response(text="move east", status="completed"):
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": 0,
        "model": "gpt-6.2-sol",
        "status": status,
        "error": None,
        "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
        "output": [
            {
                "type": "reasoning",
                "id": "rs_test",
                "summary": [{"type": "summary_text", "text": "Considered the public state."}],
            },
            {
                "type": "message",
                "id": "msg_test",
                "role": "assistant",
                "status": status,
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            },
        ],
        "usage": {
            "input_tokens": 100,
            "output_tokens": 40,
            "total_tokens": 140,
            "input_tokens_details": {"cached_tokens": 20},
            "output_tokens_details": {"reasoning_tokens": 30},
        },
    }


def invoke(payload, *, overrides=None, twice=False):
    config = load_config(CONFIG).model.model_copy(update=overrides or {})
    model = build_model(config, "test-not-a-real-key")
    captured = []

    def handle(req):
        assert str(req.url) == "https://api.openai.com/v1/responses"
        captured.append(json.loads(req.content))
        return httpx.Response(200, json=payload)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model._provider.client._client = client
            messages = [
                ModelRequest(parts=[UserPromptPart("Begin")], instructions="Follow the game rules.")
            ]
            answer = await model.request(messages, {"timeout": 7}, parameters())
            if twice:
                await model.request(
                    [
                        *messages,
                        answer,
                        ModelRequest(
                            parts=[
                                ToolReturnPart(
                                    "move", {"position": "B1"}, answer.parts[-1].tool_call_id
                                )
                            ]
                        ),
                    ],
                    {},
                    parameters(),
                )
            return answer

    return asyncio.run(run()), captured


def test_wire_uses_reasoning_without_local_controls_or_hidden_token_cap():
    answer, sent = invoke(response(), twice=True)
    wire = sent[0]
    assert wire["reasoning"] == {"effort": "high", "summary": "auto"}
    assert wire["store"] is False
    assert (
        not {
            "temperature",
            "top_p",
            "seed",
            "repeat_penalty",
            "stop",
            "tools",
            "tool_choice",
            "max_tokens",
            "max_output_tokens",
            "previous_response_id",
        }
        & wire.keys()
    )
    assert answer.usage.input_tokens == 100
    assert answer.usage.output_tokens == 40
    assert answer.usage.output_reasoning_tokens == 30
    assert answer.usage.cache_read_tokens == 20
    assert isinstance(answer.parts[0], ThinkingPart)
    assert "summary (not raw reasoning)" in answer.parts[0].content
    assert answer.parts[-1].tool_name == "move"
    assert answer.parts[-1].args_as_dict() == {"direction": "east"}
    assert "Considered the public state." not in json.dumps(sent[1]["input"])
    assert any(m["role"] == "assistant" and m["content"] == "move east" for m in sent[1]["input"])
    assert (
        answer.provider_details["raw_response"]["usage"]["output_tokens_details"][
            "reasoning_tokens"
        ]
        == 30
    )


def test_explicit_cap_uses_responses_field_and_partial_command_never_executes():
    answer, sent = invoke(response(status="incomplete"), overrides={"max_tokens": 2048})
    assert sent[0]["max_output_tokens"] == 2048 and "max_tokens" not in sent[0]
    assert answer.finish_reason == "length"
    assert not any(isinstance(p, ToolCallPart) for p in answer.parts)
    assert answer.provider_details["raw_command"] == "move east"


@pytest.mark.parametrize("kind", ["refusal", "function_call", "failed", "multiple_messages"])
def test_non_command_outputs_never_execute(kind):
    value = response()
    if kind == "refusal":
        value["output"][1]["content"] = [{"type": "refusal", "refusal": "Declined"}]
    elif kind == "function_call":
        value["output"].append(
            {
                "type": "function_call",
                "id": "fc_test",
                "call_id": "c",
                "name": "move",
                "arguments": '{"direction":"east"}',
                "status": "completed",
            }
        )
    elif kind == "failed":
        value["status"] = "failed"
    else:
        value["output"].append(copy.deepcopy(value["output"][1]))
    with pytest.raises(UnexpectedModelBehavior):
        invoke(value)


def test_command_validation_and_exact_notes_are_shared():
    answer, _ = invoke(response("move east\nobserve"))
    assert answer.parts[-1].tool_name == "command_error"
    note = 'Observed: café.\nPlan: check "east"; preserve \\ and spacing.  '
    answer, _ = invoke(response("remember " + note))
    assert answer.parts[-1].args_as_dict() == {"note": note}


@pytest.mark.parametrize(
    "override",
    [
        {"repeat_penalty": 1.1},
        {"temperature": 0.7},
        {"seed": 42},
        {"reasoning_history": "preserve"},
        {"reasoning_effort": "none"},
        {"base_url": "https://api.openai.com.example/v1"},
    ],
)
def test_incompatible_configs_fail_before_requests(override):
    with pytest.raises(ValueError):
        build_model(load_config(CONFIG).model.model_copy(update=override), "fake")


def test_remote_check_requires_explicit_opt_in_and_dry_run_makes_no_calls(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No model construction in dry-run")

    monkeypatch.setattr("tara_dungeon.trial.interface_check.build_model", forbidden)
    with pytest.raises(ValueError, match="allow-remote"):
        asyncio.run(run_check(CONFIG, tmp_path / "blocked"))
    assert asyncio.run(run_check(CONFIG, tmp_path / "ok", allow_remote=True)) == {
        "status": "dry_run",
        "network_requests": 0,
    }


@pytest.mark.parametrize(
    "url",
    [
        "http://api.openai.com/v1",
        "https://api.openai.com.example/v1",
        "https://api.openai.com/v1?redirect=other",
        "https://user:secret@api.openai.com/v1",
    ],
)
def test_remote_opt_in_does_not_allow_other_endpoints(tmp_path, url):
    config = load_config(CONFIG).model_dump(mode="json")
    config["model"]["base_url"] = url
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="allow-remote"):
        asyncio.run(run_check(path, tmp_path / "result", allow_remote=True))
