"""Configuration for durable asynchronous agent workflow workers.

The lease controls crash recovery rather than workflow duration; workers renew ownership
independently of active execution and token limits.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field, PositiveFloat, SecretStr

from config.v1 import BaseSettingsWrapper


class AgentRunConfig(BaseSettingsWrapper):
    """Hold polling and renewable lease settings for agent workers."""

    AIAE_AGENT_PROVIDER: Literal["gemini", "anthropic", "openai"] = "gemini"
    AIAE_AGENT_MODEL: str | None = Field(default=None, pattern=r"^\S+$")
    AIAE_FALLBACK_PROVIDER: Literal["gemini", "anthropic", "openai"] | None = None
    AIAE_FALLBACK_MODEL: str | None = Field(default=None, pattern=r"^\S+$")
    AIAE_FALLBACK_NODES: frozenset[str] = frozenset()
    AIAE_OPENAI_API_KEY: SecretStr | None = None
    AIAE_ANTHROPIC_API_KEY: SecretStr | None = None
    AIAE_MODEL_CONNECT_SECONDS: float = Field(default=10, gt=0, le=300)
    AIAE_MODEL_FIRST_RESPONSE_SECONDS: float = Field(default=120, gt=0, le=1800)
    AIAE_MODEL_IDLE_SECONDS: float = Field(default=90, gt=0, le=1800)
    AIAE_MODEL_TIMEOUT_SECONDS: float | None = Field(default=None, gt=0, le=1800)
    AIAE_MODEL_STAGE_SECONDS: dict[str, PositiveFloat] = Field(default_factory=dict)
    AIAE_BENCHMARK_STAGE_SECONDS: dict[UUID, PositiveFloat] = Field(
        default_factory=dict
    )
    AIAE_AGENT_ENGINE: Literal["native", "legacy"] = "native"
    AIAE_AGENT_NATIVE_ONLY: bool = False
    AIAE_BUILD_CHECK_SLOTS: int = Field(default=4, ge=1, le=32)
    AIAE_SMALL_BUDGET_VERSION_IDS: frozenset[UUID] = frozenset()
    AIAE_BUDGET_EXTENSION_VERSION_IDS: frozenset[UUID] = frozenset()
    AIAE_AGENT_MAX_STEPS: int = Field(default=64, ge=1, le=1000)
    AIAE_AGENT_TIMEOUT_SECONDS: float = Field(default=86400, gt=0)
    AIAE_AGENT_TOKEN_LIMIT: int | None = Field(default=None, gt=0)
    AIAE_BUILD_TASK_MODEL_CALLS: int | None = Field(default=None, gt=0)
    AIAE_BUILD_TASK_MODEL_SECONDS: float | None = Field(default=None, gt=0)
    AIAE_AGENT_WORKFLOW_LANES: int = Field(default=2, ge=1, le=4)
    AIAE_PREPARE_SYNTHETIC_DATA: bool = True
    AIAE_PREPARE_PLANNING_OUTCOMES: bool = True
    AIAE_PREPARE_BUILD_CONTRACT: bool = True
    AIAE_AGENT_RUN_POLL_SECONDS: float = Field(default=1.0, gt=0)
    AIAE_AGENT_RUN_LEASE_SECONDS: int = Field(default=120, ge=30)


agent_run_config = AgentRunConfig()
