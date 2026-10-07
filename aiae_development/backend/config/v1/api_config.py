from config.v1 import BaseSettingsWrapper


class APIConfig(BaseSettingsWrapper):
    """HTTP application settings loaded from the backend .env file."""

    PROJECT_NAME: str = "AIAE-Backend"
    API_VER_STR_V1: str = "/api/v1"
    BACKEND_CORS_ORIGINS: str | None = None


api_config = APIConfig()
