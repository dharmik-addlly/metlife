"""Preserve existing project ownership under a distinct project_owner role."""

from alembic import op

revision = "20261210_02"
down_revision = "20261210_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Two branches shipped revision 01. A database without the answer column
    # already ran the owner backfill, so do not grant those roles again.
    op.execute("""
        INSERT INTO access_assignments
            (id, user_id, system_id, workspace_id, role_key, is_primary,
             status, assigned_by_id, assigned_at)
        SELECT gen_random_uuid(), a.user_id, a.system_id, NULL, 'project_owner',
               true, a.status, a.assigned_by_id, a.assigned_at
        FROM access_assignments a
        WHERE a.system_id IS NOT NULL AND a.role_key = 'business_owner'
            AND a.is_primary AND a.status = 'active'
            AND EXISTS (
                SELECT 1 FROM pg_attribute
                WHERE attrelid = 'messages'::regclass AND attname = 'review_answer_body'
                    AND NOT attisdropped
            )
            AND NOT EXISTS (
                SELECT 1 FROM access_assignments existing
                WHERE existing.system_id = a.system_id
                    AND existing.role_key = 'project_owner'
            )
    """)
    op.execute("ALTER TABLE messages ADD COLUMN IF NOT EXISTS review_answer_body TEXT")


def downgrade() -> None:
    # Older application versions cannot interpret the new role.
    op.execute("DELETE FROM access_assignments WHERE role_key = 'project_owner'")
