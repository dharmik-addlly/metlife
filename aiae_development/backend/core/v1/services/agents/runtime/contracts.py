"""Provider-neutral asynchronous AI request and response contracts.

These dataclasses describe model messages, evidence sources, requests and results
without depending on Gemini. The AIProvider protocol lets workflow services use any
compliant asynchronous model integration.
"""

import hashlib
import json
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache
from time import perf_counter
from typing import TYPE_CHECKING, Generic, Literal, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel

if TYPE_CHECKING:
    from core.v1.services.lifecycle.evidence_index import EvidenceIndex

# Per-invocation transport counters. Never attach payloads or cache handles.
request_metrics: ContextVar[dict[str, int | str | bool] | None] = ContextVar(
    "request_metrics", default=None
)


OutputT = TypeVar("OutputT", bound=BaseModel, default=BaseModel, covariant=True)


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Carry one ordered user or assistant message into an AI request."""

    role: Literal["user", "assistant"]
    text: str
    questions_with_replies: tuple[str, ...] = ()
    decision_records: tuple[tuple[str, str, str], ...] = ()

    revision_target: str | None = None
    revision_mode: Literal["appearance_only"] | None = None

    def __post_init__(self) -> None:
        """Reject message roles outside the provider-neutral contract."""
        if self.role not in {"user", "assistant"}:
            raise ValueError("AI message role must be user or assistant.")


def single_revision_target(
    messages: tuple[AIMessage, ...], *, mode: str | None = None
) -> str | None:
    """Require every owner comment to select the same bound item and edit mode."""
    if not messages or any(
        m.role != "user"
        or not m.revision_target
        or m.revision_mode != mode
        or m.questions_with_replies
        or m.decision_records
        for m in messages
    ):
        return None
    targets = {m.revision_target for m in messages}
    return targets.pop() if len(targets) == 1 else None


@dataclass(frozen=True, slots=True)
class AISource:
    """Carry one approved source artifact and its content into an AI request."""

    artifact_id: UUID
    display_name: str
    category: str
    media_type: str
    content: str | bytes
    # A changing slice ends the reusable prefix. The provider still receives it.
    cacheable: bool = field(default=True, compare=False, repr=False)
    # Local telemetry only. Never include evidence text or exception messages.
    scope_fallback: str | None = field(default=None, compare=False, repr=False)
    evidence_index: EvidenceIndex | None = field(
        default=None, compare=False, repr=False
    )


@dataclass(frozen=True, slots=True)
class FirstFrameRetry:
    """Alternate evidence and reasoning for the existing silent-stream retry."""

    sources: tuple[AISource, ...]
    thinking_level: Literal["low", "medium", "high"]


@dataclass(frozen=True, slots=True)
class AIRequest:
    """Define a complete provider-neutral request for structured AI output."""

    system_instruction: str
    messages: tuple[AIMessage, ...]
    sources: tuple[AISource, ...]
    response_schema: type[BaseModel]
    model: str
    prompt_version: str
    thinking_level: Literal["low", "medium", "high"]
    recovery: bool = field(default=False, compare=False, repr=False)
    recovery_task: str | None = field(default=None, compare=False, repr=False)
    split_on_first_frame_timeout: bool = field(default=False, compare=False, repr=False)
    first_frame_retry: FirstFrameRetry | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )
    timeout_seconds: float | None = field(default=None, compare=False, repr=False)
    max_output_tokens: int | None = None
    fixture_case_ids: tuple[str, ...] = field(default=(), repr=False)
    coverage_location: str | None = None
    coverage_subject_ids: tuple[str, ...] = ()
    revision_binding: tuple[str, str] | None = None
    # Validated, host-owned scope for an edit to an exact prior artifact.
    owner_patch_target: str | None = field(default=None, kw_only=True)
    # Local routing metadata only. The approved source still defines the request.
    context_rules: tuple[tuple[int, str, int], ...] = ()

    def work_key(self) -> tuple:
        """Keep recovery, timeout and source caching boundaries when sharing work."""
        return (
            self,
            self.recovery_task,
            self.split_on_first_frame_timeout,
            self.first_frame_retry,
            self.timeout_seconds,
            self.recovery,
            tuple(source.cacheable for source in self.sources),
        )

    def __post_init__(self) -> None:
        """Coalesce exact evidence copies only within this authorized request."""
        if len(self.sources) < 2:
            return
        # Preserve distinct IDs, slices, labels and the dynamic cache boundary.
        unique = dict.fromkeys((s, s.cacheable) for s in self.sources)
        if len(unique) != len(self.sources):
            object.__setattr__(self, "sources", tuple(s for s, _ in unique))


@dataclass(frozen=True, slots=True)
class AIResult(Generic[OutputT]):
    """Return validated model output with usage, timing, and integrity metadata."""

    output: OutputT
    provider: str
    model: str
    input_token_count: int | None
    output_token_count: int | None
    latency_ms: int
    response_hash: str
    cached_input_token_count: int | None = None
    explicit_cache_used: bool | None = None
    # Private plan metadata for the assembled review. Never published as evidence.
    rule_owners: tuple[tuple[int, str], ...] = ()
    # Retain a private draft until the authorized publication commits.
    prepared_review_key: str | None = field(default=None, repr=False, compare=False)

    def shared_copy(self) -> AIResult[OutputT]:
        """Give a second reader isolated output without charging usage twice."""
        return replace(
            self,
            output=deepcopy(self.output),
            input_token_count=0,
            output_token_count=0,
            cached_input_token_count=0,
            explicit_cache_used=False,
            latency_ms=0,
        )


def combine_results(
    results: list[AIResult], output: BaseModel, started: float
) -> AIResult:
    """Combine parallel request measurements around one assembled typed output."""
    payload = output.model_dump_json()
    return replace(
        results[-1],
        output=output,
        input_token_count=sum(r.input_token_count or 0 for r in results),
        output_token_count=sum(r.output_token_count or 0 for r in results),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in results),
        latency_ms=round((perf_counter() - started) * 1000),
        response_hash=hashlib.sha256(payload.encode()).hexdigest(),
    )


class AIProvider(Protocol):
    """Define the asynchronous AI operations available to workflow services."""

    async def generate(self, request: AIRequest) -> AIResult:
        """Generate and validate structured output for an approved request."""
        ...

    async def aclose(self) -> None:
        """Close the provider client and release network resources."""
        ...


class ProviderMeter:
    """Identify a transparent usage recorder that delegates to the same provider."""

    provider: AIProvider


def source_identity(source: AISource) -> tuple[str, ...]:
    """Bind evidence identity to its exact bytes and visible metadata."""
    content = source.content
    return (
        str(source.artifact_id),
        source.category,
        source.display_name,
        source.media_type,
        hashlib.sha256(
            content.encode() if isinstance(content, str) else content
        ).hexdigest(),
    )


@lru_cache(maxsize=128)
def _schema_contract(schema: type[BaseModel]) -> dict:
    """Reuse only the static schema used for deterministic request fingerprints."""
    return schema.model_json_schema()


def request_digest(
    request: AIRequest, provider: AIProvider | None, **scope: object
) -> str:
    """Use None for portable working copies that still require validation."""
    if isinstance(provider, ProviderMeter):
        provider = provider.provider
    routes = getattr(provider, "route_identity", None)
    identity = {
        "scope": scope,
        **(
            {"owner_patch_target": request.owner_patch_target}
            if request.owner_patch_target
            else {}
        ),
        **({"routes": routes} if isinstance(routes, tuple) else {}),
        **(
            {"revision_binding": request.revision_binding}
            if request.revision_binding is not None
            else {}
        ),
        **(
            {"max_output_tokens": request.max_output_tokens}
            if request.max_output_tokens is not None
            else {}
        ),
        "provider": type(provider).__module__ + "." + type(provider).__qualname__
        if provider is not None
        else None,
        "model": request.model,
        "thinking": request.thinking_level,
        "version": request.prompt_version,
        "schema": _schema_contract(request.response_schema),
        **(
            {"fixture_case_ids": request.fixture_case_ids}
            if request.fixture_case_ids
            else {}
        ),
        **(
            {"coverage_location": request.coverage_location}
            if request.coverage_location is not None
            else {}
        ),
        **(
            {"coverage_subject_ids": request.coverage_subject_ids}
            if request.coverage_subject_ids
            else {}
        ),
        "instruction": request.system_instruction,
        "messages": [
            {k: v for k, v in asdict(message).items() if v is not None}
            for message in request.messages
        ],
        "sources": [source_identity(source) for source in request.sources],
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
