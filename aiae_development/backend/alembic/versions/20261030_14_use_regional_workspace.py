"""Use one deployment-level workspace in each regional database.

Revision ID: 20261030_14
Revises: 20261027_13
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261030_14"
down_revision: str | Sequence[str] | None = "20261027_13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Make RLS use the workspace key configured for this deployment."""
    op.execute(
        "CREATE OR REPLACE FUNCTION aiae_current_workspace_id() RETURNS uuid "
        "LANGUAGE sql STABLE AS $$ "
        "SELECT id FROM workspaces "
        "WHERE workspace_key = NULLIF("
        "current_setting('aiae.workspace_key', true), '') "
        "AND status = 'active' $$"
    )


def downgrade() -> None:
    """Restore request-level workspace selection."""
    op.execute(
        "CREATE OR REPLACE FUNCTION aiae_current_workspace_id() RETURNS uuid "
        "LANGUAGE sql STABLE AS $$ "
        "SELECT NULLIF(current_setting('aiae.workspace_id', true), '')::uuid $$"
    )
