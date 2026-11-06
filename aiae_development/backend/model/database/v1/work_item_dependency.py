"""Version-local dependency edges used to hold only affected work.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
)

from model.database.v1.base import GUID, Base, _utcnow


class WorkItemDependency(Base):
    """Represent a directed dependency between work items in one version.

    Attributes:
        system_version_id: Identifier of the related system version.
        work_item_id: Identifier of the related work item.
        depends_on_work_item_id: Work item that must be satisfied first.
        dependency_type: Meaning of the dependency edge.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "work_item_dependencies"

    system_version_id = Column(
        GUID(), ForeignKey("system_versions.id"), primary_key=True
    )
    work_item_id = Column(GUID(), ForeignKey("work_items.id"), primary_key=True)
    depends_on_work_item_id = Column(
        GUID(), ForeignKey("work_items.id"), primary_key=True
    )
    dependency_type = Column(String(24), nullable=False, default="blocks")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["work_item_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_work_item_dependencies_item_version",
        ),
        ForeignKeyConstraint(
            ["depends_on_work_item_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_work_item_dependencies_parent_version",
        ),
        CheckConstraint(
            "work_item_id <> depends_on_work_item_id",
            name="ck_work_item_dependencies_not_self",
        ),
        CheckConstraint(
            "dependency_type IN ('blocks','requires','validates','supersedes')",
            name="ck_work_item_dependencies_type",
        ),
        Index(
            "ix_work_item_dependencies_reverse",
            "system_version_id",
            "depends_on_work_item_id",
        ),
    )
