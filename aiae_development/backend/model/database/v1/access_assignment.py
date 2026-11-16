"""User roles granted at one workspace or system scope.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class AccessAssignment(Base):
    """Grant a user one role at workspace or system scope.

    Attributes:
        id: Unique identifier for this record.
        user_id: Identifier of the related user.
        workspace_id: Identifier of the related workspace.
        system_id: Identifier of the related system.
        role_key: Role granted by the assignment.
        is_primary: Whether this is the primary assignment for its scope.
        status: Current lifecycle state of the record.
        assigned_by_id: User who granted the assignment.
        assigned_at: Timestamp when the role was assigned.
    """

    __tablename__ = "access_assignments"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_access_assignments_user_id_users"),
        nullable=False,
    )
    workspace_id = Column(
        GUID(),
        ForeignKey(
            "workspaces.id",
            name="fk_access_assignments_workspace_id_workspaces",
        ),
        nullable=True,
    )
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_access_assignments_system_id_systems"),
        nullable=True,
    )
    role_key = Column(String(40), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=False)
    status = Column(String(20), nullable=False)
    assigned_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_access_assignments_assigned_by_id_users"),
        nullable=False,
    )
    assigned_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
    )

    __table_args__ = (
        CheckConstraint(
            "(workspace_id IS NOT NULL) <> (system_id IS NOT NULL)",
            name="ck_access_assignments_exactly_one_scope",
        ),
        Index("ix_access_assignments_user_status", "user_id", "status"),
        Index(
            "ix_access_assignments_workspace_role_status",
            "workspace_id",
            "role_key",
            "status",
        ),
        Index(
            "ix_access_assignments_system_role_status",
            "system_id",
            "role_key",
            "status",
        ),
        Index(
            "uq_access_assignments_user_workspace_role",
            "user_id",
            "workspace_id",
            "role_key",
            unique=True,
            postgresql_where=text("workspace_id IS NOT NULL"),
        ),
        Index(
            "uq_access_assignments_user_system_role",
            "user_id",
            "system_id",
            "role_key",
            unique=True,
            postgresql_where=text("system_id IS NOT NULL"),
        ),
    )
