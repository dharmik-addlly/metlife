"""Reopen an approved generated artifact for evidenced QA feedback.

Preserve historical decisions and require fresh artifacts and approvals.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import add_feedback, latest_artifact
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import ConversationCreateRequest
from model.database.v1 import AuditEvent, Execution
from utils.v1.enum import LifecycleStage, RoleKey
from utils.v1.errors import AuthorizationError, ConflictError


async def reopen_artifact_for_qa(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    comment: str,
    correlation_id: UUID,
    *,
    artifact_kind: Literal["architecture_design", "html_prototype", "build_candidate"],
) -> dict:
    """Preserve old approvals and require a fresh candidate and fresh review gates."""
    expected, target, view = {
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
        "build_candidate": (LifecycleStage.TEST, LifecycleStage.BUILD, "build"),
    }[artifact_kind]
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    version_id = scope.system.working_version_id
    await session.commit()
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, for_update=True
    )
    await session.refresh(scope.system)
    if (
        not principal.is_workspace_admin
        and RoleKey.TECHNICAL_OWNER not in scope.system_roles
    ):
        raise AuthorizationError(
            "Technical Owner authority is required to reopen an artifact."
        )
    if (
        scope.system.working_version_id != version_id
        or scope.system.current_stage
        not in (
            {
                LifecycleStage.SYNTHETIC_DATA,
                LifecycleStage.PLANNING,
                LifecycleStage.BUILD,
            }
            if artifact_kind == "html_prototype"
            else {expected}
        )
    ):
        raise ConflictError(
            "QA reopening requires the immediately following lifecycle stage."
        )
    artifact = await latest_artifact(session, system_id, version_id, artifact_kind)
    if artifact.id != artifact_id:
        raise ConflictError("Only the newest approved artifact may be reopened.")
    await approved_input(session, system_id, version_id, artifact_kind)
    active = await session.scalar(
        select(Execution.id)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.run_type == "build_candidate",
            Execution.status == "running",
        )
        .limit(1)
    )
    if active is not None:
        raise ConflictError(
            "Stop or finish the active Build execution before reopening its inputs."
        )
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
    await add_feedback(session, conversation.id, principal.user_id, comment)
    session.add(
        AuditEvent(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type=view + ".reopened_for_qa",
            subject_type="artifact",
            subject_id=artifact_id,
            correlation_id=correlation_id,
        )
    )
    await session.commit()
    return {
        "conversation_id": str(conversation.id),
        "source_artifact_id": str(artifact_id),
        "current_stage": target.value,
        "fresh_approvals_required": True,
    }
