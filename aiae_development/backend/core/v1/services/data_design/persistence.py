"""Persist one structured Data Design deliverable and any review requests.

Persistence locks the exact system version, revalidates every generation input, stores
canonical JSON, records readable review output and invalidates dependent old approvals.
"""

from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
)
from core.v1.services.data_design.specs import SPECS, DataDesignSpec
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageOutput, MessageResponse
from model.api.v1.data_design import DataDesignArtifactResponse, DataDesignStep
from model.database.v1 import (
    Approval,
    ApprovalInput,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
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


class DataDesignPersistence:
    """Atomically persist one generated Data Design artifact and its reviews."""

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
    ) -> DataDesignArtifactResponse:
        """Write the artifact, exact input records, approvals, message and audit."""
        try:
            await SystemVersionLockService.lock_exact(
                session, system_id, evidence.system_version_id
            )
            system = await session.scalar(
                select(System)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            conversation = await session.scalar(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.system_id == system_id,
                    Conversation.system_version_id == evidence.system_version_id,
                )
                .with_for_update()
            )
            if system is None or conversation is None:
                raise ConflictError("Data Design scope is no longer current.")
            DataDesignEvidenceService.require_current(system, conversation)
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
                    classification=evidence.classification,
                    media_type="application/json",
                    file_extension=".json",
                ),
            )
            await session.flush()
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
                body=f"{spec.progress_name.capitalize()} is ready for review.",
                message_kind=MessageKind.AGENT_RESPONSE,
            )
            approvals = DataDesignPersistence._approvals(
                system_id,
                evidence,
                artifact.id,
                staged,
                principal.user_id,
                spec,
                review_optional=not system.requires_human_review(spec.gate_key),
                assigned_user_ids=system.assigned_review_users(spec.gate_key),
            )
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
                result_summary=f"{spec.progress_name.title()} created.",
            )
            execution = await session.get(Execution, handle.id)
            assert execution is not None
            execution.output_artifact_id = artifact.id
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_DATA_DESIGN_ARTIFACT_CREATED,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=correlation_id,
                )
            )
            response = DataDesignArtifactResponse(
                message=MessageResponse.model_validate(message).model_copy(
                    update={
                        "output": MessageOutput(
                            artifact_id=artifact.id,
                            kind=artifact.kind,
                            revision=artifact.artifact_revision,
                        )
                    }
                ),
                artifact_id=artifact.id,
                approval_ids=[item.id for item in approvals],
                step=spec.step,
            )
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            await GeneratedArtifactService.discard(session, storage, staged)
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
    ) -> None:
        """Invalidate approvals for the revised step and every dependent later step."""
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
            .values(status=ApprovalStatus.INVALIDATED, invalidated_at=func.now())
        )


__all__ = ["DataDesignPersistence"]
