"""Durable receipts for exact-build development-only GitHub delivery."""

import uuid

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class GitHubDelivery(Base):
    """Reconcile retries to one feature branch and one tested source snapshot."""

    __tablename__ = "github_deliveries"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    artifact_id = Column(GUID(), nullable=False)
    connection_id = Column(GUID(), ForeignKey("github_connections.id"), nullable=False)
    repository_id = Column(BigInteger, nullable=False)
    source_sha256 = Column(String(64), nullable=False)
    receipt = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    __table_args__ = (
        ForeignKeyConstraint(
            ["artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_github_delivery_artifact_system",
        ),
        UniqueConstraint(
            "artifact_id",
            "repository_id",
            name="uq_github_delivery_artifact_repository",
        ),
    )
