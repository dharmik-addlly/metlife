"""Immutable external object versions belonging to logical artifacts.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class ArtifactObject(Base):
    """Track one immutable stored object and its retention lifecycle.

    Attributes:
        id: Unique identifier for this record.
        artifact_id: Identifier of the related artifact.
        container_name: Storage container holding the object.
        object_key: Provider-specific key locating the stored object.
        blob_version_id: Immutable storage-provider version identifier.
        checksum_sha256: SHA-256 checksum of the stored bytes.
        content_type: Media type recorded by artifact storage.
        size_bytes: Stored object size in bytes.
        storage_status: Current availability state of the stored object.
        promoted_from_id: Earlier object from which this object was promoted.
        retention_until: Earliest time at which retention permits deletion.
        legal_hold: Whether legal hold prevents deletion.
        deletion_approval_id: Identifier of the related deletion approval.
        deleted_at: Timestamp when the resource was deleted.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "artifact_objects"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    artifact_id = Column(
        GUID(),
        ForeignKey("artifacts.id", name="fk_artifact_objects_artifact_id_artifacts"),
        nullable=False,
    )
    container_name = Column(String(63), nullable=False)
    object_key = Column(Text, nullable=False)
    blob_version_id = Column(String(128), nullable=False)
    checksum_sha256 = Column(CHAR(64), nullable=False)
    content_type = Column(String(120), nullable=False)
    size_bytes = Column(BigInteger, nullable=False)
    storage_status = Column(String(24), nullable=False)
    promoted_from_id = Column(
        GUID(),
        ForeignKey(
            "artifact_objects.id",
            name="fk_artifact_objects_promoted_from_id_artifact_objects",
        ),
        nullable=True,
    )
    retention_until = Column(DateTime(timezone=True), nullable=True)
    legal_hold = Column(Boolean, nullable=False, default=False)
    deletion_approval_id = Column(GUID(), ForeignKey("approvals.id"), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "container_name",
            "object_key",
            "blob_version_id",
            name="uq_artifact_objects_storage_version",
        ),
        UniqueConstraint("id", "artifact_id", name="uq_artifact_objects_id_artifact"),
        Index(
            "ix_artifact_objects_artifact_status",
            "artifact_id",
            "storage_status",
        ),
        Index("ix_artifact_objects_retention_until", "retention_until"),
        Index(
            "ix_artifact_objects_retention_due",
            "retention_until",
            postgresql_where=text("legal_hold = false AND storage_status <> 'deleted'"),
        ),
        CheckConstraint("size_bytes >= 0", name="ck_artifact_objects_size"),
        CheckConstraint(
            "storage_status <> 'deleted' OR "
            "(deleted_at IS NOT NULL AND deletion_approval_id IS NOT NULL "
            "AND legal_hold = false)",
            name="ck_artifact_objects_governed_deletion",
        ),
    )
