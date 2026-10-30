"""Generate governed requirement and test-case baselines.

The service selects the fixed generation contract, gathers approved evidence and
validates structured provider output. Rendering and persistence are delegated to focused
collaborators before returning the new baseline.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.generated_artifact_service import GeneratedArtifactService
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.services.requirements.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.requirements.generation_specs import (
    REQUIREMENTS_SPEC,
    TEST_CASES_SPEC,
    GenerationSpec,
)
from core.v1.services.requirements.persistence import RequirementsPersistence
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import WorkItem


class RequirementsGenerationService:
    """Coordinate requirements generation business operations."""

    @staticmethod
    async def generate_requirements(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
    ) -> RequirementsArtifactResponse:
        """Generate requirements from the approved inputs."""
        return await RequirementsGenerationService._generate(
            session,
            principal,
            system_id,
            conversation_id,
            provider,
            storage,
            correlation_id,
            REQUIREMENTS_SPEC,
        )

    @staticmethod
    async def generate_test_cases(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
    ) -> RequirementsArtifactResponse:
        """Generate test cases from the approved inputs."""
        return await RequirementsGenerationService._generate(
            session,
            principal,
            system_id,
            conversation_id,
            provider,
            storage,
            correlation_id,
            TEST_CASES_SPEC,
        )

    @staticmethod
    async def _generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        spec: GenerationSpec,
    ) -> RequirementsArtifactResponse:
        """Generate requirements generation from approved evidence."""
        evidence = await RequirementsEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind=spec.input_kind,
            output_kind=spec.kind,
        )
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=str(evidence.artifact_id),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=spec.prompt_version,
            correlation_id=correlation_id,
        )
        try:
            result = await provider.generate(
                AIRequest(
                    system_instruction=load_agent_prompt(spec.prompt),
                    messages=(
                        AIMessage(
                            role="user",
                            text=(
                                "Generate the governed "
                                f"{spec.kind.replace('_', ' ')}. "
                                "Use only the supplied evidence."
                            ),
                        ),
                        *evidence.review_messages,
                    ),
                    sources=(
                        evidence.source,
                        *((evidence.prior.source,) if evidence.prior else ()),
                    ),
                    response_schema=spec.schema,
                    model=gemini_config.GEMINI_MODEL,
                    prompt_version=spec.prompt_version,
                    max_output_tokens=gemini_config.GEMINI_MAX_OUTPUT_TOKENS,
                    thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
                )
            )
            if spec.kind == "requirement_baseline":
                rendered = RequirementsRenderer.requirements(result.output, evidence)
            else:
                requirement_ids = set(
                    await session.scalars(
                        select(WorkItem.item_key).where(
                            WorkItem.system_version_id == evidence.system_version_id,
                            WorkItem.item_type == "requirement",
                            WorkItem.status == "approved",
                        )
                    )
                )
                await session.commit()
                rendered = RequirementsRenderer.test_cases(
                    result.output, requirement_ids
                )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        try:
            staged = await GeneratedArtifactService.stage_markdown(
                storage, rendered.markdown
            )
        except BaseException as exc:
            await fail_staging(session, handle)
            raise exc
        return await RequirementsPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            rendered,
            staged,
            storage,
            handle,
            artifact_kind=spec.kind,
            filename=spec.filename,
            gate_key=spec.gate_key,
            approval_roles=spec.roles,
            event_type=spec.event_type,
            correlation_id=correlation_id,
            result=result,
        )
