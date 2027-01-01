"""Reopen an approved generated artifact for evidenced QA feedback.

Preserve historical decisions and require fresh artifacts and approvals.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import add_feedback, latest_artifact
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import ConversationCreateRequest
from model.database.v1 import AgentRun, Approval, AuditEvent, Conversation, Execution
from utils.v1.enum import ApprovalStatus, ConversationStatus, LifecycleStage, ReviewGate
from utils.v1.errors import ConflictError
from utils.v1.review_gates import REVIEW_GATE_KINDS
from utils.v1.section_access import require_section_editor

# Every stage through application testing consumes the approved ER model.
# Keep the reopen window, in-flight checks and stale reviews in sync.
_ER_DOWNSTREAM = {
    LifecycleStage.SOLUTION_DESIGN: ReviewGate.ARCHITECTURE,
    LifecycleStage.TEST_CASES: ReviewGate.TEST_CASES,
    LifecycleStage.INTERACTIVE_PROTOTYPE: ReviewGate.PROTOTYPE,
    LifecycleStage.SYNTHETIC_DATA: ReviewGate.SYNTHETIC_DATA,
    LifecycleStage.PLANNING: ReviewGate.IMPLEMENTATION_PLANNING,
    LifecycleStage.BUILD: ReviewGate.BUILD,
    LifecycleStage.TEST: ReviewGate.FINAL_TESTS,
}


async def reopen_artifact_for_qa(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    comment: str,
    correlation_id: UUID,
    *,
    artifact_kind: Literal[
        "data_flow_design",
        "entity_relationship_design",
        "architecture_design",
        "html_prototype",
        "synthetic_dataset",
        "build_candidate",
    ],
    field_rename: dict | None = None,
    step_override: Literal["mapping", "model"] | None = None,
    commit: bool = True,
) -> dict:
    """Preserve old approvals and require a fresh candidate and fresh review gates."""
    expected, target, view = {
        "data_flow_design": (
            LifecycleStage.DATA_DESIGN,
            LifecycleStage.DATA_DESIGN,
            "data_flow",
        ),
        "entity_relationship_design": (
            LifecycleStage.SOLUTION_DESIGN,
            LifecycleStage.DATA_DESIGN,
            "data_model",
        ),
        "architecture_design": (
            LifecycleStage.TEST_CASES,
            LifecycleStage.SOLUTION_DESIGN,
            "architecture",
        ),
        "html_prototype": (
            LifecycleStage.BUILD,
            LifecycleStage.INTERACTIVE_PROTOTYPE,
            "prototype",
        ),
        "synthetic_dataset": (
            LifecycleStage.PLANNING,
            LifecycleStage.SYNTHETIC_DATA,
            "synthetic_data",
        ),
        "build_candidate": (LifecycleStage.TEST, LifecycleStage.BUILD, "build"),
    }[artifact_kind]
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    version_id = scope.system.working_version_id
    if field_rename is None and commit:
        await session.commit()
    elif field_rename is not None and artifact_kind != "entity_relationship_design":
        raise ConflictError("A field rename requires an ER diagram.")
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, for_update=True
    )
    require_section_editor(scope, principal, artifact_kind)

    allowed_stages = {expected}
    if artifact_kind == "html_prototype":
        allowed_stages.update({LifecycleStage.SYNTHETIC_DATA, LifecycleStage.PLANNING})
    if artifact_kind in {"entity_relationship_design", "data_flow_design"}:
        allowed_stages.update(_ER_DOWNSTREAM)
    if (
        scope.system.working_version_id != version_id
        or scope.system.current_stage not in allowed_stages
    ):
        raise ConflictError("This artifact cannot be reopened at the current stage.")
    artifact = await latest_artifact(session, system_id, version_id, artifact_kind)
    if artifact.id != artifact_id:
        raise ConflictError("Only the newest approved artifact may be reopened.")
    approved, _ = await approved_input(session, system_id, version_id, artifact_kind)
    if approved.id != artifact.id:
        raise ConflictError("The newest revision has no matching approved content.")
    guarded_runs = {"build_candidate"}
    if artifact_kind in {"entity_relationship_design", "data_flow_design"}:
        guarded_runs.update(REVIEW_GATE_KINDS[gate] for gate in _ER_DOWNSTREAM.values())
        guarded_runs.add("task_build_candidate")
    if artifact_kind == "data_flow_design":
        guarded_runs.add("entity_relationship_design")
    if artifact_kind == "synthetic_dataset":
        guarded_runs.add("implementation_plan")
    active = await session.scalar(
        select(Execution.run_type)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.run_type.in_(guarded_runs),
            Execution.status == "running",
        )
        .limit(1)
    )
    if active == "implementation_plan":
        raise ConflictError(
            "Finish the active planning run before reopening its inputs."
        )
    if active in {"build_candidate", "task_build_candidate"}:
        raise ConflictError(
            "Stop or finish the active Build execution before reopening its inputs."
        )
    if active is not None:
        raise ConflictError("Finish the active run before reopening this input.")
    if artifact_kind == "architecture_design":
        downstream = await session.scalar(
            select(Execution.id)
            .where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.run_type == "test_case_baseline",
                Execution.status.in_(("running", "succeeded")),
            )
            .limit(1)
        )
        if downstream is not None:
            raise ConflictError(
                "Architecture can be reopened before test-case generation starts."
            )
    if artifact_kind in {
        "data_flow_design",
        "entity_relationship_design",
        "synthetic_dataset",
    } and await session.scalar(
        select(AgentRun.id)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == version_id,
            AgentRun.action != "chat",
            AgentRun.status.in_(("queued", "running")),
        )
        .limit(1)
    ):
        raise ConflictError("Finish the active run before reopening this input.")
    if artifact_kind == "synthetic_dataset" and await session.scalar(
        select(Approval.id)
        .where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.gate_key == ReviewGate.IMPLEMENTATION_PLANNING,
            Approval.status.in_((ApprovalStatus.PENDING, ApprovalStatus.APPROVED)),
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
        .limit(1)
    ):
        raise ConflictError("Resolve the current plan before reopening its test data.")
    if artifact_kind in {"entity_relationship_design", "data_flow_design"}:
        thread = await session.scalar(
            select(Execution.thread_id)
            .where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.output_artifact_id == artifact.id,
                Execution.status == "succeeded",
            )
            .limit(1)
        )
        conversation = await session.get(Conversation, UUID(thread)) if thread else None
        if (
            conversation is None
            or conversation.system_id != system_id
            or conversation.system_version_id != version_id
        ):
            raise ConflictError("The saved review conversation is unavailable.")
        conversation.stage_key = target
        conversation.status = ConversationStatus.OPEN
        conversation.resolved_at = None
        conversation.resolution_summary = None
        invalidated_gates = set(_ER_DOWNSTREAM.values())
        if artifact_kind == "data_flow_design":
            invalidated_gates.add(ReviewGate.DATA_MODEL)
        downstream_reviews = update(Approval).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.gate_key.in_(invalidated_gates),
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
        # Preserve the original signer, time and decision for historical approvals.
        await session.execute(
            downstream_reviews.where(Approval.status == ApprovalStatus.APPROVED).values(
                invalidated_at=func.now()
            )
        )
        step = (
            "flow"
            if artifact_kind == "data_flow_design"
            else "mapping"
            if field_rename or step_override == "mapping"
            else "model"
        )
        comment = f"[data_design:{step}] {comment}"
        await session.execute(
            downstream_reviews.where(Approval.status == ApprovalStatus.PENDING).values(
                status=ApprovalStatus.INVALIDATED,
                invalidated_at=func.now(),
                approver_id=principal.user_id,
                decided_at=func.greatest(func.now(), Approval.requested_at),
                comment=(
                    "The approved Data Design input was reopened for technical review."
                ),
            )
        )
    else:
        scope.system.current_stage = target
        await session.flush()
        conversation = await ConversationService.create(
            session,
            principal,
            system_id,
            version_id,
            ConversationCreateRequest(stage_key=target, view_key=view),
            correlation_id,
            commit=False,
        )
    scope.system.current_stage = target
    await add_feedback(session, conversation.id, principal.user_id, comment)
    session.add(
        AuditEvent(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type="data_model.field_rename"
            if field_rename
            else view + ".reopened_for_qa",
            details=field_rename,
            subject_type="artifact",
            subject_id=artifact_id,
            correlation_id=correlation_id,
        )
    )
    if field_rename is None and commit:
        await session.commit()
    return {
        "conversation_id": str(conversation.id),
        "source_artifact_id": str(artifact_id),
        "current_stage": target.value,
        "fresh_approvals_required": True,
    }
