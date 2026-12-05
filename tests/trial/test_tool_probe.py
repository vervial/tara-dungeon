"""Offline checks of wire capture, adapter comparison, and trace reconstruction."""

import asyncio
import json

import httpx2 as httpx
import pytest

from tara_dungeon.trial import tool_probe
from tara_dungeon.trial.model import ModelConfig, build_model


def config():
    return ModelConfig(
        name="dummy",
        backend="openai-compatible",
        provider="bionic",
        base_url="http://localhost:1235/v1",
        api_key_env=None,
        max_tokens=2048,
    )


@pytest.mark.parametrize(
    "body",
    [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "move", "arguments": '{"direction":"east"}'},
                }
            ],
        },
        {"role": "assistant", "content": "", "reasoning_content": "Thinking only"},
    ],
)
def test_wire_response_is_saved_before_adapter_parsing(tmp_path, monkeypatch, body):
    def build(settings):
        model = build_model(settings)
        assert isinstance(model, tool_probe.OpenAIChatModel)

        def respond(request):
            assert request.url.path == "/v1/chat/completions"
            return httpx.Response(
                200,
                json={
                    "id": "probe",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "dummy",
                    "choices": [
                        {
                            "index": 0,
                            "message": body,
                            "finish_reason": "tool_calls" if body.get("tool_calls") else "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
                },
            )

        model.client._client._transport = httpx.MockTransport(respond)
        return model

    monkeypatch.setattr(tool_probe, "build_model", build)
    messages, definitions = tool_probe.tiny_input()
    result = asyncio.run(
        tool_probe.probe(
            config(),
            messages,
            definitions,
            "think-required",
            tmp_path / "case",
            dry_run=False,
            timeout=2,
            preserve=False,
        )
    )
    assert "error_type" not in result
    assert (
        result["raw_tool_calls"] == result["adapter_tool_calls"] == len(body.get("tool_calls", []))
    )
    assert result["usage"]["prompt_tokens"] == 12
    request = json.loads((tmp_path / "case/request.json").read_text())
    assert request["tool_choice"] == "required"
    assert request.get("max_tokens", request.get("max_completion_tokens")) == 2048
    assert "authorization" not in (tmp_path / "case/request-meta.json").read_text().lower()
    assert (
        json.loads((tmp_path / "case/response.json").read_text())["choices"][0]["message"] == body
    )


def test_dry_run_never_reaches_transport(tmp_path, monkeypatch):
    def build(settings):
        model = build_model(settings)
        assert isinstance(model, tool_probe.OpenAIChatModel)

        def forbidden(request):
            pytest.fail("Dry run sent HTTP")

        model.client._client._transport = httpx.MockTransport(forbidden)
        return model

    monkeypatch.setattr(tool_probe, "build_model", build)
    messages, definitions = tool_probe.tiny_input()
    result = asyncio.run(
        tool_probe.probe(
            config(),
            messages,
            definitions,
            "no-think-auto",
            tmp_path / "case",
            dry_run=True,
            timeout=2,
            preserve=False,
        )
    )
    assert result["result"] == "request_captured_without_sending"
    assert not (tmp_path / "case/response.json").exists()
    assert (
        json.loads((tmp_path / "case/request.json").read_text())["messages"][-1]["content"]
        == "/no_think"
    )


def test_active_schemas_and_trace_selection(tmp_path):
    definitions = asyncio.run(tool_probe.active_tools())
    assert {definition.name for definition in definitions} == {"observe", "action", "read", "write"}
    assert (
        next(d for d in definitions if d.name == "action").parameters_json_schema["properties"][
            "command"
        ]["type"]
        == "string"
    )
    path = tmp_path / "trace.jsonl"
    messages, _ = tool_probe.tiny_input()
    event = {
        "kind": "model_request_started",
        "request_id": 75,
        "messages": tool_probe.ModelMessagesTypeAdapter.dump_python(messages, mode="json"),
    }
    path.write_text(json.dumps(event) + "\n")
    assert tool_probe.load_trace(path, 75) == messages
    with pytest.raises(ValueError, match="found 0"):
        tool_probe.load_trace(path, 76)
    path.write_text((json.dumps(event) + "\n") * 2)
    with pytest.raises(ValueError, match="found 2"):
        tool_probe.load_trace(path, 75)


def test_appending_marker_preserves_system_instructions(tmp_path):
    messages, definitions = tool_probe.tiny_input()
    messages[0].instructions = "Keep this complete dungeon task and rules."
    for case, preserve in [("think-auto", True), ("think-required", False)]:
        asyncio.run(
            tool_probe.probe(
                config(),
                messages,
                definitions,
                case,
                tmp_path / case,
                dry_run=True,
                timeout=2,
                preserve=preserve,
            )
        )
    before = json.loads((tmp_path / "think-auto/request.json").read_text())
    after = json.loads((tmp_path / "think-required/request.json").read_text())
    assert before["messages"] == after["messages"][:-1]
    assert after["messages"][0] == {"role": "system", "content": messages[0].instructions}
    assert after["messages"][-1]["content"] == "/think"
    assert before["tools"] == after["tools"]
