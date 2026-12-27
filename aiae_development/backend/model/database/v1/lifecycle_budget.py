"""Version-scoped accounting, independent of the active conversation and lease."""

from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB

from model.database.v1.base import GUID, Base


class LifecycleBudget(Base):
    """Lock this row only while changing reservations or checkpoint receipts."""

    __tablename__ = "lifecycle_budgets"
    system_version_id = Column(
        GUID(), ForeignKey("system_versions.id", ondelete="CASCADE"), primary_key=True
    )
    body = Column(JSONB, nullable=False)
