"""Storage contracts for governed artifact bytes."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


class AsyncReadable(Protocol):
    async def read(self, size: int) -> bytes: ...


@dataclass(frozen=True, slots=True)
class StoredArtifactObject:
    object_key: str
    blob_version_id: str
    checksum_sha256: str
    content_type: str
    size_bytes: int


class ArtifactStorage(Protocol):
    async def save(
        self,
        *,
        object_key: str,
        content: AsyncReadable,
        content_type: str,
    ) -> StoredArtifactObject: ...

    def stream(self, object_key: str) -> AsyncIterator[bytes]: ...

    async def delete(self, object_key: str) -> None: ...
