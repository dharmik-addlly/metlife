"""Generate new stages through existing evidence, quality review and atomic
storage.

Generation uses approved inputs, independent quality review and atomic artifact
persistence. Uploads follow the same validation and human review boundary
without model rewriting.
"""

import hashlib
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.delivery_stages.validation import (
    validate_architecture,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse


class DeliveryStageService:
    """Reuse the governed generation pipeline for architecture and synthetic data."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider | None,
        storage: ArtifactStorage,
        correlation_id: UUID,
        stage: str,
        *,
        progress: ProgressReporter | None = None,
        after_build_approval: bool = False,
        uploaded: SyntheticDataset | None = None,
        before_commit: Callable[[UUID], Awaitable[None]] | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate or import a new immutable exact-input revision, never auto-
        approve.
        """
        started = perf_counter()
        if stage == "final_tests":
            from core.v1.services.build.final_testing import FinalTestingService

            return await FinalTestingService.generate(
                session,
                principal,
                system_id,
                conversation_id,
                storage,
                correlation_id,
                progress=progress,
                after_build_approval=after_build_approval,
            )
        spec = SPECS[stage]
        is_architecture = stage == "architecture"
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                message="Loading approved requirements and data design",
            )
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind=spec.kind,
            supplemental_kinds=deliverable_inputs(spec.kind),
            required_start_roles=spec.roles,
        )
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                status="completed",
                message="Approved requirements and data design loaded",
            )
        if uploaded is None:
            recovered = await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key=stage
            )
            if recovered is not None:
                return recovered
        prompt_version = "architecture-v7" if is_architecture else "synthetic-data-v7"
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(i.artifact_id) for i in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name="uploaded-data"
            if uploaded is not None
            else gemini_config.GEMINI_MODEL,
            prompt_version=prompt_version,
            correlation_id=correlation_id,
        )
        approved_inputs = (
            evidence.source,
            *(item.source for item in evidence.additional),
        )
        generation_inputs = (
            approved_inputs
            if is_architecture
            else tuple(
                source
                for source in approved_inputs
                if source.category
                in {
                    "requirement_baseline",
                    "entity_relationship_design",
                    "test_case_baseline",
                }
            )
        )
        request = AIRequest(
            system_instruction=load_agent_prompt(spec.prompt),
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/service_messages",
                        "create_the_complete_deliverable_from_approved_evidence",
                    ),
                ),
                *evidence.review_messages,
            ),
            sources=(
                *generation_inputs,
                *((evidence.prior.source,) if evidence.prior else ()),
            ),
            response_schema=spec.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=prompt_version,
            max_output_tokens=32768,
            # The dataset is a large, already specified JSON payload. Keep most
            # of the shared reasoning/output budget available for actual rows.
            thinking_level="high" if is_architecture else "low",
        )
        dataset_review = (
            replace(
                request,
                system_instruction=load_agent_prompt(
                    AgentPromptName.SYNTHETIC_DATA_REVIEWER
                ),
                messages=(),
                sources=tuple(
                    source
                    for source in generation_inputs
                    if source.category == "test_case_baseline"
                ),
                prompt_version="synthetic-data-review-v5",
            )
            if not is_architecture and uploaded is None
            else None
        )
        expected_cases: dict[str, str] = {}
        usage = []

        def validate(output: ArchitectureDesign | SyntheticDataset) -> None:
            """Enforce schema identities and constraints before persisting output."""
            if is_architecture:
                validate_architecture(
                    output,
                    set(
                        re.findall(
                            r"(?m)^#{1,6}[ \t]+(REQ-[0-9]{3,})(?=[ \t:·]|$)",
                            evidence.source.content,
                        )
                    ),
                    {
                        str(item.artifact_id): item.content
                        for item in approved_inputs
                        if isinstance(item.content, str)
                    },
                )
            else:
                source = next(
                    i.source
                    for i in evidence.additional
                    if i.source.category == "entity_relationship_design"
                )
                report = validate_dataset(
                    output, EntityRelationshipDesign.model_validate_json(source.content)
                )
                if not report["ok"]:
                    invalid(str(report["errors"][:30]))
                if uploaded is None:
                    validate_fixture_coverage(output, expected_cases)

        try:
            if dataset_review is not None:
                try:
                    expected_cases = case_sections(
                        str(dataset_review.sources[0].content)
                    )
                except ValueError as error:
                    invalid(str(error))
            if uploaded is None:
                output = await reviewed_draft(
                    provider,
                    request,
                    validate,
                    (
                        load_agent_prompt(AgentPromptName.ARCHITECTURE_REVIEWER)
                        if is_architecture
                        else ""
                    ),
                    usage,
                    progress,
                    storage,
                    stage=stage,
                    coverage_subjects=(
                        architecture_review_subjects if is_architecture else None
                    ),
                    review_messages=(
                        evidence.review_messages if is_architecture else None
                    ),
                    review_request=dataset_review,
                    required_coverage_ids=set(expected_cases),
                )
            else:
                output = uploaded
                await run_in_threadpool(validate, output)
            content = output.model_dump_json()
            result = AIResult(
                output=output,
                provider="uploaded" if uploaded else "reviewed-stage",
                model="uploaded-data"
                if uploaded is not None
                else gemini_config.GEMINI_MODEL,
                input_token_count=sum(r.input_token_count or 0 for r in usage),
                output_token_count=sum(r.output_token_count or 0 for r in usage),
                latency_ms=int((perf_counter() - started) * 1000)
                if uploaded is not None
                else sum(r.latency_ms for r in usage),
                response_hash=hashlib.sha256(content.encode()).hexdigest(),
            )
        except BaseException as error:
            await fail_provider(session, handle, error)
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message="Saving the solution design for review",
            )
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        response = await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=content,
                work_items=(),
                message_body=stage.replace("_", " ").title() + " ready for review.",
            ),
            staged,
            storage,
            handle,
            artifact_kind=spec.kind,
            filename=spec.kind + ".json",
            gate_key=stage,
            approval_roles=spec.roles,
            event_type=stage + ".created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
            before_commit=before_commit,
        )
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                status="completed",
                message="Solution design saved and ready for review",
            )
        return response


def architecture_review_subjects(output: BaseModel) -> dict[str, tuple[str, str]]:
    """Bind one independent semantic-review row to each node and connection."""
    architecture = ArchitectureDesign.model_validate(output)
    subjects = {}
    for view in architecture.views:
        if view.not_applicable is not None:
            subjects["ARCH-AI-NOT-APPLICABLE"] = (
                "ai.not_applicable.reason",
                view.not_applicable.reason,
            )
        for index, node in enumerate(view.nodes, 1):
            key = f"ARCH-{view.kind.upper()}-NODE-{index:03d}"
            subjects[key] = (
                f"{view.kind}.nodes[{index - 1}].responsibility",
                node.responsibility,
            )
        for index, edge in enumerate(view.edges, 1):
            key = f"ARCH-{view.kind.upper()}-EDGE-{index:03d}"
            subjects[key] = (f"{view.kind}.edges[{index - 1}].label", edge.label)
    return subjects
