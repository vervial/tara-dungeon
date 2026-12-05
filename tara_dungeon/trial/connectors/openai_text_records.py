"""Single command records with verbatim multiline text bodies."""

from .openai_text_commands import TextCommandModel
from ..text_interface import RECORD_GUIDANCE, RECORD_STOPS, decode_record


class TextRecordModel(TextCommandModel):
    transport = "openai-text-records-v1"
    stop_sequences = RECORD_STOPS
    guidance = RECORD_GUIDANCE
    decode = staticmethod(decode_record)


def build_model(config, api_key):
    if not config.base_url or not config.name:
        raise ValueError("Plain records require an explicit model and Chat Completions endpoint")
    if config.user_message_suffix is not None or config.reasoning_history != "omit":
        raise ValueError("Plain records require reasoning_history=omit and no control suffix")
    return TextRecordModel(config, api_key)
