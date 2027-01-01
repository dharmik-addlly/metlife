"""Record role-based decisions for generated artifacts across lifecycle stages.

Each decision is bound to the current artifact and its evidence. One eligible
reviewer approves that version and advances the lifecycle.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from core.v1.services.agents.claim import require_session_claim
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.case_plan_hold import case_approval_blocked
from core.v1.services.lifecycle.decision_records import (
    POLICY_REVIEW_EVENT,
    actor_approval,
    add_feedback,
    invalidate_replaced_inputs,
    latest_artifact,
    policy_approval,
    record_review_decision,
    require_current,
    require_fresh,
    set_item_status,
)
from core.v1.services.lifecycle.deliverable import (
    PENDING_ARCHITECTURE_DECISIONS,
    PENDING_TEST_DECISIONS,
)
from core.v1.services.lifecycle.evidence_queries import (
    RETIRED_SOURCE_ROLES,
    approved_input,
    deliverable_stage,
    latest_artifact_object,
)
from core.v1.services.lifecycle.review_draft import REQUIREMENTS_REVIEW_PENDING
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.build import StartBuildAction
from model.api.v1.delivery_stage import StartSyntheticDataAction
from model.api.v1.planning import StartPlanningAction
from model.api.v1.prototype import StartPrototypeAction
from model.api.v1.requirements import (
    RequirementsDecisionRequest,
    RequirementsDecisionResponse,
    StartTestCasesAction,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    ApprovalInput,
    Artifact,
    AuditEvent,
    Conversation,
    Execution,
    System,
)
from model.database.v1.github import GitHubConnection
from utils.v1.constant import (
    EVENT_CONVERSATION_RESOLVED,
    EVENT_REQUIREMENTS_DECISION_RECORDED,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
)
from utils.v1.errors import ConflictError, NotFoundError

_NEXT_COMMANDS = {
    "architecture_design": StartTestCasesAction(action="start_test_cases"),
    "test_case_baseline": StartPrototypeAction(action="start_prototype"),
    "html_prototype": StartSyntheticDataAction(action="start_synthetic_data"),
    "synthetic_dataset": StartPlanningAction(action="start_planning"),
    "implementation_plan": StartBuildAction(action="start_build"),
}


async def _queue_next_stage(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    artifact_kind: str,
    correlation_id: UUID,
) -> None:
    """Enqueue the follow-up in the same transaction as the final approval."""
    command = _NEXT_COMMANDS.get(artifact_kind)
    if command is None:
        return
    # Queue admission refreshes the system row with autoflush disabled in production.
    await session.flush()
    if artifact_kind == "implementation_plan":
        settings = BuildConfig()
        if not settings.AIAE_BUILD_ENABLED:
            return
        if settings.requires_delivery(system_id):
            if not GitHubConfig().GITHUB_AUTO_DELIVERY:
                return
            connection_id = await session.scalar(
                select(GitHubConnection.id).where(
                    GitHubConnection.system_id == system_id,
                    GitHubConnection.status == "connected",
                )
            )
            if connection_id is None:
                return
    from core.v1.services.agents.jobs.service import AgentRunService

    await AgentRunService.submit(
        session,
        principal,
        system_id,
        command,
        correlation_id,
        idempotency_key=f"approved-{artifact_id}-{command.action}",
        commit=False,
        approved_plan_id=artifact_id
        if artifact_kind == "implementation_plan"
        else None,
        approved_handoff_id=artifact_id
        if artifact_kind != "implementation_plan"
        else None,
    )


async def require_approved_handoff(
    session: AsyncSession, run: AgentRun, artifact_id: str, action: str
) -> None:
    """Authorize only automatic generation following an exact current approval."""
    artifact = await session.get(Artifact, UUID(artifact_id))
    system = await session.get(System, run.system_id)
    command = _NEXT_COMMANDS.get(artifact.kind) if artifact else None
    if (
        artifact is None
        or system is None
        or command is None
        or action != command.action
        or action == "start_build"
        or artifact.system_id != run.system_id
        or artifact.introduced_in_version_id != run.system_version_id
        or system.working_version_id != run.system_version_id
    ):
        raise ConflictError("This automatic handoff is no longer current.")
    approved, _ = await approved_input(
        session, run.system_id, run.system_version_id, artifact.kind
    )
    if approved.id != artifact.id:
        raise ConflictError("A newer approval has replaced this handoff.")


async def queue_build_after_repository_connection(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    correlation_id: UUID,
) -> None:
    """Start Build when a late repository connection completes its prerequisites."""
    system = await session.get(System, system_id)
    if system is None or system.current_stage != LifecycleStage.BUILD:
        return
    version_id = system.working_version_id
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
    if (
        system is None
        or system.current_stage != LifecycleStage.BUILD
        or system.working_version_id != version_id
    ):
        return
    already_started = await session.scalar(
        select(AgentRun.id)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == version_id,
            AgentRun.action == "start_build",
        )
        .limit(1)
    )
    if already_started or await latest_artifact_object(
        session, system_id, version_id, "build_candidate"
    ):
        return
    try:
        plan, _ = await approved_input(
            session, system_id, version_id, "implementation_plan"
        )
    except ConflictError:
        return
    await _queue_next_stage(
        session, principal, system_id, plan.id, "implementation_plan", correlation_id
    )


async def _refresh_source_selection(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> list[UUID] | None:
    """Reuse confirmed Mapping inputs, plus sources introduced through Context sync."""
    from core.v1.services.data_design.evidence import DataDesignEvidenceService

    catalog = await latest_artifact_object(
        session, system_id, version_id, "data_source_catalog"
    )
    history = (
        await session.execute(
            select(ApprovalInput.input_role, ApprovalInput.artifact_id)
            .join(Approval, ApprovalInput.approval_id == Approval.id)
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == version_id,
                Approval.status == ApprovalStatus.APPROVED,
                ApprovalInput.input_role.in_(
                    ("context_refresh_upload", *RETIRED_SOURCE_ROLES)
                ),
            )
            .order_by(Approval.decided_at, ApprovalInput.id)
        )
    ).all()
    retired = {
        artifact_id for role, artifact_id in history if role in RETIRED_SOURCE_ROLES
    }
    if catalog is None:
        if not retired:
            return None
        from core.v1.services.lifecycle.execution_service import ExecutionService

        current, _ = await approved_input(
            session, system_id, version_id, "context_package"
        )
        selection = await session.scalar(
            select(Execution.source_selection_text)
            .where(
                Execution.system_id == system_id,
                Execution.system_version_id == version_id,
                Execution.output_artifact_id == current.id,
                Execution.status == "succeeded",
                Execution.run_type == "context_package",
            )
            .order_by(Execution.completed_at.desc(), Execution.id.desc())
            .limit(1)
        )
        return ExecutionService.decode_source_selection(selection)
    selected = await DataDesignEvidenceService.selected_source_ids(
        session, system_id, version_id, catalog[0].id
    )
    if selected is None:
        from core.v1.services.context.source_context_builder import SourceContextBuilder

        earlier_ids = list(
            await session.scalars(
                select(Artifact.id).where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "source_document",
                    Artifact.uploaded_at <= catalog[0].uploaded_at,
                )
            )
        )
        selected = list(
            (
                await SourceContextBuilder().load_fingerprint_state(
                    session,
                    system_id,
                    version_id,
                    earlier_ids,
                    include_message_sources=False,
                )
            ).selected_artifact_ids
        )
    uploaded = [
        artifact_id for role, artifact_id in history if role == "context_refresh_upload"
    ]
    return (
        list(dict.fromkeys(i for i in [*selected, *uploaded] if i not in retired))
        or None
    )


class ArtifactDecisionService:
    """Apply review decisions to the current artifact and workflow stage."""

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
        by_policy: bool = False,
        storage: ArtifactStorage | None = None,
    ) -> RequirementsDecisionResponse:
        """Record an authorized decision and advance on approval."""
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
                raise ConflictError("This baseline requires revision.")
            if request.decision is ContextDecision.APPROVE:
                if any(
                    item.scope_text == PENDING_TEST_DECISIONS for item in approvals
                ) and await case_approval_blocked(
                    session, system_id, artifact.id, storage
                ):
                    raise ConflictError(PENDING_TEST_DECISIONS)
                for item in approvals:
                    if item.scope_text in {
                        PENDING_ARCHITECTURE_DECISIONS,
                        REQUIREMENTS_REVIEW_PENDING,
                    }:
                        raise ConflictError(item.scope_text)
            if by_policy:
                approval, assignment = (
                    policy_approval(approvals, request.decision),
                    None,
                )
            else:
                approval, assignment = await actor_approval(
                    session, principal.user_id, system_id, approvals, request.decision
                )
            subject, inputs = await require_fresh(
                session, artifact, approval, conversation_id
            )
            if (
                artifact_kind == "final_test_report"
                and request.decision is ContextDecision.APPROVE
            ):
                from core.v1.services.build.handover import require_qa_ready

                await require_qa_ready(system_id, storage, inputs, subject)
            if (
                artifact_kind == "synthetic_dataset"
                and request.decision is ContextDecision.APPROVE
            ):
                from core.v1.services.delivery_stages.upload import (
                    require_uploaded_coverage,
                )

                await require_uploaded_coverage(
                    session, system_id, version_id, artifact, storage
                )
            if (
                artifact_kind == "implementation_plan"
                and request.decision is ContextDecision.APPROVE
            ):
                from core.v1.services.planning.preflight import require_plan_ready

                if storage is None:
                    raise ConflictError("Plan approval needs verified test inputs.")
                await require_plan_ready(
                    session,
                    storage,
                    system_id,
                    version_id,
                    artifact.id,
                    approval.subject_hash,
                )
            now = datetime.now(UTC)
            comment = request.feedback_text()
            recorded = record_review_decision(
                approvals, approval, assignment, request.decision, comment, now
            )
            data_design_source_ids = None
            item_type = (
                "requirement"
                if artifact_kind == "requirement_baseline"
                else "implementation_task"
                if artifact_kind == "implementation_plan"
                else "test_scenario"
            )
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
                    session,
                    conversation_id,
                    principal.user_id,
                    comment or "",
                    revision_scope=request.selection_for(artifact.id, artifact_kind),
                )
            else:
                if recorded:
                    await invalidate_replaced_inputs(session, artifact, now)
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
                    if artifact.artifact_revision > 1:
                        data_design_source_ids = await _refresh_source_selection(
                            session, system_id, version_id
                        )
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
            if request.decision is ContextDecision.APPROVE:
                await _queue_next_stage(
                    session,
                    principal,
                    system_id,
                    artifact.id,
                    artifact_kind,
                    correlation_id,
                )
            if recorded:
                session.add(
                    AuditEvent(
                        workspace_id=principal.workspace_id,
                        system_id=system_id,
                        user_id=None if by_policy else principal.user_id,
                        event_type=POLICY_REVIEW_EVENT
                        if by_policy
                        else EVENT_REQUIREMENTS_DECISION_RECORDED,
                        subject_type="approval",
                        subject_id=approval.id,
                        correlation_id=correlation_id,
                    )
                )
            response = RequirementsDecisionResponse(
                approval_id=approval.id,
                status=ApprovalStatus(approval.status),
                remaining_roles=[],
                current_stage=LifecycleStage(system.current_stage),
                conversation_status=ConversationStatus(conversation.status),
                data_design_source_ids=data_design_source_ids,
            )
            await require_session_claim(session, system_id)
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise
