"""Generate new stages through existing evidence, quality review and atomic
storage.

Generation uses approved inputs, independent quality review and atomic artifact
persistence. Uploads follow the same validation and human review boundary
without model rewriting.
"""

import hashlib
import re
from collections.abc import Awaitable, Callable
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter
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
        evidence = await ArtifactEvidenceService.load(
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
        prompt_version = "architecture-v3" if stage == "architecture" else f"{stage}-v1"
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
                *approved_inputs,
                *((evidence.prior.source,) if evidence.prior else ()),
            ),
            response_schema=spec.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=prompt_version,
            max_output_tokens=32768,
            thinking_level="high",
        )
        usage = []

        def validate(output: ArchitectureDesign | SyntheticDataset) -> None:
            """Enforce schema identities and constraints before persisting output."""
            if stage == "architecture":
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

        try:
            if uploaded is None:
                output = await reviewed_draft(
                    provider,
                    request,
                    validate,
                    (
                        "Trace each approved requirement through the architecture "
                        "nodes and labeled edges. Check whether citations support the "
                        "claim and its status, including trade-offs, trust boundaries, "
                        "write ownership, failure paths and operational controls. "
                        "For runtime AI check evidence inputs, output contracts, "
                        "authorization, recovery and evaluation against approved scope."
                        " Reject unsupported runtime AI, technology, provider and "
                        "security claims."
                        if stage == "architecture"
                        else "Check evidence coverage, correctness and exact schema "
                        "identities."
                    ),
                    usage,
                    progress,
                    storage,
                    stage=stage,
                    coverage_subjects=(
                        architecture_review_subjects
                        if stage == "architecture"
                        else None
                    ),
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


def architecture_review_subjects(output: BaseModel) -> dict[str, tuple[str, str]]:
    """Bind one independent semantic-review row to each node and connection."""
    architecture = ArchitectureDesign.model_validate(output)
    subjects = {}
    for view in architecture.views:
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
