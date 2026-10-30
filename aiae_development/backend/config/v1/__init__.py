"""Init support for the AIAE backend.

This module marks the v1 package and exposes its supported public interface to
callers.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseSettingsWrapper(BaseSettings):
    """Define the data and behavior for base settings wrapper."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        case_sensitive=True,
        extra="ignore",
    )
