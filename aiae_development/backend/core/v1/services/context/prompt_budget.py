"""Token-aware prompt budgeting, priority compaction, and hard-cap enforcement.

Counts system instruction, sources, messages, response schema, framing, and
output/reasoning reserves. Compacts lower-priority non-authoritative context
with explicit omission markers before failing closed when pinned evidence alone
cannot fit.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from math import ceil

from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from utils.v1.errors import ProviderUnavailableError

_DEFAULT_BYTES_PER_TOKEN = 3.2
_TRIMMABLE_SOURCE_CATEGORIES = frozenset(
    {
        "saved_build_candidate",
        "prior_draft",
        "previous_draft",
        "advisory_context",
    }
)


@dataclass(frozen=True, slots=True)
class TokenBudget:
    """Explicit input, output, and reasoning reserve allowances for one call."""

    max_input_tokens: int
    output_reserve_tokens: int = 8_192
    reasoning_reserve_tokens: int = 0
    bytes_per_token: float = _DEFAULT_BYTES_PER_TOKEN

    def available_input_bytes(self) -> int:
        """Return max byte allowance for serialized input after reserves."""
        usable = (
            self.max_input_tokens
            - self.output_reserve_tokens
            - self.reasoning_reserve_tokens
        )
        return max(0, int(usable * self.bytes_per_token))


def estimate_tokens(
    byte_count: int, *, bytes_per_token: float = _DEFAULT_BYTES_PER_TOKEN
) -> int:
    """Estimate token count conservatively from UTF-8 byte length."""
    if byte_count <= 0:
        return 0
    return ceil(byte_count / max(1.0, bytes_per_token))


def measure_request_tokens(
    request: AIRequest, *, bytes_per_token: float = _DEFAULT_BYTES_PER_TOKEN
) -> dict[str, int]:
    """Break down estimated tokens across every serialized request component."""
    components = payload_components(request)
    breakdown = {
        "instruction": estimate_tokens(
            components["instruction_bytes"], bytes_per_token=bytes_per_token
        ),
        "sources": estimate_tokens(
            components["source_bytes"], bytes_per_token=bytes_per_token
        ),
        "messages": estimate_tokens(
            components["message_bytes"], bytes_per_token=bytes_per_token
        ),
        "schema": estimate_tokens(
            components["schema_bytes"], bytes_per_token=bytes_per_token
        ),
        "framing": estimate_tokens(
            components["framing_bytes"], bytes_per_token=bytes_per_token
        ),
        "total_bytes": sum(components.values()),
    }
    breakdown["total_tokens"] = estimate_tokens(
        breakdown["total_bytes"], bytes_per_token=bytes_per_token
    )
    return breakdown


def _is_authoritative(message: AIMessage) -> bool:
    """Never drop formal answers, decision records, or revision targets."""
    return bool(
        message.decision_records
        or message.questions_with_replies
        or message.revision_target
    )


def _message_bytes(message: AIMessage) -> int:
    """Return UTF-8 byte size of one message's visible text."""
    return len(message.text.encode("utf-8"))


def _trim_text(text: str, keep_bytes: int) -> str:
    """Keep the head and tail of a long non-authoritative message."""
    encoded = text.encode("utf-8")
    if len(encoded) <= keep_bytes:
        return text
    if keep_bytes < 160:
        return "[omitted to fit token budget]"
    marker_reserve = 72
    usable = max(64, keep_bytes - marker_reserve)
    head = encoded[: usable // 2].decode("utf-8", errors="ignore")
    tail = encoded[-(usable // 2) :].decode("utf-8", errors="ignore")
    omitted = max(0, len(text) - len(head) - len(tail))
    return f"{head}\n[... {omitted} chars omitted to fit token budget ...]\n{tail}"


def compact_messages_to_budget(
    messages: Sequence[AIMessage], max_bytes: int
) -> tuple[AIMessage, ...]:
    """Deduplicate and evict low-priority older messages while keeping decisions."""
    items = list(messages)
    if sum(_message_bytes(m) for m in items) <= max_bytes:
        return tuple(items)
    latest_user_idx = next(
        (i for i in range(len(items) - 1, -1, -1) if items[i].role == "user"),
        len(items) - 1,
    )
    # 1. Deduplicate exact repeated non-authoritative messages (keep newest copy).
    seen_non_auth: set[tuple[str, str]] = set()
    deduped: list[tuple[int, AIMessage]] = []
    for idx in range(len(items) - 1, -1, -1):
        msg = items[idx]
        if idx == latest_user_idx or _is_authoritative(msg):
            deduped.append((idx, msg))
            continue
        key = (msg.role, msg.text)
        if key in seen_non_auth:
            continue
        seen_non_auth.add(key)
        deduped.append((idx, msg))
    deduped.reverse()
    result = [msg for _, msg in deduped]
    latest_user_idx = next(
        (i for i in range(len(result) - 1, -1, -1) if result[i].role == "user"),
        len(result) - 1,
    )
    total = sum(_message_bytes(m) for m in result)
    if total <= max_bytes:
        return tuple(result)
    # 2. Trim oldest non-authoritative messages to compact head/tail summaries.
    for idx, msg in enumerate(result):
        if total <= max_bytes:
            break
        if idx == latest_user_idx or _is_authoritative(msg):
            continue
        before = _message_bytes(msg)
        if before <= 240:
            continue
        trimmed = _trim_text(msg.text, 240)
        after = len(trimmed.encode("utf-8"))
        if after < before:
            result[idx] = replace(msg, text=trimmed, reasoning_parts=())
            total -= before - after
    if total <= max_bytes:
        return tuple(result)
    # 3. Drop oldest non-authoritative messages if still over budget.
    kept: list[AIMessage] = []
    for idx, msg in enumerate(result):
        if total > max_bytes and idx != latest_user_idx and not _is_authoritative(msg):
            total -= _message_bytes(msg)
            continue
        kept.append(msg)
    return tuple(kept)


def fit_request_budget(request: AIRequest, budget: TokenBudget) -> AIRequest:
    """Fit a request inside its token budget without dropping authoritative inputs."""
    allowed = budget.available_input_bytes()
    components = payload_components(request)
    total = sum(components.values())
    if total <= allowed:
        return request
    fixed = (
        components["instruction_bytes"]
        + components["schema_bytes"]
        + components["framing_bytes"]
        + components["source_bytes"]
    )
    msg_allowance = max(0, allowed - fixed)
    messages = compact_messages_to_budget(request.messages, msg_allowance)
    candidate = replace(request, messages=messages)
    components = payload_components(candidate)
    total = sum(components.values())
    if total <= allowed:
        return candidate
    # Only lower-priority non-cacheable or superseded sources may be trimmed.
    sources = list(candidate.sources)
    excess = total - allowed
    for idx in range(len(sources)):
        if excess <= 0:
            break
        source = sources[idx]
        if (
            not isinstance(source.content, str)
            or (
                source.cacheable
                and source.category not in _TRIMMABLE_SOURCE_CATEGORIES
            )
        ):
            continue
        before = len(source.content.encode("utf-8"))
        keep = max(256, before - excess)
        if keep >= before:
            continue
        trimmed = _trim_text(source.content, keep)
        after = len(trimmed.encode("utf-8"))
        if after < before:
            sources[idx] = replace(source, content=trimmed)
            excess -= before - after
    fitted = replace(candidate, sources=tuple(sources))
    if sum(payload_components(fitted).values()) > allowed:
        raise ProviderUnavailableError("source_evidence_too_dense")
    return fitted


def require_message_budget(messages: Iterable[AIMessage], max_bytes: int) -> None:
    """Reject an oversized message set before it reaches a model provider."""
    if sum(len(message.text.encode("utf-8")) for message in messages) > max_bytes:
        raise ProviderUnavailableError("source_evidence_too_dense")


__all__ = [
    "TokenBudget",
    "compact_messages_to_budget",
    "estimate_tokens",
    "fit_request_budget",
    "measure_request_tokens",
    "require_message_budget",
]
