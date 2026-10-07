from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseSettingsWrapper(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        case_sensitive=True,
        extra="ignore",
    )
