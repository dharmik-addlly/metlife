"""Controlled deployments and operations handovers."""

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text

from model.database.v1.base import GUID, Base


class Release(Base):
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
        Index(
            "ix_releases_system_version",
            "system_id",
            "system_version_id",
        ),
        Index("ix_releases_status", "status"),
    )
