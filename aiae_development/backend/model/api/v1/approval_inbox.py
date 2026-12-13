"""Workspace approval inbox read models."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ApprovalPerson(BaseModel):
    """Display identity for a requester, reviewer or decision maker."""

    id: UUID
    name: str


class ApprovalInboxItem(BaseModel):
    """Review status and participants for one versioned project artifact."""

    id: UUID
    project_id: UUID
    project_name: str
    project_version: int
    section: str
    revision: int
    status: Literal["pending", "approved", "changes_requested", "rejected"]
    occurred_at: datetime
    requested_by: ApprovalPerson | None = None
    decided_by: ApprovalPerson | None = None
    reviewers: list[ApprovalPerson] = Field(default_factory=list)
    href: str | None = None


class ApprovalInbox(BaseModel):
    """Visible reviews grouped by who can act and whether a decision is recorded."""

    for_you: list[ApprovalInboxItem] = Field(default_factory=list)
    waiting: list[ApprovalInboxItem] = Field(default_factory=list)
    completed: list[ApprovalInboxItem] = Field(default_factory=list)
