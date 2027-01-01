"""Record the authorized review decision for a Context Package.

The service verifies reviewer authority and confirms that the reviewed Context
Package still matches current evidence. It records accept or change decisions
without replacing external MetLife governance.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.claim import require_session_claim
from core.v1.services.context.context_evidence import (
    ContextEvidence,
    UnderstandingState,
)
from core.v1.services.context.context_package_service import DIRECT_CONTEXT_STEP
from core.v1.services.context.input_fingerprint import (
    FingerprintMessage,
    InputFingerprint,
)
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import (
    POLICY_REVIEW_EVENT,
    POLICY_REVIEW_NOTE,
    actor_approval,
    invalidate_dependent_reviews,
    policy_approval,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ContextDecisionResponse,
    ContextPackageDecisionRequest,
)
from model.database.v1 import (
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.constant import (
    EVENT_CONTEXT_DECISION_RECORDED,
    EVENT_CONVERSATION_REOPENED,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError, NotFoundError


class ContextApprovalService:
    """Validate and record authorized decisions on Context Packages."""

    @staticmethod
    async def decide(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ContextPackageDecisionRequest,
        correlation_id: UUID,
        *,
        by_policy: bool = False,
        storage: ArtifactStorage | None = None,
    ) -> ContextDecisionResponse:
        """Approve the latest Context Package or return it for changes."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        version_id = conversation.system_version_id
        await session.commit()

        try:
            await SystemVersionLockService.lock_exact(session, system_id, version_id)
            system = await session.scalar(
                select(System)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            locked_conversation = await session.scalar(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.system_id == system_id,
                    Conversation.system_version_id == version_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if system is None or locked_conversation is None:
                raise NotFoundError("Context Package not found.")
            ContextApprovalService.require_current_context(system, locked_conversation)
            package = await session.scalar(
                select(Artifact).where(
                    Artifact.id == request.package_artifact_id,
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "context_package",
                )
            )
            if package is None:
                raise NotFoundError("Context Package not found.")
            approval = await ContextApprovalService.pending_approval(
                session, system_id, version_id, package.id, lock=True
            )
            assignment = None
            if by_policy:
                policy_approval([approval], request.decision)
            else:
                _, assignment = await actor_approval(
                    session, principal.user_id, system_id, [approval], request.decision
                )
            latest_package_id = await session.scalar(
                select(Artifact.id)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "context_package",
                )
                .order_by(
                    Artifact.artifact_revision.desc(),
                    Artifact.uploaded_at.desc(),
                    Artifact.id.desc(),
                )
                .limit(1)
            )
            if latest_package_id != package.id:
                raise ConflictError("Only the newest Context Package can be decided.")
            if request.decision is ContextDecision.APPROVE:
                query = select(ArtifactObject.checksum_sha256).where(
                    ArtifactObject.artifact_id == package.id
                )
                if approval.subject_hash:
                    query = query.order_by(
                        ArtifactObject.created_at.desc(), ArtifactObject.id.desc()
                    ).limit(1)
                else:
                    query = query.distinct().limit(2)
                versions = list(await session.scalars(query))
                if len(versions) != 1 or approval.subject_hash not in (
                    None,
                    versions[0],
                ):
                    raise ConflictError(
                        "The Context Package differs from its reviewed version."
                    )
                approval.subject_hash = versions[0]
                await ContextApprovalService.require_fresh_evidence(
                    session,
                    system_id,
                    locked_conversation,
                    package,
                )
                if storage is not None and not by_policy:
                    from core.v1.services.conversation.review_questions import (
                        has_recorded_answer,
                        saved_questions,
                    )
                    from core.v1.services.lifecycle.evidence_service import (
                        ArtifactEvidenceService,
                    )
                    from core.v1.services.lifecycle.review_answers import (
                        load_project_review_answers,
                    )

                    pkg_object = await session.scalar(
                        select(ArtifactObject)
                        .where(ArtifactObject.artifact_id == package.id)
                        .order_by(
                            ArtifactObject.created_at.desc(), ArtifactObject.id.desc()
                        )
                        .limit(1)
                    )
                    if pkg_object is not None:
                        raw = await ArtifactEvidenceService.read_verified(
                            storage, pkg_object
                        )
                        pending = [
                            q
                            for q in saved_questions(
                                "context_package", package.artifact_revision, raw
                            )
                            if any(
                                marker in q.text.casefold()
                                for marker in (
                                    "decision pending",
                                    "pending decision",
                                )
                            )
                        ]
                        if pending:
                            answers = await load_project_review_answers(
                                session, system_id, version_id
                            )
                            unanswered = [
                                q
                                for q in pending
                                if not has_recorded_answer(q, answers)
                            ]
                            if unanswered:
                                raise ConflictError(
                                    f"Resolve {len(unanswered)} pending Context "
                                    "decision(s) in Conversation before approving and "
                                    "moving to Business requirements."
                                )

            now = datetime.now(UTC)
            approval.approver_id = assignment.user_id if assignment else None
            approval.authority_assignment_id = assignment.id if assignment else None
            approval.comment = POLICY_REVIEW_NOTE if by_policy else request.comment
            approval.decided_at = now
            if request.decision is ContextDecision.APPROVE:
                approval.status = ApprovalStatus.APPROVED
                refreshed_from = await session.scalar(
                    select(ApprovalInput.artifact_id).where(
                        ApprovalInput.approval_id == approval.id,
                        ApprovalInput.input_role == "context_refresh_base",
                    )
                )
                if refreshed_from is not None:
                    await invalidate_dependent_reviews(
                        session, system_id, version_id, refreshed_from, package.id, now
                    )
                system.current_stage = LifecycleStage.REQUIREMENTS
                locked_conversation.stage_key = LifecycleStage.REQUIREMENTS
                locked_conversation.status = ConversationStatus.OPEN
                locked_conversation.resolution_summary = None
                locked_conversation.resolved_at = None
                conversation_event_type = None
            else:
                approval.status = ApprovalStatus.CHANGES_REQUESTED
                locked_conversation.status = ConversationStatus.OPEN
                locked_conversation.resolution_summary = None
                locked_conversation.resolved_at = None
                conversation_event_type = EVENT_CONVERSATION_REOPENED
                session.add(
                    Message(
                        id=uuid4(),
                        conversation_id=conversation_id,
                        sender_id=principal.user_id,
                        sender_type=MessageSenderType.USER,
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
                        body=request.comment or "",
                        message_kind=MessageKind.COMMENT,
                    )
                )
            audit_events = [
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=None if by_policy else principal.user_id,
                    event_type=POLICY_REVIEW_EVENT
                    if by_policy
                    else EVENT_CONTEXT_DECISION_RECORDED,
                    subject_type="approval",
                    subject_id=approval.id,
                    correlation_id=correlation_id,
                )
            ]
            if conversation_event_type is not None:
                audit_events.append(
                    AuditEvent(
                        workspace_id=principal.workspace_id,
                        system_id=system_id,
                        user_id=principal.user_id,
                        event_type=conversation_event_type,
                        subject_type="conversation",
                        subject_id=locked_conversation.id,
                        correlation_id=correlation_id,
                    )
                )
            session.add_all(audit_events)
            await session.flush()
            response = ContextDecisionResponse(
                approval_id=approval.id,
                status=ApprovalStatus(approval.status),
                current_stage=LifecycleStage(system.current_stage),
                conversation_status=ConversationStatus(locked_conversation.status),
            )
            await require_session_claim(session, system_id)
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def pending_approval(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        package_id: UUID,
        *,
        lock: bool = False,
    ) -> Approval:
        """Find the review for this exact Context Package."""
        query = select(Approval).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.gate_key == "context",
            Approval.subject_type == "context_package",
            Approval.subject_id == package_id,
            Approval.evidence_artifact_id == package_id,
        )
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        approval = await session.scalar(query)
        if approval is None:
            raise NotFoundError("Context Package approval not found.")
        if approval.status != ApprovalStatus.PENDING:
            raise ConflictError("This Context Package has already been decided.")
        if approval.superseded_by_id is not None or approval.invalidated_at is not None:
            raise ConflictError("This Context Package is no longer pending review.")
        return approval

    @staticmethod
    async def require_fresh_evidence(
        session: AsyncSession,
        system_id: UUID,
        conversation: Conversation,
        package: Artifact,
        *,
        at_generation: bool = False,
    ) -> UnderstandingState | None:
        """Validate current review inputs or the original inputs for export."""
        package_execution = await session.scalar(
            select(Execution).where(
                Execution.system_id == system_id,
                Execution.system_version_id == conversation.system_version_id,
                Execution.thread_id == str(conversation.id),
                Execution.run_type == "context_package",
                Execution.status == "succeeded",
                Execution.output_artifact_id == package.id,
            )
        )
        if package_execution is None or package_execution.input_hash is None:
            raise ConflictError("Context Package evidence is incomplete.")
        cutoff = package_execution.started_at if at_generation else None
        grounding = await ContextEvidence.load_grounding(
            session, conversation.id, before=cutoff
        )
        builder = SourceContextBuilder()
        understanding = None
        records: tuple[FingerprintMessage, ...] = grounding.records
        if package_execution.step_key != DIRECT_CONTEXT_STEP:
            understanding = await ContextEvidence.load_archived_understanding(
                session, conversation, before=cutoff
            )
            try:
                await ContextEvidence.require_archived_understanding_fingerprint(
                    session, conversation, understanding, records
                )
            except ConflictError:
                raise ConflictError(
                    "The Context Package evidence has changed."
                ) from None
            records = (*records, understanding.message)
        package_selection = ExecutionService.decode_source_selection(
            package_execution.source_selection_text
        )
        package_sources = await builder.load_fingerprint_state(
            session,
            system_id,
            conversation.system_version_id,
            package_selection,
        )
        current_hash = InputFingerprint.build_from_state(
            conversation.system_version_id,
            package_sources.state_hash,
            package_sources.selected_artifact_ids,
            records,
        )
        if current_hash != package_execution.input_hash:
            raise ConflictError("The Context Package evidence has changed.")
        return understanding

    @staticmethod
    def require_current_context(system: System, conversation: Conversation) -> None:
        """Require the conversation to be on the working version in Context."""
        if system.working_version_id != conversation.system_version_id:
            raise ConflictError("The Context Package is not on the working version.")
        if (
            LifecycleStage(system.current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("This Context decision is no longer available.")
