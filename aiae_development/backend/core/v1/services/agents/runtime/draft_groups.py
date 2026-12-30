"""Resume interrupted independent model work without carrying forward approvals.

Save each completed draft until its peers finish. Check the schema and content
digest on recovery and leave the merged result to the stage's own validators.
"""

import hashlib
from collections.abc import Callable
from functools import partial
from time import perf_counter, time

from pydantic import BaseModel

from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    combine_results,
    request_digest,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ProviderUnavailableError


async def read_draft(
    storage: ArtifactStorage,
    key: str,
    request: AIRequest,
    validate: Callable[[BaseModel], None] | None = None,
    *,
    maximum_age_seconds: int | None = None,
) -> AIResult | None:
    """Revalidate the typed output against today's contract before any reuse."""
    saved = await read_json(storage, key, 5_000_000)
    if saved is None:
        return None
    if maximum_age_seconds is not None:
        created = saved.get("created_at")
        if type(created) is not int or not 0 <= time() - created < maximum_age_seconds:
            return None
    try:
        output = request.response_schema.model_validate(saved["output"])
        digest = hashlib.sha256(output.model_dump_json().encode()).hexdigest()
        if digest != saved["hash"]:
            return None
        if validate is not None:
            validate(output)
    except KeyError, ValueError, ProviderUnavailableError:
        return None
    return AIResult(output, "saved-draft", request.model, 0, 0, 0, digest)


async def save_draft(
    storage: ArtifactStorage,
    key: str,
    output: BaseModel,
    *,
    created_at: int | None = None,
) -> None:
    """Checkpoint a typed draft and its digest for interrupted work."""
    await save_json(
        storage,
        key,
        {
            **({"created_at": created_at} if created_at is not None else {}),
            "output": output.model_dump(mode="json"),
            "hash": hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
        },
    )


def _controls(request: AIRequest) -> dict:
    """Preserve existing default keys and separate nondefault execution policies."""
    controls = {}
    if request.recovery:
        controls["recovery"] = True
    if request.timeout_seconds is not None:
        controls["timeout"] = request.timeout_seconds
    if any(not source.cacheable for source in request.sources):
        controls["cacheable"] = [s.cacheable for s in request.sources]
    return controls


async def repair_groups(
    provider: AIProvider,
    requests: list[AIRequest],
    storage: ArtifactStorage | None,
    scope: str | None,
    *,
    validate: Callable[[AIRequest, BaseModel], None] | None = None,
    correct: Callable[[AIRequest, ProviderUnavailableError], AIRequest] | None = None,
) -> list[AIResult]:
    """Save completed parts until all arrive. Callers check and merge every edit.

    Consume the checkpoints before merging so that a semantically rejected
    patch cannot become a permanent cache hit on the next repair.
    """
    if (storage is None or not scope) and validate is None:
        return await run_independent(partial(provider.generate, r) for r in requests)

    rejected: list[ProviderUnavailableError] = []

    async def generate(request: AIRequest, key: str) -> AIResult:
        """Restore a verified batch member or request only its missing output."""
        check = partial(validate, request) if validate is not None else None
        if storage is not None and scope:
            saved = await read_draft(storage, key, request, check)
            if saved is not None:
                return saved
        started = perf_counter()
        current = request
        attempts = []
        for attempt in range(2):
            result = await provider.generate(current)
            attempts.append(result)
            output = request.response_schema.model_validate(result.output)
            if check is None:
                break
            try:
                check(output)
            except ProviderUnavailableError as error:
                if storage is None or not scope:
                    raise
                if attempt or correct is None or error.retry_stopped:
                    # Save valid siblings on a local rejection. Transport
                    # failures still stop the whole group immediately.
                    rejected.append(error)
                    return result
                current = correct(request, error)
            else:
                break
        if storage is not None and scope:
            await save_draft(storage, key, output)
        return (
            combine_results(attempts, output, started) if len(attempts) > 1 else result
        )

    if storage is None or not scope:
        return await run_independent(partial(generate, r, "") for r in requests)

    identities = [r.work_key() for r in requests]
    unique = dict.fromkeys(identities)
    keys = [
        "repair-groups/"
        + request_digest(r, provider, scope=scope, task=r.recovery_task, **_controls(r))
        + ".json"
        for r, *_ in unique
    ]
    results = await run_independent(
        partial(generate, request, key)
        for (request, *_), key in zip(unique, keys, strict=True)
    )
    if rejected:
        raise rejected[0]
    unique_keys = dict.fromkeys(keys)
    if len(unique_keys) == 1:
        await storage.delete(keys[0])
    else:
        await run_independent(partial(storage.delete, key) for key in unique_keys)
    by_identity = dict(zip(unique, results, strict=True))
    ordered = []
    for identity in identities:
        result = by_identity[identity]
        ordered.append(result if identity in unique else result.shared_copy())
        unique.pop(identity, None)
    return ordered
