"""Observe actual calls and steps without logging prompts, secrets or source
content.

Logical model invocations and progress intervals are measured for each request.
Numeric measurements are emitted for durable replay and persisted within the
project version.
"""

import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid4

from langgraph.config import get_config, get_stream_writer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.bytes_reader import BytesAsyncReader
from model.database.v1 import Execution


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

    def __init__(self) -> None:
        """Create one request-local journal; no cross-user mutable global state."""
        self.rows = []
        self.attempts = Counter()
        self.steps = {}
        self.started = perf_counter()
        self.failure_evidence: tuple[ArtifactStorage, str] | None = None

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
        key = (stage, step)
        now = perf_counter()
        for old in list(self.steps):
            if old[0] == stage and old != key:
                self.finish_step(old, now, "advanced")
        if key not in self.steps:
            self.steps[key] = (now, datetime.now(UTC), str(uuid4()))
        if data.get("status") == "completed":
            self.finish_step(key, now, "completed")

    def finish_step(self, key: tuple[str, str], now: float, status: str) -> None:
        """Record wall time for an observed progress interval."""
        start, at, identity = self.steps.pop(key)
        self.rows.append(
            {
                "id": identity,
                "kind": "step",
                "stage": key[0],
                "step": key[1],
                "status": status,
                "latency_ms": int((now - start) * 1000),
                "started_at": at.isoformat(),
                "completed_at": datetime.now(UTC).isoformat(),
                "accuracy": None,
                "accuracy_basis": "not_measured",
            }
        )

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
                    started_at=datetime.fromisoformat(row["started_at"]),
                    completed_at=datetime.fromisoformat(row["completed_at"]),
                    correlation_id=correlation_id,
                    result_summary=json.dumps(row),
                )
            )
            existing.add(UUID(identity))
        await session.commit()


class ObservedProvider:
    """Wrap every logical model request, including reviewers, retries and failures."""

    def __init__(self, provider: AIProvider, journal: WorkflowObservations) -> None:
        """Reuse the already authorized provider; do not own its lifetime."""
        self.provider, self.journal = provider, journal

    async def generate(self, request: AIRequest) -> AIResult:
        """Measure one model invocation."""
        return await self._generate(request)

    async def generate_stream(
        self, request: AIRequest, on_text: Callable[[str], None]
    ) -> AIResult:
        """Forward reply chunks through the observed provider boundary."""
        return await self._generate(request, on_text)

    async def _generate(
        self, request: AIRequest, on_text: Callable[[str], None] | None = None
    ) -> AIResult:
        """Emit only allow-listed metadata for model observations."""
        try:
            stage = get_config().get("metadata", {}).get("langgraph_node", "generation")
            writer = get_stream_writer()
        except RuntimeError:
            stage, writer = "generation", lambda value: None
        stage = canonical_stage(stage)
        key = (stage, request.prompt_version, request.response_schema.__name__)
        self.journal.attempts[key] += 1
        started, at = perf_counter(), datetime.now(UTC)
        row = {
            "id": str(uuid4()),
            "kind": "model_request",
            "stage": stage,
            "step": request.response_schema.__name__,
            "prompt_version": request.prompt_version,
            "model": request.model,
            "attempt": self.journal.attempts[key],
            "attempt_scope": "stage_step_logical_invocation",
            "status": "running",
            "latency_ms": 0,
            "started_at": at.isoformat(),
            "accuracy": None,
            "accuracy_basis": "not_measured",
        }
        self.journal.rows.append(row)
        try:
            writer(
                {
                    "kind": "workflow_observation",
                    "stage": stage,
                    "step": row["step"],
                    "status": "running",
                    "message": "Model request started",
                    "observation": dict(row),
                }
            )
            stream = getattr(self.provider, "generate_stream", None)
            if on_text is not None and stream is not None:
                result = await stream(request, on_text)
            else:
                result = await self.provider.generate(request)
            row.update(
                status="completed",
                provider=result.provider,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
                cached_input_tokens=result.cached_input_token_count,
            )
            if isinstance(result.output, ArtifactQualityReview):
                coverage = result.output.coverage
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
                row["validation"] = exc.diagnostics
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
            row["status"] = "failed"
            raise
        finally:
            row.update(
                latency_ms=int((perf_counter() - started) * 1000),
                completed_at=datetime.now(UTC).isoformat(),
            )
            writer(
                {
                    "kind": "workflow_observation",
                    "stage": stage,
                    "step": row["step"],
                    "status": row["status"],
                    "message": "Model request measured",
                    "observation": row,
                }
            )

    async def aclose(self) -> None:
        """The request-scoped provider factory remains responsible for closing."""
