"""Chunked local-filesystem artifact storage for development.

This module owns artifact storage contracts or implementations and keeps stored
bytes separate from database metadata.
"""

import asyncio
import hashlib
import os
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

from config.v1.artifact_storage_config import ArtifactStorageConfig
from core.v1.storage.artifact_storage import AsyncReadable, StoredArtifactObject
from utils.v1.errors import BadRequestError, NotFoundError


class LocalArtifactStorage:
    """Define the data and behavior for local artifact storage."""

    def __init__(self, config: ArtifactStorageConfig) -> None:
        """Initialize the local artifact storage with its required dependencies."""
        self._root = config.LOCAL_ARTIFACT_STORAGE_ROOT.resolve()
        self._max_size_bytes = config.MAX_ARTIFACT_SIZE_BYTES
        self._chunk_bytes = config.ARTIFACT_STREAM_CHUNK_BYTES

    async def save(
        self,
        *,
        object_key: str,
        content: AsyncReadable,
        content_type: str,
    ) -> StoredArtifactObject:
        """Store local artifact storage and return its immutable identity."""
        target = self._resolve_object_path(object_key)
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.uploading-{uuid4().hex}")
        checksum = hashlib.sha256()
        size_bytes = 0
        output = None
        try:
            output = await asyncio.to_thread(temporary.open, "xb")
            while chunk := await content.read(self._chunk_bytes):
                size_bytes += len(chunk)
                if size_bytes > self._max_size_bytes:
                    raise BadRequestError(
                        f"File size exceeds the {self._max_size_bytes} bytes limit."
                    )
                checksum.update(chunk)
                await asyncio.to_thread(output.write, chunk)

            if size_bytes == 0:
                raise BadRequestError("The uploaded file is empty.")

            await asyncio.to_thread(output.flush)
            await asyncio.to_thread(os.fsync, output.fileno())
            await asyncio.to_thread(output.close)
            output = None
            await asyncio.to_thread(os.replace, temporary, target)
            return StoredArtifactObject(
                object_key=object_key,
                blob_version_id=str(uuid4()),
                checksum_sha256=checksum.hexdigest(),
                content_type=content_type,
                size_bytes=size_bytes,
            )
        except BaseException:
            if output is not None:
                await asyncio.to_thread(output.close)
            await asyncio.to_thread(temporary.unlink, missing_ok=True)
            raise

    def stream(self, object_key: str) -> AsyncIterator[bytes]:
        """Stream local artifact storage without loading the full object into memory."""
        target = self._resolve_object_path(object_key)
        try:
            source = target.open("rb")
        except FileNotFoundError as error:
            raise NotFoundError("The stored artifact was not found.") from error
        except IsADirectoryError as error:
            raise NotFoundError("The stored artifact was not found.") from error

        async def iterate_file() -> AsyncIterator[bytes]:
            """Yield file as an asynchronous stream."""
            try:
                while chunk := await asyncio.to_thread(
                    source.read,
                    self._chunk_bytes,
                ):
                    yield chunk
            finally:
                await asyncio.to_thread(source.close)

        return iterate_file()

    async def delete(self, object_key: str) -> None:
        """Delete local artifact storage from its configured store."""
        target = self._resolve_object_path(object_key)
        await asyncio.to_thread(target.unlink, missing_ok=True)

    def _resolve_object_path(self, object_key: str) -> Path:
        """Resolve object path to the exact value required by the caller."""
        if not object_key.strip():
            raise BadRequestError("A valid storage object key is required.")
        target = (self._root / object_key).resolve()
        try:
            target.relative_to(self._root)
        except ValueError as error:
            raise BadRequestError(
                "The storage object key must remain inside the storage root."
            ) from error
        if target == self._root:
            raise BadRequestError("A valid storage object key is required.")
        return target
