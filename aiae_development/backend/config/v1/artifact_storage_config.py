"""Validated local artifact-storage settings."""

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
    ARTIFACT_STORAGE_PROVIDER: Literal["local"] = "local"
    LOCAL_ARTIFACT_STORAGE_ROOT: Path = DEFAULT_ARTIFACT_STORAGE_ROOT
    MAX_ARTIFACT_SIZE_BYTES: int = Field(
        default=DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
        gt=0,
    )
    ARTIFACT_STREAM_CHUNK_BYTES: int = Field(
        default=DEFAULT_ARTIFACT_STREAM_CHUNK_BYTES,
        gt=0,
    )


artifact_storage_config = ArtifactStorageConfig()
