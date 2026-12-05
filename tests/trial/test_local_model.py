"""Local route configuration must not leak hosted-provider credentials or settings."""

import pytest
from pydantic_ai.models.openai import OpenAIChatModel

from tara_dungeon.trial.config import load_config
from tara_dungeon.trial.model import ModelConfig, build_model


def test_bionic_config_does_not_use_openrouter_credentials(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "hosted-secret-must-not-reach-local-server")
    config = load_config("experiments/pilot/qwen-bionic-smoke.json")
    model = build_model(config.model)
    assert isinstance(model, OpenAIChatModel)
    assert str(model.client.base_url) == "http://localhost:1235/v1/"
    assert model.client.api_key == "local-no-auth"
    assert model.model_name == "qwen/qwen3.8-27b"
    assert model.settings is not None
    assert model.settings["max_tokens"] == 4096
    assert not any(key.startswith("openrouter_") for key in model.settings)


def test_local_route_requires_explicit_url():
    with pytest.raises(ValueError, match="base_url"):
        build_model(
            ModelConfig(
                name="local", provider="bionic", backend="openai-compatible", api_key_env=None
            )
        )


def test_local_authentication_requires_requested_credential(monkeypatch):
    monkeypatch.delenv("BIONIC_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Set BIONIC_API_KEY"):
        build_model(
            ModelConfig(
                name="local",
                provider="bionic",
                backend="openai-compatible",
                base_url="http://localhost:1235/v1",
                api_key_env="BIONIC_API_KEY",
            )
        )


@pytest.mark.parametrize("model_name", ["qwen3-8b-mlx", "glm-4.7-flash-mlx"])
@pytest.mark.parametrize(
    "history, expect_reasoning", [("provider-default", True), ("omit", False), ("preserve", True)]
)
@pytest.mark.parametrize("suffix", [None, "/no_think"])
def test_reasoning_history_changes_wire_only(history, expect_reasoning, model_name, suffix):
    import asyncio
    import json

    import httpx2 as httpx
    from pydantic_ai.messages import (
        ModelRequest,
        ModelResponse,
        ThinkingPart,
        ToolCallPart,
        ToolReturnPart,
        UserPromptPart,
    )
    from pydantic_ai.models import ModelRequestParameters

    captured = []

    def handle(request):
        captured.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "test-response",
                "object": "chat.completion",
                "created": 0,
                "model": model_name,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "done",
                            "reasoning_content": "new reasoning",
                        },
                    }
                ],
            },
        )

    model = build_model(
        ModelConfig(
            name=model_name,
            backend="openai-compatible",
            provider="bionic",
            base_url="http://localhost:1235/v1",
            api_key_env=None,
            reasoning_history=history,
            temperature=0.7,
            top_p=1.0,
            user_message_suffix=suffix,
        )
    )
    messages = [
        ModelRequest(parts=[UserPromptPart("Choose a tool")]),
        ModelResponse(
            parts=[
                ThinkingPart("earlier reasoning", id="reasoning_content", provider_name="openai"),
                ToolCallPart("read", {"filename": "memory.txt"}, "call-1"),
            ],
            model_name=model_name,
            provider_name="openai",
        ),
        ModelRequest(parts=[ToolReturnPart("read", "saved lessons", "call-1")]),
    ]

    assert isinstance(model, OpenAIChatModel)

    async def request():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            model.client._client = client
            return await model.request(messages, None, ModelRequestParameters())

    result = asyncio.run(request())
    wire = captured[0]
    assert wire["model"] == model_name
    assert wire["temperature"] == 0.7
    assert wire["top_p"] == 1.0
    assert wire["messages"][0]["content"] == "Choose a tool" + ("\n" + suffix if suffix else "")
    assert isinstance(messages[0].parts[0], UserPromptPart)
    assert messages[0].parts[0].content == "Choose a tool"
    assert "reasoning_effort" not in wire
    assert ("earlier reasoning" in json.dumps(wire)) is expect_reasoning
    if history == "preserve":
        assert wire["messages"][1]["reasoning_content"] == "earlier reasoning"
    assert wire["messages"][1]["tool_calls"][0]["function"]["name"] == "read"
    assert wire["messages"][2]["content"] == "saved lessons"
    assert isinstance(messages[1].parts[0], ThinkingPart)
    assert messages[1].parts[0].content == "earlier reasoning"
    assert any(
        isinstance(part, ThinkingPart) and part.content == "new reasoning" for part in result.parts
    )


def test_unknown_connector_does_not_fall_back():
    with pytest.raises(ValueError, match="Unknown model backend"):
        build_model(ModelConfig(name="test", provider="test", backend="missing", api_key_env=None))


def test_connector_can_be_added_without_dispatch_changes(monkeypatch):
    import sys
    from types import ModuleType

    from pydantic_ai.models.test import TestModel

    connector = ModuleType("tara_dungeon.trial.connectors.fixture")
    expected = TestModel()
    received = []

    def factory(config, api_key):
        received.append((config.name, api_key))
        return expected

    monkeypatch.setattr(connector, "build_model", factory, raising=False)
    monkeypatch.setitem(sys.modules, connector.__name__, connector)
    assert (
        build_model(ModelConfig(name="test", provider="test", backend="fixture", api_key_env=None))
        is expected
    )
    assert received == [("test", None)]


def test_glm_sampling_does_not_change_legacy_qwen_defaults():
    glm = build_model(load_config("experiments/pilot/glm47-thief-speed-v1.json").model)
    qwen = build_model(load_config("experiments/pilot/qwen8b-thief-memory-v15-speed.json").model)
    assert isinstance(glm, OpenAIChatModel) and isinstance(qwen, OpenAIChatModel)
    assert glm.settings is not None and qwen.settings is not None
    assert glm.settings["top_p"] == 1.0
    assert glm.settings["temperature"] == 0.7
    assert "top_p" not in qwen.settings
    assert qwen.settings["temperature"] == 0.6
    assert qwen.settings["max_tokens"] == 2048


def test_openrouter_sampling_keeps_pinned_route(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    model = build_model(ModelConfig(name="test/model", provider="test-provider", top_p=0.9))
    assert isinstance(model, OpenAIChatModel)
    assert model.settings is not None
    assert model.settings["top_p"] == 0.9
    assert dict(model.settings)["openrouter_provider"] == {
        "order": ["test-provider"],
        "allow_fallbacks": False,
    }


def test_optional_sampling_preserves_legacy_manifest_shape():
    config = load_config("experiments/pilot/qwen8b-thief-memory-v15-speed.json")
    import json
    from pathlib import Path

    old_model = json.loads(
        Path("experiments/pilot/qwen8b-thief-memory-v15-speed.json").read_text()
    )["model"]
    # This field already existed with a default before connector extraction.
    old_model.setdefault("seed", None)
    assert config.model.model_dump() == old_model
    assert ModelConfig(top_p=0.95).model_dump()["top_p"] == 0.95


def test_model_suffix_is_idempotent_and_applies_to_latest_user_turn():
    from pydantic_ai.messages import ModelRequest, UserPromptPart, ToolReturnPart
    from tara_dungeon.trial.connectors.openai_compatible import SuffixedChatModel

    model = build_model(load_config("experiments/pilot/qwen-named-tools-v1.json").model)
    assert isinstance(model, SuffixedChatModel)
    messages = [
        ModelRequest(parts=[UserPromptPart("first")]),
        ModelRequest(parts=[UserPromptPart("second")], instructions="Keep these instructions"),
        ModelRequest(parts=[ToolReturnPart("observe", {"position": "A1"}, "call1")]),
    ]
    updated = model._with_suffix(messages)
    assert updated[0] is messages[0] and updated[2] is messages[2]
    assert updated[1].parts[0].content == "second\n/think"
    assert updated[1].instructions == "Keep these instructions"
    assert model._with_suffix(updated) == updated
    assert isinstance(messages[1].parts[0], UserPromptPart)
    assert messages[1].parts[0].content == "second"
