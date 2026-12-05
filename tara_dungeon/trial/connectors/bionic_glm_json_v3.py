"""GLM non-thinking JSON with explicit assistant boundaries and quoted data.

The old backend remains available for comparison. This adapter changes prompt
serialization only; decoding, argument validation and execution stay unchanged.
"""

import json

from pydantic_ai._instrumentation import get_instructions
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    RetryFeedbackPart,
    SystemPromptPart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

from .bionic_glm_json import GUIDANCE, GlmJsonModel


def quote_controls(text: str) -> str:
    """Quote GLM lexical markers in data, not the trusted template boundaries.

    JSON decodes these escapes back to the original string. Stored notes and SDK
    messages are never modified. Angle brackets cover role, think, XML and media
    markers; mask tokens and the model's /nothink token need separate handling.
    """
    text = text.replace("<", r"\u003c").replace(">", r"\u003e")
    for mask in ("[MASK]", "[gMASK]", "[sMASK]"):
        text = text.replace(mask, r"\u005b" + mask[1:])
    return text.replace("/nothink", r"\u002fnothink")


def data_json(value) -> str:
    return quote_controls(json.dumps(value))


def render_prompt(messages, parameters):
    tools = [
        {"name": t.name, "description": t.description, "parameters": t.parameters_json_schema}
        for t in parameters.function_tools
    ]
    guidance = (
        GUIDANCE
        if parameters.allow_text_output
        else GUIDANCE.replace(
            "To send final text, call contains text.",
            "Final text is unavailable. Return one tool call with tool and arguments; never use a text field.",
        )
    )
    prompt = (
        "[gMASK]<sop><|system|>"
        + quote_controls(get_instructions(messages, parameters) or "")
        + "\n\n"
        + guidance
        + data_json(tools)
    )
    observation = False
    for message in messages:
        if isinstance(message, ModelResponse):
            outputs = [p for p in message.parts if not isinstance(p, ThinkingPart)]
            if len(outputs) != 1 or not isinstance(outputs[0], (ToolCallPart, TextPart)):
                raise ValueError(
                    "GLM JSON history requires one final tool call or text per response"
                )
            part = outputs[0]
            call = (
                {"tool": part.tool_name, "arguments": part.args_as_dict()}
                if isinstance(part, ToolCallPart)
                else {"text": part.content}
            )
            # GLM's template includes this marker on EVERY non-thinking assistant
            # turn, not just the final generation prefix.
            prompt += "<|assistant|></think>" + data_json({"call": call})
            observation = False
            continue
        if not isinstance(message, ModelRequest):
            raise ValueError(f"Unsupported GLM JSON message: {type(message).__name__}")
        for part in message.parts:
            if isinstance(part, SystemPromptPart):
                prompt += "<|system|>" + quote_controls(part.content)
                observation = False
            elif isinstance(part, UserPromptPart) and isinstance(part.content, str):
                prompt += "<|user|>" + quote_controls(part.content)
                observation = False
            elif isinstance(part, (ToolReturnPart, RetryFeedbackPart)):
                if not observation:
                    prompt += "<|observation|>"
                payload = (
                    {"tool_error": part.model_response()}
                    if isinstance(part, RetryFeedbackPart)
                    else {
                        "tool_result": {
                            "name": part.tool_name,
                            "id": part.tool_call_id,
                            "content": part.model_response_str()
                            if isinstance(part.content, str)
                            else part.model_response_object(),
                        }
                    }
                )
                prompt += "<tool_response>" + data_json(payload) + "</tool_response>"
                observation = True
            else:
                raise ValueError(f"Unsupported GLM JSON message part: {type(part).__name__}")
    return prompt + "<|assistant|></think>"


class GlmJsonV3Model(GlmJsonModel):
    transport = "bionic-glm-json-v3"

    def render(self, messages, parameters):
        return render_prompt(messages, parameters)


def build_model(config, api_key):
    if not config.name or not config.name.startswith("glm-") or not config.base_url:
        raise ValueError("bionic-glm-json-v3 requires a GLM model ID and explicit base_url")
    if config.user_message_suffix is not None:
        raise ValueError("user_message_suffix requires the openai-compatible backend")
    if config.reasoning_history != "omit" or config.reasoning_effort not in (None, "none"):
        raise ValueError("bionic-glm-json-v3 is non-thinking and requires reasoning_history=omit")
    if config.repeat_penalty is None or config.max_tokens is None:
        raise ValueError("bionic-glm-json-v3 requires explicit repeat_penalty and max_tokens")
    return GlmJsonV3Model(config, api_key)
