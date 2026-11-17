"""Add password credentials and encrypted project-scoped GitHub PAT connections.

Revision ID: 20261117_19
Revises: 20261116_18

Existing identities and GitHub App connections remain valid. Passwords are provisioned
explicitly; existing user records never receive a shared or default password.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import CITEXT

from alembic import op

revision = "20261117_19"
down_revision = "20261116_18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add hashed passwords and ciphertext while preserving existing connection data."""
    op.add_column("users", sa.Column("password_hash", sa.String(512)))
    op.add_column("users", sa.Column("username", CITEXT()))
    op.create_unique_constraint(
        "uq_users_tenant_username", "users", ["tenant_id", "username"]
    )
    op.add_column(
        "users",
        sa.Column("password_version", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column("github_connections", "app_id", nullable=True)
    op.alter_column("github_connections", "installation_id", nullable=True)
    op.add_column(
        "github_connections",
        sa.Column("auth_type", sa.String(12), nullable=False, server_default="app"),
    )
    op.add_column("github_connections", sa.Column("token_ciphertext", sa.String(4096)))
    op.create_check_constraint(
        "ck_github_connections_auth_type",
        "github_connections",
        "auth_type IN ('app', 'pat')",
    )


def downgrade() -> None:
    """Remove credential additions only when no PAT connections would be destroyed."""
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM github_connections "
        "WHERE auth_type = 'pat') THEN RAISE EXCEPTION "
        "'Remove PAT connection records before downgrade'; END IF; END $$"
    )
    op.drop_constraint(
        "ck_github_connections_auth_type", "github_connections", type_="check"
    )
    op.drop_column("github_connections", "token_ciphertext")
    op.drop_column("github_connections", "auth_type")
    op.alter_column("github_connections", "installation_id", nullable=False)
    op.alter_column("github_connections", "app_id", nullable=False)
    op.drop_column("users", "password_version")
    op.drop_column("users", "password_hash")
    op.drop_constraint("uq_users_tenant_username", "users", type_="unique")
    op.drop_column("users", "username")
