"""Read-only workspace administrator views of saved project activity."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ProjectActivityEntry(BaseModel):
    """Describe a dated project action and the person responsible for it."""

    id: UUID
    occurred_at: datetime
    actor_email: str | None = None
    action: str
    subject: str
    details: str | None = None
    status: str | None = None
    stage: str | None = None
    section_revision: int | None = None
    question: str | None = None
    is_current: bool = True
    conversation_id: UUID | None = None
    message_count: int | None = None


class ProjectActivityMessage(BaseModel):
    """Represent a conversation turn linked to a project activity entry."""

    id: UUID
    occurred_at: datetime
    actor_email: str | None = None
    sender_type: str
    body: str
    message_kind: str
    question: str | None = None
    sequence_no: int
