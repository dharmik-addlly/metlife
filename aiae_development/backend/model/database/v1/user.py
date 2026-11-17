"""Enterprise identities authorized to use AIAE.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import CITEXT

from model.database.v1.base import GUID, Base


class User(Base):
    """Represent an enterprise identity authorized to use AIAE.

    Attributes:
        id: Unique identifier for this record.
        tenant_id: Enterprise identity-provider tenant identifier.
        object_id: Enterprise identity-provider object identifier.
        email: User's enterprise email address.
        status: Current lifecycle state of the record.
        last_login_at: Timestamp of the most recent successful login.
    """

    __tablename__ = "users"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String(64), nullable=False)
    object_id = Column(String(64), nullable=False)
    email = Column(CITEXT(), nullable=False)
    username = Column(CITEXT(), nullable=True)
    status = Column(String(20), nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    password_hash = Column(String(512), nullable=True)
    password_version = Column(Integer, nullable=False, default=0, server_default="0")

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
        UniqueConstraint("tenant_id", "username", name="uq_users_tenant_username"),
    )
