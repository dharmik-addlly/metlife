"""Manage follow-up requests against visible, exact-version deliverables.

The service owns artifact visibility, approval checks, idempotency and audit
records. API routes only pass the request and present the results.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    require_approved_artifacts,
)
from core.v1.services.lifecycle.summary import REVIEWED_KINDS
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ChangeRequestCreate, ChangeRequestResponse
from model.database.v1 import (
    AgentRun,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
    Message,
)
from utils.v1.constant import REQUIREMENT_CHANGE_VIEW_PREFIX
from utils.v1.errors import ConflictError, NotFoundError
from utils.v1.section_access import require_section_editor


async def list_project_change_requests(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
) -> list[dict]:
    """Return saved feedback on the project's deliverables for conversation history."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    rows = list(
        (
            await session.execute(
                select(ArtifactChangeRequest, Artifact)
                .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == scope.version.id,
                )
                .order_by(
                    ArtifactChangeRequest.created_at.desc(), ArtifactChangeRequest.id
                )
            )
        ).all()
    )
    req_views = {
        f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{feedback.id}": feedback.id
        for feedback, _ in rows
    }
    thread_by_request: dict[UUID, UUID] = {}
    if req_views:
        for view_key, conv_id in (
            await session.execute(
                select(Conversation.view_key, Conversation.id).where(
                    Conversation.system_id == system_id,
                    Conversation.system_version_id == scope.version.id,
                    Conversation.view_key.in_(req_views.keys()),
                )
            )
        ).all():
            thread_by_request[req_views[view_key]] = conv_id
    results = []
    for feedback, artifact in rows:
        conversation_id = thread_by_request.get(feedback.id)
        message_id = None
        if conversation_id is None and feedback.comment:
            row = (
                await session.execute(
                    select(Message.conversation_id, Message.id)
                    .join(Conversation, Conversation.id == Message.conversation_id)
                    .where(
                        Conversation.system_id == system_id,
                        Conversation.system_version_id == scope.version.id,
                        Message.sender_type == "user",
                        Message.body.contains(feedback.comment[:120], autoescape=True),
                    )
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(1)
                )
            ).first()
            if row is not None:
                conversation_id, message_id = row
        results.append(
            {
                **ChangeRequestResponse.model_validate(feedback).model_dump(),
                "artifact_id": artifact.id,
                "kind": artifact.kind,
                "stage_key": deliverable_stage(artifact.kind),
                "revision": artifact.artifact_revision,
                "conversation_id": conversation_id,
                "message_id": message_id,
            }
        )
    return results


async def _visible_artifact(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> Artifact:
    """Resolve an artifact only after checking access to its project."""
    await ConversationScopeService.load_visible(session, principal, system_id)
    artifact = await session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id, Artifact.system_id == system_id
        )
    )
    if artifact is None:
        raise NotFoundError("Reviewed artifact not found.")
    return artifact


async def list_change_requests(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> list[ChangeRequestResponse]:
    """Read feedback for the visible artifact revision."""
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    requests = list(
        await session.scalars(
            select(ArtifactChangeRequest)
            .where(ArtifactChangeRequest.artifact_id == artifact_id)
            .order_by(ArtifactChangeRequest.created_at.desc(), ArtifactChangeRequest.id)
        )
    )
    runs = {}
    if requests and artifact.kind == "requirement_baseline":
        for view_key, run_id, status, conv_id in await session.execute(
            select(
                Conversation.view_key, AgentRun.id, AgentRun.status, Conversation.id
            )
            .join(AgentRun, AgentRun.conversation_id == Conversation.id)
            .where(
                Conversation.system_id == system_id,
                Conversation.system_version_id == artifact.introduced_in_version_id,
                Conversation.view_key.in_(
                    [f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{item.id}" for item in requests]
                ),
                AgentRun.action == "start_requirements",
            )
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
        ):
            runs.setdefault(
                view_key,
                {
                    "draft_run_id": run_id,
                    "draft_run_status": status,
                    "conversation_id": conv_id,
                },
            )
    responses = []
    for item in requests:
        extra = dict(runs.get(f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{item.id}", {}))
        if not extra.get("conversation_id") and item.comment:
            row = (
                await session.execute(
                    select(Message.conversation_id, Message.id)
                    .join(Conversation, Conversation.id == Message.conversation_id)
                    .where(
                        Conversation.system_id == system_id,
                        Conversation.system_version_id
                        == artifact.introduced_in_version_id,
                        Message.sender_type == "user",
                        Message.body.contains(item.comment[:120], autoescape=True),
                    )
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(1)
                )
            ).first()
            if row is not None:
                extra["conversation_id"], extra["message_id"] = row
        responses.append(ChangeRequestResponse.model_validate(item).model_copy(update=extra))
    return responses


async def request_artifact_changes(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    payload: ChangeRequestCreate,
    correlation_id: UUID,
    *,
    commit: bool = True,
) -> ChangeRequestResponse:
    """Record post-approval feedback for later review."""
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    require_section_editor(scope, principal, artifact.kind)
    version_id = artifact.introduced_in_version_id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    selection = payload.selection_for(artifact_id, artifact.kind)
    comment = payload.feedback_text()
    existing = await session.get(ArtifactChangeRequest, payload.id)
    if existing is not None:
        if (
            existing.artifact_id != artifact_id
            or existing.requested_by_id != principal.user_id
            or existing.revision_scope != selection
            or existing.comment != comment
        ):
            raise ConflictError("This change request identifier is already in use.")
        if not payload.start_revision:
            return ChangeRequestResponse.model_validate(existing)
    if artifact.kind not in REVIEWED_KINDS or artifact.kind == "data_source_catalog":
        raise ConflictError("This artifact does not have an approval review.")
    if artifact.kind != "requirement_baseline":
        try:
            await require_approved_artifacts(session, system_id, version_id, [artifact])
        except ConflictError as error:
            raise ConflictError(
                "Complete the approval review before submitting follow-up changes."
            ) from error
    row = existing
    if row is None:
        row = ArtifactChangeRequest(
            id=payload.id,
            artifact_id=artifact_id,
            requested_by_id=principal.user_id,
            comment=comment,
            revision_scope=selection,
        )
        session.add(row)
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type="artifact.change_requested",
                subject_type="artifact",
                subject_id=artifact_id,
                correlation_id=correlation_id,
            )
        )
        await session.flush()
    response = ChangeRequestResponse.model_validate(row)
    if payload.start_revision:
        from core.v1.services.requirements.approved_revision import (
            queue_requirement_change,
        )

        if artifact.kind != "requirement_baseline":
            raise ConflictError(
                "Select a requirement to start a revision from this request."
            )
        started = await queue_requirement_change(
            session,
            principal,
            system_id,
            artifact_id,
            row.id,
            correlation_id,
            commit=False,
        )
        response = response.model_copy(
            update={"draft_run_id": started.id, "draft_run_status": started.status}
        )
    if commit:
        await session.commit()
    return response


async def draft_saved_requirement_change(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    correlation_id: UUID,
) -> AgentRunSubmissionResponse:
    """Start a reviewable Requirements revision from an exact saved request."""
    from core.v1.services.requirements.approved_revision import queue_requirement_change

    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    if artifact.kind != "requirement_baseline":
        raise ConflictError("Draft changes to approved requirements from Requirements.")
    try:
        return await queue_requirement_change(
            session,
            principal,
            system_id,
            artifact_id,
            request_id,
            correlation_id,
        )
    except BaseException:
        await session.rollback()
        raise
