"""Record governed approvals for each Data Design deliverable.

The service verifies the newest artifact and exact input fingerprint, then advances
after one eligible reviewer approves that revision.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.claim import require_session_claim
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.data_design.evidence import DataDesignEvidenceService
from core.v1.services.data_design.persistence import MODEL_QUESTIONS_PENDING
from core.v1.services.data_design.specs import SPECS
from core.v1.services.lifecycle.decision_records import (
    POLICY_REVIEW_EVENT,
    actor_approval,
    add_feedback,
    invalidate_replaced_inputs,
    latest_artifact,
    policy_approval,
    record_review_decision,
)
from core.v1.services.lifecycle.review_draft import FLOW_REVIEW_PENDING
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import (
    DataDesignDecisionRequest,
    DataDesignDecisionResponse,
    DataDesignStep,
)
from model.database.v1 import Approval, ArtifactObject, AuditEvent, Conversation, System
from utils.v1.constant import EVENT_DATA_DESIGN_DECISION_RECORDED
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
)
from utils.v1.errors import ConflictError, NotFoundError


class DataDesignDecisionService:
    """Apply one authorized decision to the exact current Data Design revision."""

    @staticmethod
    async def decide(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: DataDesignDecisionRequest,
        correlation_id: UUID,
        *,
        by_policy: bool = False,
    ) -> DataDesignDecisionResponse:
        """Record a decision and advance after the approval group completes."""
        spec = SPECS[request.step]
        if not spec.roles:
            raise ConflictError("This Data Design step does not require approval.")
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        scoped_conversation = scope.conversation
        assert scoped_conversation is not None
        version_id = scoped_conversation.system_version_id
        await session.commit()
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        system = await session.scalar(
            select(System)
            .where(
                System.id == system_id, System.workspace_id == principal.workspace_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        conversation = await session.scalar(
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.system_id == system_id,
                Conversation.system_version_id == version_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if system is None or conversation is None:
            raise NotFoundError("Data Design approval not found.")
        try:
            DataDesignEvidenceService.require_current(system, conversation)
            artifact = await latest_artifact(
                session, system_id, conversation.system_version_id, spec.kind
            )
            if artifact.id != request.artifact_id:
                raise ConflictError(
                    "Only the newest Data Design artifact can be decided."
                )
            approvals = list(
                await session.scalars(
                    select(Approval)
                    .where(
                        Approval.system_id == system_id,
                        Approval.system_version_id == conversation.system_version_id,
                        Approval.gate_key == spec.gate_key,
                        Approval.subject_id == artifact.id,
                        Approval.invalidated_at.is_(None),
                        Approval.superseded_by_id.is_(None),
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            )
            if not approvals or any(
                ApprovalStatus(item.status) is ApprovalStatus.CHANGES_REQUESTED
                for item in approvals
            ):
                raise ConflictError("This Data Design artifact requires revision.")
            if request.decision is ContextDecision.APPROVE and any(
                a.scope_text == FLOW_REVIEW_PENDING for a in approvals
            ):
                raise ConflictError(FLOW_REVIEW_PENDING)
            if request.decision is ContextDecision.APPROVE and any(
                a.scope_text == MODEL_QUESTIONS_PENDING for a in approvals
            ):
                raise ConflictError(
                    "Submit the ER answers for independent review before approval."
                )
            if by_policy:
                approval, assignment = (
                    policy_approval(approvals, request.decision),
                    None,
                )
            else:
                approval, assignment = await actor_approval(
                    session, principal.user_id, system_id, approvals, request.decision
                )
            await DataDesignDecisionService._require_fresh(
                session,
                artifact.id,
                approval,
                conversation.id,
                spec.step,
                spec.input_kinds,
            )
            now = datetime.now(UTC)
            comment = request.feedback_text()
            recorded = record_review_decision(
                approvals, approval, assignment, request.decision, comment, now
            )
            if request.decision is ContextDecision.REQUEST_CHANGES:
                await add_feedback(
                    session,
                    conversation_id,
                    principal.user_id,
                    f"[data_design:{request.step.value}] {comment or ''}",
                    revision_scope=request.selection_for(artifact.id, spec.kind),
                )
            elif recorded:
                await invalidate_replaced_inputs(session, artifact, now)
            if (
                request.step is DataDesignStep.MODEL
                and request.decision is ContextDecision.APPROVE
            ):
                system.current_stage = LifecycleStage.SOLUTION_DESIGN
                conversation.stage_key = LifecycleStage.SOLUTION_DESIGN
            if recorded:
                session.add(
                    AuditEvent(
                        workspace_id=principal.workspace_id,
                        system_id=system_id,
                        user_id=None if by_policy else principal.user_id,
                        event_type=POLICY_REVIEW_EVENT
                        if by_policy
                        else EVENT_DATA_DESIGN_DECISION_RECORDED,
                        subject_type="approval",
                        subject_id=approval.id,
                        correlation_id=correlation_id,
                    )
                )
            response = DataDesignDecisionResponse(
                approval_id=approval.id,
                status=ApprovalStatus(approval.status),
                remaining_roles=[],
                current_stage=LifecycleStage(system.current_stage),
                conversation_status=ConversationStatus(conversation.status),
                step=request.step,
            )
            await require_session_claim(session, system_id)
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _require_fresh(
        session: AsyncSession,
        artifact_id: UUID,
        approval: Approval,
        conversation_id: UUID,
        step: DataDesignStep,
        input_kinds: tuple[str, ...],
    ) -> None:
        """Reject decisions when the subject or any generation input has changed."""
        artifact_object = await session.scalar(
            select(ArtifactObject)
            .where(ArtifactObject.artifact_id == artifact_id)
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
        )
        if (
            artifact_object is None
            or artifact_object.checksum_sha256 != approval.subject_hash
        ):
            raise ConflictError("The Data Design artifact has changed.")
        current = await DataDesignEvidenceService.current_fingerprint(
            session,
            approval.system_id,
            approval.system_version_id,
            conversation_id,
            step=step,
            input_kinds=input_kinds,
        )
        if current != approval.input_fingerprint:
            raise ConflictError("The Data Design inputs have changed.")


__all__ = ["DataDesignDecisionService"]
