"""Reuse repeated Gemini evidence prefixes within one provider session.

Cache identity includes the model, system prompt and immutable source content. Draft
candidates and changing messages stay outside the cache. This is an optional cost
optimization: unsupported, expired or unavailable caches fall back to full requests.
"""

import asyncio
import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

from google.genai import types

from core.v1.services.agents.runtime.contracts import AIRequest

logger = logging.getLogger(__name__)


class GeminiPromptCache:
    """Create caches only for repeated prefixes and release owned resources."""

    def __init__(self) -> None:
        """Initialize session-local cache identities and provider resources."""
        self._seen: set[str] = set()
        self._entries: dict[str, object | None] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._owned: set[str] = set()

    async def get(
        self,
        client: Any,
        request: AIRequest,
        contents: list[types.Content],
    ) -> tuple[str | None, int]:
        """Return a reusable cache name and the cached source-prefix length."""
        caches = getattr(client.aio, "caches", None)
        if caches is None:
            return None, 0
        digest = hashlib.sha256(
            json.dumps([request.model, request.system_instruction]).encode()
        )
        count = 0
        for source in request.sources:
            if source.category == "candidate_for_review":
                break
            digest.update(
                str(
                    (
                        source.artifact_id,
                        source.display_name,
                        source.category,
                        source.media_type,
                    )
                ).encode()
            )
            data = source.content
            digest.update(
                hashlib.sha256(
                    data if isinstance(data, bytes) else data.encode()
                ).digest()
            )
            count += 1
        if not count:
            return None, 0
        key = digest.hexdigest()
        if key not in self._seen:
            self._seen.add(key)
            return None, count
        async with self._locks.setdefault(key, asyncio.Lock()):
            if key in self._entries:
                cached = self._entries[key]
                if cached is None:
                    return None, count
                expiry = getattr(cached, "expire_time", None)
                if expiry is None or expiry > datetime.now(UTC):
                    return cached.name, count
            try:
                cached = await caches.create(
                    model=request.model,
                    config=types.CreateCachedContentConfig(
                        system_instruction=request.system_instruction,
                        contents=contents[:count],
                    ),
                )
                if not cached.name:
                    raise ValueError("The provider returned no cache identity.")
                self._entries[key] = cached
                self._owned.add(cached.name)
                return cached.name, count
            except Exception as exc:
                self._entries[key] = None
                logger.info(
                    "Gemini explicit cache unavailable code=%s",
                    getattr(exc, "code", None),
                )
                return None, count

    def invalidate(self, name: str) -> None:
        """Avoid repeatedly using a cache rejected by the provider."""
        for key, cached in self._entries.items():
            if cached is not None and cached.name == name:
                self._entries[key] = None

    async def close(self, client: Any) -> None:
        """Delete only cache resources created by this provider session."""
        caches = getattr(client.aio, "caches", None)
        if caches is not None:
            results = await asyncio.gather(
                *(caches.delete(name=name) for name in self._owned),
                return_exceptions=True,
            )
            if any(isinstance(result, BaseException) for result in results):
                logger.warning(
                    "Some Gemini caches could not be deleted; "
                    "provider expiry still applies"
                )
        self._owned.clear()
        self._entries.clear()
        self._seen.clear()
        self._locks.clear()
