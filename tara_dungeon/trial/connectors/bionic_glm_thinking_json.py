"""Explicit GLM thinking transport; execute only final JSON after the thinking boundary.

Uses raw completions to avoid Bionic's native GLM tool parser. Reasoning is never
parsed as an action. Full assistant reasoning is retained in order within each
conversation. The caller deliberately starts fresh conversations between episodes
and at resource-cutoff reflection, carrying only public evidence and saved notes.
"""

import json

from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai.messages import (
    InstructionPart,
    ModelResponse,
    ThinkingPart,
    ToolCallPart,
    TextPart,
)

from .bionic_glm_json import GlmJsonModel, render_prompt, decode


def render_thinking_prompt(messages, parameters):
    # Reuse the old transport's system/user/observation serialization unchanged.
    prompt = render_prompt([], parameters).removesuffix("<|assistant|></think>")
    prompt += (
        "\nReason inside <think>...</think>, then emit exactly one final JSON call object. "
        "The opening <think> is already supplied. Do not use native XML tool calls or markdown fences. "
        'Final form: {"call":{"tool":"advertised tool name","arguments":{...}}}. '
        "Arguments must follow that tool's schema."
    )
    for message in messages:
        if isinstance(message, ModelResponse):
            reasoning = "".join(p.content for p in message.parts if isinstance(p, ThinkingPart))
            outputs = [p for p in message.parts if isinstance(p, (ToolCallPart, TextPart))]
            if len(outputs) != 1:
                raise ValueError("Expected exactly one completed GLM assistant output")
            part = outputs[0]
            call = (
                {"tool": part.tool_name, "arguments": part.args_as_dict()}
                if isinstance(part, ToolCallPart)
                else {"text": part.content}
            )
            prompt += "<|assistant|><think>" + reasoning + "</think>" + json.dumps({"call": call})
        else:
            rendered = render_prompt([message], parameters)
            # Remove the common system header, preserving this request's parts.
            header = render_prompt([], parameters).removesuffix("<|assistant|></think>")
            # Instructions can come from messages, so use an explicit empty instruction
            # list in the caller parameters (SDK normally resolves these already).
            if not rendered.startswith(header):
                raise ValueError("Request instructions must be resolved before GLM rendering")
            prompt += rendered[len(header) :].removesuffix("<|assistant|></think>")
    return prompt + "<|assistant|><think>"


class GlmThinkingJsonModel(GlmJsonModel):
    transport = "bionic-glm-thinking-json-v1"

    def render(self, messages, parameters):
        # Resolve instruction fallback once, before rendering individual messages.
        from dataclasses import replace
        from pydantic_ai._instrumentation import get_instructions

        parameters = replace(
            parameters,
            instruction_parts=[InstructionPart(get_instructions(messages, parameters) or "")],
        )
        return render_thinking_prompt(messages, parameters)

    def extra_body(self, parameters):
        # A JSON-only grammar would suppress reasoning. Validate final JSON locally;
        # do not claim that this server enforces a grammar during generation.
        return {"repeat_penalty": self.config.repeat_penalty}

    def truncated_parts(self, text):
        # Display returned reasoning, even at the output cap. Never decode a call.
        return [ThinkingPart(text.partition("</think>")[0])]

    def decode_parts(self, text, parameters, call_id):
        reasoning, boundary, final = text.partition("</think>")
        if not boundary:
            raise UnexpectedModelBehavior(
                "GLM thinking response missing end boundary; no tool accepted"
            )
        return [ThinkingPart(reasoning), decode(final, parameters, call_id)]


def build_model(config, api_key):
    if (
        not config.name
        or not config.name.startswith("glm-")
        or not config.base_url
        or config.reasoning_history != "preserve"
        or config.reasoning_effort is not None
        or config.user_message_suffix is not None
    ):
        raise ValueError(
            "bionic-glm-thinking-json requires GLM, base_url, reasoning_history=preserve and no reasoning_effort/suffix"
        )
    if config.repeat_penalty is None or config.max_tokens is None:
        raise ValueError("Explicit repeat_penalty and max_tokens are required")
    return GlmThinkingJsonModel(config, api_key)
