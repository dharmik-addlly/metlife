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
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import asynccontextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from math import ceil
from time import perf_counter
from uuid import UUID, uuid4

from langgraph.config import get_config, get_stream_writer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.budget import ProjectBudget
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
    request_metrics,
)
from core.v1.services.agents.runtime.model_work import (
    ModelWork,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArchitectureSubjectReview,
    ArtifactQualityReview,
    SubjectReview,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.agents.runtime.transitions import current_step
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.bytes_reader import BytesAsyncReader
from model.database.v1 import Execution
from utils.v1.errors import ProviderUnavailableError

_STAGE_RECOVERY_LIMIT = 24
# A scheduling estimate for an unseen output shape under an opt-in allowance.
# Large allocations leave provider-native response capacity unchanged.
_COLD_OUTPUT_RESERVE = 65536


def canonical_stage(value: str) -> str:
    """Group model nodes and progress events under one lifecycle stage."""
    key = value.removesuffix("_agent").removesuffix("_decision_gate")
    return {
        "clarification": "context",
        "understanding": "context",
        "context_package": "context",
        "data_sources": "data_design",
        "mapping": "data_design",
        "flow": "data_design",
        "model": "data_design",
        "data_mapping": "data_design",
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
        key = str(row.get("model")), str(row.get("step"))
        prior = self._peak.get(key, (0, 0))
        self._peak[key] = max(incoming, prior[0]), max(outgoing, prior[1])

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
        if self.seen_requests[scope, digest] >= 4:
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="The same request repeated without new input.",
            )
        if (recovery or (scope, digest) in self.seen_requests) and self.recovery_calls[
            scope
        ] >= _STAGE_RECOVERY_LIMIT:
            raise ProviderUnavailableError(
                "stage_recovery_budget_exhausted",
                message="Automatic repair paused after reaching the stage retry limit.",
            )
        self._count_request(scope, digest, recovery)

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
                or row.get("error_code") == "provider_timeout"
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

    def deadline(self, request: AIRequest, row: dict) -> float:
        """Estimate duration from comparable calls, applying all hard limits."""
        ceiling = gemini_config.GEMINI_REQUEST_TIMEOUT_SECONDS
        if request.timeout_seconds is not None:
            ceiling = min(ceiling, request.timeout_seconds)
        sizes = ("source_bytes", "message_bytes", "instruction_bytes")
        input_size = sum(row[key] for key in sizes)
        samples = []
        for prior in reversed(self._timings.values()):
            if any(
                prior.get(k) != row.get(k)
                for k in (
                    "model",
                    "stage",
                    "step",
                    "thinking_level",
                    "review_timing_group",
                )
            ):
                continue
            # Relearn the estimate after a timeout. One fast recovery cannot
            # establish that the previous deadline is safe again.
            if prior.get("error_code") == "provider_timeout":
                break
            if prior.get("provider") in {"reviewed-cache", "saved-draft"}:
                continue
            elapsed = prior.get("latency_ms")
            if type(elapsed) is int and elapsed > 0:
                # A much larger prompt needs its own measurements.
                previous_size = sum(
                    prior[key] for key in sizes if type(prior.get(key)) is int
                )
                if input_size <= previous_size * 2:
                    samples.append(elapsed)
                    if len(samples) == 64:
                        break
        # One premature timeout cancels sibling QA partitions. A handful of
        # short suites cannot estimate the slow tail of a parallel batch.
        partitioned = "/qa-" in (request.recovery_task or "")
        if len(samples) < 5:
            return ceiling
        recent = sorted(samples)
        tail_ms = recent[-1] if partitioned else recent[ceil(len(recent) * 0.95) - 1]
        margin = 1.75 if partitioned and len(samples) < 20 else 1.25
        return min(ceiling, max(30, ceil(tail_ms * margin / 1000)))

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
                    prompt_version=row.get("prompt_version"),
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
workflow_slots: ContextVar[asyncio.Semaphore | None] = ContextVar(
    "workflow_slots", default=None
)


def _active_node() -> str:
    """Identify the graph node associated with the current observation."""
    if step := current_step.get():
        return step.name
    try:
        return get_config().get("metadata", {}).get("langgraph_node", "generation")
    except RuntimeError:
        return "generation"


class ObservedProvider:
    """Wrap every logical model request, including reviewers, retries and failures."""

    def __init__(self, provider: AIProvider, journal: WorkflowObservations) -> None:
        """Reuse the already authorized provider; do not own its lifetime."""
        self.provider, self.journal = provider, journal
        self._capacity = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        self._limit = self._capacity
        self._active = self._healthy = 0
        self._slots = asyncio.Condition()
        self._work = ModelWork()

    async def generate(self, request: AIRequest) -> AIResult:
        """Share structured work across callers within this node only."""
        return await self._work.run(
            preparation_scope.get() or _active_node(), request, self._generate
        )

    async def generate_stream(
        self, request: AIRequest, on_text: Callable[[str], None]
    ) -> AIResult:
        """Forward reply chunks through the observed provider boundary."""
        return await self._generate(request, on_text)

    async def _generate(
        self, request: AIRequest, on_text: Callable[[str], None] | None = None
    ) -> AIResult:
        """Bound nested fan-out across a workflow, including streaming and retries."""
        queued = perf_counter()
        async with self._slots:
            await self._slots.wait_for(lambda: self._active < self._limit)
            self._active += 1
            limit = self._limit
        try:
            step = (
                "ArtifactQualityReview"
                if request.response_schema in (SubjectReview, ArchitectureSubjectReview)
                else request.response_schema.__name__
            )
            async with (
                self.journal.reserve(request, step) as (reserved, bounded),
                workflow_slots.get() or nullcontext(),
            ):
                result = await self._measure(
                    request, on_text, queued, limit, bounded, reserved, step
                )
        except ProviderUnavailableError as error:
            if error.error_code in {
                "provider_rate_limit",
                "provider_timeout",
                "provider_quota",
                "provider_unavailable",
            }:
                # One burst of concurrent failures should shrink the window once.
                self._limit = min(self._limit, max(1, limit // 2))
                self._healthy = 0
            raise
        else:
            if self._limit == limit and limit < self._capacity:
                self._healthy += 1
                if self._healthy >= max(4, limit):
                    self._healthy = 0
                    self._limit += 1
            return result
        finally:
            async with self._slots:
                self._active -= 1
                self._slots.notify_all()

    async def _measure(
        self,
        request: AIRequest,
        on_text: Callable[[str], None] | None,
        queued: float,
        limit: int,
        bounded: AIRequest,
        reserved: int,
        step: str,
    ) -> AIResult:
        """Emit only allow-listed metadata for model observations."""
        node = stage = _active_node()
        try:
            active = current_step.get()
            writer = active.stream_writer if active else get_stream_writer()
        except RuntimeError:
            stage, writer = "generation", lambda _: None
        scope = (
            f"{stage}/{request.recovery_task}"
            if request.recovery_task
            else preparation_scope.get() or stage
        )
        pending = pending_preparations.get()
        preparation = preparation_scope.get()
        if pending and preparation in pending.tasks:
            # Only finish work already admitted by the live step.
            raise asyncio.CancelledError
        stage = canonical_stage(stage)
        digest = request_digest(request, self.provider)
        repeated = (scope, digest) in self.journal.seen_requests
        task = request.recovery_task.split("/", 1)[0] if request.recovery_task else None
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
        self.journal.admit_request(scope, digest, request.recovery)
        if task:
            self.journal.task_calls[task] += 1
        key = (stage, request.prompt_version, step)
        self.journal.attempts[key] += 1
        started, at = perf_counter(), datetime.now(UTC)
        configured_model = getattr(self.provider, "model", None)
        row = {
            "id": str(uuid4()),
            "kind": "model_request",
            "stage": stage,
            "step": step,
            "prompt_version": request.prompt_version,
            "model": configured_model
            if isinstance(configured_model, str)
            else request.model,
            "input_hash": digest,
            "thinking_level": request.thinking_level,
            "source_count": len(request.sources),
            "source_bytes": sum(
                len(s.content.encode() if isinstance(s.content, str) else s.content)
                for s in request.sources
            ),
            "message_bytes": sum(len(m.text.encode()) for m in request.messages),
            "instruction_bytes": len(request.system_instruction.encode()),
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
            "repeated_input": repeated,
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
            )
        self.journal.rows.append(row)
        metrics: dict[str, int | str | bool] = {}
        if budget:
            metrics["project_budget"] = True
        token = request_metrics.set(metrics)
        dispatched = False
        try:
            # Even a deadline that expires while waiting for admission must
            # release the reservation through the normal settlement path.
            deadline = self.journal.deadline(bounded, row)
            bounded = replace(bounded, timeout_seconds=deadline)
            row["timeout_seconds"] = deadline
            start_event = {
                "kind": "workflow_observation",
                "stage": stage,
                "step": row["step"],
                "status": "running",
                "message": "Model request started",
                "observation": dict(row),
            }
            if pending and preparation in pending.tasks:
                raise asyncio.CancelledError
            if active and active.publish:
                await active.publish(start_event)
            else:
                writer(start_event)
            stream = getattr(self.provider, "generate_stream", None)
            dispatched = True
            if on_text is not None and stream is not None:
                result = await stream(bounded, on_text)
            else:
                result = await self.provider.generate(bounded)
            row.update(
                status="completed",
                provider=result.provider,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
                cached_input_tokens=result.cached_input_token_count,
                explicit_cache_used=result.explicit_cache_used,
                output_hash=result.response_hash,
            )
            if isinstance(result.output, (ArtifactQualityReview, SubjectReview)):
                coverage = result.output.coverage
                if isinstance(result.output, ArchitectureSubjectReview):
                    coverage = [*coverage, *result.output.requirements]
                row.update(
                    review_items=len(coverage),
                    covered_items=sum(c.status == "covered" for c in coverage),
                    material_findings=sum(
                        f.severity in {"material", "blocker"}
                        for f in result.output.findings
                    ),
                )
            return result
        except BaseException as exc:
            if isinstance(exc, StructuredResponseError):
                row.update(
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
            elif isinstance(exc, asyncio.CancelledError):
                # A verifier may end speculative work before the provider replies.
                # Keep the failure and unknown usage, without claiming a timeout.
                row["error_code"] = "request_cancelled"
            row["status"] = "failed"
            raise
        finally:
            request_metrics.reset(token)
            row.update(metrics)
            if not dispatched:
                # A local failure before dispatch has known zero usage. A lost
                # reply after dispatch still retains its conservative charge.
                row.update(input_tokens=0, output_tokens=0)
            row.update(
                latency_ms=int((perf_counter() - started) * 1000),
                completed_at=datetime.now(UTC).isoformat(),
            )
            self.journal._record_timing(row)
            self.journal.charge(row)
            if budget:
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
