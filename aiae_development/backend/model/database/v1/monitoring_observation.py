"""Normalized technical measurements and business outcomes.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
)

from model.database.v1.base import GUID, Base, _utcnow


class MonitoringObservation(Base):
    """Store one monitoring observation record in the regional database."""

    __tablename__ = "monitoring_observations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey(
            "systems.id",
            name="fk_monitoring_observations_system_id_systems",
        ),
        nullable=False,
    )
    integration_id = Column(
        GUID(),
        ForeignKey(
            "integrations.id",
            name="fk_monitoring_observations_integration_id_integrations",
        ),
        nullable=False,
    )
    release_id = Column(
        GUID(),
        ForeignKey(
            "releases.id",
            name="fk_monitoring_observations_release_id_releases",
        ),
        nullable=False,
    )
    observation_type = Column(String(40), nullable=False)
    metric_key = Column(String(120), nullable=False)
    numeric_value = Column(Numeric, nullable=True)
    text_value = Column(Text, nullable=True)
    source_record_ref = Column(Text, nullable=True)
    window_start = Column(DateTime(timezone=True), nullable=False)
    window_end = Column(DateTime(timezone=True), nullable=False)
    observed_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    freshness_status = Column(String(20), nullable=False)
    evidence_hash = Column(CHAR(64), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["integration_id", "system_id"],
            ["integrations.id", "integrations.system_id"],
            name="fk_monitoring_observations_integration_system",
        ),
        ForeignKeyConstraint(
            ["release_id", "system_id"],
            ["releases.id", "releases.system_id"],
            name="fk_monitoring_observations_release_system",
        ),
        Index(
            "ix_monitoring_observations_system_release_observed",
            "system_id",
            "release_id",
            "observed_at",
        ),
        Index(
            "ix_monitoring_observations_integration_observed",
            "integration_id",
            "observed_at",
        ),
        Index(
            "ix_monitoring_observations_metric_window",
            "metric_key",
            "window_start",
            "window_end",
        ),
        CheckConstraint(
            "window_end >= window_start", name="ck_monitoring_observations_window"
        ),
        CheckConstraint(
            "numeric_value IS NOT NULL OR text_value IS NOT NULL",
            name="ck_monitoring_observations_value",
        ),
        CheckConstraint(
            "freshness_status IN ('fresh','stale','incomplete','unavailable')",
            name="ck_monitoring_observations_freshness",
        ),
    )
