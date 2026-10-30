"""Evidence observations supporting a recommendation.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

from sqlalchemy import Column, DateTime, ForeignKey, String

from model.database.v1.base import GUID, Base, _utcnow


class RecommendationEvidence(Base):
    """Store one recommendation evidence record in the regional database."""

    __tablename__ = "recommendation_evidence"

    recommendation_id = Column(
        GUID(),
        ForeignKey(
            "recommendations.id",
            name="fk_recommendation_evidence_recommendation_id_recommendations",
        ),
        primary_key=True,
    )
    observation_id = Column(
        GUID(),
        ForeignKey(
            "monitoring_observations.id",
            name="fk_recommendation_evidence_observation_id",
        ),
        primary_key=True,
    )
    evidence_role = Column(String(24), nullable=False)
    linked_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
