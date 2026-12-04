"""Typed Gemini configuration with no client or credential side effects.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from config.v1 import BaseSettingsWrapper


class GeminiConfig(BaseSettingsWrapper):
    """Hold validated gemini settings loaded from the environment."""

    APP_ENVIRONMENT: str = "development"
    GEMINI_ENABLED: bool = False
    GOOGLE_CLOUD_PROJECT: str | None = None
    GOOGLE_CLOUD_LOCATION: str = "global"
    GOOGLE_APPLICATION_CREDENTIALS: Path | None = None
    GEMINI_MODEL: str = "gemini-3.6-flash"
    GEMINI_BUILD_MODEL: str | None = None
    GEMINI_REQUEST_TIMEOUT_SECONDS: float = Field(default=300, ge=1, le=1800)
    GEMINI_CHUNK_MAX_OUTPUT_TOKENS: int = Field(default=16384, ge=4096, le=32768)
    GEMINI_BUILD_MAX_OUTPUT_TOKENS: int = Field(default=65536, ge=4096, le=65536)
    GEMINI_REVIEW_MODEL: str | None = None
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(default=4096, gt=0)
    GEMINI_CHAT_MAX_OUTPUT_TOKENS: int = Field(default=8192, ge=1024, le=32768)
    GEMINI_THINKING_LEVEL: Literal["low", "medium", "high"] = "medium"
    GEMINI_REVIEW_THINKING_LEVEL: Literal["low", "medium", "high"] = "high"
    GEMINI_ROUTING_THINKING_LEVEL: Literal["low", "medium", "high"] = "low"
    GEMINI_CLARIFICATION_PROMPT_VERSION: str = "clarification-v5"
    GEMINI_CONTEXT_CHAT_PROMPT_VERSION: str = "context-chat-v7"
    GEMINI_UNDERSTANDING_PROMPT_VERSION: str = "understanding-v13"
    GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION: str = "context-package-v11"
    GEMINI_REQUIREMENTS_PROMPT_VERSION: str = "requirements-v14"
    GEMINI_TEST_CASES_PROMPT_VERSION: str = "test-cases-v13"
    GEMINI_DATA_SOURCES_PROMPT_VERSION: str = "data-sources-v7"
    GEMINI_DATA_MAPPING_PROMPT_VERSION: str = "data-mapping-v9"
    GEMINI_DATA_FLOW_PROMPT_VERSION: str = "data-flow-v9"
    GEMINI_DATA_MODEL_PROMPT_VERSION: str = "data-model-v8"
    GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION: str = "implementation-plan-v13"
    GEMINI_PROTOTYPE_PROMPT_VERSION: str = "prototype-v22"
    GEMINI_PROTOTYPE_MAX_OUTPUT_TOKENS: int = Field(default=32768, ge=1024, le=65536)
    GEMINI_HISTORY_MESSAGE_LIMIT: int = Field(default=40, gt=0)
    GEMINI_MAX_SOURCE_ARTIFACTS: int = Field(default=20, gt=0)
    GEMINI_MAX_SOURCE_CHARACTERS: int = Field(default=300_000, gt=0)
    GEMINI_MAX_PREPARED_SOURCE_BYTES: int = Field(default=150_000, gt=0)
    GEMINI_EVIDENCE_CHUNK_BYTES: int = Field(default=45_000, ge=4_096)
    GEMINI_EVIDENCE_SOURCE_BYTES: int = Field(default=12_000, ge=1_000)
    GEMINI_EVIDENCE_MAX_CONCURRENCY: int = Field(default=6, gt=0, le=32)
    GEMINI_MAX_GROUNDING_BYTES: int = Field(default=150_000, gt=0)
    GEMINI_OCR_MAX_PAGES: int = Field(default=200, gt=0)
    GEMINI_OCR_MAX_OUTPUT_BYTES: int = Field(default=5_000_000, gt=0)
    GEMINI_OCR_TIMEOUT_SECONDS: float = Field(default=300, gt=0, le=3_600)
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
