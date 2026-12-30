"""Measure a projected request at the last provider-neutral boundary.

Only explicit stage selectors may discard evidence. Size bands are observations,
never an instruction to clip a required source, message or response schema.
"""

from time import perf_counter_ns

from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.contracts import AIRequest

_BUILD_COUNTS = {
    "build_target_bytes",
    "build_output_reserve_tokens",
    "build_prefix_bytes",
    "build_history_bytes",
    "build_history_budget_bytes",
    "build_projected_bytes",
    "build_request_bytes",
    "build_prepare_ms",
    "build_turn",
}
_LABELS = {
    "build_policy": {"observe", "targeted_v1"},
    "build_scope": {"target_met", "required_evidence_wider", "unscoped"},
}


def _range(request: AIRequest, stage: str) -> tuple[str, int, int]:
    """Classify by operation before stage so repairs and reviews remain distinct."""
    name = request.response_schema.__name__.lower()
    if "build_turn" in dict(request.request_trace) or "codingturn" in name:
        return "coding", 16000, 32000
    if any(key in name for key in ("repair", "patch", "correction")):
        return "repair", 4000, 8000
    if any(
        key in name for key in ("route", "routing", "classification", "chat", "intent")
    ):
        return "routing", 2000, 4000
    if "review" not in name and stage in {
        "requirements",
        "test_cases",
        "data_mapping",
        "cases",
        "data_mapping_feasibility",
    }:
        return "group", 6000, 12000
    return "shared", 12000, 24000


def sanitized_request_trace(request: AIRequest) -> dict[str, int | str]:
    """Admit host counters and fixed policy labels, never arbitrary strings."""
    result = {}
    for key, value in request.request_trace:
        if (
            key in _BUILD_COUNTS
            and type(value) is int
            and 0 <= value < 2**63
            or isinstance(value, str)
            and value in _LABELS.get(key, ())
        ):
            result[key] = value
    return result


def request_profile(request: AIRequest, stage: str) -> dict:
    """Record verified identities, controlled labels and numeric sizes only."""
    started = perf_counter_ns()
    components = payload_components(request)
    total = sum(components.values())
    kind, low, high = _range(request, stage)
    result = dict(
        **components,
        request_bytes=total,
        request_kind=kind,
        trial_min_tokens=low,
        trial_max_tokens=high,
        output_reserve_tokens=request.max_output_tokens,
        input_size_band="binary"
        if any(isinstance(s.content, bytes) for s in request.sources)
        else "below"
        if total < 3 * low
        else "within"
        if total <= 3 * high
        else "wider",
    )
    if result["input_size_band"] == "wider":
        result["size_reason"] = "retain_required_scope"
    result.update(sanitized_request_trace(request))
    if result["output_reserve_tokens"] is None:
        result["output_reserve_tokens"] = result.get("build_output_reserve_tokens")
    selection = request.evidence_selection
    if selection is not None:
        result["evidence_selection"] = selection.trace_summary()
    result["preflight_us"] = (perf_counter_ns() - started) // 1000
    return result


def finish_profile(row: dict) -> None:
    """Distinguish output validation from independent business approval."""
    incoming, cached = row.get("input_tokens"), row.get("cached_input_tokens")
    known = (
        isinstance(incoming, int)
        and isinstance(cached, int)
        and 0 <= cached <= incoming
    )
    row["uncached_input_tokens"] = incoming - cached if known else None
    row["cache_usage_known"] = known
    row["usage_complete"] = isinstance(incoming, int) and isinstance(
        row.get("output_tokens"), int
    )
    row["physical_sends"] = (
        row.get("generation_http_attempts") if row["dispatched"] else 0
    )
    row["output_validation"] = (
        "accepted"
        if row["status"] == "completed"
        else "rejected"
        if "validation" in row
        else "unconfirmed"
    )
    if isinstance(incoming, int):
        row["above_trial_range"] = incoming > row["trial_max_tokens"]
    if row.get("background"):
        row["speculation"] = "discarded" if row["status"] == "failed" else "prepared"
