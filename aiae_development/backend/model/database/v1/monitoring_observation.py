"""Normalized technical measurements and business outcomes."""

import uuid

from sqlalchemy import CHAR, Column, DateTime, ForeignKey, Index, Numeric, String, Text

from model.database.v1.base import GUID, Base, _utcnow


class MonitoringObservation(Base):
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
    )
