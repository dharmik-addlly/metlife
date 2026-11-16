"""Fixed workspace and identity settings for the foundation API.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from pydantic import EmailStr, model_validator

from config.v1 import BaseSettingsWrapper
from utils.v1.constant import (
    DEFAULT_ENVIRONMENT,
    DEFAULT_REGION_CODE,
    DEFAULT_WORKSPACE_KEY,
)
from utils.v1.enum import AuthMode, WorkspaceStatus


class FoundationConfig(BaseSettingsWrapper):
    """Hold validated foundation settings loaded from the environment."""

    AUTH_MODE: AuthMode = AuthMode.DEVELOPMENT
    APP_ENVIRONMENT: str = DEFAULT_ENVIRONMENT
    AIAE_WORKSPACE_KEY: str = DEFAULT_WORKSPACE_KEY
    AIAE_REGION_CODE: str = DEFAULT_REGION_CODE
    AIAE_WORKSPACE_ENVIRONMENT: str = DEFAULT_ENVIRONMENT
    AIAE_WORKSPACE_STATUS: WorkspaceStatus = WorkspaceStatus.ACTIVE
    DEV_IDENTITY_TENANT_ID: str = "local-development"
    DEV_IDENTITY_OBJECT_ID: str = "local-admin"
    DEV_IDENTITY_EMAIL: EmailStr = "aiae-admin@dev.metlife.com"

    @model_validator(mode="after")
    def validate_development_identity_boundary(self) -> FoundationConfig:
        """Validate development identity boundary."""
        if (
            self.AUTH_MODE is AuthMode.DEVELOPMENT
            and self.APP_ENVIRONMENT != DEFAULT_ENVIRONMENT
        ):
            raise ValueError(
                "Development identity is allowed only in the development "
                "application environment."
            )
        return self


foundation_config = FoundationConfig()
