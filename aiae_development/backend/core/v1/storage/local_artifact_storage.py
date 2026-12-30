"""Chunked local-filesystem artifact storage for development.

This module owns artifact storage contracts or implementations and keeps stored
bytes separate from database metadata.
"""

import asyncio
import fcntl
import hashlib
import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from contextlib import ExitStack, asynccontextmanager, suppress
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from config.v1.artifact_storage_config import ArtifactStorageConfig
from core.v1.storage.artifact_storage import AsyncReadable, StoredArtifactObject
from utils.v1.async_cleanup import finish_before_cancel
from utils.v1.errors import BadRequestError, NotFoundError

logger = logging.getLogger(__name__)


async def _acquire(fd: int, mode: int) -> None:
    """Wait for another process without blocking the event loop."""
    while True:
        try:
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            await asyncio.sleep(0.05)


async def _write_io[T](operation: Callable[..., T], *args: object) -> T:
    """Drain a disk operation before cancellation closes or unlinks its file."""
    return await finish_before_cancel(asyncio.to_thread(operation, *args))


class LocalArtifactStorage:
    """Define the data and behavior for local artifact storage."""

    def __init__(self, config: ArtifactStorageConfig) -> None:
        """Initialize the local artifact storage with its required dependencies."""
        self._root = config.ARTIFACT_STORAGE_ROOT.resolve()
        self._max_size_bytes = config.MAX_ARTIFACT_SIZE_BYTES
        self._chunk_bytes = config.ARTIFACT_STREAM_CHUNK_BYTES
        self._evidence_retention_seconds = (
            config.EVIDENCE_CACHE_RETENTION_DAYS * 24 * 60 * 60
        )
        self._last_evidence_cleanup = 0.0

    @asynccontextmanager
    async def lock_source(self, object_key: str) -> AsyncIterator[None]:
        """Serialize cold extraction across local workers on the immutable source."""
        path = self._resolve_object_path(object_key)
        try:
            source = path.open("rb")
        except (FileNotFoundError, IsADirectoryError) as exc:
            raise NotFoundError("The stored artifact was not found.") from exc
        with source:
            await _acquire(source.fileno(), fcntl.LOCK_EX)
            yield

    async def save(
        self,
        *,
        object_key: str,
        content: AsyncReadable,
        content_type: str,
    ) -> StoredArtifactObject:
        """Publish complete bytes while excluding concurrent evidence collection."""
        target = self._resolve_object_path(object_key)
        async with self._write_scope(target):
            return await self._save(target, object_key, content, content_type)

    @asynccontextmanager
    async def _write_scope(self, target: Path) -> AsyncIterator[None]:
        """Share the cache root with writers while a cleanup requires it exclusively."""
        root = self._root / "evidence"
        if not target.is_relative_to(root):
            yield
            return
        await asyncio.to_thread(root.mkdir, parents=True, exist_ok=True)
        await self._cleanup_evidence_cache_if_due()
        fd = os.open(root, os.O_RDONLY)
        try:
            await _acquire(fd, fcntl.LOCK_SH)
            yield
        finally:
            os.close(fd)

    async def _save(
        self, target: Path, object_key: str, content: AsyncReadable, content_type: str
    ) -> StoredArtifactObject:
        """Keep upload operations ordered and atomically replace the destination."""
        temporary = target.with_name(f".{target.name}.uploading-{uuid4().hex}")
        checksum = hashlib.sha256()
        size_bytes = 0

        def begin(stack: ExitStack) -> BinaryIO:
            """Keep the file in the cleanup stack even if the caller was cancelled."""
            target.parent.mkdir(parents=True, exist_ok=True)
            return stack.enter_context(
                open(
                    temporary,
                    "xb",
                    opener=lambda path, flags: os.open(path, flags, 0o600),
                )
            )

        def finish(output: BinaryIO) -> None:
            """Flush buffered writes before making the file visible to readers."""
            output.flush()
            os.fsync(output.fileno())

        try:
            with ExitStack() as stack:
                output = await _write_io(begin, stack)
                while chunk := await content.read(self._chunk_bytes):
                    size_bytes += len(chunk)
                    if size_bytes > self._max_size_bytes:
                        raise BadRequestError(
                            f"File size exceeds the {self._max_size_bytes} bytes limit."
                        )
                    checksum.update(chunk)
                    await _write_io(output.write, chunk)

                if size_bytes == 0:
                    raise BadRequestError("The uploaded file is empty.")

                await _write_io(finish, output)
            # Hand ownership to the caller without a cancellation point between
            # the same-directory rename and the return of the stored identity.
            os.replace(temporary, target)
            return StoredArtifactObject(
                container_name="local-artifacts",
                object_key=object_key,
                blob_version_id=str(uuid4()),
                checksum_sha256=checksum.hexdigest(),
                content_type=content_type,
                size_bytes=size_bytes,
            )
        except BaseException:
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

    async def _cleanup_evidence_cache_if_due(self) -> None:
        """Remove expired derived evidence without delaying every cache write."""
        now = time.monotonic()
        if now - self._last_evidence_cleanup < 60 * 60:
            return
        self._last_evidence_cleanup = now
        try:
            await asyncio.to_thread(self._cleanup_evidence_cache)
        except OSError:
            logger.warning("Evidence cache cleanup failed.", exc_info=True)

    def _cleanup_evidence_cache(self) -> None:
        """Delete old evidence files and any empty cache directories."""
        root = self._root / "evidence"
        if not root.exists():
            return
        fd = os.open(root, os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            self._remove_expired(root)
        finally:
            os.close(fd)

    def _remove_expired(self, root: Path) -> None:
        """Inspect only after acquiring the shared filesystem's cleanup lock."""
        cutoff = time.time() - self._evidence_retention_seconds
        for path in root.rglob("*"):
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        directories = sorted(
            (path for path in root.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        )
        for directory in directories:
            with suppress(OSError):
                directory.rmdir()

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
