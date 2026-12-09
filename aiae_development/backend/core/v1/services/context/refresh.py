"""Bind a Context refresh to saved evidence and the current project version.

Reuse the approved package's question thread and freeze the evidence selected for
the new draft without changing the active stage until that draft is persisted.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import RefreshContextAction
from model.database.v1 import (
    Artifact,
    ArtifactChangeRequest,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
)
from utils.v1.enum import LifecycleStage, RoleKey, SystemStatus
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


@dataclass(frozen=True, slots=True)
class ContextRefresh:
    """Describe the approved base and exact source set for one refresh."""

    conversation_id: UUID
    base_artifact_id: UUID
    artifact_ids: list[UUID]
    unchanged: bool = False


async def prepare_refresh(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    request: RefreshContextAction,
) -> ContextRefresh:
    """Keep formal answers in their existing thread and select exact source objects."""
    from core.v1.services.lifecycle.decision_records import add_feedback
    from core.v1.services.lifecycle.execution_service import ExecutionService
    from core.v1.services.system.version_lock_service import SystemVersionLockService

    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    assert scope.version is not None
    version_id = scope.version.id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    await session.refresh(scope.system, with_for_update=True)
    if (
        scope.system.working_version_id != version_id
        or scope.system.status
        in {
            SystemStatus.PAUSED,
            SystemStatus.ARCHIVED,
            SystemStatus.DELETED,
        }
        or scope.system.current_stage in {LifecycleStage.INTAKE, LifecycleStage.CONTEXT}
    ):
        raise ConflictError(
            "Context refresh is unavailable while the project is paused "
            "or in Context review."
        )
    base, _ = await approved_input(session, system_id, version_id, "context_package")
    if request.base_artifact_id is not None and request.base_artifact_id != base.id:
        raise ConflictError(
            "Context has a newer version. Review the change against that version first."
        )
    execution = await session.scalar(
        select(Execution)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.output_artifact_id == base.id,
            Execution.status == "succeeded",
            Execution.run_type == "context_package",
        )
        .order_by(Execution.started_at.desc())
        .limit(1)
    )
    if execution is None or not execution.thread_id:
        raise ConflictError(
            "The approved Context does not have a saved evidence thread."
        )
    conversation_id = UUID(execution.thread_id)
    if (
        request.conversation_id is not None
        and request.conversation_id != conversation_id
    ):
        raise ConflictError(
            "This change no longer refers to the active Context thread."
        )
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None or conversation.system_version_id != version_id:
        raise ConflictError("The approved Context thread is not available.")

    chosen = ExecutionService.decode_source_selection(execution.source_selection_text)
    if chosen is None:
        earlier = list(
            await session.scalars(
                select(Artifact.id).where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "source_document",
                    Artifact.uploaded_at <= execution.started_at,
                )
            )
        )
        chosen = (
            list(
                (
                    await SourceContextBuilder().load_fingerprint_state(
                        session,
                        system_id,
                        version_id,
                        earlier,
                    )
                ).selected_artifact_ids
            )
            if earlier
            else []
        )

    if request.source_artifact_id is not None:
        upload = await session.get(Artifact, request.source_artifact_id)
        if (
            upload is None
            or upload.system_id != system_id
            or upload.introduced_in_version_id != version_id
            or upload.kind != "source_document"
        ):
            raise NotFoundError(
                "The uploaded source is not available in this project version."
            )
        if (
            upload.created_by_id != principal.user_id
            and not principal.is_workspace_admin
        ):
            raise AuthorizationError(
                "Use your own upload to start this Context refresh."
            )
        if upload.id in chosen or await duplicate_source(session, upload, chosen):
            return ContextRefresh(conversation_id, base.id, chosen, unchanged=True)
        chosen = [*chosen, upload.id]
    else:
        if not principal.is_workspace_admin and not set(
            scope.system_roles
        ).intersection(
            {
                RoleKey.DATA_OWNER,
                RoleKey.BUSINESS_OWNER,
                RoleKey.TECHNICAL_OWNER,
            }
        ):
            raise AuthorizationError(
                "A project owner is required to refresh approved Context."
            )
        feedback = await session.get(ArtifactChangeRequest, request.feedback_id)
        if (
            feedback is None
            or feedback.artifact_id != base.id
            or feedback.requested_by_id != principal.user_id
        ):
            raise NotFoundError(
                "The saved change request is not available for this Context version."
            )
        note = await session.get(Message, feedback.id)
        if note is None:
            await add_feedback(
                session,
                conversation_id,
                principal.user_id,
                feedback.comment,
                message_id=feedback.id,
            )
        elif (
            note.conversation_id != conversation_id
            or note.sender_id != principal.user_id
            or note.body != feedback.comment
        ):
            raise ConflictError("This change is already linked to a different message.")

    return ContextRefresh(conversation_id, base.id, chosen)


async def duplicate_source(
    session: AsyncSession, upload: Artifact, chosen: list[UUID]
) -> bool:
    """Skip byte-identical uploads already covered by the same evidence policy."""
    current_hash = (
        select(ArtifactObject.checksum_sha256)
        .where(ArtifactObject.artifact_id == upload.id)
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    return bool(
        await session.scalar(
            select(Artifact.id)
            .join(
                ArtifactObject,
                ArtifactObject.artifact_id == Artifact.id,
            )
            .where(
                Artifact.id.in_(chosen),
                Artifact.source_category_id == upload.source_category_id,
                Artifact.classification == upload.classification,
                ArtifactObject.checksum_sha256 == current_hash,
            )
            .limit(1)
        )
    )
