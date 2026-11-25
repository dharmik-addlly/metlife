"""Save idempotent exact-build GitHub delivery receipts.

Revision ID: 20261118_21
Revises: 20261118_20
"""

import sqlalchemy as sa

from alembic import op
from model.database.v1.base import GUID

revision = "20261118_21"
down_revision = "20261118_20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve GitHub delivery identity and safe remote checkpoint metadata."""
    op.create_table(
        "github_deliveries",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("system_id", GUID(), sa.ForeignKey("systems.id"), nullable=False),
        sa.Column("artifact_id", GUID(), nullable=False),
        sa.Column(
            "connection_id",
            GUID(),
            sa.ForeignKey("github_connections.id"),
            nullable=False,
        ),
        sa.Column("repository_id", sa.BigInteger(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_github_delivery_artifact_system",
        ),
        sa.UniqueConstraint(
            "artifact_id",
            "repository_id",
            name="uq_github_delivery_artifact_repository",
        ),
    )

    op.execute("ALTER TABLE github_deliveries ENABLE ROW LEVEL SECURITY")
    predicate = (
        "EXISTS (SELECT 1 FROM systems WHERE systems.id=github_deliveries.system_id "
        "AND systems.workspace_id=aiae_current_workspace_id())"
    )
    op.execute(
        "CREATE POLICY workspace_isolation ON github_deliveries "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def downgrade() -> None:
    """Remove receipt records without changing remote repositories."""
    op.drop_table("github_deliveries")
