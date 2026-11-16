"""Add verified GitHub project grants, browser flows and signed webhook receipts.

Revision ID: 20261116_18
Revises: 20261111_17

Credentials are deliberately absent. Project records are workspace isolated; the
global provider delivery ledger contains only identifiers and sanitized status.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "20261116_18"
down_revision = "20261111_17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Install tenant-scoped connection metadata and an append-only receipt ledger."""
    op.create_table(
        "github_connections",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "workspace_id", UUID(), sa.ForeignKey("workspaces.id"), nullable=False
        ),
        sa.Column("system_id", UUID(), nullable=False, unique=True),
        sa.Column("connected_by_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("app_id", sa.BigInteger(), nullable=False),
        sa.Column("installation_id", sa.BigInteger(), nullable=False),
        sa.Column("github_user_id", sa.BigInteger(), nullable=False),
        sa.Column("account_login", sa.String(100), nullable=False),
        sa.Column("authorized_repository_ids", sa.JSON(), nullable=False),
        sa.Column("repository_id", sa.BigInteger()),
        sa.Column("repository_full_name", sa.String(255)),
        sa.Column("base_branch", sa.String(100)),
        sa.Column("base_sha", sa.String(64)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("access_revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["system_id", "workspace_id"],
            ["systems.id", "systems.workspace_id"],
            name="fk_github_connections_system_workspace",
        ),
        sa.CheckConstraint(
            "status IN ('connected', 'verification_required', 'disconnected')",
            name="ck_github_connections_status",
        ),
        sa.CheckConstraint(
            "access_revision > 0", name="ck_github_connections_revision"
        ),
    )
    op.create_index(
        "ix_github_connections_installation",
        "github_connections",
        ["app_id", "installation_id"],
    )
    op.create_table(
        "github_auth_flows",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "workspace_id", UUID(), sa.ForeignKey("workspaces.id"), nullable=False
        ),
        sa.Column("system_id", UUID(), nullable=False),
        sa.Column("user_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("app_id", sa.BigInteger(), nullable=False),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("cookie_hash", sa.String(64), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("installation_id", sa.BigInteger()),
        sa.Column("verified_metadata", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["system_id", "workspace_id"],
            ["systems.id", "systems.workspace_id"],
            name="fk_github_auth_flows_system_workspace",
        ),
        sa.CheckConstraint(
            "stage IN ('install', 'authorize', 'verified', 'complete')",
            name="ck_github_auth_flows_stage",
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name="ck_github_auth_flows_expiry"
        ),
    )
    op.create_index("ix_github_auth_flows_expiry", "github_auth_flows", ["expires_at"])
    op.create_table(
        "github_webhook_deliveries",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("delivery_id", UUID(), nullable=False),
        sa.Column("app_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("installation_id", sa.BigInteger()),
        sa.Column("repository_id", sa.BigInteger()),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("app_id", "delivery_id", name="uq_github_webhook_delivery"),
    )
    op.create_index(
        "ix_github_webhook_repository_received",
        "github_webhook_deliveries",
        ["app_id", "installation_id", "repository_id", "received_at"],
    )
    for table in ("github_connections", "github_auth_flows"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY workspace_isolation ON {table} "
            "USING (workspace_id = aiae_current_workspace_id()) "
            "WITH CHECK (workspace_id = aiae_current_workspace_id())"
        )
    op.execute(
        "CREATE TRIGGER trg_github_webhook_deliveries_append_only "
        "BEFORE UPDATE OR DELETE ON github_webhook_deliveries "
        "FOR EACH ROW EXECUTE FUNCTION aiae_reject_mutation()"
    )


def downgrade() -> None:
    """Remove only GitHub-owned tables without changing existing application data."""
    op.drop_table("github_webhook_deliveries")
    op.drop_table("github_auth_flows")
    op.drop_table("github_connections")
