"""Read and write bounded JSON artifacts used by source preparation.

Evidence and OCR processing share this small persistence boundary so corrupt, missing,
or oversized cache entries are consistently ignored without weakening source checks.
"""

import json

from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.bytes_reader import BytesAsyncReader
from utils.v1.errors import NotFoundError


async def save_json(
    storage: ArtifactStorage,
    key: str,
    value: dict,
) -> None:
    """Atomically replace one JSON cache object through the storage contract."""
    payload = json.dumps(value, ensure_ascii=False).encode()
    await storage.save(
        object_key=key,
        content=BytesAsyncReader(payload),
        content_type="application/json",
    )


async def read_json(
    storage: ArtifactStorage,
    key: str,
    max_bytes: int,
) -> dict | None:
    """Read a bounded JSON cache entry and ignore missing or corrupt data."""
    try:
        data = bytearray()
        async for part in storage.stream(key):
            data.extend(part)
            if len(data) > max_bytes:
                return None
        value = json.loads(data)
        return value if isinstance(value, dict) else None
    except NotFoundError, KeyError, ValueError, OSError, UnicodeError:
        return None


__all__ = ["read_json", "save_json"]
