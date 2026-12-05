"""Explicit GLM non-thinking template with single command record boundaries."""

from .bionic_glm_text import GlmTextCommandModel, validate_config
from ..text_interface import RECORD_GUIDANCE, RECORD_STOPS, decode_record


class GlmTextRecordModel(GlmTextCommandModel):
    transport = "bionic-glm-text-records-v1"
    guidance = RECORD_GUIDANCE
    stop_sequences = RECORD_STOPS
    decode = staticmethod(decode_record)


def build_model(config, api_key):
    validate_config(config)
    return GlmTextRecordModel(config, api_key)
