"""Current controller boundary for a scoped chat or lifecycle thread.

The durable run ledger retains events. This small row contains only the latest
resumable control state and a fencing identifier for its next writer.
"""

from sqlalchemy import Column, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB

from model.database.v1.base import GUID, Base


class AgentHead(Base):
    """Record the current fenced transition for one workspace thread."""

    __tablename__ = "agent_heads"

    thread_id = Column(String(96), primary_key=True)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    checkpoint_id = Column(GUID(), nullable=False)
    body = Column(JSONB, nullable=False)
