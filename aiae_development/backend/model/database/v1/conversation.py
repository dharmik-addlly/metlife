"""Lifecycle conversations attached to exact system versions.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
)

from model.database.v1.base import GUID, Base, _utcnow
from utils.v1.constant import MAX_CONVERSATION_VIEW_KEY_LENGTH


class Conversation(Base):
    """Hold one lifecycle discussion scoped to an exact system version.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        created_by_id: User who created the record.
        stage_key: Lifecycle stage owning the conversation.
        view_key: User-interface view associated with the conversation.
        status: Current lifecycle state of the record.
        resolution_summary: Summary recorded when the conversation was resolved.
        resolved_at: Timestamp when the conversation was resolved.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "conversations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_conversations_system_id_systems"),
        nullable=False,
    )
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_conversations_system_version_id_system_versions",
        ),
        nullable=False,
    )
    created_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_conversations_created_by_id_users"),
        nullable=False,
    )
    stage_key = Column(String(40), nullable=False)
    view_key = Column(String(MAX_CONVERSATION_VIEW_KEY_LENGTH), nullable=True)
    status = Column(String(20), nullable=False)
    resolution_summary = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_conversations_version_system",
        ),
        Index(
            "ix_conversations_version_stage_status",
            "system_version_id",
            "stage_key",
            "status",
        ),
        Index(
            "ix_conversations_version_created",
            "system_version_id",
            "created_at",
            "id",
        ),
    )
