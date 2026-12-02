"""Password login and browser session settings for AIAE."""

from functools import cache

from config.v1.jwt_config import JWTConfig


class PasswordAuthConfig(JWTConfig):
    """Add browser cookie settings to the session token configuration."""

    APP_ENVIRONMENT: str = "development"

    @property
    def cookie_secure(self) -> bool:
        """Require HTTPS for session cookies outside the development environment."""
        return self.APP_ENVIRONMENT != "development"


@cache
def get_password_auth_config() -> PasswordAuthConfig:
    """Load password authentication settings without exposing secret values."""
    return PasswordAuthConfig()
