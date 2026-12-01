"""Api config support for the AIAE backend.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from config.v1 import BaseSettingsWrapper


class APIConfig(BaseSettingsWrapper):
    """HTTP application settings loaded from the backend .env file."""

    PROJECT_NAME: str = "AIAE-Backend"
    API_VER_STR_V1: str = "/api/v1"
    BACKEND_CORS_ORIGINS: str | None = None

    @property
    def cors_origins(self) -> list[str]:
        """Normalize the optional allowlist for both HTTP and cookie checks."""
        return [
            origin
            for value in (self.BACKEND_CORS_ORIGINS or "").split(",")
            if (origin := value.strip())
        ]


api_config = APIConfig()
