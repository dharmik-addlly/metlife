"""Typed Gemini configuration with no client or credential side effects.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from config.v1 import BaseSettingsWrapper


class TokenRates(BaseModel):
    """Configured USD per million measured tokens for one deployed model."""

    input: float = Field(ge=0, allow_inf_nan=False)
    cached_input: float = Field(ge=0, allow_inf_nan=False)
    output: float = Field(ge=0, allow_inf_nan=False)


class GeminiConfig(BaseSettingsWrapper):
    """Hold validated gemini settings loaded from the environment."""

    APP_ENVIRONMENT: str = "development"
    GEMINI_ENABLED: bool = False
    AIAE_TOKEN_RATES_USD_PER_MILLION: dict[str, TokenRates] = Field(
        default_factory=dict
    )
    GOOGLE_CLOUD_PROJECT: str | None = None
    GOOGLE_CLOUD_LOCATION: str = "global"
    GOOGLE_APPLICATION_CREDENTIALS: Path | None = None
    GEMINI_MODEL: str = "gemini-3.6-flash"
    GEMINI_BUILD_MODEL: str | None = None
    GEMINI_BUILD_ROUTINE_MODEL: str | None = Field(default=None, pattern=r"^\S+$")
    GEMINI_BUILD_THINKING_LEVEL: Literal["low", "adaptive", "inherit"] = "inherit"
    GEMINI_ROUTINE_THINKING_LEVEL: Literal["low", "inherit"] = "inherit"
    GEMINI_ROUTINE_MODEL: str | None = Field(default=None, pattern=r"^\S+$")
    GEMINI_REQUEST_TIMEOUT_SECONDS: float = Field(default=300, ge=1, le=1800)
    GEMINI_REVIEW_MODEL: str | None = None
    GEMINI_REVIEW_REFERENCE_LIMIT: int = Field(default=256, ge=0)
    GEMINI_STORY_REFERENCE_LIMIT: int = Field(default=256, ge=0)
    # Enable the paired-trial route after evaluating the project cohort.
    GEMINI_CONSOLIDATE_PROVEN_REVIEWS: bool = False
    GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW: bool = False
    GEMINI_FLOW_MERGE_GLOBAL_REVIEWS: bool = False
    GEMINI_SCOPED_RETRIEVAL: frozenset[str] = frozenset()
    # Enable dependency-equivalent reuse only for an evaluated version and family.
    GEMINI_DEPENDENCY_REUSE: dict[UUID, frozenset[str]] = Field(default_factory=dict)
    # Restrict the named version and prompt families to exact checkpoints.
    GEMINI_EXACT_REUSE_ONLY: dict[UUID, frozenset[str]] = Field(default_factory=dict)
    GEMINI_SECTION_CORPUS_INDEX: bool = False
    GEMINI_LOCAL_OCR: bool = False
    GEMINI_LOCAL_OCR_HELPER: Path | None = None
    GEMINI_THINKING_LEVEL: Literal["low", "medium", "high"] = "medium"
    GEMINI_DESIGN_THINKING_LEVEL: Literal["medium", "high"] = Field(
        default_factory=lambda settings: (
            "high" if settings["GEMINI_THINKING_LEVEL"] == "high" else "medium"
        )
    )
    GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL: Literal["medium", "high"] = "high"
    GEMINI_COMPLEX_THINKING_LEVEL: Literal["medium", "high"] = "high"
    GEMINI_REVIEW_THINKING_LEVEL: Literal["low", "medium", "high"] = "medium"
    GEMINI_ROUTING_THINKING_LEVEL: Literal["low", "medium", "high"] = "medium"
    GEMINI_CLARIFICATION_THINKING_LEVEL: Literal["low", "medium", "high"] = "medium"
    GEMINI_CLARIFICATION_PROMPT_VERSION: str = "clarification-v22"
    GEMINI_CONTEXT_CHAT_PROMPT_VERSION: str = "context-chat-v18"
    GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION: str = "context-package-v31"
    GEMINI_REQUIREMENTS_PROMPT_VERSION: str = "requirements-v31"
    GEMINI_TEST_CASES_PROMPT_VERSION: str = "test-cases-v29"
    GEMINI_DATA_SOURCES_PROMPT_VERSION: str = "data-sources-v14"
    GEMINI_DATA_MAPPING_PROMPT_VERSION: str = "data-mapping-v23"
    AIAE_MAPPING_SCOPED_REPAIR_ENABLED: bool = Field(
        default_factory=lambda settings: settings["APP_ENVIRONMENT"] == "development"
    )
    GEMINI_DATA_FLOW_PROMPT_VERSION: str = "data-flow-v41"
    GEMINI_DATA_MODEL_PROMPT_VERSION: str = "data-model-v23"
    GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION: str = "implementation-plan-v23"
    GEMINI_PROTOTYPE_PROMPT_VERSION: str = "prototype-v57"
    GEMINI_PROTOTYPE_THINKING_LEVEL: Literal["low", "adaptive", "inherit"] = "inherit"
    GEMINI_HISTORY_MESSAGE_LIMIT: int = Field(default=40, gt=0)
    GEMINI_MAX_SOURCE_ARTIFACTS: int = Field(default=20, gt=0)
    GEMINI_MAX_SOURCE_CHARACTERS: int = Field(default=300_000, gt=0)
    GEMINI_MAX_PREPARED_SOURCE_BYTES: int = Field(default=150_000, gt=0)
    GEMINI_FLOW_SPLIT_SCENARIOS: int = Field(default=32, ge=1)
    GEMINI_FLOW_AUTO_RECHECK_PASSES: int = Field(default=2, ge=0, le=5)
    GEMINI_MAPPING_COMPACT_THINKING_LEVEL: Literal["low", "inherit"] = "inherit"
    GEMINI_CONTEXT_COMPACT_THINKING_LEVEL: Literal["low", "adaptive", "inherit"] = (
        "adaptive"
    )
    GEMINI_EVIDENCE_CHUNK_BYTES: int = Field(default=45_000, ge=4_096)
    GEMINI_EVIDENCE_SOURCE_BYTES: int = Field(default=12_000, ge=1_000)
    GEMINI_EVIDENCE_MAX_CONCURRENCY: int = Field(default=8, gt=0, le=32)
    GEMINI_MAX_GROUNDING_BYTES: int = Field(default=150_000, gt=0)
    GEMINI_OCR_MAX_PAGES: int = Field(default=200, gt=0)
    GEMINI_OCR_MAX_OUTPUT_BYTES: int = Field(default=5_000_000, gt=0)
    GEMINI_OCR_TIMEOUT_SECONDS: float = Field(default=300, gt=0, le=3_600)
    GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT: bool = False

    def scoped_retrieval(self, system_id: UUID, version: int, stage: str) -> bool:
        """Require an explicit enrollment for this project, version and stage."""
        return f"{system_id}:{version}:{stage}" in self.GEMINI_SCOPED_RETRIEVAL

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
