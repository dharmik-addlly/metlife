"""add intrinsic conversation creation timestamp

Revision ID: 20261015_02
Revises: 20261015_01
Create Date: 2026-10-15

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261015_02"
down_revision: str | Sequence[str] | None = "20261015_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE conversations AS conversation
            SET created_at = COALESCE(
                (
                    SELECT MIN(audit_event.occurred_at)
                    FROM audit_events AS audit_event
                    JOIN systems AS source_system
                        ON source_system.id = conversation.system_id
                    WHERE audit_event.subject_type = 'conversation'
                      AND audit_event.event_type = 'conversation.created'
                      AND audit_event.subject_id = conversation.id
                      AND audit_event.system_id = conversation.system_id
                      AND audit_event.workspace_id = source_system.workspace_id
                ),
                CURRENT_TIMESTAMP
            )
            """
        )
    )
    op.alter_column(
        "conversations",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.create_index(
        "ix_conversations_version_created",
        "conversations",
        ["system_version_id", "created_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_conversations_version_created",
        table_name="conversations",
    )
    op.drop_column("conversations", "created_at")
