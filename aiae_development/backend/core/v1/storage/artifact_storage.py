"""Storage contracts for governed artifact bytes.

This module owns artifact storage contracts or implementations and keeps stored
bytes separate from database metadata.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


class AsyncReadable(Protocol):
    """Define the data and behavior for async readable."""

    async def read(self, size: int) -> bytes:
        """Read and return async readable."""
        ...


@dataclass(frozen=True, slots=True)
class StoredArtifactObject:
    """Define the data and behavior for stored artifact object."""

    container_name: str
    object_key: str
    blob_version_id: str
    checksum_sha256: str
    content_type: str
    size_bytes: int


class ArtifactStorage(Protocol):
    """Define the data and behavior for artifact storage."""

    async def save(
        self,
        *,
        object_key: str,
        content: AsyncReadable,
        content_type: str,
    ) -> StoredArtifactObject:
        """Store artifact storage and return its immutable identity."""
        ...

    def stream(self, object_key: str) -> AsyncIterator[bytes]:
        """Stream artifact storage without loading the full object into memory."""
        ...

    async def delete(self, object_key: str) -> None:
        """Delete artifact storage from its configured store."""
        ...
