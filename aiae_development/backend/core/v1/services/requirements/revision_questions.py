"""Link a requirement change to the saved answer in its project version.

Match the initiating user's chat turn by its change ID so later answers in the
same conversation cannot replace the one that triggered this revision.
"""

from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import Artifact, ArtifactChangeRequest, Conversation, Message


async def linked_answer(
    session: AsyncSession, artifact: Artifact, change: ArtifactChangeRequest
) -> str | None:
    """Use only the initiating user's saved answer in this project version."""
    if change.artifact_id != artifact.id:
        return None
    turns = await session.execute(
        select(Message.id, Message.review_answer_body)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.system_id == artifact.system_id,
            Conversation.system_version_id == artifact.introduced_in_version_id,
            Message.sender_type == "user",
            Message.sender_id == change.requested_by_id,
            Message.review_answer_body.is_not(None),
        )
    )
    return next(
        (body for turn, body in turns if chat_change_id(turn) == change.id), None
    )


def chat_change_id(turn: UUID) -> UUID:
    """Match the idempotent request created for the human chat turn."""
    return uuid5(NAMESPACE_URL, f"aiae:chat-change:{turn}")
