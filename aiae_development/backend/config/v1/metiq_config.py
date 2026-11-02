"""Typed Gemini configuration with no client or credential side effects.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from typing import Literal

from pydantic import Field, model_validator

from config.v1 import BaseSettingsWrapper


class GeminiConfig(BaseSettingsWrapper):
    """Hold validated gemini settings loaded from the environment."""

    APP_ENVIRONMENT: str = "development"
    GEMINI_ENABLED: bool = False
    GOOGLE_CLOUD_PROJECT: str | None = None
    GOOGLE_CLOUD_LOCATION: str = "global"
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(default=4096, gt=0)
    GEMINI_THINKING_LEVEL: Literal["low"] = "low"
    GEMINI_CLARIFICATION_PROMPT_VERSION: str = "clarification-v2"
    GEMINI_CONTEXT_CHAT_PROMPT_VERSION: str = "context-chat-v1"
    GEMINI_UNDERSTANDING_PROMPT_VERSION: str = "understanding-v6"
    GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION: str = "context-package-v5"
    GEMINI_REQUIREMENTS_PROMPT_VERSION: str = "requirements-v7"
    GEMINI_TEST_CASES_PROMPT_VERSION: str = "test-cases-v4"
    GEMINI_HISTORY_MESSAGE_LIMIT: int = Field(default=40, gt=0)
    GEMINI_MAX_SOURCE_ARTIFACTS: int = Field(default=20, gt=0)
    GEMINI_MAX_SOURCE_CHARACTERS: int = Field(default=300_000, gt=0)
    GEMINI_MAX_PREPARED_SOURCE_BYTES: int = Field(default=150_000, gt=0)
    GEMINI_EVIDENCE_CHUNK_BYTES: int = Field(default=45_000, ge=4_096)
    GEMINI_EVIDENCE_SOURCE_BYTES: int = Field(default=12_000, ge=1_000)
    GEMINI_EVIDENCE_MAX_CONCURRENCY: int = Field(default=6, gt=0, le=32)
    GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT: bool = False

    @model_validator(mode="after")
    def validate_unscanned_source_boundary(self) -> GeminiConfig:
        """Validate unscanned source boundary."""
        if (
            self.GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT
            and self.APP_ENVIRONMENT != "development"
        ):
            raise ValueError(
                "Unscanned Gemini sources are allowed only in development."
            )
        return self


gemini_config = GeminiConfig()
