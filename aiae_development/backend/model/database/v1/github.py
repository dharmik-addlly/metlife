"""Project GitHub grants, browser-bound authorization flows and webhook receipts.

Only installation/repository metadata and hashed browser state are persisted. User
access tokens, installation tokens and App signing credentials never enter these rows.
"""

import uuid

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class GitHubConnection(Base):
    """Bind a project to a verified installation and explicit repository grants."""

    __tablename__ = "github_connections"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    system_id = Column(GUID(), nullable=False, unique=True)
    connected_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    app_id = Column(BigInteger, nullable=True)
    installation_id = Column(BigInteger, nullable=True)
    auth_type = Column(String(12), nullable=False, default="app", server_default="app")
    token_ciphertext = Column(String(4096), nullable=True)
    github_user_id = Column(BigInteger, nullable=False)
    account_login = Column(String(100), nullable=False)
    authorized_repository_ids = Column(JSON, nullable=False)
    repository_id = Column(BigInteger, nullable=True)
    repository_full_name = Column(String(255), nullable=True)
    base_branch = Column(String(100), nullable=True)
    base_sha = Column(String(64), nullable=True)
    status = Column(String(24), nullable=False)
    access_revision = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    __table_args__ = (
        ForeignKeyConstraint(
            ["system_id", "workspace_id"],
            ["systems.id", "systems.workspace_id"],
            name="fk_github_connections_system_workspace",
        ),
        CheckConstraint(
            "status IN ('connected', 'verification_required', 'disconnected')",
            name="ck_github_connections_status",
        ),
        CheckConstraint("access_revision > 0", name="ck_github_connections_revision"),
        CheckConstraint(
            "auth_type IN ('app', 'pat')", name="ck_github_connections_auth_type"
        ),
        Index("ix_github_connections_installation", "app_id", "installation_id"),
    )


class GitHubAuthFlow(Base):
    """Keep a short-lived, single-use installation and user-authorization exchange."""

    __tablename__ = "github_auth_flows"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    system_id = Column(GUID(), nullable=False)
    user_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    app_id = Column(BigInteger, nullable=False)
    state_hash = Column(String(64), nullable=False)
    cookie_hash = Column(String(64), nullable=False)
    stage = Column(String(20), nullable=False)
    installation_id = Column(BigInteger, nullable=True)
    verified_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["system_id", "workspace_id"],
            ["systems.id", "systems.workspace_id"],
            name="fk_github_auth_flows_system_workspace",
        ),
        CheckConstraint(
            "stage IN ('install', 'authorize', 'verified', 'complete')",
            name="ck_github_auth_flows_stage",
        ),
        CheckConstraint("expires_at > created_at", name="ck_github_auth_flows_expiry"),
        Index("ix_github_auth_flows_expiry", "expires_at"),
    )


class GitHubWebhookDelivery(Base):
    """Deduplicate signed provider envelopes without retaining raw provider payloads."""

    __tablename__ = "github_webhook_deliveries"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    delivery_id = Column(GUID(), nullable=False)
    app_id = Column(BigInteger, nullable=False)
    event_type = Column(String(50), nullable=False)
    payload_sha256 = Column(String(64), nullable=False)
    installation_id = Column(BigInteger, nullable=True)
    repository_id = Column(BigInteger, nullable=True)
    summary = Column(JSON, nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    __table_args__ = (
        UniqueConstraint("app_id", "delivery_id", name="uq_github_webhook_delivery"),
        Index(
            "ix_github_webhook_repository_received",
            "app_id",
            "installation_id",
            "repository_id",
            "received_at",
        ),
    )
