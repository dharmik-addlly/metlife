"""Validated filesystem artifact-storage settings.

This module defines validated configuration loaded from environment variables and
fails early when settings are unsafe.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field

from config.v1 import BaseSettingsWrapper
from utils.v1.constant import (
    DEFAULT_ARTIFACT_STORAGE_ROOT,
    DEFAULT_ARTIFACT_STREAM_CHUNK_BYTES,
    DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
)


class ArtifactStorageConfig(BaseSettingsWrapper):
    """Hold validated artifact storage settings loaded from the environment."""

    ARTIFACT_STORAGE_PROVIDER: Literal["filesystem"] = "filesystem"
    ARTIFACT_STORAGE_ROOT: Path = DEFAULT_ARTIFACT_STORAGE_ROOT
    MAX_ARTIFACT_SIZE_BYTES: int = Field(
        default=DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
        gt=0,
    )
    ARTIFACT_STREAM_CHUNK_BYTES: int = Field(
        default=DEFAULT_ARTIFACT_STREAM_CHUNK_BYTES,
        gt=0,
    )
    EVIDENCE_CACHE_RETENTION_DAYS: int = Field(default=30, ge=1)


artifact_storage_config = ArtifactStorageConfig()
