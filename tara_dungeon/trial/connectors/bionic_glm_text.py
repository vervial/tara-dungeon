"""GLM plain commands with an explicit non-thinking prefix and one output line.

Bionic's chat route ignored reasoning controls for the installed GLM artifact.
This explicit alternative follows its installed no-tools Jinja template, without
any server JSON grammar. Historical generic chat and JSON backends remain intact.
"""

import hashlib

from openai import NOT_GIVEN
from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse, ThinkingPart, ToolCallPart
from pydantic_ai.usage import RequestUsage

from .bionic_glm_json import GlmJsonModel
from .bionic_glm_json_v3 import quote_controls
from .openai_text_commands import CHAT_LAYOUT, chat_messages
from ..text_interface import ERROR_TOOL, GUIDANCE, LINE_GUIDANCE, decode_command, decode_line

THINKING_GUIDANCE = (
    "Reason about the task using the public observations and CURRENT COMMAND CATALOG. "
    "When ready, close the thinking section and put exactly one command in the final answer. "
    "Wait for its result before choosing another command."
)
# The plain-command constraint applies to the final answer, not to reasoning.
THINKING_COMMAND_GUIDANCE = GUIDANCE.replace(
    "Return exactly ONE command in plain text, without JSON wrappers, code fences, or explanation.",
    "After reasoning, the final answer must contain exactly ONE command in plain text, "
    "without JSON wrappers, code fences, or explanation outside the thinking section.",
)


def render_chat(chat, *, thinking=False):
    """Installed GLM-4.7-Flash text-only template with explicit reasoning policy."""
    prompt = "[gMASK]<sop>"
    for message in chat:
        role = message["role"]
        if role not in {"system", "user", "assistant"}:
            raise ValueError("GLM plain text supports system/user/assistant messages only")
        content = message["content"]
        if not isinstance(content, str):
            raise ValueError("GLM plain text requires string messages")
        prompt += "<|" + role + "|>"
        if role == "assistant":
            reasoning = message.get("reasoning_content", "")
            prompt += ("<think>" + quote_controls(reasoning)) if reasoning else ""
            prompt += "</think>"
            content = content.strip()
        prompt += quote_controls(content)
    return prompt + ("<|assistant|><think>" if thinking else "<|assistant|></think>")


class GlmTextCommandModel(GlmJsonModel):
    transport = "bionic-glm-text-lines-v2"
    thinking = False
    guidance = LINE_GUIDANCE
    stop_sequences = ["\n"]
    decode = staticmethod(decode_line)

    async def request(self, messages, model_settings, model_request_parameters):
        settings, parameters = self.prepare_request(model_settings, model_request_parameters)
        settings = settings or {}
        if ERROR_TOOL not in {t.name for t in parameters.function_tools}:
            raise ValueError("GLM plain commands require files-v13")
        if parameters.native_tools or parameters.output_tools:
            raise ValueError("GLM plain commands do not support native/output tools")
        chat = chat_messages(
            messages,
            parameters,
            preserve_reasoning=self.config.reasoning_history == "preserve",
            guidance=THINKING_COMMAND_GUIDANCE if self.thinking else self.guidance,
        )
        if self.thinking:
            chat[0]["content"] += "\n\n" + THINKING_GUIDANCE
        # Keep the turn-taking instruction next to the latest result. A distant
        # system instruction alone made this server/model emit entire sequences.
        if chat[-1]["role"] != "user":
            # The SDK may append a system notification when dynamic tools change.
            chat.append(
                {"role": "user", "content": "Choose the next command using the latest result."}
            )
        chat[-1]["content"] += (
            "\nWhen your reasoning is complete, return one command in the final answer, then wait for its result."
            if self.thinking
            else "\nWhat is your next command? Return exactly one command now, then wait for its result."
        )
        prompt = render_chat(chat, thinking=self.thinking)
        raw = await self._provider.client.with_options(max_retries=0).completions.create(
            model=self.model_name,
            prompt=prompt,
            stream=False,
            stop=NOT_GIVEN if self.thinking else self.stop_sequences,
            temperature=settings.get("temperature", 0.7),
            top_p=settings.get("top_p", 1.0),
            max_tokens=settings.get("max_tokens", NOT_GIVEN if self.thinking else 1024),
            seed=settings.get("seed"),
            extra_body={"repeat_penalty": self.config.repeat_penalty},
            timeout=settings.get("timeout", NOT_GIVEN),
        )
        if len(raw.choices) != 1:
            raise UnexpectedModelBehavior("Expected one plain GLM completion")
        choice = raw.choices[0]
        reasoning, boundary, command = (
            choice.text.partition("</think>") if self.thinking else ("", "", choice.text)
        )
        response = ModelResponse(
            parts=[],
            model_name=self.model_name,
            provider_name=self.system,
            provider_response_id=raw.id,
            finish_reason=choice.finish_reason,
            usage=RequestUsage(
                input_tokens=raw.usage.prompt_tokens if raw.usage else 0,
                output_tokens=raw.usage.completion_tokens if raw.usage else 0,
            ),
            provider_details={
                "transport": self.transport,
                "chat_layout": CHAT_LAYOUT,
                "raw_command": command,
                "raw_response": raw.model_dump(mode="json"),
                "wire_prompt": prompt,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "stop_sequences": [] if self.thinking else self.stop_sequences,
                "thinking": self.thinking,
            },
        )
        if self.thinking:
            response.parts = [ThinkingPart(reasoning)]
        if choice.finish_reason == "length":
            return response
        if choice.finish_reason != "stop":
            raise UnexpectedModelBehavior("GLM completion did not stop normally")
        call = (
            ToolCallPart(
                ERROR_TOOL,
                {"message": "Missing end of thinking section; no command executed."},
                f"{raw.id}-0",
            )
            if self.thinking and not boundary
            else decode_command(command.lstrip("\r\n"), parameters, f"{raw.id}-0")
            if self.thinking
            else self.decode(command, parameters, f"{raw.id}-0")
        )
        response.parts = [*response.parts, call]
        response.finish_reason = "tool_call"
        assert response.provider_details is not None
        response.provider_details["command_status"] = (
            "invalid_format_or_arguments" if call.tool_name == ERROR_TOOL else "parsed"
        )
        return response


def validate_config(config):
    if not config.name or not config.name.startswith("glm-") or not config.base_url:
        raise ValueError("bionic-glm-text requires an explicit GLM model and endpoint")
    if (
        config.reasoning_history != "omit"
        or config.reasoning_effort not in (None, "none")
        or config.user_message_suffix is not None
    ):
        raise ValueError("bionic-glm-text requires non-thinking mode and no user suffix")
    if config.repeat_penalty is None or config.max_tokens is None:
        raise ValueError("bionic-glm-text requires explicit penalty and max_tokens")


def build_model(config, api_key):
    validate_config(config)
    return GlmTextCommandModel(config, api_key)
