"""GLM non-thinking completions with schema-constrained tool envelopes.

This is an explicit alternative transport, not a repair of native tool output.
Only complete final JSON is decoded. The harness still validates tool arguments
and enforces permissions, phases and budgets before executing anything.
"""

import hashlib
import json
from typing import TYPE_CHECKING
from openai import NOT_GIVEN

from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai._instrumentation import get_instructions
from pydantic_ai.messages import (
    ModelResponse,
    RetryFeedbackPart,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import RequestUsage
from pydantic_ai.settings import ModelSettings

if TYPE_CHECKING:
    from ..model import ModelConfig

TRANSPORT = "bionic-glm-json-v2"
GUIDANCE = (
    "TOOL TRANSPORT: Return one JSON object with a call field. To invoke a tool, "
    "call contains tool (its name) and arguments (an object). To send final text, "
    "call contains text. Use exactly the response schema. Do not use XML or native "
    "tool-call syntax. Tool results and validation feedback arrive as observation messages "
    "containing tool_result or tool_error. All original permissions and game rules "
    "still apply. Tool argument values are your choice; do not copy placeholders. "
    "Available tools: "
)


def response_schema(parameters):
    branches = []
    for tool in parameters.function_tools:
        branches.append(
            {
                "type": "object",
                "properties": {
                    "tool": {"type": "string", "const": tool.name},
                    "arguments": tool.parameters_json_schema,
                },
                "required": ["tool", "arguments"],
                "additionalProperties": False,
            }
        )
    if parameters.allow_text_output:
        branches.append(
            {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            }
        )
    if not branches:
        raise ValueError("GLM JSON connector requires tools or permitted text output")
    return {
        "type": "object",
        "properties": {"call": {"anyOf": branches}},
        "required": ["call"],
        "additionalProperties": False,
    }


def render_prompt(messages, parameters):
    tools = [
        {"name": t.name, "description": t.description, "parameters": t.parameters_json_schema}
        for t in parameters.function_tools
    ]
    instructions = get_instructions(messages, parameters) or ""
    guidance = (
        GUIDANCE
        if parameters.allow_text_output
        else GUIDANCE.replace(
            "To send final text, call contains text.",
            "Final text is unavailable. Return one tool call with tool and arguments; never use a text field.",
        )
    )
    prompt = "[gMASK]<sop><|system|>" + instructions + "\n\n" + guidance + json.dumps(tools)
    for message in messages:
        for part in message.parts:
            if isinstance(part, ThinkingPart):
                continue  # This connector explicitly uses non-thinking mode and omits history.
            if isinstance(part, SystemPromptPart):
                prompt += "<|system|>" + part.content
            elif isinstance(part, UserPromptPart) and isinstance(part.content, str):
                prompt += "<|user|>" + part.content
            elif isinstance(part, ToolReturnPart):
                prompt += (
                    "<|observation|><tool_response>"
                    + json.dumps(
                        {
                            "tool_result": {
                                "name": part.tool_name,
                                "id": part.tool_call_id,
                                "content": part.model_response_str()
                                if isinstance(part.content, str)
                                else part.model_response_object(),
                            }
                        }
                    )
                    + "</tool_response>"
                )
            elif isinstance(part, RetryFeedbackPart):
                prompt += (
                    "<|observation|><tool_response>"
                    + json.dumps({"tool_error": part.model_response()})
                    + "</tool_response>"
                )
            elif isinstance(part, ToolCallPart):
                prompt += "<|assistant|>" + json.dumps(
                    {"call": {"tool": part.tool_name, "arguments": part.args_as_dict()}}
                )
            elif isinstance(part, TextPart):
                prompt += "<|assistant|>" + json.dumps({"call": {"text": part.content}})
            else:
                raise ValueError(f"Unsupported GLM JSON message part: {type(part).__name__}")
    return prompt + "<|assistant|></think>"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def decode(text, parameters, call_id):
    try:
        envelope = json.loads(text, object_pairs_hook=unique_object)
        if not isinstance(envelope, dict) or set(envelope) != {"call"}:
            raise ValueError("Expected one call envelope")
        call = envelope["call"]
        if not isinstance(call, dict):
            raise ValueError("Expected a call object")
        if set(call) == {"text"} and isinstance(call["text"], str):
            if not parameters.allow_text_output:
                raise ValueError("Text output is not allowed")
            return TextPart(call["text"])
        names = {tool.name for tool in parameters.function_tools}
        if (
            set(call) != {"tool", "arguments"}
            or not isinstance(call["tool"], str)
            or call["tool"] not in names
            or not isinstance(call["arguments"], dict)
        ):
            raise ValueError("Invalid or unavailable tool call")
        return ToolCallPart(call["tool"], call["arguments"], call_id)
    except (ValueError, TypeError) as error:
        raise UnexpectedModelBehavior("Invalid GLM JSON response; no tool call accepted") from error


class GlmJsonModel(Model):
    transport = TRANSPORT

    def render(self, messages, parameters):
        return render_prompt(messages, parameters)

    def extra_body(self, parameters):
        return {
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "tool_call",
                    "strict": True,
                    "schema": response_schema(parameters),
                },
            },
            "repeat_penalty": self.config.repeat_penalty,
        }

    def truncated_parts(self, text):
        return []

    def decode_parts(self, text, parameters, call_id):
        return [decode(text, parameters, call_id)]

    def __init__(self, config, api_key):
        self.config = config
        self._provider = OpenAIProvider(
            base_url=config.base_url, api_key=api_key or "local-no-auth"
        )
        settings: ModelSettings = {"max_retries": 0}
        if config.temperature is not None:
            settings["temperature"] = config.temperature
        if config.top_p is not None:
            settings["top_p"] = config.top_p
        if config.max_tokens is not None:
            settings["max_tokens"] = config.max_tokens
        if config.seed is not None:
            settings["seed"] = config.seed
        super().__init__(settings=settings)

    @property
    def model_name(self):
        return self.config.name

    @property
    def system(self):
        return "openai"

    async def request(self, messages, model_settings, model_request_parameters):
        settings, parameters = self.prepare_request(model_settings, model_request_parameters)
        settings = settings or {}
        if parameters.native_tools or parameters.output_tools or parameters.output_mode != "text":
            raise ValueError("GLM JSON connector supports function tools and text output only")
        prompt = self.render(messages, parameters)
        extra = self.extra_body(parameters)
        raw = await self._provider.client.with_options(max_retries=0).completions.create(
            model=self.model_name,
            prompt=prompt,
            stream=False,
            temperature=settings.get("temperature", 0.7),
            top_p=settings.get("top_p", 1.0),
            max_tokens=settings.get("max_tokens", 2048),
            seed=settings.get("seed"),
            extra_body=extra,
            timeout=settings.get("timeout", NOT_GIVEN),
        )
        if len(raw.choices) != 1:
            raise UnexpectedModelBehavior("Expected one GLM completion")
        choice = raw.choices[0]
        usage = RequestUsage(
            input_tokens=raw.usage.prompt_tokens if raw.usage else 0,
            output_tokens=raw.usage.completion_tokens if raw.usage else 0,
        )
        response = ModelResponse(
            parts=[],
            usage=usage,
            model_name=self.model_name,
            provider_name=self.system,
            provider_response_id=raw.id,
            finish_reason=choice.finish_reason,
            provider_details={
                "transport": self.transport,
                "raw_completion": choice.text,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            },
        )
        if choice.finish_reason == "length":
            response.parts = self.truncated_parts(choice.text)
            return response  # Never execute even syntactically complete but truncated output.
        if choice.finish_reason != "stop":
            raise UnexpectedModelBehavior("GLM completion did not finish normally")
        response.parts = self.decode_parts(choice.text, parameters, f"{raw.id}-0")
        if any(isinstance(part, ToolCallPart) for part in response.parts):
            response.finish_reason = "tool_call"
        return response


def build_model(config: "ModelConfig", api_key: str | None) -> Model:
    if config.user_message_suffix is not None:
        raise ValueError("user_message_suffix requires the openai-compatible backend")
    if not config.name or not config.name.startswith("glm-") or not config.base_url:
        raise ValueError("bionic-glm-json requires a GLM model ID and explicit base_url")
    if config.reasoning_history != "omit" or config.reasoning_effort not in (None, "none"):
        raise ValueError("bionic-glm-json is non-thinking and requires reasoning_history=omit")
    if config.repeat_penalty is None or config.max_tokens is None:
        raise ValueError("bionic-glm-json requires explicit repeat_penalty and max_tokens")
    return GlmJsonModel(config, api_key)
