"""Observe actual calls and steps without logging prompts, secrets or source
content.

Logical model invocations and progress intervals are measured for each request.
Numeric measurements are emitted for durable replay and persisted within the
project version.
"""

import asyncio
import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import asynccontextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from math import ceil
from statistics import median
from time import perf_counter
from uuid import UUID, uuid4

from langgraph.config import get_config, get_stream_writer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.budget import (
    ProjectBudget,
    charged_output,
    payload_components,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    ProviderMeter,
    request_digest,
    request_metrics,
)
from core.v1.services.agents.runtime.model_deadlines import request_limit, request_watch
from core.v1.services.agents.runtime.model_routes import (
    TRANSPORT_ERRORS,
    Dispatch,
    ModelHealth,
    RoutedProvider,
)
from core.v1.services.agents.runtime.model_work import (
    ModelWork,
    PendingPreparations,
    logical_request,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import (
    ModelSlots,
    SpareCapacity,
    preparation_joined,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArchitectureSubjectReview,
    ArtifactQualityReview,
    IndexedReview,
    PassageReview,
    ScopedRepairReview,
    SubjectReview,
)
from core.v1.services.agents.runtime.request_policy import (
    finish_profile,
    request_profile,
)
from core.v1.services.agents.runtime.stage_time import stage_remaining_ms
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    retry_feedback,
)
from core.v1.services.agents.runtime.transitions import current_step
from core.v1.services.telemetry.calibration import (
    MIN_SAMPLES,
    ExecutionProfile,
    calibrate_stream,
    summarize,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.bytes_reader import BytesAsyncReader
from model.database.v1 import Execution
from utils.v1.errors import ProviderUnavailableError

# A scheduling estimate for an unseen output shape under an opt-in allowance.
# Large allocations leave provider-native response capacity unchanged.
_COLD_OUTPUT_RESERVE = 65536


def _prompt_version_key(version: str | None) -> str | None:
    """Bound the lookup key and retain the full version in result_summary."""
    limit = Execution.prompt_version.type.length
    if version is None or len(version) <= limit:
        return version
    digest = hashlib.sha256(version.encode()).hexdigest()
    return f"{version[: limit - len(digest) - 1]}~{digest}"


def canonical_stage(value: str) -> str:
    """Group model nodes and progress events under one lifecycle stage."""
    key = value.removesuffix("_agent").removesuffix("_decision_gate")
    return {
        "clarification": "context",
        "prepare_context": "context",
        "prepare_requirements": "requirements",
        "prepare_test_cases": "test_cases",
        "prepare_prototype": "interactive_prototype",
        "understanding": "context",
        "context_package": "context",
        "data_sources": "data_design",
        "mapping": "data_design",
        "flow": "data_design",
        "model": "data_design",
        "data_mapping": "data_design",
        "prepare_data_mapping": "data_design",
        "data_flow": "data_design",
        "data_model": "data_design",
        "entity_relationship": "data_design",
        "architecture": "solution_design",
        "prototype": "interactive_prototype",
        "synthetic_data": "synthetic_data",
        "application_testing": "test",
        "final_tests": "test",
        "handover": "test",
    }.get(key, key)


class WorkflowObservations:
    """Keep safe records for synchronous persistence and durable event replay."""

    def __init__(self, history: Iterable[Mapping[str, object]] = ()) -> None:
        """Create one request-local journal; no cross-user mutable global state."""
        self.budget: ProjectBudget | None = None
        self.rows = []
        # Historical timings are calibration inputs only. Never replay them as
        # new usage, recovery attempts or project-budget charges.
        self._timings: dict[str, Mapping[str, object]] = {}
        self.attempts = Counter()
        self.steps = {}
        self.recovery_calls: Counter[str] = Counter()
        self.seen_requests: Counter[tuple[str, str]] = Counter()
        self.repeated_defects: dict[tuple[str, str], tuple[str, int]] = {}
        self.schema_failures: dict[tuple[str, str], dict] = {}
        self.interruptions: Counter[tuple[str, str]] = Counter()
        self.interrupted_ms: Counter[tuple[str, str]] = Counter()
        self.first_frame_stalls: set[tuple[str, str]] = set()
        self.stage_started: dict[str, float] = {}
        self.task_calls: Counter[str] = Counter()
        self.task_ms: Counter[str] = Counter()
        self.tokens = 0
        self.unknown_calls = 0
        self.unconfirmed_tokens = 0
        self._reserved = 0
        self._budget = asyncio.Condition()
        self._peak: dict[tuple[str, str], tuple[int, int]] = {}
        for row in history:
            self._record_timing(row)
            self.charge(row)
            if isinstance(task := row.get("build_task"), str):
                self.task_calls[task] += 1
            scope, digest = row.get("recovery_scope"), row.get("input_hash")
            if isinstance(scope, str) and isinstance(digest, str):
                self._count_request(scope, digest, row.get("recovery") is True)
        self.started = perf_counter()
        self.failure_evidence: tuple[ArtifactStorage, str] | None = None

    def charge(self, row: Mapping[str, object]) -> None:
        """Account reported usage once per physical call, including failed replies."""
        for key in ("input_tokens", "output_tokens"):
            amount = row.get(key)
            if isinstance(amount, int) and amount > 0:
                self.tokens += amount

        if row.get("kind") != "model_request":
            return
        # Only this run's durable events are charged. Calibration history
        # from other runs must never burn a new attempt or its time budget.
        if (
            (node := row.get("node"))
            and node not in self.stage_started
            and (stamp := row.get("started_at"))
        ):
            age = datetime.now(UTC) - datetime.fromisoformat(stamp)
            self.stage_started[node] = perf_counter() - max(0, age.total_seconds())
        if (scope := row.get("recovery_scope")) and (digest := row.get("input_hash")):
            identity = (scope, digest)
            if row.get("timeout_origin") == "first_frame":
                self.first_frame_stalls.add(identity)
            elif row.get("status") != "running":
                self.first_frame_stalls.discard(identity)
            if row.get("status") == "completed" or row.get("schema_defect_hash"):
                self.interruptions.pop(identity, None)
                self.interrupted_ms.pop(identity, None)
                previous, count = self.repeated_defects.pop(identity, ("", 0))
                self.schema_failures.pop(identity, None)
                validation = row.get("validation")
                if (
                    row.get("schema_defect_hash")
                    and not row.get("retry_stopped")
                    and isinstance(validation, dict)
                ):
                    self.schema_failures[identity] = validation
                defect = row.get("schema_defect_hash") or row.get("defect_hash")
                if isinstance(defect, str) and defect:
                    self.repeated_defects[identity] = (
                        defect,
                        count + 1 if defect == previous else 1,
                    )
            elif row.get("retry_stopped"):
                self.interruptions[identity] = 2
            elif row.get("status") == "running" or (
                row.get("error_code") in TRANSPORT_ERRORS
                and row.get("dispatched") is not False
            ):
                self.interruptions[identity] += 1
                if row.get("status") != "running":
                    self.interrupted_ms[identity] += row.get("latency_ms", 0)
        latency = row.get("latency_ms")
        if isinstance(task := row.get("build_task"), str) and isinstance(latency, int):
            self.task_ms[task] += latency
        incoming, outgoing = row.get("input_tokens"), row.get("output_tokens")
        if not isinstance(incoming, int) or not isinstance(outgoing, int):
            self.unknown_calls += 1
            reserved = row.get("reserved_tokens")
            if isinstance(reserved, int):
                known = sum(n for n in (incoming, outgoing) if isinstance(n, int))
                self.unconfirmed_tokens += max(0, reserved - known)
            return
        measured = charged_output(row, incoming, outgoing)
        self.tokens += measured - outgoing
        key = str(row.get("model")), str(row.get("step"))
        prior = self._peak.get(key, (0, 0))
        self._peak[key] = max(incoming, prior[0]), max(measured, prior[1])

    @asynccontextmanager
    async def reserve(
        self, request: AIRequest, step: str
    ) -> AsyncIterator[tuple[int, AIRequest]]:
        """Share remaining tokens across callers and restore prior usage."""
        ceiling = agent_run_config.AIAE_AGENT_TOKEN_LIMIT
        if ceiling is None:
            yield 0, request
            return
        size = len(request.system_instruction.encode()) + sum(
            len(m.text.encode()) for m in request.messages
        )
        size += sum(
            len(s.content.encode() if isinstance(s.content, str) else s.content)
            for s in request.sources
        )
        async with self._budget:
            while True:
                remaining = ceiling - self.tokens - self.unconfirmed_tokens
                peak = self._peak.get((request.model, step))
                incoming = max((size + 2) // 3, peak[0] if peak else 0)
                # Learn from one cold call per response shape. Reconcile usage
                # before waking waiters and reserve room for output variation.
                output = (
                    max(1, (peak[1] * 5 + 3) // 4)
                    if peak
                    else min(remaining - incoming, _COLD_OUTPUT_RESERVE)
                )
                if peak:
                    # Leave burst capacity for larger responses of the same shape.
                    spare = remaining - incoming - output
                    slots = max(1, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)
                    output += min(
                        max(0, _COLD_OUTPUT_RESERVE - output), max(0, spare) // slots
                    )
                if request.max_output_tokens is not None:
                    output = min(output, request.max_output_tokens)
                reserved = incoming + output
                if output < 1 or reserved > remaining:
                    raise ProviderUnavailableError(
                        "agent_token_limit",
                        message="Insufficient token allowance for the next request.",
                    )
                if self._reserved + reserved <= remaining:
                    self._reserved += reserved
                    break
                await self._budget.wait()
        try:
            # Leave high allowances at provider capacity instead of sending a
            # potentially unsupported value as an explicit generation parameter.
            yield (
                reserved,
                (
                    replace(request, max_output_tokens=output)
                    if output < _COLD_OUTPUT_RESERVE
                    else request
                ),
            )
        finally:
            async with self._budget:
                self._reserved -= reserved
                self._budget.notify_all()

    def _count_request(self, scope: str, digest: str, recovery: bool) -> None:
        """Count repeated requests against the stage's recovery budget."""
        if recovery or (scope, digest) in self.seen_requests:
            self.recovery_calls[scope] += 1
        self.seen_requests[scope, digest] += 1

    def admit_request(self, scope: str, digest: str, recovery: bool) -> None:
        """Share recovery across a stage or a single approved Build task."""
        limit = agent_run_config.AIAE_AGENT_TOKEN_LIMIT
        if limit is not None and self.tokens >= limit:
            raise ProviderUnavailableError(
                "agent_token_limit", message="This run reached its model token limit."
            )
        if (
            self.seen_requests[scope, digest]
            >= agent_run_config.AIAE_IDENTICAL_REQUEST_LIMIT
        ):
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="The same request repeated without new input.",
            )
        if (
            self.repeated_defects.get((scope, digest), ("", 0))[1]
            >= agent_run_config.AIAE_IDENTICAL_DEFECT_LIMIT
        ):
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="The same request reached the limit for identical defects. "
                "Correct the reported field or evidence before retrying.",
            )
        if (recovery or (scope, digest) in self.seen_requests) and self.recovery_calls[
            scope
        ] >= agent_run_config.AIAE_STAGE_RECOVERY_LIMIT:
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="Automatic repair paused after reaching the stage retry limit.",
            )
        self._count_request(scope, digest, recovery)

    def remaining(
        self, request: AIRequest, node: str, scope: str, digest: str
    ) -> float:
        """Two transport attempts share one time allowance across worker leases."""
        key = (scope, digest)
        left = request_limit(request) - self.interrupted_ms[key] / 1000
        now = perf_counter()
        start = self.stage_started.setdefault(node, now)
        if seconds := agent_run_config.AIAE_MODEL_STAGE_SECONDS.get(node):
            left = min(left, seconds - (now - start))
        if self.interruptions[key] >= 2 or left <= 0:
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="Model attempts or processing time exhausted for this step.",
            )
        return left

    async def drain(self, pending: PendingPreparations, *, completed: bool) -> None:
        """Separate time spent joining or cancelling work from model durations."""
        if not pending.tasks and pending.mapping is None:
            return
        active = sum(not task.done() for task in pending.tasks.values())
        if pending.mapping and not pending.mapping[1].done():
            active += 1
        start, at = perf_counter(), datetime.now(UTC)
        drained = False
        try:
            await pending.drain(completed=completed)
            drained = True
        finally:
            if active:
                self.rows.append(
                    {
                        "id": str(uuid4()),
                        "kind": "preparation_drain",
                        "stage": "workflow",
                        "step": "preparation_drain",
                        "status": "completed" if drained else "failed",
                        "mode": "join" if completed else "cancel",
                        "active_at_start": active,
                        "latency_ms": int((perf_counter() - start) * 1000),
                        "started_at": at.isoformat(),
                        "completed_at": datetime.now(UTC).isoformat(),
                    }
                )

    def progress(self, data: dict) -> None:
        """Close a measured step on completion/advance, never infer correctness."""
        if data.get("observation"):
            row = data["observation"]
            if not any(r["id"] == row["id"] for r in self.rows):
                self.rows.append(row)
            return
        stage, step = data.get("stage"), data.get("step")
        stage = canonical_stage(stage) if stage else stage
        if not stage or not step:
            return
        key = (stage, step, data.get("task_id"), data.get("attempt"))
        now = perf_counter()
        for old in list(self.steps):
            if old[0] == stage and old[2] == key[2] and old != key:
                self.finish_step(old, now, "advanced")
        if key not in self.steps:
            self.steps[key] = (now, datetime.now(UTC), str(uuid4()))
        if data.get("status") in {"completed", "failed", "cancelled"}:
            self.finish_step(key, now, data["status"])

    def finish_step(
        self, key: tuple[str, str, str | None, int | None], now: float, status: str
    ) -> None:
        """Record wall time for an observed progress interval."""
        start, at, identity = self.steps.pop(key)
        self.rows.append(
            {
                "id": identity,
                "kind": "step",
                "stage": key[0],
                "step": key[1],
                **({"task_id": key[2]} if key[2] else {}),
                **({"attempt": key[3]} if key[3] is not None else {}),
                "status": status,
                "latency_ms": int((now - start) * 1000),
                "started_at": at.isoformat(),
                "completed_at": datetime.now(UTC).isoformat(),
                "accuracy": None,
                "accuracy_basis": "not_measured",
            }
        )

    def _record_timing(self, row: Mapping[str, object]) -> None:
        """Keep only finished model work, once per observed request."""
        if (
            row.get("kind") == "model_request"
            and isinstance(identity := row.get("id"), str)
            and (
                row.get("status") == "completed"
                or row.get("error_code")
                in {
                    "provider_timeout",
                    "provider_invalid_request",
                    "provider_invalid_response",
                    "provider_output_truncated",
                }
            )
        ):
            self._timings[identity] = row

    async def load_timings(
        self, session: AsyncSession, system_id: UUID, version_id: UUID
    ) -> None:
        """Seed a worker from the current project's recent durable measurements."""
        results = await session.scalars(
            select(Execution.result_summary)
            .where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.run_type == "workflow_observation",
                Execution.model_name.is_not(None),
            )
            .order_by(Execution.started_at.desc(), Execution.id.desc())
            .limit(256)
        )
        recovery = self._timings
        self._timings = {}
        for content in reversed(results.all()):
            try:
                row = json.loads(content)
            except ValueError, TypeError:
                continue
            # Recovery contains the whole current job in event order. If its
            # tail also appears in this capped query, dict.update would leave
            # those newest entries before older recovery-only samples.
            if isinstance(row, dict) and not (
                isinstance(row.get("id"), str) and row["id"] in recovery
            ):
                self._record_timing(row)
        self._timings.update(recovery)

    def resume_silent_requests(self) -> None:
        """Reuse the latest first-frame signal on an explicit retry or recheck."""
        seen = set(self.seen_requests)
        for row in reversed(self._timings.values()):
            identity = row.get("recovery_scope"), row.get("input_hash")
            if (
                not all(isinstance(value, str) for value in identity)
                or identity in seen
            ):
                continue
            seen.add(identity)
            # A peer failure can cancel the second send. Only an exact request
            # with an explicit FirstFrameRetry uses the signal. Leave the new
            # run's usage, time and attempt counters independent.
            if row.get("timeout_origin") == "first_frame":
                self.first_frame_stalls.add(identity)

    def profile(self, request: AIRequest, route: str) -> ExecutionProfile:
        """Limit policy decisions to the current step and measured request shape."""
        node = preparation_scope.get() or _active_node()
        target = dict(
            **payload_components(request),
            node=node,
            stage=canonical_stage(node),
            step=request.response_schema.__name__,
            model=request.model,
            route=route,
            thinking_level=request.thinking_level,
            prompt_version=request.prompt_version,
        )
        return summarize(reversed(self._timings.values()), target)

    def deadline(self, request: AIRequest, row: dict) -> float:
        """Estimate a soft progress checkpoint. It must never cancel generation."""
        ceiling = request_limit(request)
        samples = calibrate_stream(reversed(self._timings.values()), row, ceiling)
        # One premature timeout cancels sibling QA partitions. A handful of
        # short suites cannot estimate the slow tail of a parallel batch.
        partitioned = "/qa-" in (request.recovery_task or "")
        if len(samples) < MIN_SAMPLES:
            return ceiling
        recent = sorted(samples)
        if row.get("stage_remaining_ms") is not None:
            # A forecast is evidence for tuning, never proof that a required
            # review cannot finish. Only the actual stage clock cancels work.
            row["matched_requests"] = len(recent)
            row["median_request_ms"] = median(recent)
            row["median_fits_stage"] = (
                row["stage_remaining_ms"] >= row["median_request_ms"]
            )
        tail_ms = recent[-1] if partitioned else recent[ceil(len(recent) * 0.95) - 1]
        margin = 1.75 if partitioned and len(samples) < 20 else 1.25
        return min(ceiling, max(30, ceil(tail_ms * margin / 1000)))

    def discard_preparation(self) -> None:
        """Attribute abandoned calls to the original attempt, keeping usage intact."""
        for row in self.rows:
            if row.get("kind") == "model_request" and row.get("background"):
                row["speculation"] = "discarded"

    async def persist(
        self,
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        correlation_id: UUID,
    ) -> None:
        """Save safe observations in existing scoped execution records."""
        for key in list(self.steps):
            self.finish_step(key, perf_counter(), "ended")
        ids = {UUID(row["id"]) for row in self.rows}
        existing = (
            set(
                await session.scalars(select(Execution.id).where(Execution.id.in_(ids)))
            )
            if ids
            else set()
        )
        for row in self.rows:
            identity = row["id"]
            if UUID(identity) in existing:
                continue
            session.add(
                Execution(
                    id=UUID(identity),
                    system_id=system_id,
                    system_version_id=version_id,
                    run_type="workflow_observation",
                    agent_key=row["stage"][:80],
                    step_key=row["step"][:100],
                    status="failed" if row["status"] == "failed" else "succeeded",
                    provider_key=row.get("provider"),
                    model_name=row.get("model"),
                    prompt_version=_prompt_version_key(row.get("prompt_version")),
                    latency_ms=row["latency_ms"],
                    retry_count=row.get("retry_count", 0),
                    input_token_count=row.get("input_tokens"),
                    output_token_count=row.get("output_tokens"),
                    input_hash=row.get("input_hash"),
                    output_hash=row.get("output_hash"),
                    started_at=datetime.fromisoformat(row["started_at"]),
                    completed_at=datetime.fromisoformat(row["completed_at"]),
                    correlation_id=correlation_id,
                    result_summary=json.dumps(row),
                )
            )
            existing.add(UUID(identity))
        await session.commit()


# Each durable workflow gets its own journal and adaptive limit. The worker
# supplies a shared ceiling so extra project lanes cannot multiply model traffic.
workflow_slots: ContextVar[asyncio.Semaphore | ModelSlots | SpareCapacity | None] = (
    ContextVar("workflow_slots", default=None)
)


def _active_node() -> str:
    """Identify the graph node associated with the current observation."""
    if step := current_step.get():
        return step.name
    try:
        return get_config().get("metadata", {}).get("langgraph_node", "generation")
    except RuntimeError:
        return "generation"


def record_preparation_reuse(stage: str) -> None:
    """Record an accepted handoff as a milestone without charging another call."""
    _record_event(stage, "prepared_result", "reuse", "Reused the prepared draft")


def record_review_reuse(*, equivalent: bool) -> None:
    """Count a validated cached verdict independently of provider prompt caching."""
    _record_event(
        canonical_stage(preparation_scope.get() or _active_node()),
        "equivalent_review" if equivalent else "exact_review",
        "model_dispatch_reused",
        "Rechecked the saved review against the current evidence",
    )


def record_build_reuse(step: str, *, test_execution: bool = False) -> None:
    """Count an actual bypass of a model dispatch or measured test execution."""
    kind = "test_execution_reused" if test_execution else "model_dispatch_reused"
    message = (
        "Reused a verified check" if test_execution else "Reused verified model output"
    )
    _record_event("build", step, kind, message)


def record_mapping_validation(rules: frozenset[str]) -> None:
    """Record failed checks without sending evidence or charging a model call."""
    _record_event(
        "data_mapping",
        "feasibility",
        "local_validation",
        "Feasibility checks found issues",
        rules=rules,
    )


def _record_event(
    stage: str,
    step: str,
    kind: str,
    message: str,
    *,
    rules: frozenset[str] = frozenset(),
) -> None:
    """Persist an idempotent numeric observation without charging model tokens."""
    active = current_step.get()
    try:
        writer = active.stream_writer if active else get_stream_writer()
    except RuntimeError:
        return
    now = datetime.now(UTC).isoformat()
    row = {
        "id": str(uuid4()),
        "kind": kind,
        "stage": stage,
        "step": step,
        "status": "completed",
        "started_at": now,
        "completed_at": now,
        "latency_ms": 0,
    }
    if rules:
        row["validation_rules"] = sorted(rules)
    writer(
        {
            "kind": "workflow_observation",
            "stage": stage,
            "step": row["step"],
            "status": "completed",
            "message": message,
            "observation": row,
        }
    )


class ObservedProvider:
    """Wrap every logical model request, including reviewers, retries and failures."""

    def __init__(
        self,
        provider: AIProvider,
        journal: WorkflowObservations,
        *,
        one_dispatch: bool = False,
        capacity: int | None = None,
    ) -> None:
        """Reuse the already authorized provider; do not own its lifetime."""
        self.provider, self.journal = provider, journal
        self._capacity = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        if capacity is not None:
            self._capacity = min(self._capacity, max(1, capacity))
        self._remaining_dispatches = 1 if one_dispatch else None
        self._healthy = 0
        self._slots = ModelSlots(self._capacity)
        self._work = ModelWork()
        self._health = defaultdict(ModelHealth)
        self.route_identity = getattr(provider, "route_identity", None)

    @property
    def concurrency_limit(self) -> int:
        """Expose the current admission limit to callers scheduling optional work."""
        return self._slots.limit

    async def generate(self, request: AIRequest) -> AIResult:
        """Share structured work across callers within this node only."""
        node = preparation_scope.get() or _active_node()
        return await self._work.run(
            node,
            request,
            self._generate,
            on_shared=lambda: _record_event(
                canonical_stage(node),
                "concurrent_request",
                "model_dispatch_reused",
                "Reused the concurrent model result",
            ),
        )

    async def generate_stream(
        self, request: AIRequest, on_text: Callable[[str], None]
    ) -> AIResult:
        """Forward reply chunks through the observed provider boundary."""
        return await self._work.run(
            preparation_scope.get() or _active_node(),
            request,
            lambda current: self._generate(current, on_text),
            share=False,
        )

    async def _generate(
        self, request: AIRequest, on_text: Callable[[str], None] | None = None
    ) -> AIResult:
        """Bound nested fan-out across a workflow, including streaming and retries."""
        if self._remaining_dispatches is not None:
            if self._remaining_dispatches == 0:
                raise ProviderUnavailableError("agent_task_limit")
            self._remaining_dispatches -= 1
        queued = perf_counter()
        await self._slots.acquire()
        limit = self._slots.limit
        health = None
        try:
            attempt = Dispatch.select(
                self.provider,
                request,
                preparation_scope.get() or _active_node(),
                self.journal.interrupted_ms,
                self._health,
            )
            # Select the route and enforce the retry ceiling against the original
            # logical request. Meter the evidence actually sent on the second call.
            retry_hash = None
            retry = request.first_frame_retry
            if (
                retry
                and (attempt.scope, attempt.digest) in self.journal.first_frame_stalls
            ):
                request = replace(
                    request, sources=retry.sources, thinking_level=retry.thinking_level
                )
                retry_hash = request_digest(request, self.provider)
            elif on_text is None and (
                failure := self.journal.schema_failures.get(
                    (attempt.scope, attempt.digest)
                )
            ):
                # Only enrich a retry the caller already requested. A changed
                # draft, task or schema has a different logical identity.
                if feedback := retry_feedback(request.response_schema, failure):
                    request = replace(
                        request,
                        recovery=True,
                        messages=(*request.messages, AIMessage("user", feedback)),
                    )
                    retry_hash = request_digest(request, self.provider)
            request = attempt.route.resolve(request)
            step = (
                "ArtifactQualityReview"
                if request.response_schema in (SubjectReview, ArchitectureSubjectReview)
                else request.response_schema.__name__
            )
            shared = workflow_slots.get()
            if self._remaining_dispatches is not None and isinstance(
                shared, SpareCapacity
            ):
                shared = shared.immediately()
            async with (
                self.journal.reserve(request, step) as (reserved, bounded),
                shared or nullcontext(),
            ):
                health = attempt.health
                completed, interrupted = health.completions, health.interruptions
                result = await self._measure(
                    request,
                    on_text,
                    queued,
                    limit,
                    bounded,
                    reserved,
                    step,
                    attempt,
                    retry_hash,
                )
        except ProviderUnavailableError as error:
            # A slow first frame can outlive an entire wave of successful
            # requests. Only exempt an isolated stall on that same route.
            # Keep the circuit breaker, retry bounds and admission cap intact.
            isolated = (
                health is not None
                and error.error_code == "provider_timeout"
                and error.first_frame_timeout
                and not (error.retry_after_seconds or error.retry_stopped)
                and health.interruptions == interrupted + 1
                and health.completions - completed >= max(2, limit - 1)
                and not health.blocked()
            )
            if error.error_code in TRANSPORT_ERRORS and not isolated:
                # One burst of concurrent failures should shrink the window once.
                self._slots.limit = min(self._slots.limit, max(1, limit // 2))
                self._healthy = 0
            raise
        else:
            if self._slots.limit == limit and limit < self._capacity:
                self._healthy += 1
                if self._healthy >= max(4, limit):
                    self._healthy = 0
                    self._slots.limit += 1
                    self._slots._changed.set()
            return result
        finally:
            self._slots.release()

    async def _measure(
        self,
        request: AIRequest,
        on_text: Callable[[str], None] | None,
        queued: float,
        limit: int,
        bounded: AIRequest,
        reserved: int,
        step: str,
        attempt: Dispatch,
        retry_hash: str | None = None,
    ) -> AIResult:
        """Emit only allow-listed metadata for model observations."""
        node, scope, digest = attempt.node, attempt.scope, attempt.digest
        target, health = attempt.route.provider, attempt.health
        stage = canonical_stage(node)
        try:
            active = current_step.get()
            writer = active.stream_writer if active else get_stream_writer()
        except RuntimeError:

            def writer(_event: dict) -> None:
                """Discard stream events when running outside a streaming controller."""

        pending = pending_preparations.get()
        preparation = preparation_scope.get()
        if pending and preparation in pending.tasks:
            # Only finish work already admitted by the live step.
            raise asyncio.CancelledError
        health.check()
        remaining = self.journal.remaining(request, node, scope, digest)
        bounded = replace(bounded, timeout_seconds=remaining)
        repeated = (scope, digest) in self.journal.seen_requests
        task = (
            request.recovery_task.split("/", 1)[0]
            if request.recovery_task
            and node not in {"requirements_agent", "prepare_requirements"}
            else None
        )
        if task:
            calls = agent_run_config.AIAE_BUILD_TASK_MODEL_CALLS
            seconds = agent_run_config.AIAE_BUILD_TASK_MODEL_SECONDS
            if (calls and self.journal.task_calls[task] >= calls) or (
                seconds and self.journal.task_ms[task] >= 1000 * seconds
            ):
                raise ProviderUnavailableError(
                    "agent_task_limit",
                    message="This task reached its configured model allowance.",
                )
            if seconds:
                bounded = replace(
                    bounded,
                    timeout_seconds=min(
                        request_limit(bounded),
                        seconds - self.journal.task_ms[task] / 1000,
                    ),
                )
        self.journal.admit_request(scope, digest, request.recovery)
        if task:
            self.journal.task_calls[task] += 1
        key = (stage, request.prompt_version, step)
        self.journal.attempts[key] += 1
        started, at = perf_counter(), datetime.now(UTC)
        configured_model = getattr(target, "model", None)
        row = {
            "id": str(uuid4()),
            "kind": "model_request",
            "stage": stage,
            "node": node,
            "execution_stage": canonical_stage(active.name) if active else stage,
            "consuming_stage": {
                "prepare_data_mapping": "data_mapping",
                "prepare_data_model": "data_model",
                "prepare_synthetic_data": "synthetic_data",
                "prepare_planning_outcomes": "planning",
                "prepare_planning_tasks": "planning",
                "prepare_build_contract": "build",
            }.get(node, stage),
            "background": preparation is not None and not preparation_joined(),
            "route": attempt.route.name,
            "fallback": attempt.fallback,
            "transport_attempt": self.journal.interruptions[scope, digest] + 1,
            "step": step,
            "prompt_version": request.prompt_version,
            "model": configured_model
            if isinstance(configured_model, str)
            else request.model,
            "input_hash": digest,
            **({"retry_input_hash": retry_hash} if retry_hash else {}),
            "thinking_level": request.thinking_level,
            "source_count": len(request.sources),
            "logical_request_id": logical_request.get(),
            **request_profile(bounded, node.removesuffix("_agent")),
            "recovery_scope": scope,
            **(
                {
                    "fixture_case_ids": [
                        key
                        for key in request.fixture_case_ids
                        if re.fullmatch(r"TC-\d{3,12}", key)
                    ]
                }
                if request.fixture_case_ids
                else {}
            ),
            **(
                {"build_task": task, "task_calls": self.journal.task_calls[task]}
                if task
                else {}
            ),
            "recovery": request.recovery or repeated,
            "repeated_input": repeated and retry_hash in {None, digest},
            "concurrency_limit": limit,
            "reserved_tokens": reserved,
            "max_output_tokens": bounded.max_output_tokens,
            "queue_ms": int((started - queued) * 1000),
            "attempt": self.journal.attempts[key],
            "attempt_scope": "stage_step_logical_invocation",
            "status": "running",
            "latency_ms": 0,
            "started_at": at.isoformat(),
            "accuracy": None,
            "accuracy_basis": "not_measured",
        }
        fallbacks = [
            {
                "reason": source.scope_fallback
                if source.scope_fallback
                in {
                    "flow_scope",
                    "mapping_scope",
                    "entity_scope",
                    "architecture_scope",
                    "incomplete_design",
                    "incompatible_design_indexes",
                    "unmapped_write",
                }
                else "wider_evidence",
                "bytes": len(
                    source.content.encode()
                    if isinstance(source.content, str)
                    else source.content
                ),
            }
            for source in request.sources
            if source.scope_fallback
        ]
        if fallbacks:
            row["evidence_fallbacks"] = fallbacks
        reads_source = "source_requests" in request.response_schema.model_fields
        if reads_source or step in {"ArtifactQualityReview", "CodeReviewAssessment"}:
            # Different review tasks share the same response schema and UI stage.
            # Keep the raw instructions private and isolate their timing samples.
            group = [node, request.prompt_version, request.system_instruction]
            if reads_source:
                # Tool observations append messages. A quick request to read a
                # file cannot predict the time to assess the returned source.
                group.append(str(len(request.messages)))
            row["review_timing_group"] = hashlib.sha256(
                json.dumps(group).encode()
            ).hexdigest()
        budget = self.journal.budget
        if budget:
            charge, timeout = await budget.admit(row, _active_node(), bounded)
            bounded = replace(
                bounded,
                max_output_tokens=charge.outgoing,
                timeout_seconds=min(timeout, bounded.timeout_seconds or timeout),
            )
            row.update(
                budget_pool=charge.pool,
                reserved_input_tokens=charge.incoming,
                max_output_tokens=charge.outgoing,
                output_reserve_tokens=charge.outgoing,
            )
        self.journal.rows.append(row)
        metrics: dict[str, int | str | bool] = {}
        if self._remaining_dispatches is not None:
            metrics["single_dispatch"] = True
        if budget:
            metrics["project_budget"] = True
        token = request_metrics.set(metrics)
        dispatched = False
        try:
            # Even a deadline that expires while waiting for admission must
            # release the reservation through the normal settlement path.
            # Admission may have waited on another project reservation.
            if node in agent_run_config.AIAE_MODEL_STAGE_SECONDS:
                bounded = replace(
                    bounded,
                    timeout_seconds=min(
                        request_limit(bounded),
                        self.journal.remaining(request, node, scope, digest),
                    ),
                )
            if not row["background"] and (left := stage_remaining_ms()) is not None:
                row["stage_remaining_ms"] = left
            soft = self.journal.deadline(bounded, row)
            row["timeout_seconds"] = request_limit(bounded)
            row["soft_timeout_seconds"] = soft
            for field in ("expected_first_frame_ms", "expected_frame_gap_ms"):
                if expected := row.get(field):
                    metrics[field] = expected
            message = "Model request started"
            if retry_hash:
                subject = {
                    "FlowPart": "a Data Flow section",
                    "CompactFlowPart": "a Data Flow section",
                    "ArtifactQualityReview": "a Data Flow review",
                }.get(step, "the outline")
                message = f"Retrying {subject} after a first-response timeout"
            start_event = {
                "kind": "workflow_observation",
                "stage": stage,
                "step": row["step"],
                "status": "running",
                "message": message,
                "observation": dict(row),
            }
            if pending and preparation in pending.tasks:
                raise asyncio.CancelledError
            if active and active.publish:
                await active.publish(start_event)
            else:
                writer(start_event)
            if retry_hash:
                retry_event = {
                    "kind": "workflow_progress",
                    "stage": stage,
                    "step": f"{row['step']}_timeout_retry",
                    "status": "warning",
                    "severity": "warning",
                    "background": bool(row["background"]),
                    "message": message,
                }
                if active and active.publish:
                    await active.publish(retry_event)
                else:
                    writer(retry_event)
            stream = getattr(target, "generate_stream", None)
            probe = health.admit()
            dispatched = True
            async with request_watch(bounded, soft):
                if on_text is not None and stream is not None:

                    def emit(text: str) -> None:
                        """Record visibility before forwarding text."""
                        metrics["visible_output"] = True
                        on_text(text)

                    result = await stream(bounded, emit)
                else:
                    result = await target.generate(bounded)
            row.update(
                status="completed",
                provider=result.provider,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
                cached_input_tokens=result.cached_input_token_count,
                explicit_cache_used=result.explicit_cache_used,
                output_hash=result.response_hash,
            )
            if isinstance(result.output, IndexedReview):
                covered = len(result.output.matches)
                if isinstance(result.output, PassageReview):
                    covered += len(result.output.confirmed_lines)
                row.update(
                    review_items=covered + len(result.output.gaps),
                    covered_items=covered,
                )
                findings = result.output.gaps
            elif isinstance(result.output, (ArtifactQualityReview, SubjectReview)):
                coverage = result.output.coverage
                if isinstance(result.output, ArchitectureSubjectReview):
                    coverage = [*coverage, *result.output.requirements]
                row.update(
                    review_items=len(coverage),
                    covered_items=sum(c.status == "covered" for c in coverage),
                )
                findings = result.output.findings
            else:
                findings = None
            if findings is not None:
                blocking = [
                    f
                    for f in findings
                    if f.severity in {"material", "blocker"}
                    and f.confidence in {"high", "medium"}
                ]
                row["material_findings"] = sum(
                    f.severity in {"material", "blocker"} for f in findings
                )
                if blocking:
                    # The input digest already includes the exact evidence and
                    # candidate. Count a reworded finding at the same anchors
                    # as the same rejection across worker restarts.
                    anchors = ScopedRepairReview(
                        coverage=[], decision_checks=[], findings=blocking
                    ).defect_anchors()
                    row["defect_hash"] = hashlib.sha256(
                        json.dumps(anchors).encode()
                    ).hexdigest()
            return result
        except BaseException as exc:
            if isinstance(exc, StructuredResponseError):
                row.update(
                    schema_defect_hash=exc.defect_signature(),
                    validation=exc.diagnostics,
                    input_tokens=exc.input_token_count,
                    output_tokens=exc.output_token_count,
                    cached_input_tokens=exc.cached_input_token_count,
                )
                capture = self.journal.failure_evidence
                if capture and exc.raw_response:
                    storage, prefix = capture
                    try:
                        await storage.save(
                            object_key=f"{prefix}/{row['id']}.json",
                            content=BytesAsyncReader(exc.raw_response.encode()),
                            content_type="application/octet-stream",
                        )
                    except Exception:
                        # Preserve the original failure when storage is unavailable.
                        row["response_retention"] = "unavailable"
                    else:
                        row["response_retention"] = "restricted_evidence"
                row["error_code"] = exc.error_code
            if isinstance(exc, ProviderUnavailableError):
                row["error_code"] = exc.error_code
                if dispatched and exc.error_code in TRANSPORT_ERRORS:
                    exc.retry_after_seconds = int(metrics.get("retry_after_seconds", 0))
                    exc.retry_stopped = (
                        (scope, digest) in self.journal.interrupted_ms
                        or metrics.get("timeout_origin") == "hard"
                        or exc.retry_after_seconds >= request_limit(bounded)
                    )
                    exc.retry_locally = attempt.has_alternate or bool(
                        metrics.get("timeout_origin")
                        or metrics.get("generation_http_attempts")
                    )
                if metrics.get("visible_output") or metrics.get("single_dispatch"):
                    exc.retry_stopped = True
                if exc.retry_stopped:
                    row["retry_stopped"] = True
            elif isinstance(exc, asyncio.CancelledError):
                # A verifier may end speculative work before the provider replies.
                # Keep the failure and unknown usage, without claiming a timeout.
                row["error_code"] = "request_cancelled"
            row["status"] = "failed"
            raise
        finally:
            request_metrics.reset(token)
            row.update(metrics)
            row["dispatched"] = dispatched
            if dispatched:
                health.finish(
                    row.get("error_code"),
                    int(metrics.get("retry_after_seconds", 0)),
                    probe=probe,
                )
            if not dispatched:
                # A local failure before dispatch has known zero usage. A lost
                # reply after dispatch still retains its conservative charge.
                row.update(input_tokens=0, output_tokens=0, cached_input_tokens=0)
            finish_profile(row)
            row.update(
                latency_ms=int((perf_counter() - started) * 1000),
                completed_at=datetime.now(UTC).isoformat(),
            )
            self.journal._record_timing(row)
            self.journal.charge(row)
            if budget:
                if not dispatched:
                    await budget.release(row["id"])
                else:
                    await budget.settle(row)
            if task:
                row["task_model_ms"] = self.journal.task_ms[task]
            row["unconfirmed_tokens"] = self.journal.unconfirmed_tokens
            row["unknown_usage_calls"] = self.journal.unknown_calls
            if ceiling := agent_run_config.AIAE_AGENT_TOKEN_LIMIT:
                row["token_limit"] = ceiling
                row["token_warning"] = (
                    self.journal.tokens + self.journal.unconfirmed_tokens
                ) >= 0.8 * ceiling
            event = {
                "kind": "workflow_observation",
                "stage": stage,
                "step": row["step"],
                "status": row["status"],
                "message": "Model request measured",
                "observation": row,
            }
            if pending and preparation in pending.tasks:
                pending.events.append(event)
            else:
                writer(event)

    async def aclose(self) -> None:
        """The request-scoped provider factory remains responsible for closing."""


def execution_profile(provider: AIProvider, request: AIRequest) -> ExecutionProfile:
    """Resolve the configured primary model without admitting or sending work."""
    while isinstance(provider, ProviderMeter):
        provider = provider.provider
    if not isinstance(provider, ObservedProvider):
        return ExecutionProfile()
    target = provider.provider
    if isinstance(target, RoutedProvider):
        if not target.primary.accepts(request):
            return ExecutionProfile()
        return provider.journal.profile(
            target.primary.resolve(request), target.primary.name
        )
    route = getattr(type(target), "route_name", type(target).__name__)
    return provider.journal.profile(request, route)


def select_adaptive_request(
    provider: AIProvider, preferred: AIRequest, alternative: AIRequest
) -> AIRequest:
    """Choose between caller-approved settings before request identity is computed."""
    if (preferred.model, preferred.thinking_level) == (
        alternative.model,
        alternative.thinking_level,
    ):
        return preferred
    current = execution_profile(provider, preferred)
    other = execution_profile(provider, alternative)
    if not other.rejected_route and (
        current.rejected_route or other.improves_on(current)
    ):
        return alternative
    return preferred
