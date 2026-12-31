"""Atomically persist a generated lifecycle deliverable.

This service writes the generated artifact, work items, traceability and
approval inputs in one transaction. It checks the expected lifecycle version and
cleans up staged storage if the database operation fails.
"""

import json
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.lifecycle.decision_records import require_current
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    require_current_draft,
)
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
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
from core.v1.services.lifecycle.persistence_cleanup import (
    cleanup_failed_persistence,
)
from core.v1.services.lifecycle.persistence_models import (
    add_traceability,
    approval_inputs,
    approvals,
    work_items,
)
from core.v1.services.lifecycle.review_preparation import prepare_next_review
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageResponse
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import AuditEvent, Conversation, Execution, Message, System
from utils.v1.enum import (
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ArtifactInputsChanged, ConflictError

logger = logging.getLogger(__name__)


class ArtifactPersistence:
    """Save generated artifacts, work items, and their approval evidence."""

    @staticmethod
    async def persist(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        evidence: ApprovedEvidence,
        rendered: RenderedDeliverable,
        staged: StagedGeneratedArtifact,
        storage: ArtifactStorage,
        handle: ExecutionHandle,
        *,
        artifact_kind: str,
        filename: str,
        gate_key: str,
        approval_roles: tuple[RoleKey, ...],
        event_type: str,
        correlation_id: UUID,
        result: AIResult,
        media_type: str = "text/markdown",
        file_extension: str = ".md",
        result_summary: str | None = None,
        manually_edited: bool = False,
        prepare_review: Callable[[System, Conversation], Awaitable[None]] | None = None,
        before_commit: Callable[[UUID], Awaitable[None]] | None = None,
    ) -> RequirementsArtifactResponse:
        """Save the deliverable and its review records in one transaction."""
        committing = False
        try:
            system, conversation = await SystemVersionLockService.lock_artifact_scope(
                session,
                workspace_id=principal.workspace_id,
                system_id=system_id,
                version_id=evidence.system_version_id,
                conversation_id=conversation_id,
            )
            if prepare_review is not None:
                await prepare_review(system, conversation)
            expected_stage = deliverable_stage(artifact_kind)
            require_current(system, conversation, expected_stage)
            await require_current_draft(
                session,
                system_id,
                evidence.system_version_id,
                artifact_kind,
                evidence.prior.artifact_id if evidence.prior else None,
            )
            current = await ArtifactEvidenceService.current_fingerprint(
                session,
                system_id,
                evidence.system_version_id,
                conversation_id,
                evidence.source.category,
                tuple(item.source.category for item in evidence.additional),
            )
            if current != evidence.fingerprint:
                raise ArtifactInputsChanged(
                    "Requirements inputs changed during generation."
                )
            artifact = await GeneratedArtifactService.add_models(
                session,
                staged,
                GeneratedArtifactMetadata(
                    system_id=system_id,
                    system_version_id=evidence.system_version_id,
                    created_by_id=principal.user_id,
                    kind=artifact_kind,
                    filename=filename,
                    classification=evidence.classification,
                    media_type=media_type,
                    file_extension=file_extension,
                ),
            )
            await session.flush()
            item_records = work_items(
                evidence.system_version_id,
                artifact.artifact_revision,
                rendered,
            )
            session.add_all(item_records)
            await session.flush()
            await add_traceability(session, system_id, evidence, rendered, item_records)
            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.SYSTEM
                if manually_edited
                else MessageSenderType.AGENT,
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
                body=rendered.message_body,
                message_kind=MessageKind.AGENT_RESPONSE,
            )
            approval_records = approvals(
                system_id,
                evidence,
                artifact.id,
                staged.stored_object.checksum_sha256,
                principal.user_id,
                artifact_kind,
                gate_key,
                approval_roles,
                assigned_user_ids=system.assigned_review_users(gate_key),
                review_optional=not system.requires_human_review(gate_key)
                and not manually_edited,
            )
            if rendered.approval_blocker:
                for approval in approval_records:
                    approval.review_optional = False
                    approval.scope_text = rendered.approval_blocker
            session.add_all([message, *approval_records])
            await session.flush()
            session.add_all(approval_inputs(system_id, evidence, approval_records))
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary=(
                    json.dumps({"test_coverage": rendered.test_coverage})
                    if rendered.test_coverage
                    else result_summary
                )
                or f"{artifact_kind.replace('_', ' ').title()} created.",
            )
            execution = await session.get(Execution, handle.id)
            assert execution is not None
            execution.output_artifact_id = artifact.id
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=event_type,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=correlation_id,
                )
            )
            response = RequirementsArtifactResponse(
                message=MessageResponse.model_validate(message).model_copy(
                    update={"artifact_ids": []}
                ),
                artifact_id=artifact.id,
                approval_ids=[approval.id for approval in approval_records],
            )
            if before_commit is not None:
                await before_commit(artifact.id)
            committing = True
            await ExecutionService.commit_result(
                session, handle, message.id, artifact.id
            )
        except BaseException as exc:
            await cleanup_failed_persistence(
                session,
                staged,
                storage,
                handle,
                (
                    "stale_input"
                    if isinstance(exc, ConflictError)
                    else "persistence_failed"
                ),
            )
            check_save_failure(exc, committing=committing)
            raise

        if not manually_edited and not rendered.approval_blocker:
            try:
                prepare_next_review(
                    principal,
                    system_id,
                    conversation_id,
                    artifact_kind,
                    response.artifact_id,
                    storage,
                )
            except Exception:
                logger.exception("Could not schedule private review preparation")
        return response
