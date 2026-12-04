"""GitHub App settings with server-only credentials and explicit enablement.

Only GitHub.com is supported. Callback destinations are deployment configuration,
never supplied by a browser request, and production callbacks require HTTPS.
"""

from functools import cache
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from config.v1 import BaseSettingsWrapper


class GitHubConfig(BaseSettingsWrapper):
    """Configure one regional GitHub App without exposing credential values."""

    model_config = SettingsConfigDict(hide_input_in_errors=True, env_ignore_empty=True)
    APP_ENVIRONMENT: str = "development"
    GITHUB_ENABLED: bool = False
    GITHUB_PAT_ENABLED: bool = False
    GITHUB_AUTO_DELIVERY: bool = False
    GITHUB_REPLACE_DEVELOPMENT_BASES: dict[str, str] = Field(default_factory=dict)
    GITHUB_TOKEN_ENCRYPTION_KEY: SecretStr | None = None
    GITHUB_APP_ID: int | None = Field(default=None, gt=0)
    GITHUB_APP_SLUG: str | None = Field(default=None, pattern=r"^[a-z0-9-]+$")
    GITHUB_CLIENT_ID: str | None = None
    GITHUB_CLIENT_SECRET: SecretStr | None = None
    GITHUB_PRIVATE_KEY_PATH: Path | None = None
    GITHUB_WEBHOOK_SECRET: SecretStr | None = None
    GITHUB_CALLBACK_URL: str | None = None
    GITHUB_FRONTEND_RETURN_URL: str | None = None
    GITHUB_FLOW_TTL_SECONDS: int = Field(default=900, ge=60, le=1800)
    GITHUB_HTTP_TIMEOUT_SECONDS: float = Field(default=10, ge=1, le=60)
    GITHUB_MAX_REPOSITORY_PAGES: int = Field(default=100, ge=1, le=1000)
    GITHUB_WEBHOOK_MAX_BYTES: int = Field(default=1_048_576, ge=1024, le=5_242_880)
    GITHUB_API_VERSION: str = "2026-03-10"

    @model_validator(mode="after")
    def validate_enabled(self) -> Self:
        """Fail closed when enabled settings or redirect destinations are unsafe."""
        if self.GITHUB_PAT_ENABLED:
            if not self.GITHUB_TOKEN_ENCRYPTION_KEY:
                raise ValueError(
                    "PAT connections require a server token encryption key."
                )
            try:
                Fernet(self.GITHUB_TOKEN_ENCRYPTION_KEY.get_secret_value().encode())
            except (ValueError, TypeError) as error:
                raise ValueError("Invalid GitHub token encryption key.") from error
        if not self.GITHUB_ENABLED:
            return self
        required = (
            "GITHUB_APP_ID",
            "GITHUB_APP_SLUG",
            "GITHUB_CLIENT_ID",
            "GITHUB_CLIENT_SECRET",
            "GITHUB_PRIVATE_KEY_PATH",
            "GITHUB_WEBHOOK_SECRET",
            "GITHUB_CALLBACK_URL",
        )
        if any(not getattr(self, field) for field in required):
            raise ValueError("Enabled GitHub integration requires all App settings.")
        if not self.GITHUB_CLIENT_SECRET.get_secret_value().strip():
            raise ValueError("GitHub client secret must not be empty.")
        if len(self.GITHUB_WEBHOOK_SECRET.get_secret_value()) < 32:
            raise ValueError(
                "GitHub webhook secret must contain at least 32 characters."
            )
        for value in (self.GITHUB_CALLBACK_URL, self.GITHUB_FRONTEND_RETURN_URL):
            if value is None:
                continue
            parsed = urlsplit(value)
            loopback = self.APP_ENVIRONMENT == "development" and parsed.hostname in {
                "localhost",
                "127.0.0.1",
                "::1",
            }
            if (
                not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or (
                    parsed.scheme != "https"
                    and not (loopback and parsed.scheme == "http")
                )
            ):
                raise ValueError(
                    "GitHub redirect URLs require HTTPS or development loopback HTTP."
                )
        return self

    @property
    def cookie_secure(self) -> bool:
        """Allow insecure cookies only for the validated loopback HTTP callback."""
        return not (self.GITHUB_CALLBACK_URL or "").startswith("http://")


@cache
def get_github_config() -> GitHubConfig:
    """Load settings lazily so an unconfigured integration remains disabled."""
    return GitHubConfig()
