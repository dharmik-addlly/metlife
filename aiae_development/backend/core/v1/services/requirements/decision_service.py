"""Record exact-role decisions for Requirements-stage approval groups.

The service records role-specific accept or change decisions for requirement and test-
case baselines. It advances the lifecycle only after every required role has supplied a
valid decision.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.requirements.decision_records import (
    actor_approval,
    add_feedback,
    latest_artifact,
    require_current,
    require_fresh,
    set_item_status,
)
from core.v1.services.requirements.evidence_queries import deliverable_stage
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import (
    RequirementsDecisionRequest,
    RequirementsDecisionResponse,
)
from model.database.v1 import (
    Approval,
    AuditEvent,
    Conversation,
    System,
)
from utils.v1.constant import (
    EVENT_CONVERSATION_RESOLVED,
    EVENT_REQUIREMENTS_DECISION_RECORDED,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)
from utils.v1.errors import ConflictError, NotFoundError


class RequirementsDecisionService:
    """Coordinate requirements decision business operations."""

    @staticmethod
    async def decide(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: RequirementsDecisionRequest,
        correlation_id: UUID,
        *,
        artifact_kind: str,
        gate_key: str,
    ) -> RequirementsDecisionResponse:
        """Record and apply the decision for requirements decision."""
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
            )
            conversation = await session.scalar(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.system_id == system_id,
                    Conversation.system_version_id == version_id,
                )
                .with_for_update()
            )
            if system is None or conversation is None:
                raise NotFoundError("Requirements approval not found.")
            expected_stage = deliverable_stage(artifact_kind)
            require_current(system, conversation, expected_stage)
            artifact = await latest_artifact(
                session, system_id, version_id, artifact_kind
            )
            if artifact.id != request.artifact_id:
                raise ConflictError("Only the newest baseline can be decided.")
            approvals = list(
                await session.scalars(
                    select(Approval)
                    .where(
                        Approval.system_id == system_id,
                        Approval.system_version_id == version_id,
                        Approval.gate_key == gate_key,
                        Approval.subject_id == artifact.id,
                    )
                    .with_for_update()
                )
            )
            if not approvals or any(
                ApprovalStatus(item.status) is ApprovalStatus.CHANGES_REQUESTED
                for item in approvals
            ):
                raise ConflictError("This baseline requires revision.")
            approval, assignment = await actor_approval(
                session, principal.user_id, system_id, approvals
            )
            await require_fresh(session, artifact, approval, conversation_id)
            now = datetime.now(UTC)
            approval.approver_id = principal.user_id
            approval.authority_assignment_id = assignment.id
            approval.comment = request.comment
            approval.decided_at = now
            approval.status = (
                ApprovalStatus.APPROVED
                if request.decision is ContextDecision.APPROVE
                else ApprovalStatus.CHANGES_REQUESTED
            )
            item_type = (
                "requirement"
                if artifact_kind == "requirement_baseline"
                else "implementation_task"
                if artifact_kind == "implementation_plan"
                else "test_scenario"
            )
            remaining = [
                RoleKey(item.required_role_key)
                for item in approvals
                if item is not approval
                and ApprovalStatus(item.status) is ApprovalStatus.PENDING
            ]
            if request.decision is ContextDecision.REQUEST_CHANGES:
                if artifact_kind in {
                    "requirement_baseline",
                    "implementation_plan",
                    "test_case_baseline",
                }:
                    await set_item_status(
                        session,
                        version_id,
                        item_type,
                        artifact.artifact_revision,
                        "changes_requested",
                    )
                await add_feedback(
                    session, conversation_id, principal.user_id, request.comment or ""
                )
            elif not remaining:
                if artifact_kind in {
                    "requirement_baseline",
                    "implementation_plan",
                    "test_case_baseline",
                }:
                    await set_item_status(
                        session,
                        version_id,
                        item_type,
                        artifact.artifact_revision,
                        "approved",
                    )
                if artifact_kind == "requirement_baseline":
                    system.current_stage = LifecycleStage.DATA_DESIGN
                    conversation.stage_key = LifecycleStage.DATA_DESIGN
                    conversation.status = ConversationStatus.OPEN
                    conversation.resolution_summary = None
                    conversation.resolved_at = None
                else:
                    next_stage = {
                        "test_case_baseline": LifecycleStage.INTERACTIVE_PROTOTYPE,
                        "architecture_design": LifecycleStage.TEST_CASES,
                        "synthetic_dataset": LifecycleStage.PLANNING,
                        "implementation_plan": LifecycleStage.BUILD,
                        "html_prototype": LifecycleStage.SYNTHETIC_DATA,
                        "build_candidate": LifecycleStage.TEST,
                        "final_test_report": LifecycleStage.TEST,
                    }[artifact_kind]
                    system.current_stage = next_stage
                    conversation.stage_key = next_stage
                    conversation.status = (
                        ConversationStatus.OPEN
                        if artifact_kind == "build_candidate"
                        else ConversationStatus.RESOLVED
                    )
                    conversation.resolution_summary = {
                        "test_case_baseline": "Test cases approved for prototyping.",
                        "architecture_design": "Architecture approved for Test Cases.",
                        "synthetic_dataset": "Test data approved for planning.",
                        "implementation_plan": "Task plan approved for build.",
                        "html_prototype": "HTML prototype approved for synthetic data.",
                        "build_candidate": "Application build approved for testing.",
                        "final_test_report": "Final tests approved for handover.",
                    }[artifact_kind]
                    conversation.resolved_at = (
                        None if artifact_kind == "build_candidate" else now
                    )
                    session.add(
                        AuditEvent(
                            workspace_id=principal.workspace_id,
                            system_id=system_id,
                            user_id=principal.user_id,
                            event_type=EVENT_CONVERSATION_RESOLVED,
                            subject_type="conversation",
                            subject_id=conversation.id,
                            correlation_id=correlation_id,
                        )
                    )
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_REQUIREMENTS_DECISION_RECORDED,
                    subject_type="approval",
                    subject_id=approval.id,
                    correlation_id=correlation_id,
                )
            )
            response = RequirementsDecisionResponse(
                approval_id=approval.id,
                status=ApprovalStatus(approval.status),
                remaining_roles=(
                    remaining if request.decision is ContextDecision.APPROVE else []
                ),
                current_stage=LifecycleStage(system.current_stage),
                conversation_status=ConversationStatus(conversation.status),
            )
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise
