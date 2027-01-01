"""Reuse repeated Gemini evidence prefixes within an authorized worker scope.

Cache identity includes the model, system prompt and immutable source content. Draft
candidates and changing messages stay outside the cache. This is an optional cost
optimization: unsupported, expired or unavailable caches fall back to full requests.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from weakref import WeakValueDictionary

from google.genai import types

from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AISource,
    request_metrics,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json

logger = logging.getLogger(__name__)
_TTL = timedelta(minutes=10)
_UNSUPPORTED_TTL = timedelta(hours=6)
_SUPPORTED_MODELS: OrderedDict[tuple[str, str], datetime] = OrderedDict()
# Foreground and speculative clients can share one worker handle map. Drop a
# prefix lock once neither its owner nor a waiting client holds a reference.
_PREFIX_LOCKS: WeakValueDictionary[tuple[int, int, str], asyncio.Lock] = (
    WeakValueDictionary()
)
_HANDLE = re.compile(r"(?:projects/[\w.-]+/locations/[\w-]+/)?cachedContents/[\w.-]+")


def _handle_path(key: str) -> str:
    """Locate the shared prefix handle for one cache key."""
    return f"evidence/gemini-prefixes/{key}.json"


def _handle_checksum(key: str, name: str, expiry: str) -> str:
    """Bind the stored handle and expiry to the expected cache key."""
    return hashlib.sha256(json.dumps([key, name, expiry]).encode()).hexdigest()


class GeminiPromptCache:
    """Create caches only for repeated prefixes and release owned resources."""

    def __init__(self) -> None:
        """Initialize session-local cache identities and provider resources."""
        self._unsupported_models: set[str] = set()
        self._probing: set[str] = set()
        self._supported_models: set[str] = set()
        self._seen: set[str] = set()
        self._entries: dict[str, object | None] = {}
        self._owned: set[str] = set()
        self._shared: OrderedDict[str, tuple[str, datetime]] | None = None
        self._scope = ""
        self._storage: ArtifactStorage | None = None

    def bind(
        self,
        handles: OrderedDict[str, tuple[str, datetime]],
        scope: str,
        storage: ArtifactStorage | None = None,
    ) -> None:
        """Share only short-lived cache names, never source text or client objects."""
        self._shared = handles
        self._scope = scope
        self._storage = storage if scope else None

    def _prefix_lock(self, key: str) -> asyncio.Lock:
        """Serialize creation, restoration and eviction only for the same prefix."""
        owner = self if self._shared is None else self._shared
        identity = (id(asyncio.get_running_loop()), id(owner), key)
        return _PREFIX_LOCKS.setdefault(identity, asyncio.Lock())

    async def _restore(self, key: str) -> str | None:
        """Look up an exact prefix once per session, without extending its TTL."""
        if self._storage is None or self._shared is None:
            return None
        try:
            record = await read_json(self._storage, _handle_path(key), 2048)
            if not record:
                return None
            name, expiry = record["name"], record["expires"]
            expires = datetime.fromisoformat(expiry)
            now = datetime.now(UTC)
            if (
                _HANDLE.fullmatch(name)
                and now < expires <= now + _TTL
                and record.get("checksum") == _handle_checksum(key, name, expiry)
            ):
                self._remember(key, name, expires)
                return name
        except Exception as exc:
            logger.debug("Cache handle unavailable type=%s", type(exc).__name__)
        return None

    def _remember(self, key: str, name: str, expires: datetime) -> None:
        """Save a reusable provider handle in the shared cache."""
        assert self._shared is not None
        self._shared[key] = (name, expires)
        if len(self._shared) > 128:
            self._shared.popitem(last=False)

    async def _persist(self, key: str, name: str, expires: datetime) -> None:
        """Persist only provider handles in the worker's private scratch store."""
        if self._storage is None or not _HANDLE.fullmatch(name):
            return
        expiry = expires.isoformat()
        try:
            await save_json(
                self._storage,
                _handle_path(key),
                {
                    "name": name,
                    "expires": expiry,
                    "checksum": _handle_checksum(key, name, expiry),
                },
            )
        except Exception as exc:
            logger.debug("Cache handle save failed type=%s", type(exc).__name__)

    def _unsupported(self, model: str) -> bool:
        """Share explicit provider rejections within the bound worker scope only."""
        if self._shared is None:
            return model in self._unsupported_models
        key = self._capability_key(model)
        entry = self._shared.get(key)
        if entry is None:
            return False
        if entry[1] > datetime.now(UTC):
            return True
        del self._shared[key]
        return False

    def _capability_key(self, model: str, prefix: str = "unsupported") -> str:
        """Separate capability markers from prefix digests and provider handles."""
        identity = json.dumps([self._scope, model]).encode()
        return f"{prefix}:" + hashlib.sha256(identity).hexdigest()

    def _supported(self, model: str) -> bool:
        """Reuse confirmed model cache support across sessions in the worker scope."""
        if model in self._supported_models:
            return True
        if self._shared is None:
            return False
        key = (self._scope, model)
        expires = _SUPPORTED_MODELS.get(key)
        if expires is None:
            return False
        if expires > datetime.now(UTC):
            self._supported_models.add(model)
            return True
        _SUPPORTED_MODELS.pop(key, None)
        return False

    async def get(
        self,
        client: Any,
        request: AIRequest,
        render: Callable[[AISource], types.Content],
    ) -> tuple[str | None, int]:
        """Return a reusable cache name and the cached source-prefix length."""

        def result(
            reason: str, count: int = 0, handle: str | None = None
        ) -> tuple[str | None, int]:
            """Record the cache decision and return its reusable prefix length."""
            metrics = request_metrics.get()
            if metrics is not None:
                metrics.update(cache_status=reason, cacheable_sources=count)
                if reason == "unsupported_model":
                    metrics["cache_fallback"] = "implicit_prefix"
            return handle, count

        if self._unsupported(request.model):
            return result("unsupported_model")
        caches = getattr(client.aio, "caches", None)
        if caches is None:
            logger.debug("Explicit cache skipped reason=unsupported_client")
            return result("unsupported_client")
        digest = hashlib.sha256(
            json.dumps(
                [
                    "gemini-prefix-v2",
                    self._scope,
                    request.evidence_selection.version
                    if request.evidence_selection
                    else None,
                    request.evidence_selection.authority_identity
                    if request.evidence_selection
                    else None,
                    request.model,
                    request.prompt_version.removesuffix("-frontend").removesuffix(
                        "-backend"
                    )
                    if getattr(request.response_schema, "__name__", None)
                    == "FeaturePatch"
                    else request.prompt_version,
                    request.system_instruction,
                ]
            ).encode()
        )
        count = 0
        for source in request.sources:
            if not source.cacheable or source.category == "candidate_for_review":
                break
            digest.update(
                str(
                    (
                        source.artifact_id,
                        source.display_name,
                        source.category,
                        source.media_type,
                        isinstance(source.content, bytes),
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
            logger.debug("Explicit cache skipped reason=no_stable_sources")
            return result("no_stable_sources")
        key = digest.hexdigest()
        async with self._prefix_lock(key):
            if self._unsupported(request.model):
                return result("unsupported_model")
            if self._shared is not None and key in self._shared:
                name, expires = self._shared[key]
                if expires > datetime.now(UTC):
                    self._shared.move_to_end(key)
                    return result("worker_hit", count, name)
                del self._shared[key]
            if key not in self._seen:
                self._seen.add(key)
                if restored := await self._restore(key):
                    return result("storage_hit", count, restored)
                if not request.cache_eager:
                    logger.debug(
                        "Explicit cache skipped reason=first_use sources=%s", count
                    )
                    return result("first_use", count)
            if key in self._entries:
                cached = self._entries[key]
                if cached is None:
                    logger.debug("Explicit cache skipped reason=previous_failure")
                    return result("previous_failure", count)
                expiry = getattr(cached, "expire_time", None)
                if expiry is None or expiry > datetime.now(UTC):
                    return result("local_hit", count, cached.name)
            # Different prefixes may become eligible in the same review round.
            # While the first create tests model support, send the others with
            # their full evidence immediately. Identical keys still share a lock.
            if request.model in self._probing:
                return result("capability_pending", count)
            probe = not self._supported(request.model)
            if probe:
                self._probing.add(request.model)
            try:
                cached = await caches.create(
                    model=request.model,
                    config=types.CreateCachedContentConfig(
                        system_instruction=request.system_instruction,
                        contents=[render(s) for s in request.sources[:count]],
                        ttl="600s" if self._shared is not None else None,
                    ),
                )
                if not cached.name:
                    raise ValueError("The provider returned no cache identity.")
                self._supported_models.add(request.model)
                if self._shared is None:
                    self._entries[key] = cached
                    self._owned.add(cached.name)
                else:
                    now = datetime.now(UTC)
                    expiry = now + _TTL
                    expires = min(
                        expiry, getattr(cached, "expire_time", None) or expiry
                    )
                    if expires <= now:
                        self._entries[key] = None
                        return result("expired", count)
                    _SUPPORTED_MODELS[(self._scope, request.model)] = now + _TTL
                    _SUPPORTED_MODELS.move_to_end((self._scope, request.model))
                    if len(_SUPPORTED_MODELS) > 128:
                        _SUPPORTED_MODELS.popitem(last=False)
                    self._remember(key, cached.name, expires)
                    await self._persist(key, cached.name, expires)
                return result("created", count, cached.name)
            except Exception as exc:
                # Only a model capability rejection applies to other prefixes.
                # Size, content and transient errors stay local to this key.
                if getattr(exc, "code", None) == 400 and (
                    "does not support explicit context caching"
                    in str(getattr(exc, "message", "")).lower()
                ):
                    self._supported_models.discard(request.model)
                    if self._shared is None:
                        self._unsupported_models.add(request.model)
                    else:
                        _SUPPORTED_MODELS.pop((self._scope, request.model), None)
                        self._remember(
                            self._capability_key(request.model),
                            "",
                            datetime.now(UTC) + _UNSUPPORTED_TTL,
                        )
                    logger.info("Explicit cache unsupported model=%s", request.model)
                    return result("unsupported_model", count)
                self._entries[key] = None
                logger.info(
                    "Gemini explicit cache unavailable type=%s code=%s",
                    type(exc).__name__,
                    getattr(exc, "code", None),
                )
                return result("create_failed", count)
            finally:
                if probe:
                    self._probing.discard(request.model)

    async def invalidate(self, name: str) -> None:
        """Avoid repeatedly using a cache rejected by the provider."""
        if self._shared is not None:
            for key, entry in list(self._shared.items()):
                if entry[0] != name:
                    continue
                async with self._prefix_lock(key):
                    if self._shared.get(key) != entry:
                        continue  # Another client replaced or evicted this handle.
                    del self._shared[key]
                    self._seen.add(key)
                    self._entries[key] = None
                    if self._storage is not None:
                        try:
                            await self._storage.delete(_handle_path(key))
                        except Exception as exc:
                            logger.debug(
                                "Cache eviction failed type=%s", type(exc).__name__
                            )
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
        self._unsupported_models.clear()
        self._probing.clear()
        self._supported_models.clear()
        self._seen.clear()
