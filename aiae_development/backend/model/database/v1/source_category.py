"""Controlled source types and extraction policies.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import Boolean, Column, DateTime, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY

from model.database.v1.base import GUID, Base, _utcnow


class SourceCategory(Base):
    """Define a controlled upload category and its extraction policy.

    Attributes:
        id: Unique identifier for this record.
        category_key: Stable business key for the source category.
        label: Human-readable category label.
        description: Human-readable explanation of the record.
        allowed_extensions: File extensions accepted for this source category.
        extraction_strategy: Configured method for extracting source content.
        requires_human_review: Whether extracted content requires human review.
        active: Whether the record is available for new use.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "source_categories"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    category_key = Column(String(50), nullable=False)
    label = Column(String(80), nullable=False)
    description = Column(Text, nullable=False)
    allowed_extensions = Column(ARRAY(Text), nullable=False)
    extraction_strategy = Column(String(40), nullable=False)
    requires_human_review = Column(Boolean, nullable=False, default=False)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "category_key",
            name="uq_source_categories_category_key",
        ),
    )
