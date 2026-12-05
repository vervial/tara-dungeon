"""GLM reasoning followed by a locally validated plain command.

Uses the installed template's cleared or preserved thinking history as explicitly
configured. Raw reasoning remains in diagnostics and is never executed as a tool.
"""

from .bionic_glm_text import GlmTextCommandModel


class GlmThinkingTextModel(GlmTextCommandModel):
    transport = "bionic-glm-thinking-text-v3"
    thinking = True


def build_model(config, api_key):
    if (
        not config.name
        or not config.name.startswith("glm-")
        or not config.base_url
        or config.reasoning_history not in ("omit", "preserve")
        or config.reasoning_effort is not None
        or config.user_message_suffix is not None
        or config.repeat_penalty is None
    ):
        raise ValueError(
            "GLM thinking text requires GLM, endpoint, explicit penalty, and no effort/suffix override"
        )
    return GlmThinkingTextModel(config, api_key)
