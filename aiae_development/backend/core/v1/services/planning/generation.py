"""Coordinate approved evidence, model generation and immutable task-plan storage.

This domain reuses the existing execution, artifact, exact-input persistence and role
review machinery. It adds no planning tables or separate provider integration.
"""

import asyncio
import logging
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIResult,
    AISource,
    reported_total,
)
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    defer_preparation,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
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
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.planning.rendering import render_tasks
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import ArtifactClassification, RoleKey

PLANNING_INPUTS = deliverable_inputs("implementation_plan")
logger = logging.getLogger(__name__)


async def draft_with_verification(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None,
    *,
    storage: ArtifactStorage,
    source_documents: tuple[AISource, ...],
) -> AIResult:
    """Use spare model slots for the contract while planning owns the stage."""
    plan = draft_implementation_plan(
        provider, evidence, progress, storage=storage, source_documents=source_documents
    )
    config = agent_run_config
    if (
        not config.AIAE_PREPARE_BUILD_CONTRACT
        or evidence.prior is not None
        or evidence.review_messages
        or evidence.build_decision_answers
        or config.AIAE_AGENT_TOKEN_LIMIT is not None
        or config.AIAE_BUILD_TASK_MODEL_CALLS is not None
        or config.AIAE_BUILD_TASK_MODEL_SECONDS is not None
        or evidence.system_version_id in config.AIAE_SMALL_BUDGET_VERSION_IDS
        or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 3
    ):
        return await plan
    usage: list[AIResult] = []

    async def prepare() -> None:
        """Prepare the build acceptance contract while planning proceeds."""
        from core.v1.services.build import prepare_build_contract
        from core.v1.services.build.structured_generation import BuildProvider

        step = "prepare_build_contract"
        try:
            with preparation_scope.set(step):
                prepared = await prepare_build_contract(
                    BuildProvider(provider, usage), evidence
                )
        except Exception as error:
            if type(error).__name__ == "ProviderUnavailableError":
                logger.info("Build contract deferred: %s", type(error).__name__)
            else:
                logger.warning("Build contract deferred: %s", type(error).__name__)
        else:
            pending = pending_preparations.get()
            if prepared and (pending is None or step not in pending.tasks):
                report_progress(
                    progress,
                    stage="planning",
                    step=step,
                    status="completed",
                    background=True,
                    severity="success",
                    message="Prepared the reviewed acceptance contract for Build",
                )

    pending = pending_preparations.get()
    admission = None
    if pending is not None and pending.start_contract is not None:
        admission = PendingPreparations()
        task = pending.start_contract(evidence, admission)
    else:
        task = asyncio.create_task(prepare(), name="prepare_build_contract")
    try:
        result = await plan
    except BaseException:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        raise
    if defer_preparation(task):
        if admission is not None:
            # Only already-admitted calls may finish after the plan is drafted.
            admission.tasks[task.get_name()] = task
    else:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    if not usage:
        return result
    return replace(
        result,
        input_token_count=reported_total(r.input_token_count for r in (result, *usage)),
        output_token_count=reported_total(
            r.output_token_count for r in (result, *usage)
        ),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in (result, *usage)
        ),
    )


class PlanningGenerationService:
    """Generate a complete implementation plan with exact-baseline human review."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
    ) -> RequirementsArtifactResponse:
        """Create a reviewed task plan and persist its exact inputs and review gates."""
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind="implementation_plan",
            supplemental_kinds=PLANNING_INPUTS,
        )
        recovered = await saved_deliverable(
            session,
            system_id,
            conversation_id,
            evidence,
            gate_key="implementation_planning",
        )
        if recovered is not None:
            return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type="implementation_plan",
            agent_key="implementation_plan_agent",
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(item.artifact_id) for item in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            original = await approved_source_documents(
                session,
                principal,
                system_id,
                evidence,
                provider,
                storage,
                progress,
                stage="planning",
            )
            if original is not None:
                evidence = replace(
                    evidence,
                    classification=ArtifactClassification.most_restrictive(
                        evidence.classification, original.classification
                    ),
                )
            result = await draft_with_verification(
                provider,
                evidence,
                progress,
                storage=storage,
                source_documents=original.sources if original is not None else (),
            )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        content = result.output.to_storage_json()
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        return await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            render_tasks(result.output),
            staged,
            storage,
            handle,
            artifact_kind="implementation_plan",
            filename="implementation-plan.json",
            gate_key="implementation_planning",
            approval_roles=(RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER),
            event_type="planning.created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
        )
