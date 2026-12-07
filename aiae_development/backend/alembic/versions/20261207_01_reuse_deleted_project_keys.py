"""Release project keys from deleted records without rewriting audit history."""

import sqlalchemy as sa

from alembic import op

revision = "20261207_01"
down_revision = "20261203_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep a project key unique among non-deleted projects in its workspace."""
    op.create_index(
        "uq_systems_workspace_live_key",
        "systems",
        ["workspace_id", "system_key"],
        unique=True,
        postgresql_where=sa.text("status <> 'deleted'"),
    )
    op.drop_constraint("uq_systems_workspace_key", "systems", type_="unique")


def downgrade() -> None:
    """Restore global key uniqueness, refusing to downgrade if keys were reused."""
    op.create_unique_constraint(
        "uq_systems_workspace_key", "systems", ["workspace_id", "system_key"]
    )
    op.drop_index("uq_systems_workspace_live_key", table_name="systems")
