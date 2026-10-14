"""Immutable external object versions belonging to logical artifacts."""

import uuid

from sqlalchemy import (
    CHAR,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class ArtifactObject(Base):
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
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "container_name",
            "object_key",
            "blob_version_id",
            name="uq_artifact_objects_storage_version",
        ),
        Index(
            "ix_artifact_objects_artifact_status",
            "artifact_id",
            "storage_status",
        ),
        Index("ix_artifact_objects_retention_until", "retention_until"),
    )
