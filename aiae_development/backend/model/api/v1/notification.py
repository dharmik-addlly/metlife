"""Personal notification feed and count contracts."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationItem(BaseModel):
    id: UUID
    kind: Literal[
        "approval_required",
        "changes_requested",
        "human_input_required",
        "workflow_attention",
        "assignment_changed",
    ]
    title: str
    section: str | None
    section_revision: int | None
    occurred_at: datetime
    read_at: datetime | None
    state: Literal["active", "resolved", "superseded"]
    requires_action: bool
    system_id: UUID | None
    project_name: str | None
    actor_email: str | None
    href: str | None
    notification_ids: list[UUID] = Field(default_factory=list)
    section_count: int = 1
    opens_details: bool = True


class NotificationPage(BaseModel):
    items: list[NotificationItem]
    total: int
    limit: int
    offset: int


class NotificationCounts(BaseModel):
    unread: int
    needs_action: int


class NotificationSection(BaseModel):
    previous_reviewers: list[str] = Field(default_factory=list)
    reviewers: list[str] = Field(default_factory=list)
    label: str
    revision: int | None = None
    change: Literal["assigned", "removed", "review"] | None = None
    href: str | None = None


class NotificationDetail(NotificationItem):
    message: str
    guidance: str
    reference: str | None = None
    reason: str | None = None
    sections: list[NotificationSection] = Field(default_factory=list)
