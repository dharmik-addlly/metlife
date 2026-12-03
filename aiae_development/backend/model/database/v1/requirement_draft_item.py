"""Unsubmitted requirement revisions, keyed to their shared base version."""

from uuid import uuid4

from sqlalchemy import JSON, Column, ForeignKey, String, Text

from model.database.v1.base import GUID, Base


class RequirementDraftItem(Base):
    """Keep staged content separate from the numbered approval history."""

    __tablename__ = "requirement_draft_items"

    artifact_id = Column(GUID(), ForeignKey("artifacts.id"), primary_key=True)
    requirement_id = Column(String(100), primary_key=True)
    change_id = Column(GUID(), nullable=False, default=uuid4)
    context_object_id = Column(
        GUID(), ForeignKey("artifact_objects.id"), nullable=False
    )
    feedback_id = Column(
        GUID(), ForeignKey("artifact_change_requests.id"), nullable=True
    )
    edited_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    summary = Column(Text, nullable=False)
    section = Column(Text, nullable=False)
    item = Column(JSON, nullable=False)
