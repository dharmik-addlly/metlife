import asyncio
import hashlib
import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from config.v1.artifact_storage_config import ArtifactStorageConfig
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError


class FakeAsyncReader:
    def __init__(self, content: bytes, *, source_chunk_bytes: int = 3) -> None:
        self.content = content
        self.source_chunk_bytes = source_chunk_bytes
        self.offset = 0
        self.requested_sizes: list[int] = []

    async def read(self, size: int) -> bytes:
        if size < 0:
            raise AssertionError("Storage must not request a complete read.")
        self.requested_sizes.append(size)
        end = min(self.offset + self.source_chunk_bytes, len(self.content))
        chunk = self.content[self.offset : end]
        self.offset = end
        return chunk


class LocalArtifactStorageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.config = ArtifactStorageConfig(
            _env_file=None,
            ARTIFACT_STORAGE_ROOT=self.root,
            MAX_ARTIFACT_SIZE_BYTES=8,
            ARTIFACT_STREAM_CHUNK_BYTES=3,
        )
        self.storage = LocalArtifactStorage(self.config)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    async def test_verified_reads_are_bounded_ordered_and_cancel_siblings_on_failure(
        self,
    ):
        active = peak = 0
        keys = [str(i) for i in range(8)]
        objects = [
            SimpleNamespace(
                object_key=k,
                size_bytes=1,
                checksum_sha256=hashlib.sha256(k.encode()).hexdigest(),
            )
            for k in keys
        ]

        async def stream(key):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            try:
                await asyncio.sleep(0)
                if key == "0":
                    await asyncio.sleep(0)
                yield key.encode()
            finally:
                active -= 1

        storage = SimpleNamespace(stream=stream)
        self.assertEqual(
            await ArtifactEvidenceService.read_texts(storage, objects), keys
        )
        self.assertEqual(peak, 4)
        objects[1].checksum_sha256 = "invalid"
        with self.assertRaises(ConflictError):
            await ArtifactEvidenceService.read_texts(storage, objects)
        self.assertEqual(active, 0)

    async def test_save_streams_file_and_returns_checksum_and_size(self) -> None:
        content = b"abcdefgh"
        reader = FakeAsyncReader(content, source_chunk_bytes=2)

        stored = await self.storage.save(
            object_key="system/artifact/object/file.txt",
            content=reader,
            content_type="text/plain",
        )

        self.assertEqual(stored.object_key, "system/artifact/object/file.txt")
        self.assertEqual(
            stored.checksum_sha256,
            "9c56cc51b374c3ba189210d5b6d4bf57790d351c96c47c02190ecf1e430635ab",
        )
        self.assertEqual(stored.content_type, "text/plain")
        self.assertEqual(stored.size_bytes, len(content))
        self.assertTrue(stored.blob_version_id)
        self.assertEqual(reader.requested_sizes, [3, 3, 3, 3, 3])
        self.assertEqual(
            (self.root / stored.object_key).read_bytes(),
            content,
        )

    async def test_save_rejects_empty_stream_and_removes_temporary_file(
        self,
    ) -> None:
        with self.assertRaisesRegex(BadRequestError, "empty"):
            await self.storage.save(
                object_key="system/artifact/object/empty.txt",
                content=FakeAsyncReader(b""),
                content_type="text/plain",
            )

        self.assertEqual([path for path in self.root.rglob("*") if path.is_file()], [])

    async def test_save_rejects_size_over_limit_after_multiple_chunks(self) -> None:
        reader = FakeAsyncReader(b"123456789", source_chunk_bytes=2)

        with self.assertRaisesRegex(BadRequestError, "8 bytes"):
            await self.storage.save(
                object_key="system/artifact/object/large.txt",
                content=reader,
                content_type="text/plain",
            )

        self.assertGreater(len(reader.requested_sizes), 1)
        self.assertEqual([path for path in self.root.rglob("*") if path.is_file()], [])

    async def test_generated_object_key_cannot_escape_storage_root(self) -> None:
        outside = self.root.parent / "escaped.txt"

        with self.assertRaisesRegex(BadRequestError, "object key"):
            await self.storage.save(
                object_key="../escaped.txt",
                content=FakeAsyncReader(b"content"),
                content_type="text/plain",
            )

        self.assertFalse(outside.exists())

    async def test_stream_returns_saved_bytes_in_chunks(self) -> None:
        content = b"12345678"
        await self.storage.save(
            object_key="system/artifact/object/file.bin",
            content=FakeAsyncReader(content),
            content_type="application/octet-stream",
        )

        chunks = [
            chunk
            async for chunk in self.storage.stream("system/artifact/object/file.bin")
        ]

        self.assertEqual(chunks, [b"123", b"456", b"78"])

    async def test_stream_rejects_missing_object(self) -> None:
        with self.assertRaisesRegex(NotFoundError, "not found"):
            async for _chunk in self.storage.stream("missing/file.txt"):
                pass

    async def test_delete_is_idempotent(self) -> None:
        key = "system/artifact/object/file.txt"
        await self.storage.save(
            object_key=key,
            content=FakeAsyncReader(b"content"),
            content_type="text/plain",
        )

        await self.storage.delete(key)
        await self.storage.delete(key)

        self.assertFalse((self.root / key).exists())

    async def test_evidence_save_removes_expired_cache_files(self) -> None:
        stale = self.root / "evidence" / "old" / "ledger.json"
        stale.parent.mkdir(parents=True)
        stale.write_bytes(b"old")
        expired = time.time() - (31 * 24 * 60 * 60)
        os.utime(stale, (expired, expired))

        await self.storage.save(
            object_key="evidence/current/ledger.json",
            content=FakeAsyncReader(b"fresh"),
            content_type="application/json",
        )

        self.assertFalse(stale.exists())
        self.assertEqual(
            (self.root / "evidence/current/ledger.json").read_bytes(),
            b"fresh",
        )
