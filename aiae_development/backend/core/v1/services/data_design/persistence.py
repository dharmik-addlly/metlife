"""Persist one structured Data Design deliverable and any review requests.

Persistence locks the exact system version, revalidates every generation input, stores
canonical JSON, records readable review output and invalidates dependent old approvals.
"""

from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
)
from core.v1.services.data_design.flow_key_contract import publication_details
from core.v1.services.data_design.model_draft import QuestionDraft
from core.v1.services.data_design.model_integrity import VerifiedERWrite
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)
from core.v1.services.data_design.specs import SPECS, DataDesignSpec
from core.v1.services.lifecycle.decision_records import dependent_artifact_ids
from core.v1.services.lifecycle.evidence_queries import require_current_draft
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
    check_save_failure,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.lifecycle.review_draft import (
    FLOW_REVIEW_PENDING,
    MODEL_QUESTIONS_PENDING,
    ReviewDraft,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageOutput, MessageResponse
from model.api.v1.data_design import DataDesignArtifactResponse, DataDesignStep
from model.database.v1 import (
    Approval,
    ApprovalInput,
    Artifact,
    AuditEvent,
    Execution,
    Message,
)
from utils.v1.constant import EVENT_DATA_DESIGN_ARTIFACT_CREATED
from utils.v1.enum import ApprovalStatus, MessageKind, MessageSenderType
from utils.v1.errors import ConflictError

_ORDER = {
    DataDesignStep.SOURCES: 0,
    DataDesignStep.MAPPING: 1,
    DataDesignStep.FLOW: 2,
    DataDesignStep.MODEL: 3,
}


def _reference_details(
    result: AIResult, evidence: DataDesignEvidence, checksum: str
) -> dict:
    """Publish field and transformation references for these exact bytes."""
    value = result.output
    if isinstance(value, DataSourceCatalog):
        references = value.field_references()
    elif isinstance(value, MappingFeasibilityDesign):
        catalogs = [
            item.source.content
            for item in evidence.inputs
            if item.source.category == "data_source_catalog"
        ]
        catalog = (
            DataSourceCatalog.model_validate_json(catalogs[0])
            if len(catalogs) == 1
            else None
        )
        references = value.field_references(catalog)
    else:
        return {}
    return {
        "artifact_sha256": checksum,
        "field_references": references.model_dump(mode="json"),
    }


class DataDesignPersistence:
    """Atomically persist one generated Data Design artifact and its reviews."""

    @staticmethod
    async def recover_saved(
        session: AsyncSession,
        system_id: UUID,
        conversation_id: UUID,
        evidence: DataDesignEvidence,
        spec: DataDesignSpec,
        correlation_id: UUID,
    ) -> DataDesignArtifactResponse | None:
        """Reconcile a commit made just before the worker lost its graph checkpoint."""
        saved = await session.scalar(
            select(Execution)
            .where(
                Execution.correlation_id == correlation_id,
                Execution.system_id == system_id,
                Execution.system_version_id == evidence.system_version_id,
                Execution.thread_id == str(conversation_id),
                Execution.run_type == spec.kind,
                Execution.status == "succeeded",
            )
            .order_by(Execution.completed_at.desc())
            .limit(1)
        )
        if saved is None:
            return None
        if (
            not evidence.prior
            or saved.output_artifact_id != evidence.prior.artifact_id
            or saved.input_hash != evidence.fingerprint
            or not saved.checkpoint_id
        ):
            raise ConflictError("The saved Data Design result is no longer current.")
        artifact = await session.get(Artifact, saved.output_artifact_id)
        message = await session.get(Message, UUID(saved.checkpoint_id))
        if (
            not artifact
            or not message
            or message.conversation_id != conversation_id
            or message.generated_by_execution_id != saved.id
        ):
            raise ConflictError("The saved Data Design result is incomplete.")
        approvals = list(
            await session.scalars(
                select(Approval).where(
                    Approval.system_version_id == evidence.system_version_id,
                    Approval.subject_id == artifact.id,
                    Approval.status == ApprovalStatus.PENDING,
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                )
            )
        )
        if sorted(item.required_role_key for item in approvals) != sorted(spec.roles):
            raise ConflictError("The Data Design review has changed.")
        return DataDesignPersistence._response(message, artifact, approvals, spec)

    @staticmethod
    def _response(
        message: Message,
        artifact: Artifact,
        approvals: list[Approval],
        spec: DataDesignSpec,
    ) -> DataDesignArtifactResponse:
        """Build the review response for the saved artifact and its approvals."""
        output = MessageOutput(
            artifact_id=artifact.id,
            kind=artifact.kind,
            revision=artifact.artifact_revision,
        )
        return DataDesignArtifactResponse(
            message=MessageResponse.model_validate(message).model_copy(
                update={"output": output}
            ),
            artifact_id=artifact.id,
            approval_ids=[item.id for item in approvals],
            step=spec.step,
        )

    @staticmethod
    async def persist(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        evidence: DataDesignEvidence,
        staged: StagedGeneratedArtifact,
        storage: ArtifactStorage,
        handle: ExecutionHandle,
        spec: DataDesignSpec,
        correlation_id: UUID,
        result: AIResult,
        *,
        key_contract: VerifiedERWrite | None = None,
        group_history: list[dict] | None = None,
    ) -> DataDesignArtifactResponse:
        """Write the artifact, exact input records, approvals, message and audit."""
        committing = False
        try:
            system, conversation = await SystemVersionLockService.lock_artifact_scope(
                session,
                workspace_id=principal.workspace_id,
                system_id=system_id,
                version_id=evidence.system_version_id,
                conversation_id=conversation_id,
            )
            DataDesignEvidenceService.require_current(system, conversation)
            await require_current_draft(
                session,
                system_id,
                evidence.system_version_id,
                spec.kind,
                evidence.prior.artifact_id if evidence.prior else None,
            )
            current = await DataDesignEvidenceService.current_fingerprint(
                session,
                system_id,
                evidence.system_version_id,
                conversation_id,
                step=spec.step,
                input_kinds=spec.input_kinds,
                source_artifact_ids=evidence.source_artifact_ids,
            )
            if current != evidence.fingerprint:
                raise ConflictError("Data Design inputs changed during generation.")
            await DataDesignPersistence._invalidate_dependent_approvals(
                session,
                system_id,
                evidence.system_version_id,
                spec.step,
                principal.user_id,
                prior_id=evidence.prior.artifact_id if evidence.prior else None,
            )
            artifact = await GeneratedArtifactService.add_models(
                session,
                staged,
                GeneratedArtifactMetadata(
                    system_id=system_id,
                    system_version_id=evidence.system_version_id,
                    created_by_id=principal.user_id,
                    kind=spec.kind,
                    filename=spec.filename,
                    artifact_id=evidence.output_artifact_id,
                    classification=evidence.classification,
                    media_type="application/json",
                    file_extension=".json",
                ),
            )
            await session.flush()
            pending = (
                FLOW_REVIEW_PENDING
                if isinstance(result, ReviewDraft)
                else MODEL_QUESTIONS_PENDING
                if isinstance(result, QuestionDraft)
                else None
            )
            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=(
                    int(
                        await session.scalar(
                            select(func.max(Message.sequence_no)).where(
                                Message.conversation_id == conversation_id
                            )
                        )
                        or 0
                    )
                    + 1
                ),
                body=pending
                or f"{spec.progress_name.capitalize()} is ready for review.",
                message_kind=MessageKind.AGENT_RESPONSE,
            )
            approvals = DataDesignPersistence._approvals(
                system_id,
                evidence,
                artifact.id,
                staged,
                principal.user_id,
                spec,
                review_optional=result.model != "field-rename"
                and not system.requires_human_review(spec.gate_key),
                assigned_user_ids=system.assigned_review_users(spec.gate_key),
            )
            if pending:
                for approval in approvals:
                    approval.review_optional = False
                    approval.scope_text = pending
            session.add_all([message, *approvals])
            await session.flush()
            session.add_all(
                DataDesignPersistence._approval_inputs(system_id, evidence, approvals)
            )
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary=(
                    result.summary()
                    if isinstance(result, ReviewDraft)
                    else pending or f"{spec.progress_name.title()} created."
                ),
            )
            execution = await session.get(Execution, handle.id)
            assert execution is not None
            execution.output_artifact_id = artifact.id
            details = (
                publication_details(
                    evidence,
                    result.output,
                    staged.stored_object.checksum_sha256,
                    key_contract,
                )
                if spec.step is DataDesignStep.FLOW
                else _reference_details(
                    result, evidence, staged.stored_object.checksum_sha256
                )
            )
            if group_history:
                details["artifact_sha256"] = staged.stored_object.checksum_sha256
                details["design_check_groups"] = group_history
                details["review_status"] = "open" if pending else "reviewed"
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_DATA_DESIGN_ARTIFACT_CREATED,
                    details=details or None,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=correlation_id,
                )
            )
            response = DataDesignPersistence._response(
                message, artifact, approvals, spec
            )
            committing = True
            await ExecutionService.commit_result(
                session, handle, message.id, artifact.id
            )
            return response
        except BaseException as error:
            await session.rollback()
            await GeneratedArtifactService.discard(session, storage, staged)
            check_save_failure(error, committing=committing)
            raise

    @staticmethod
    def _approvals(
        system_id: UUID,
        evidence: DataDesignEvidence,
        artifact_id: UUID,
        staged: StagedGeneratedArtifact,
        user_id: UUID,
        spec: DataDesignSpec,
        *,
        review_optional: bool = False,
        assigned_user_ids: list[str] | None = None,
    ) -> list[Approval]:
        """Create a role specific approval group for the exact JSON revision."""
        group_id = uuid4()
        return [
            Approval(
                id=uuid4(),
                approval_group_id=group_id,
                system_id=system_id,
                system_version_id=evidence.system_version_id,
                gate_key=spec.gate_key,
                subject_type=spec.kind,
                subject_id=artifact_id,
                required_role_key=role,
                evidence_artifact_id=artifact_id,
                requested_by_id=user_id,
                status=ApprovalStatus.PENDING,
                review_optional=review_optional,
                assigned_user_ids=assigned_user_ids,
                subject_hash=staged.stored_object.checksum_sha256,
                input_fingerprint=evidence.fingerprint,
                scope_text=f"Exact {spec.progress_name} revision",
            )
            for role in spec.roles
        ]

    @staticmethod
    def _approval_inputs(
        system_id: UUID,
        evidence: DataDesignEvidence,
        approvals: list[Approval],
    ) -> list[ApprovalInput]:
        """Record every generated and uploaded object covered by the approval."""
        identities = [
            (
                item.artifact_id,
                item.object_id,
                item.checksum_sha256,
                item.source.category,
            )
            for item in evidence.inputs
        ]
        if evidence.raw_context is not None:
            used_sources = {
                source.artifact_id for source in evidence.raw_context.sources
            }
            identities.extend(
                (
                    item.artifact_id,
                    item.object_id,
                    item.checksum_sha256,
                    "source_document"
                    if item.artifact_id in used_sources
                    else "source_document_skipped",
                )
                for item in evidence.raw_context.object_identities
            )
        return [
            ApprovalInput(
                system_id=system_id,
                approval_id=approval.id,
                artifact_id=artifact_id,
                artifact_object_id=object_id,
                input_role=input_role[:40],
                input_hash=checksum,
            )
            for approval in approvals
            for artifact_id, object_id, checksum, input_role in identities
        ]

    @staticmethod
    async def _invalidate_dependent_approvals(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        step: DataDesignStep,
        actor_id: UUID,
        *,
        prior_id: UUID | None,
    ) -> None:
        """Mark current dependent reviews stale, preserving historic human decisions."""
        dependent_gates = [
            spec.gate_key
            for candidate, spec in SPECS.items()
            if _ORDER[candidate] >= _ORDER[step]
        ]
        scope = (
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.gate_key.in_(dependent_gates),
            Approval.invalidated_at.is_(None),
        )
        if prior_id is not None:
            # Older installations can lack materialized input links. Retain the
            # stage-wide fallback for those reviews until their scope is known.
            input_link = (
                select(ApprovalInput.id)
                .where(
                    ApprovalInput.approval_id == Approval.id,
                    ApprovalInput.input_role == SPECS[step].kind,
                )
                .exists()
            )
            scope = (
                *scope,
                or_(
                    Approval.subject_id == prior_id,
                    Approval.subject_id.in_(
                        dependent_artifact_ids(system_id, version_id, prior_id)
                    ),
                    ~input_link,
                ),
            )
        await session.execute(
            update(Approval)
            .where(
                *scope,
                Approval.status == ApprovalStatus.PENDING,
                Approval.superseded_by_id.is_(None),
            )
            .values(
                status=ApprovalStatus.INVALIDATED,
                approver_id=actor_id,
                decided_at=func.greatest(func.now(), Approval.requested_at),
                invalidated_at=func.now(),
                comment="Superseded by a revised Data Design input.",
            )
        )
        await session.execute(
            update(Approval)
            .where(*scope, Approval.status == ApprovalStatus.APPROVED)
            .values(invalidated_at=func.now())
        )


__all__ = ["DataDesignPersistence"]
