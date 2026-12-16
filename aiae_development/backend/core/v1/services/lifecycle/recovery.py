"""Reuse a fully persisted deliverable after an interrupted checkpoint write.

Recovery requires the same conversation, exact input fingerprint and pending reviews.
An unrelated start cannot replace a deliverable that is already awaiting human review.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from model.api.v1.conversation import MessageResponse
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Approval, AuditEvent, Execution, Message
from utils.v1.constant import EVENT_CONVERSATION_CREATED
from utils.v1.errors import ConflictError


async def saved_deliverable(
    session: AsyncSession,
    system_id: UUID,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
    *,
    gate_key: str,
) -> RequirementsArtifactResponse | None:
    """Recover the current completed generation or require explicit review/revision."""
    if evidence.prior is None:
        return None
    approvals = list(
        await session.scalars(
            select(Approval).where(
                Approval.system_id == system_id,
                Approval.system_version_id == evidence.system_version_id,
                Approval.subject_id == evidence.prior.artifact_id,
                Approval.gate_key == gate_key,
                Approval.superseded_by_id.is_(None),
            )
        )
    )
    if any(
        item.status == "changes_requested" and item.invalidated_at is None
        for item in approvals
    ):
        return None
    if (
        approvals
        and all(
            item.invalidated_at is not None
            or item.status in {"approved", "invalidated"}
            for item in approvals
        )
        and any(item.input_fingerprint != evidence.fingerprint for item in approvals)
    ):
        # The lifecycle already reopened this stage after an upstream change.
        # Create fresh evidence and reviews; never reuse historical approvals.
        return None
    if gate_key in {"architecture", "prototype", "build"}:
        # The reopening service already checks authority and approved input roles.
        # Only its exact artifact/conversation audit pair permits this new revision.
        correction_conversation = select(AuditEvent.correlation_id).where(
            AuditEvent.system_id == system_id,
            AuditEvent.subject_id == conversation_id,
            AuditEvent.event_type == EVENT_CONVERSATION_CREATED,
        )
        reopened = await session.scalar(
            select(AuditEvent.id)
            .where(
                AuditEvent.system_id == system_id,
                AuditEvent.subject_id == evidence.prior.artifact_id,
                AuditEvent.event_type == gate_key + ".reopened_for_qa",
                AuditEvent.correlation_id.in_(correction_conversation),
            )
            .limit(1)
        )
        if reopened is not None:
            return None
    execution = await session.scalar(
        select(Execution).where(
            Execution.system_id == system_id,
            Execution.system_version_id == evidence.system_version_id,
            Execution.thread_id == str(conversation_id),
            Execution.output_artifact_id == evidence.prior.artifact_id,
            Execution.input_hash == evidence.fingerprint,
            Execution.status == "succeeded",
        )
    )
    if (
        execution is not None
        and approvals
        and all(
            item.invalidated_at is None
            and item.status == "pending"
            and item.input_fingerprint == evidence.fingerprint
            and item.subject_hash == evidence.prior.checksum_sha256
            for item in approvals
        )
    ):
        message = await session.get(Message, UUID(execution.checkpoint_id))
        if message is not None and message.conversation_id == conversation_id:
            response = RequirementsArtifactResponse(
                message=MessageResponse.model_validate(message).model_copy(
                    update={"artifact_ids": []}
                ),
                artifact_id=evidence.prior.artifact_id,
                approval_ids=[item.id for item in approvals],
            )
            await session.commit()
            return response
    raise ConflictError(
        "Review the saved deliverable or request changes "
        "before generating another version."
    )
