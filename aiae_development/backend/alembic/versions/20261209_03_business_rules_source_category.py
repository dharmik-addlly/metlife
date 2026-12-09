"""Register a distinct category for uploaded business rule documents."""

from alembic import op

revision = "20261209_03"
down_revision = "20261209_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Make the Business rules upload category available in existing deployments."""
    op.execute("""
        INSERT INTO source_categories
            (id, category_key, label, description, allowed_extensions,
             requires_human_review, active, created_at)
        VALUES ('836894f0-77dc-4c8e-8f31-291821d9a688', 'business_rules',
            'Business rules',
            'Policies, decision tables, and rules that govern the application.',
            ARRAY['.pdf', '.docx', '.txt', '.md', '.xlsx', '.xls', '.csv', '.json'],
            true, true, now())
        ON CONFLICT (category_key) DO NOTHING
    """)


def downgrade() -> None:
    """Remove the migration's unused category without orphaning uploaded documents."""
    op.execute("""
        DELETE FROM source_categories AS category
        WHERE category.id = '836894f0-77dc-4c8e-8f31-291821d9a688'
          AND NOT EXISTS (
            SELECT 1 FROM artifacts WHERE source_category_id = category.id
          )
    """)
