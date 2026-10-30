"""Exact source locations supporting governed work.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
)

from model.database.v1.base import GUID, Base, _utcnow


class EvidenceLink(Base):
    """Store one evidence link record in the regional database."""

    __tablename__ = "evidence_links"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_evidence_links_system_id_systems"),
        nullable=False,
    )
    work_item_id = Column(
        GUID(),
        ForeignKey(
            "work_items.id",
            name="fk_evidence_links_work_item_id_work_items",
        ),
        nullable=False,
    )
    artifact_id = Column(
        GUID(),
        ForeignKey("artifacts.id", name="fk_evidence_links_artifact_id_artifacts"),
        nullable=False,
    )
    artifact_object_id = Column(
        GUID(),
        ForeignKey(
            "artifact_objects.id",
            name="fk_evidence_links_artifact_object_id_artifact_objects",
        ),
        nullable=False,
    )
    locator_type = Column(String(24), nullable=False)
    locator_value = Column(Text, nullable=False)
    evidence_role = Column(String(24), nullable=False)
    excerpt_hash = Column(CHAR(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_evidence_links_artifact_system",
        ),
        ForeignKeyConstraint(
            ["artifact_object_id", "artifact_id"],
            ["artifact_objects.id", "artifact_objects.artifact_id"],
            name="fk_evidence_links_object_artifact",
        ),
        Index("ix_evidence_links_work_item_id", "work_item_id"),
        Index("ix_evidence_links_artifact_object_id", "artifact_object_id"),
        Index("ix_evidence_links_system_id", "system_id"),
    )
