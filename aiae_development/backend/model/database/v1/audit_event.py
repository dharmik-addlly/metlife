"""Append-only records of governed activity.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, String

from model.database.v1.base import GUID, Base, _utcnow


class AuditEvent(Base):
    """Record who performed a governed action and what it affected.

    Attributes:
        id: Unique identifier for this record.
        workspace_id: Identifier of the related workspace.
        system_id: Identifier of the related system.
        user_id: Identifier of the related user.
        event_type: Stable type of the emitted event.
        subject_type: Type of record governed by the decision.
        subject_id: Identifier of the record governed by the decision.
        details: Optional structured evidence of the change.
        correlation_id: Identifier joining records from one request or workflow.
        occurred_at: Timestamp when the audited action occurred.
    """

    __tablename__ = "audit_events"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(
        GUID(),
        ForeignKey("workspaces.id", name="fk_audit_events_workspace_id_workspaces"),
        nullable=False,
    )
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_audit_events_system_id_systems"),
        nullable=True,
    )
    user_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_audit_events_user_id_users"),
        nullable=True,
    )
    event_type = Column(String(60), nullable=False)
    subject_type = Column(String(40), nullable=False)
    subject_id = Column(GUID(), nullable=False)
    correlation_id = Column(GUID(), nullable=False)
    details = Column(JSON(none_as_null=True), nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index(
            "ix_audit_events_workspace_system_occurred",
            "workspace_id",
            "system_id",
            "occurred_at",
        ),
        Index("ix_audit_events_correlation_id", "correlation_id"),
        Index("ix_audit_events_subject", "subject_type", "subject_id"),
    )
