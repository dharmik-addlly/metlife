"""Settings for the opt-in local code-change pilot.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from config.v1 import BaseSettingsWrapper


class CodeChangeConfig(BaseSettingsWrapper):
    """Hold validated code change settings loaded from the environment."""

    APP_ENVIRONMENT: str = "development"
    AIAE_CODE_REPO_ROOT: str = ""
    AIAE_CODE_WORKTREE_ROOT: str = ""
    AIAE_CODE_REPOSITORIES: dict[str, list[str]] = {}
    AIAE_CODE_PILOT_ENABLED: bool = False
    AIAE_CODE_LOCAL_CHECKS_ENABLED: bool = False
