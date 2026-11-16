"""Immutable governed versions of an AIAE system.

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
    Integer,
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class SystemVersion(Base):
    """Represent one immutable, numbered snapshot of a governed system.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        version_no: Monotonic version number within the system.
        based_on_id: Earlier system version from which this version was derived.
        status: Current lifecycle state of this system version.
        created_by_id: User who created the record.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "system_versions"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_system_versions_system_id_systems"),
        nullable=False,
    )
    version_no = Column(Integer, nullable=False)
    based_on_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_system_versions_based_on_id_system_versions",
        ),
        nullable=True,
    )
    status = Column(String(24), nullable=False)
    created_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_system_versions_created_by_id_users"),
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["based_on_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_system_versions_base_system",
        ),
        UniqueConstraint(
            "system_id",
            "version_no",
            name="uq_system_versions_system_version",
        ),
        UniqueConstraint("id", "system_id", name="uq_system_versions_id_system"),
        Index("ix_system_versions_system_status", "system_id", "status"),
    )
