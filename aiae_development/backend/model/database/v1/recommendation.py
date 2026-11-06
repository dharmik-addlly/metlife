"""Evidence-backed technical or business change proposals.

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
)

from model.database.v1.base import GUID, Base, _utcnow


class Recommendation(Base):
    """Propose an evidence-backed technical or business change.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        release_id: Identifier of the related release.
        recommendation_type: Category of proposed change.
        title: Short human-readable title.
        proposed_change: Change recommended from the evidence.
        expected_result: Expected outcome if the recommendation is accepted.
        status: Current lifecycle state of the record.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "recommendations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_recommendations_system_id_systems"),
        nullable=False,
    )
    release_id = Column(
        GUID(),
        ForeignKey("releases.id", name="fk_recommendations_release_id_releases"),
        nullable=False,
    )
    recommendation_type = Column(String(20), nullable=False)
    title = Column(String(180), nullable=False)
    proposed_change = Column(Text, nullable=False)
    expected_result = Column(Text, nullable=False)
    status = Column(String(24), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["release_id", "system_id"],
            ["releases.id", "releases.system_id"],
            name="fk_recommendations_release_system",
        ),
        Index(
            "ix_recommendations_system_release_status",
            "system_id",
            "release_id",
            "status",
        ),
        CheckConstraint(
            "recommendation_type IN ('technical','business')",
            name="ck_recommendations_type",
        ),
        CheckConstraint(
            "status IN "
            "('draft','pending_review','approved','changes_requested','rejected','implemented')",
            name="ck_recommendations_status",
        ),
    )
