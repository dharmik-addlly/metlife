"""Logical source files and generated evidence records.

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
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class Artifact(Base):
    """Represent one logical source or generated artifact in a system version.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        introduced_in_version_id: System version that introduced the artifact.
        work_item_id: Identifier of the related work item.
        origin_message_id: Identifier of the related origin message.
        source_category_id: Identifier of the related source category.
        created_by_id: User who created the record.
        kind: Domain type of the artifact.
        ingestion_method: Method used to create or upload the artifact.
        original_filename: Original user-visible filename.
        media_type: Declared MIME type of the artifact.
        file_extension: Normalized filename extension.
        scan_status: Result of the document safety scan.
        extraction_status: Current source-text extraction state.
        artifact_revision: Revision number within the artifact kind and version.
        classification: Highest information classification applied to the artifact.
        uploaded_at: Timestamp when the artifact was accepted.
    """

    __tablename__ = "artifacts"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_artifacts_system_id_systems"),
        nullable=False,
    )
    introduced_in_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_artifacts_introduced_version_id_system_versions",
        ),
        nullable=False,
    )
    work_item_id = Column(
        GUID(),
        ForeignKey("work_items.id", name="fk_artifacts_work_item_id_work_items"),
        nullable=True,
    )
    origin_message_id = Column(
        GUID(),
        ForeignKey(
            "messages.id",
            name="fk_artifacts_origin_message_id_messages",
        ),
        nullable=True,
    )
    source_category_id = Column(
        GUID(),
        ForeignKey(
            "source_categories.id",
            name="fk_artifacts_source_category_id_source_categories",
        ),
        nullable=True,
    )
    created_by_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_artifacts_created_by_id_users"),
        nullable=False,
    )
    kind = Column(String(40), nullable=False)
    ingestion_method = Column(String(24), nullable=False)
    original_filename = Column(Text, nullable=True)
    media_type = Column(String(120), nullable=True)
    file_extension = Column(String(12), nullable=True)
    scan_status = Column(String(24), nullable=False)
    extraction_status = Column(String(24), nullable=False)
    artifact_revision = Column(Integer, nullable=False)
    classification = Column(String(24), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_artifacts_id_system"),
        ForeignKeyConstraint(
            ["introduced_in_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_artifacts_version_system",
        ),
        ForeignKeyConstraint(
            ["work_item_id", "introduced_in_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_artifacts_work_item_version",
        ),
        Index(
            "ix_artifacts_system_version_kind",
            "system_id",
            "introduced_in_version_id",
            "kind",
        ),
        Index(
            "ix_artifacts_revision_page",
            "system_id",
            "introduced_in_version_id",
            "kind",
            "artifact_revision",
            "id",
        ),
        Index("ix_artifacts_work_item_id", "work_item_id"),
        Index("ix_artifacts_origin_message_id", "origin_message_id"),
    )
