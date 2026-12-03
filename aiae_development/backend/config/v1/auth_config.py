"""Password login and browser session settings for AIAE."""

from functools import cache

from pydantic import Field

from config.v1.jwt_config import JWTConfig


class PasswordAuthConfig(JWTConfig):
    """Add browser cookie settings to the session token configuration."""

    APP_ENVIRONMENT: str = "development"
    AUTH_REFRESH_TTL_SECONDS: int = Field(default=604800, ge=3600, le=2592000)

    @property
    def cookie_secure(self) -> bool:
        """Require HTTPS for session cookies outside the development environment."""
        return self.APP_ENVIRONMENT != "development"


@cache
def get_password_auth_config() -> PasswordAuthConfig:
    """Load password authentication settings without exposing secret values."""
    return PasswordAuthConfig()
