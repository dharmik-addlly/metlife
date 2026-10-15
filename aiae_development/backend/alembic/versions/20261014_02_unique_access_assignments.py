"""enforce unique access assignments within each scope

Revision ID: 20261014_02
Revises: 20261014_01
Create Date: 2026-10-14

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261014_02"
down_revision: str | Sequence[str] | None = "20261014_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_access_assignments_user_workspace_role",
        "access_assignments",
        ["user_id", "workspace_id", "role_key"],
        unique=True,
        postgresql_where=sa.text("workspace_id IS NOT NULL"),
    )
    op.create_index(
        "uq_access_assignments_user_system_role",
        "access_assignments",
        ["user_id", "system_id", "role_key"],
        unique=True,
        postgresql_where=sa.text("system_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_access_assignments_user_system_role",
        table_name="access_assignments",
        postgresql_where=sa.text("system_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_access_assignments_user_workspace_role",
        table_name="access_assignments",
        postgresql_where=sa.text("workspace_id IS NOT NULL"),
    )
