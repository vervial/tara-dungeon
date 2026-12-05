"""One plain command per response, bounded by a provider newline stop sequence."""

from .openai_text_commands import TextCommandModel
from ..text_interface import LINE_GUIDANCE, decode_line


class TextLineModel(TextCommandModel):
    transport = "openai-text-lines-v1"
    stop_sequences = ["\n"]
    guidance = LINE_GUIDANCE
    decode = staticmethod(decode_line)


def build_model(config, api_key):
    if not config.base_url or not config.name:
        raise ValueError("Plain lines require an explicit model and Chat Completions endpoint")
    if config.user_message_suffix is not None or config.reasoning_history != "omit":
        raise ValueError("Plain lines require reasoning_history=omit and no control suffix")
    return TextLineModel(config, api_key)
