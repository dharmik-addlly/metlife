"""Coordinate approved evidence, model generation and immutable task-plan storage.

This domain reuses the existing execution, artifact, exact-input persistence and role
review machinery. It adds no planning tables or separate provider integration.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.generated_artifact_service import GeneratedArtifactService
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.planning.rendering import render_tasks
from core.v1.services.requirements.evidence_queries import deliverable_inputs
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.services.requirements.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.requirements.persistence import RequirementsPersistence
from core.v1.services.requirements.recovery import saved_deliverable
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import RoleKey

PLANNING_INPUTS = deliverable_inputs("implementation_plan")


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
        evidence = await RequirementsEvidenceService.load(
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
            result = await draft_implementation_plan(
                provider, evidence, progress, storage=storage
            )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        content = result.output.model_dump_json()
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        return await RequirementsPersistence.persist(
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
