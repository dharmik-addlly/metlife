"""Provider-neutral asynchronous AI request and response contracts.

These dataclasses describe model messages, evidence sources, requests and results
without depending on Gemini. The AIProvider protocol lets workflow services use any
compliant asynchronous model integration.
"""

import hashlib
import json
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache
from time import perf_counter
from typing import TYPE_CHECKING, Generic, Literal, Protocol, TypeVar
from uuid import UUID, uuid5

from pydantic import BaseModel

if TYPE_CHECKING:
    from core.v1.services.agents.runtime.evidence_scope import RequestEvidenceSelection
    from core.v1.services.lifecycle.evidence_index import EvidenceIndex

# Per-invocation transport counters. Never attach payloads or cache handles.
request_metrics: ContextVar[dict[str, int | str | bool] | None] = ContextVar(
    "request_metrics", default=None
)
# Only response length crosses this boundary, including on incomplete streams.
output_progress: ContextVar[Callable[[int], None] | None] = ContextVar(
    "output_progress", default=None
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
    # Opaque provider reasoning/thought signatures preserved across multi-turn loops.
    reasoning_parts: tuple[tuple[str | None, bytes | None], ...] = field(
        default=(), compare=False, repr=False
    )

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
    # Only a checked selector may bind (parent, final bytes, dependency digest).
    projection_proof: tuple[str, str, str] | None = field(
        default=None, compare=False, repr=False, kw_only=True
    )

    def work_scope(self) -> tuple:
        """Preserve authority even for equal visible bytes in distinct snapshots."""
        index = self.evidence_index
        return (
            self.cacheable,
            (index.version, index.identity) if index else None,
            self.scope_fallback,
            self.projection_proof,
        )

    def dependency_digest(self) -> str | None:
        """Retain full parent scope unless a verified projection is unchanged."""
        index = self.evidence_index
        if index is None:
            return None
        if (
            self.projection_proof
            and not self.scope_fallback
            and isinstance(self.content, str)
        ):
            parent, visible, digest = self.projection_proof
            if parent == index.identity and visible == source_identity(self)[-1]:
                return digest
        return index.content_hash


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
    candidate_reference_ids: tuple[str, ...] = field(
        default=(), repr=False, compare=False, kw_only=True
    )
    candidate_reference_pattern: str | None = field(
        default=None, repr=False, kw_only=True
    )
    revision_binding: tuple[str, str] | None = None
    # Validated, host-owned scope for an edit to an exact prior artifact.
    owner_patch_target: str | None = field(default=None, kw_only=True)
    # Local routing metadata only. The approved source still defines the request.
    context_rules: tuple[tuple[int, str, int], ...] = ()
    request_trace: tuple[tuple[str, int | str], ...] = field(
        default=(), compare=False, repr=False, kw_only=True
    )
    evidence_selection: RequestEvidenceSelection | None = field(
        default=None, compare=False, repr=False, kw_only=True
    )
    cache_eager: bool = field(default=False, compare=False, repr=False, kw_only=True)

    def work_key(self) -> tuple:
        """Keep recovery, timeout and source caching boundaries when sharing work."""
        return (
            self,
            self.candidate_reference_ids,
            self.recovery_task,
            self.split_on_first_frame_timeout,
            self.first_frame_retry,
            tuple(s.work_scope() for s in self.first_frame_retry.sources)
            if self.first_frame_retry
            else (),
            self.timeout_seconds,
            self.recovery,
            self.evidence_selection.identity if self.evidence_selection else None,
            tuple(s.work_scope() for s in self.sources),
        )

    def __post_init__(self) -> None:
        """Coalesce exact evidence copies only within this authorized request."""
        if len(self.sources) < 2 and self.evidence_selection is None:
            return
        # Preserve distinct IDs, slices, labels and the dynamic cache boundary.
        unique = dict.fromkeys((s, s.work_scope()) for s in self.sources)
        if len(unique) != len(self.sources):
            object.__setattr__(self, "sources", tuple(s for s, _ in unique))
        if self.evidence_selection is not None:
            from core.v1.services.agents.runtime.evidence_scope import (
                request_evidence_selection,
            )

            object.__setattr__(
                self, "evidence_selection", request_evidence_selection(self)
            )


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
    # Opaque provider thought parts / signatures for multi-turn continuity.
    reasoning_parts: tuple[tuple[str | None, bytes | None], ...] = field(
        default=(), repr=False, compare=False
    )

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


def reported_total(counts: Iterable[int | None]) -> int | None:
    """Return a complete total only when every contributing count is known."""
    total = 0
    for count in counts:
        if count is None:
            return None
        total += count
    return total


def combine_results(
    results: list[AIResult], output: BaseModel, started: float
) -> AIResult:
    """Combine parallel request measurements around one assembled typed output."""
    payload = output.model_dump_json()
    return replace(
        results[-1],
        output=output,
        input_token_count=reported_total(r.input_token_count for r in results),
        output_token_count=reported_total(r.output_token_count for r in results),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in results
        ),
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


def versioned_evidence_request(request: AIRequest) -> tuple[AIRequest, set[str]] | None:
    """Identify content-equivalent review inputs inside one authorized version.

    Only generated artifacts with a host-bound version index qualify. All other
    source IDs, the visible candidate, decisions and byte contents stay exact.
    """
    indexed = [s for s in request.sources if s.evidence_index is not None]
    versions = {s.evidence_index.version for s in indexed}
    if len(versions) != 1 or len({s.category for s in indexed}) != len(indexed):
        return None
    version = versions.pop()
    from config.v1.metiq_config import gemini_config

    def applies(families: frozenset[str]) -> bool:
        """Match a whole prompt family inside the selected project version."""
        return any(
            family == "*"
            or request.prompt_version == family
            or request.prompt_version.startswith(family + "-")
            for family in families
        )

    if not applies(
        gemini_config.GEMINI_DEPENDENCY_REUSE.get(version, frozenset())
    ) or applies(gemini_config.GEMINI_EXACT_REUSE_ONLY.get(version, frozenset())):
        return None
    dependencies = {str(s.artifact_id): s.dependency_digest() for s in indexed}
    if len(dependencies) != len(indexed):
        return None
    namespace = version
    if selection := request.evidence_selection:
        if selection.version != str(version) or any(
            row.state in {"unreadable", "unresolved"} for row in selection.selected
        ):
            return None
        # The projected source bytes can stay identical after an authority or
        # assignment change. Normalize generated IDs only inside that scope.
        namespace = uuid5(
            version,
            json.dumps(
                [
                    "projection-v2",
                    selection.reason,
                    selection.targets,
                    [
                        (s.kind, s.state, s.reason, s.locations)
                        for s in selection.selected
                    ],
                    [
                        (
                            s.kind,
                            dependencies.get(s.artifact_id, s.source_hash),
                            s.availability,
                        )
                        for s in selection.inventory
                        if s.availability != "eligible" or s.artifact_id in dependencies
                    ],
                    selection.decision_inventory,
                    selection.included_decisions,
                    selection.authority_identity,
                ]
            ),
        )
    identities = {}
    for source in indexed:
        index = source.evidence_index
        if index.artifact_id != source.artifact_id or index.kind != source.category:
            return None
        identities[source.artifact_id] = uuid5(
            namespace,
            f"review-input/{source.category}/{dependencies[str(source.artifact_id)]}",
        )
    sources = tuple(
        replace(s, artifact_id=identities[s.artifact_id])
        if s.evidence_index is not None
        else s
        for s in request.sources
    )
    return replace(request, sources=sources, evidence_selection=None), {
        str(key)[:8] for key in identities
    }


def source_identity(source: AISource) -> tuple[str, ...]:
    """Bind evidence identity to its exact bytes and visible metadata."""
    content = source.content
    return (
        str(source.artifact_id),
        source.category,
        source.display_name,
        source.media_type,
        *(("inline_data",) if isinstance(content, bytes) else ()),
        hashlib.sha256(
            content.encode() if isinstance(content, str) else content
        ).hexdigest(),
    )


@lru_cache(maxsize=128)
def _schema_contract(schema: type[BaseModel]) -> dict:
    """Reuse only the static schema used for deterministic request fingerprints."""
    return schema.model_json_schema()


def json_safe_asdict(value: AIMessage | AIResult) -> dict[str, object]:
    """Convert an AI message or result to a JSON-safe dict without thought bytes."""
    return {k: v for k, v in asdict(value).items() if k != "reasoning_parts"}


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
            {"selection": request.evidence_selection.identity}
            if request.evidence_selection is not None
            else {}
        ),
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
        **(
            {"candidate_reference_ids": request.candidate_reference_ids}
            if request.candidate_reference_ids
            else {}
        ),
        **(
            {"candidate_reference_pattern": request.candidate_reference_pattern}
            if request.candidate_reference_pattern
            else {}
        ),
        "instruction": request.system_instruction,
        "messages": [
            {k: v for k, v in json_safe_asdict(message).items() if v is not None}
            for message in request.messages
        ],
        "sources": [source_identity(source) for source in request.sources],
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
