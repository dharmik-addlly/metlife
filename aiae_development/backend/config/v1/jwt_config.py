"""Configure signing and verification for short-lived AIAE session tokens."""

from typing import Final

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from config.v1 import BaseSettingsWrapper
from utils.v1.errors import ConflictError

JWT_ALGORITHM: Final = "HS256"


class JWTConfig(BaseSettingsWrapper):
    """Load session token settings and protect the signing secret."""

    model_config = SettingsConfigDict(hide_input_in_errors=True, env_ignore_empty=True)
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
