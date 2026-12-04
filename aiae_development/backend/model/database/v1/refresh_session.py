"""Revocable browser sessions with opaque refresh token digests."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from model.database.v1.base import GUID, Base


class RefreshSession(Base):
    """Keep the browser session identity and expiry server-side."""

    __tablename__ = "refresh_sessions"

    id = Column(GUID(), primary_key=True)
    user_id = Column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_digest = Column(String(64), nullable=False, unique=True)
    password_version = Column(Integer, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
