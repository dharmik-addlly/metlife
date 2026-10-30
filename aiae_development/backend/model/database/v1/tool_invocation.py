"""Auditable operations performed through approved integrations.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import CHAR, Column, DateTime, ForeignKey, Index, String

from model.database.v1.base import GUID, Base, _utcnow


class ToolInvocation(Base):
    """Store one tool invocation record in the regional database."""

    __tablename__ = "tool_invocations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    execution_id = Column(
        GUID(),
        ForeignKey(
            "executions.id",
            name="fk_tool_invocations_execution_id_executions",
        ),
        nullable=False,
    )
    integration_id = Column(
        GUID(),
        ForeignKey(
            "integrations.id",
            name="fk_tool_invocations_integration_id_integrations",
        ),
        nullable=False,
    )
    tool_key = Column(String(80), nullable=False)
    operation = Column(String(100), nullable=False)
    request_hash = Column(CHAR(64), nullable=False)
    response_hash = Column(CHAR(64), nullable=True)
    status = Column(String(24), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "ix_tool_invocations_execution_status",
            "execution_id",
            "status",
        ),
    )
