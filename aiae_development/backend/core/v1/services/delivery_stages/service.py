"""Generate new stages through existing evidence, quality review and atomic
storage.

Generation uses approved inputs, independent quality review and atomic artifact
persistence. Uploads follow the same validation and human review boundary
without model rewriting.
"""

import hashlib
import re
from time import perf_counter
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.generated_artifact_service import GeneratedArtifactService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.delivery_stages.validation import (
    validate_architecture,
    validate_dataset,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.validation import invalid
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
from utils.v1.errors import AuthorizationError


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
        uploaded: SyntheticDataset | None = None,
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
            )
        spec = SPECS[stage]
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        roles = set(spec.roles)
        if not principal.is_workspace_admin and not roles.intersection(
            scope.system_roles
        ):
            raise AuthorizationError(
                "An assigned reviewer or administrator must start this operation."
            )
        evidence = await RequirementsEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind=spec.kind,
            supplemental_kinds=deliverable_inputs(spec.kind),
        )
        if uploaded is None:
            recovered = await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key=stage
            )
            if recovered is not None:
                return recovered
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
            prompt_version=stage + "-v1",
            correlation_id=correlation_id,
        )
        request = AIRequest(
            system_instruction=load_agent_prompt(spec.prompt),
            messages=(
                AIMessage(
                    role="user",
                    text="Create the complete deliverable from approved evidence.",
                ),
                *evidence.review_messages,
            ),
            sources=(
                evidence.source,
                *(i.source for i in evidence.additional),
                *((evidence.prior.source,) if evidence.prior else ()),
            ),
            response_schema=spec.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=stage + "-v1",
            max_output_tokens=32768,
            thinking_level="high",
        )
        usage = []

        def validate(output: ArchitectureDesign | SyntheticDataset) -> None:
            """Enforce schema identities and constraints before persisting output."""
            if stage == "architecture":
                validate_architecture(
                    output, set(re.findall(r"\bREQ-\d{3,}\b", evidence.source.content))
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

        try:
            if uploaded is None:
                output = await reviewed_draft(
                    provider,
                    request,
                    validate,
                    (
                        "Trace each approved requirement through the architecture "
                        "nodes and labeled edges. Check trust boundaries, identity, "
                        "data storage, failure paths and operational controls against "
                        "the actual evidence. Reject invented runtime AI where none "
                        "is required, and unsupported provider or security claims."
                        if stage == "architecture"
                        else "Check evidence coverage, correctness and exact schema "
                        "identities."
                    ),
                    usage,
                    progress,
                    storage,
                    stage=stage,
                )
            else:
                output = uploaded
                validate(output)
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
        )
