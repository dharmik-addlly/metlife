"""Controlled deployments and operations handovers.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base


class Release(Base):
    """Record a controlled deployment and its operational handover evidence.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        deployment_execution_id: Identifier of the related deployment execution.
        candidate_id: Identifier of the related candidate.
        package_ref: Reference to the deployed package.
        package_digest: Immutable digest of the deployed package.
        status: Current lifecycle state of the record.
        health_status: Latest health state of the release.
        runbook_artifact_id: Identifier of the related runbook artifact.
        operations_owner_id: Identifier of the related operations owner.
        released_at: Timestamp when the release became live.
    """

    __tablename__ = "releases"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_releases_system_id_systems"),
        nullable=False,
    )
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_releases_system_version_id_system_versions",
        ),
        nullable=False,
    )
    deployment_execution_id = Column(
        GUID(),
        ForeignKey(
            "executions.id",
            name="fk_releases_deployment_execution_id_executions",
        ),
        nullable=False,
    )
    candidate_id = Column(GUID(), ForeignKey("delivery_candidates.id"), nullable=True)
    package_ref = Column(Text, nullable=False)
    package_digest = Column(String(160), nullable=False)
    status = Column(String(24), nullable=False)
    health_status = Column(String(24), nullable=True)
    runbook_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_releases_runbook_artifact_id_artifacts",
        ),
        nullable=False,
    )
    operations_owner_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_releases_operations_owner_id_users"),
        nullable=False,
    )
    released_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_releases_id_system"),
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_releases_version_system",
        ),
        ForeignKeyConstraint(
            ["deployment_execution_id", "system_id"],
            ["executions.id", "executions.system_id"],
            name="fk_releases_execution_system",
        ),
        ForeignKeyConstraint(
            ["candidate_id", "system_id", "system_version_id"],
            [
                "delivery_candidates.id",
                "delivery_candidates.system_id",
                "delivery_candidates.system_version_id",
            ],
            name="fk_releases_candidate_system_version",
        ),
        Index(
            "ix_releases_system_version",
            "system_id",
            "system_version_id",
        ),
        Index("ix_releases_status", "status"),
        Index("ix_releases_candidate_id", "candidate_id"),
        CheckConstraint(
            "status IN ('authorized','deploying','live','rolled_back','failed')",
            name="ck_releases_status",
        ),
        CheckConstraint(
            "status <> 'live' OR released_at IS NOT NULL",
            name="ck_releases_live_time",
        ),
    )
