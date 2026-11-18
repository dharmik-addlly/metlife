"""Password login and short-lived JWT settings for the AIAE browser app.

Credentials are deployment secrets. No default signing key or user password is
created, and browser sessions never depend on the development identity shortcut.
"""

from functools import cache

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from config.v1 import BaseSettingsWrapper
from utils.v1.errors import ConflictError


class PasswordAuthConfig(BaseSettingsWrapper):
    """Keep session limits and the server-only signing key outside application code."""

    model_config = SettingsConfigDict(hide_input_in_errors=True, env_ignore_empty=True)
    APP_ENVIRONMENT: str = "development"
    AUTH_JWT_SECRET: SecretStr | None = None
    AUTH_JWT_TTL_SECONDS: int = Field(default=900, ge=60, le=3600)
    AUTH_JWT_ISSUER: str = "aiae"
    AUTH_JWT_AUDIENCE: str = "aiae-browser"

    @property
    def signing_key(self) -> str:
        """Reject missing or weak keys without exposing credential configuration."""
        value = self.AUTH_JWT_SECRET.get_secret_value() if self.AUTH_JWT_SECRET else ""
        if len(value.encode()) < 32:
            raise ConflictError(
                "Configure AUTH_JWT_SECRET with at least 32 random bytes."
            )
        return value

    @property
    def cookie_secure(self) -> bool:
        """Require HTTPS for session cookies outside the development environment."""
        return self.APP_ENVIRONMENT != "development"


@cache
def get_password_auth_config() -> PasswordAuthConfig:
    """Load password authentication settings without exposing secret values."""
    return PasswordAuthConfig()
