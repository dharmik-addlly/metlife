"""Configuration for deterministic document safety guardrails."""

from pydantic import Field

from config.v1 import BaseSettingsWrapper
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES


class GuardrailConfig(BaseSettingsWrapper):
    MAX_ARCHIVE_MEMBERS: int = Field(default=10_000, gt=0)
    MAX_ARCHIVE_EXPANDED_BYTES: int = Field(
        default=DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
        gt=0,
    )
    MAX_ARCHIVE_COMPRESSION_RATIO: int = Field(default=100, gt=0)


guardrail_config = GuardrailConfig()
