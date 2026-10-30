"""AIAE system roots and lifecycle pointers.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base


class System(Base):
    """Store one system record in the regional database."""

    __tablename__ = "systems"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(
        GUID(),
        ForeignKey("workspaces.id", name="fk_systems_workspace_id_workspaces"),
        nullable=False,
    )
    created_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_systems_created_by_id_users"),
        nullable=False,
    )
    system_key = Column(String(80), nullable=False)
    market_code = Column(String(16), nullable=False)
    status = Column(String(20), nullable=False)
    current_stage = Column(String(40), nullable=False)
    lifecycle_template_key = Column(String(60), nullable=False)
    working_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_systems_working_version_id_system_versions",
            use_alter=True,
        ),
        nullable=True,
    )
    live_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_systems_live_version_id_system_versions",
            use_alter=True,
        ),
        nullable=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["working_version_id", "id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_systems_working_version_system",
            use_alter=True,
        ),
        ForeignKeyConstraint(
            ["live_version_id", "id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_systems_live_version_system",
            use_alter=True,
        ),
        UniqueConstraint(
            "workspace_id",
            "system_key",
            name="uq_systems_workspace_key",
        ),
        UniqueConstraint("id", "workspace_id", name="uq_systems_id_workspace"),
        Index(
            "ix_systems_workspace_status_stage",
            "workspace_id",
            "status",
            "current_stage",
        ),
    )
