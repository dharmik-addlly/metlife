"""Evidence-backed technical or business change proposals."""

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text

from model.database.v1.base import GUID, Base, _utcnow


class Recommendation(Base):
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
        Index(
            "ix_recommendations_system_release_status",
            "system_id",
            "release_id",
            "status",
        ),
    )
