"""Follow-up feedback linked to an exact approved artifact."""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Text

from model.database.v1.base import GUID, Base, _utcnow


class ArtifactChangeRequest(Base):
    """Record a stakeholder request for a future revision."""

    __tablename__ = "artifact_change_requests"

    id = Column(GUID(), primary_key=True)
    artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    requested_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    revision_scope = Column(JSON, nullable=True)
    comment = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_artifact_change_requests_artifact", "artifact_id", "created_at"),
    )
