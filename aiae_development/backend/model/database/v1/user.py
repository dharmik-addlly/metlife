"""Enterprise identities authorized to use AIAE.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import Column, DateTime, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import CITEXT

from model.database.v1.base import GUID, Base


class User(Base):
    """Store one user record in the regional database."""

    __tablename__ = "users"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String(64), nullable=False)
    object_id = Column(String(64), nullable=False)
    email = Column(CITEXT(), nullable=False)
    status = Column(String(20), nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "object_id",
            name="uq_users_tenant_object",
        ),
        UniqueConstraint(
            "tenant_id",
            "email",
            name="uq_users_tenant_email",
        ),
    )
