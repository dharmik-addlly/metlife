"""Settings for the opt-in local code-change pilot."""

from config.v1 import BaseSettingsWrapper


class CodeChangeConfig(BaseSettingsWrapper):
    APP_ENVIRONMENT: str = "development"
    AIAE_CODE_REPO_ROOT: str = ""
    AIAE_CODE_WORKTREE_ROOT: str = ""
    AIAE_CODE_REPOSITORIES: dict[str, list[str]] = {}
    AIAE_CODE_PILOT_ENABLED: bool = False
    AIAE_CODE_LOCAL_CHECKS_ENABLED: bool = False
