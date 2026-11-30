"""Synthetic evaluation support without changing approvals or customer systems."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import review_artifact
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from scripts.evaluation_report import write_evaluation_report
from utils.v1.enum import ArtifactClassification

NOTICE = (
    "Synthetic application evaluation; no human lifecycle approval is asserted. "
    "Implement only the two-screen scope in the source requirements. "
    "Creating the specified application-owned SQLite data and API contracts "
    "is authorized for this evaluation; no external system discovery is needed. "
    "Do not invent missing business policies or external-access blockers. "
    "The prototype simulates authentication; the build implements real authentication."
)


class Evaluation:
    """Keep call metrics and stage evidence; capture raw responses on request."""

    def __init__(
        self,
        output: Path,
        *,
        resume: bool = False,
        capture_responses: bool = False,
        notice: str = NOTICE,
        identity: str = "authentication-evaluation",
    ) -> None:
        """Open the provider and recover explicitly saved evaluation evidence."""
        self.output = output.resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.capture_responses = capture_responses
        self.notice = notice
        self.identity = identity
        if capture_responses:
            (self.output / "calls").mkdir(exist_ok=True)
        self.provider = GeminiAIProvider(gemini_config)
        self.calls = []
        self.rows = {}
        self.stages = {}
        self.active_stage = None
        self.progress_steps = []
        self.started = perf_counter()
        if resume:
            previous = json.loads((self.output / "generation-report.json").read_text())
            self.calls = previous["calls"]
            invocations = Counter()
            for call in self.calls:
                key = (call.get("stage"), call["schema"])
                invocations[key] += 1
                call.setdefault("attempt", invocations[key])
                call.setdefault("attempt_scope", "stage_step_logical_invocation")
                call.setdefault("accuracy", None)
                call.setdefault("accuracy_basis", "not_measured")
            self.stages = previous["stages"]
            self.progress_steps = previous.get("progress_steps", [])
            self.started -= previous["elapsed_seconds"]
            for kind in (
                "context_package",
                "requirement_baseline",
                "data_source_catalog",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
                "architecture_design",
                "synthetic_dataset",
                "test_case_baseline",
                "implementation_plan",
                "html_prototype",
                "build",
            ):
                for suffix in ("md", "json"):
                    file = self.output / f"{kind}.{suffix}"
                    if file.exists():
                        self.add(kind, file.read_text(), suffix)

    def save(self) -> None:
        """Write recoverable progress even if a later live call fails."""
        (self.output / "generation-report.json").write_text(
            json.dumps(
                {
                    "scope": "production-prompt/engine evaluation; "
                    "not governed API approvals",
                    "model": gemini_config.GEMINI_MODEL,
                    "elapsed_seconds": round(perf_counter() - self.started, 2),
                    "stages": self.stages,
                    "calls": self.calls,
                    "progress_steps": self.progress_steps,
                    "business_accuracy": None,
                    "business_accuracy_basis": "not_measured; business UAT required",
                },
                indent=2,
            )
            + "\n"
        )
        write_evaluation_report(
            self.output,
            {"calls": self.calls, "stages": self.stages},
            title=(
                "Japan lead management lifecycle evidence"
                if self.identity.startswith("japan-lead-management")
                else "Auth and CRUD lifecycle evidence"
            ),
        )

    def progress(self, update: dict[str, object]) -> None:
        """Stream only workflow metadata, never credentials."""
        if update.get("step") == "refining" and self.active_stage in self.stages:
            self.stages[self.active_stage]["request_changes"] += 1
        self.progress_steps.append(
            {
                "elapsed_ms": int((perf_counter() - self.started) * 1000),
                "stage": self.active_stage,
                **update,
            }
        )
        self.save()
        print(json.dumps(update), flush=True)

    async def generate(self, request: AIRequest) -> AIResult:
        """Use the actual configured Gemini adapter and record its typed output."""
        index = len(self.calls) + 1
        row = dict(
            call=index,
            started_at=datetime.now(UTC).isoformat(),
            stage=self.active_stage,
            schema=request.response_schema.__name__,
            prompt=request.prompt_version,
            status="running",
            attempt=1
            + sum(
                c.get("stage") == self.active_stage
                and c["schema"] == request.response_schema.__name__
                for c in self.calls
            ),
            attempt_scope="stage_step_logical_invocation",
            accuracy=None,
            accuracy_basis="not_measured",
        )
        self.calls.append(row)
        self.save()
        started = perf_counter()
        try:
            result = await self.provider.generate(request)
            content = result.output.model_dump_json(indent=2)
            if self.capture_responses:
                file = f"calls/{index:03d}-{request.response_schema.__name__}.json"
                (self.output / file).write_text(content)
                row["file"] = file
            row.update(
                status="returned",
                response_sha256=hashlib.sha256(content.encode()).hexdigest(),
                response_bytes=len(content.encode()),
                latency_ms=result.latency_ms,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
            )
            if isinstance(result.output, ArtifactQualityReview):
                row["review_items"] = len(result.output.coverage)
                row["covered_items"] = sum(
                    item.status == "covered" for item in result.output.coverage
                )
                row["material_findings"] = sum(
                    item.severity in {"material", "blocker"}
                    for item in result.output.findings
                )
            return result
        except BaseException as error:
            row.update(status="failed", error=type(error).__name__)
            raise
        finally:
            row["seconds"] = round(perf_counter() - started, 2)
            self.save()

    def add(self, kind: str, content: str, suffix: str = "md") -> PriorEvidence:
        """Hash actual saved bytes and preserve their input lineage."""
        file = self.output / f"{kind}.{suffix}"
        file.write_text(content)
        digest = hashlib.sha256(content.encode()).hexdigest()
        identity = uuid5(NAMESPACE_URL, str(file) + digest)
        row = PriorEvidence(
            artifact_id=identity,
            object_id=identity,
            checksum_sha256=digest,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                artifact_id=identity,
                display_name=file.name,
                category=kind,
                media_type="text/markdown" if suffix == "md" else "application/json",
                content=content,
            ),
        )
        self.rows[kind] = row
        return row

    def evidence(self, primary: str, additional: Iterable[str]) -> ApprovedEvidence:
        """Supply exact-byte evidence without writing formal approvals."""
        row = self.rows[primary]
        return ApprovedEvidence(
            system_version_id=uuid5(NAMESPACE_URL, self.identity),
            artifact_id=row.artifact_id,
            object_id=row.object_id,
            checksum_sha256=row.checksum_sha256,
            classification=row.classification,
            fingerprint=row.checksum_sha256,
            source=row.source,
            prior=None,
            additional=tuple(self.rows[k] for k in additional),
            review_messages=(AIMessage(role="user", text=self.notice),),
        )

    def request(
        self,
        prompt: AgentPromptName,
        schema: type[BaseModel],
        version: str,
        kinds: Iterable[str],
    ) -> AIRequest:
        """Load the production Markdown prompt and selected real stage artifacts."""
        return AIRequest(
            system_instruction=load_agent_prompt(prompt),
            messages=(AIMessage(role="user", text=self.notice),),
            sources=tuple(self.rows[k].source for k in kinds),
            response_schema=schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=version,
            max_output_tokens=None,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    async def reviewed(
        self,
        request: AIRequest,
        validator: Callable[[BaseModel], object],
        generator: Callable[[AIRequest], Awaitable[AIResult]] | None = None,
        *,
        focus: str = "",
    ) -> tuple[AIResult, object]:
        """Retain bounded integrity/reviewer failures as real repair evidence."""
        for attempt in range(5):
            result = await (generator(request) if generator else self.generate(request))
            try:
                rendered = validator(result.output)
                await review_artifact(
                    self,
                    request,
                    result.output,
                    focus=focus,
                    require_candidate_quotes=isinstance(
                        result.output,
                        (RequirementsBaselineOutput, TestCaseBaselineOutput),
                    ),
                    required_coverage_ids=(
                        set(
                            re.findall(
                                r"\bREQ-\d{3,}-SC-\d{2,}\b",
                                "\n".join(
                                    source.content
                                    for source in request.sources
                                    if source.category == "requirement_baseline"
                                ),
                            )
                        )
                        if isinstance(result.output, TestCaseBaselineOutput)
                        else None
                    ),
                )
                return result, rendered
            except Exception as error:
                detail = getattr(error, "detail", str(error))
                if attempt == 4:
                    raise
                self.progress(
                    {
                        "step": "refining",
                        "attempt": attempt + 1,
                        "schema": request.response_schema.__name__,
                        "detail": detail,
                    }
                )
                request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="assistant", text=result.output.model_dump_json()
                        ),
                        AIMessage(
                            role="user",
                            text="Correct actual validation/review findings: " + detail,
                        ),
                    ),
                )
                generator = None

    async def stage(
        self, name: str, operation: Callable[[], Awaitable[object]]
    ) -> object:
        """Measure wall latency including all stage repairs and reviews."""
        started = perf_counter()
        previous = self.stages.get(name, {})
        history = list(previous.get("runs", []))
        if previous:
            history.append({k: v for k, v in previous.items() if k != "runs"})
        self.active_stage = name
        self.stages[name] = {
            "status": "running",
            "attempt": len(history) + 1,
            "runs": history,
            "accuracy": None,
            "accuracy_basis": "not_measured",
            "request_changes": 0,
        }
        self.progress({"stage": name, "status": "running"})
        self.save()
        try:
            result = await operation()
            self.stages[name]["status"] = "completed"
            return result
        except BaseException as error:
            self.stages[name].update(
                status="failed",
                error=type(error).__name__,
                detail=getattr(error, "detail", str(error)),
            )
            raise
        finally:
            self.stages[name]["seconds"] = round(perf_counter() - started, 2)
            self.save()

    async def aclose(self) -> None:
        """Close only the provider owned by this evaluation."""
        await self.provider.aclose()
