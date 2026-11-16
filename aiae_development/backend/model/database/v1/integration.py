"""Approved external connections without embedded credentials.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    Boolean,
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

from model.database.v1.base import GUID, Base


class Integration(Base):
    """Describe an approved external connection without storing credentials.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        integration_type: Kind of external system connected.
        provider_key: External provider used for the execution.
        endpoint_ref: Non-secret reference to the external endpoint.
        scope_text: Human-readable permissions granted to the integration.
        config_artifact_id: Identifier of the related config artifact.
        secret_ref: Reference to credentials stored outside this database.
        monitor_type: Monitoring mechanism used for the integration.
        source_kind: Type of external source exposed by the integration.
        source_name: Human-readable external source name.
        read_only: Whether the integration is restricted to reads.
        freshness_limit_minutes: Maximum acceptable age of integration data.
        last_checked_at: Timestamp of the latest integration health check.
        check_status: Result of the latest integration health check.
        status: Current lifecycle state of the record.
    """

    __tablename__ = "integrations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_integrations_system_id_systems"),
        nullable=False,
    )
    integration_type = Column(String(40), nullable=False)
    provider_key = Column(String(60), nullable=False)
    endpoint_ref = Column(Text, nullable=False)
    scope_text = Column(Text, nullable=False)
    config_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_integrations_config_artifact_id_artifacts",
        ),
        nullable=True,
    )
    secret_ref = Column(Text, nullable=True)
    monitor_type = Column(String(20), nullable=True)
    source_kind = Column(String(30), nullable=True)
    source_name = Column(String(120), nullable=True)
    read_only = Column(Boolean, nullable=False, default=False)
    freshness_limit_minutes = Column(Integer, nullable=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    check_status = Column(String(24), nullable=True)
    status = Column(String(20), nullable=False)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_integrations_id_system"),
        ForeignKeyConstraint(
            ["config_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_integrations_config_artifact_system",
        ),
        Index(
            "ix_integrations_system_type_status",
            "system_id",
            "integration_type",
            "status",
        ),
        Index(
            "ix_integrations_monitor_status",
            "system_id",
            "monitor_type",
            "check_status",
        ),
    )
