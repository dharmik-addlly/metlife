"""Coordinate approved evidence, model generation and immutable prototype storage.

This domain reuses the existing execution, artifact, exact-input persistence and role
review machinery. It adds no prototype tables or separate provider integration.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.generated_artifact_service import GeneratedArtifactService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.requirements.evidence_queries import deliverable_inputs
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.services.requirements.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.requirements.persistence import RequirementsPersistence
from core.v1.services.requirements.recovery import saved_deliverable
from core.v1.services.requirements.rendering import RenderedDeliverable
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import RoleKey
from utils.v1.errors import ConflictError

PROTOTYPE_INPUTS = deliverable_inputs("html_prototype")


class PrototypeGenerationService:
    """Generate one complete HTML prototype with exact-baseline human review."""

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
        """Create a reviewed prototype and persist its exact inputs and review gates."""
        evidence = await RequirementsEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind="html_prototype",
            supplemental_kinds=PROTOTYPE_INPUTS,
        )
        task_source = next(
            i for i in evidence.additional if i.source.category == "implementation_plan"
        )
        approved_plan = PlanningBundle.model_validate_json(task_source.source.content)
        actual = {
            (
                evidence.artifact_id,
                evidence.object_id,
                evidence.source.category,
                evidence.checksum_sha256,
            ),
            *(
                (i.artifact_id, i.object_id, i.source.category, i.checksum_sha256)
                for i in evidence.additional
                if i.source.category != "implementation_plan"
            ),
        }
        planned = {
            (i.artifact_id, i.object_id, i.kind, i.checksum_sha256)
            for i in approved_plan.inputs
        }
        if planned != actual:
            raise ConflictError(
                "The approved plan does not match current requirements/data design."
            )
        recovered = await saved_deliverable(
            session, system_id, conversation_id, evidence, gate_key="prototype"
        )
        if recovered is not None:
            return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type="html_prototype",
            agent_key="prototype_agent",
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(item.artifact_id) for item in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            result = await draft_prototype(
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
        plan = result.output.plan
        return await RequirementsPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=content,
                message_body=f"{plan.title}: {len(plan.screens)} detailed HTML "
                "screens ready for review.",
                work_items=(),
            ),
            staged,
            storage,
            handle,
            artifact_kind="html_prototype",
            filename="html-prototype.json",
            gate_key="prototype",
            approval_roles=(RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER),
            event_type="prototype.created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
        )
