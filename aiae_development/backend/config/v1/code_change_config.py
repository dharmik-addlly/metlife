"""Settings for the opt-in code-change workflow.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from pydantic import Field

from config.v1 import BaseSettingsWrapper
from model.api.v1.code_verification import CodeCheckProfile


class CodeChangeConfig(BaseSettingsWrapper):
    """Hold validated code change settings loaded from the environment."""

    APP_ENVIRONMENT: str = "development"
    AIAE_CODE_REPO_ROOT: str = ""
    AIAE_CODE_WORKTREE_ROOT: str = ""
    AIAE_CODE_REPOSITORIES: dict[str, list[str]] = Field(default_factory=dict)
    AIAE_CODE_DOCKER_CONTEXTS: list[str] = Field(default_factory=list, max_length=16)
    AIAE_CODE_MCP_TOOLS: dict[str, str] = Field(default_factory=dict)
    AIAE_CODE_ADAPTIVE_ROUNDS: int = Field(default=8, ge=2, le=16)
    AIAE_CODE_PILOT_ENABLED: bool = False
    AIAE_CODE_CHECKS_ENABLED: bool = False
    AIAE_CODE_CHECK_IMAGE: str = Field(
        default="", pattern=r"^(?:$|[A-Za-z0-9][A-Za-z0-9._:/@-]{0,299})$"
    )
    AIAE_CODE_CONTEXT_ROUNDS: int = Field(default=4, ge=2, le=8)
    AIAE_CODE_MAX_PATCH_ATTEMPTS: int = Field(default=8, ge=1, le=20)
    AIAE_CODE_CHECK_PROFILES: dict[str, CodeCheckProfile] = Field(default_factory=dict)
