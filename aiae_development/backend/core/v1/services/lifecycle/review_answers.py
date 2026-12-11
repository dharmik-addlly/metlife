"""Find saved human responses across lifecycle stages and artifact versions

within the same project version without changing artifact approvals.
"""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from core.v1.services.conversation.review_questions import REVIEW_TITLES
from core.v1.services.conversation.review_reply import has_answer
from core.v1.services.lifecycle.change_requests import _visible_artifact
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactChangeRequest,
    Conversation,
    Message,
)


async def list_review_answers(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
) -> list[dict]:
    """Return only persisted human responses for this project's artifact version.

    Chat already stores the selected item text and version with the user's answer.
    Reading that record also recognizes responses sent before answer-state UI was
    added. Agent replies and queued turns do not count. Reading human feedback
    and decision comments does not change the artifact's approval state.
    """
    artifact = await _visible_artifact(session, principal, system_id, artifact_id)
    if artifact.kind not in REVIEW_TITLES:
        return []
    return await load_project_review_answers(
        session, system_id, artifact.introduced_in_version_id
    )


async def load_project_review_answers(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> list[dict]:
    """Read accepted responses after the caller has established project access."""
    # A question may be repeated in another deliverable or artifact revision.
    # Read human responses across stages, within the same project version.
    prefixes = [
        f" · {title} {variant} "
        for title in (*REVIEW_TITLES.values(), "Requirements")
        for variant in ("version", "working draft based on version")
    ]

    def has_context(column: ColumnElement[str]) -> ColumnElement[bool]:
        """Match a supported stage and version marker inside a saved response."""
        return or_(*(column.contains(prefix) for prefix in prefixes))

    saved_body = func.coalesce(Message.review_answer_body, Message.body)
    messages = await session.execute(
        select(
            Message.id,
            saved_body,
            Message.created_at,
            Message.conversation_id,
            Conversation.stage_key,
        )
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Message.sender_type == "user",
            has_context(saved_body),
            saved_body.contains("\n\nResponse:\n"),
        )
    )
    feedback = await session.execute(
        select(
            ArtifactChangeRequest.id,
            ArtifactChangeRequest.comment,
            ArtifactChangeRequest.created_at,
        )
        .join(Artifact, Artifact.id == ArtifactChangeRequest.artifact_id)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            has_context(ArtifactChangeRequest.comment),
            ArtifactChangeRequest.comment.contains("\n\nResponse:\n"),
        )
    )
    decisions = await session.execute(
        select(Approval.id, Approval.comment, Approval.decided_at).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.decided_at.is_not(None),
            has_context(Approval.comment),
            Approval.comment.contains("\n\nResponse:\n"),
        )
    )
    rows = [
        {
            "id": str(row_id),
            "body": body,
            "created_at": created_at.isoformat(),
            "conversation_id": str(conversation_id),
            "stage_key": stage_key,
        }
        for row_id, body, created_at, conversation_id, stage_key in messages
        if has_answer(body)
    ]
    rows.extend(
        {"id": str(row_id), "body": body, "created_at": created_at.isoformat()}
        for row_id, body, created_at in [*feedback, *decisions]
        if has_answer(body)
    )
    return sorted(rows, key=lambda row: (row["created_at"], row["id"]), reverse=True)
