"""Approved limits, reservations, and measured execution usage.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
)

from model.database.v1.base import GUID, Base, _utcnow


class ExecutionBudget(Base):
    """Store one execution budget record in the regional database."""

    __tablename__ = "execution_budgets"

    execution_id = Column(GUID(), ForeignKey("executions.id"), primary_key=True)
    max_attempts = Column(Integer, nullable=False)
    timeout_seconds = Column(Integer, nullable=False)
    token_limit = Column(Integer, nullable=False)
    spend_limit = Column(Numeric(18, 6), nullable=False)
    currency = Column(CHAR(3), nullable=False)
    reserved_amount = Column(Numeric(18, 6), nullable=False, default=0)
    actual_amount = Column(Numeric(18, 6), nullable=False, default=0)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint("max_attempts >= 0", name="ck_execution_budgets_attempts"),
        CheckConstraint("timeout_seconds > 0", name="ck_execution_budgets_timeout"),
        CheckConstraint("token_limit >= 0", name="ck_execution_budgets_token_limit"),
        CheckConstraint(
            "spend_limit >= 0 AND reserved_amount >= 0 AND actual_amount >= 0",
            name="ck_execution_budgets_amounts",
        ),
        CheckConstraint(
            "reserved_amount <= spend_limit AND actual_amount <= spend_limit",
            name="ck_execution_budgets_cap",
        ),
        CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0",
            name="ck_execution_budgets_tokens",
        ),
    )
