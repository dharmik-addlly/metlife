"""Artifact-storage dependency factory.

This module owns artifact storage contracts or implementations and keeps stored
bytes separate from database metadata.
"""

from functools import lru_cache

from config.v1.artifact_storage_config import artifact_storage_config
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.local_artifact_storage import LocalArtifactStorage


@lru_cache(maxsize=1)
def get_artifact_storage() -> ArtifactStorage:
    """Return artifact storage."""
    if artifact_storage_config.ARTIFACT_STORAGE_PROVIDER == "filesystem":
        return LocalArtifactStorage(artifact_storage_config)
    raise ValueError(
        "Unsupported artifact storage provider: "
        f"{artifact_storage_config.ARTIFACT_STORAGE_PROVIDER}"
    )
