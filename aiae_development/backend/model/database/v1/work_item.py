"""Versioned requirements, designs, tasks, and test scenarios.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base


class WorkItem(Base):
    """Store a versioned requirement, design, task, or test scenario.

    Attributes:
        id: Unique identifier for this record.
        system_version_id: Identifier of the related system version.
        parent_id: Identifier of the related parent.
        item_revision: Revision number of the work item within its version.
        item_type: Whether the item is a requirement, design, task, or test.
        item_key: Stable business key for the work item.
        title: Short human-readable title.
        description: Human-readable explanation of the record.
        acceptance_criteria: Conditions required for the work item to be accepted.
        status: Current lifecycle state of the record.
    """

    __tablename__ = "work_items"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_work_items_system_version_id_system_versions",
        ),
        nullable=False,
    )
    parent_id = Column(
        GUID(),
        ForeignKey("work_items.id", name="fk_work_items_parent_id_work_items"),
        nullable=True,
    )
    item_revision = Column(Integer, nullable=False)
    item_type = Column(String(40), nullable=False)
    item_key = Column(String(100), nullable=False)
    title = Column(String(240), nullable=False)
    description = Column(Text, nullable=False)
    acceptance_criteria = Column(Text, nullable=False)
    status = Column(String(24), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["parent_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_work_items_parent_version",
        ),
        UniqueConstraint(
            "system_version_id",
            "item_type",
            "item_key",
            "item_revision",
            name="uq_work_items_version_type_key_revision",
        ),
        UniqueConstraint("id", "system_version_id", name="uq_work_items_id_version"),
        Index(
            "ix_work_items_version_type_status",
            "system_version_id",
            "item_type",
            "status",
        ),
        Index("ix_work_items_parent_id", "parent_id"),
    )
