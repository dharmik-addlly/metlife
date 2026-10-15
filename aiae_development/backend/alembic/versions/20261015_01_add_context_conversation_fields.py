"""add context conversation fields

Revision ID: 20261015_01
Revises: 20261014_02
Create Date: 2026-10-15

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261015_01"
down_revision: str | Sequence[str] | None = "20261014_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("reply_to_message_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column(
            "generated_by_execution_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column(
        "messages",
        sa.Column("question_batch_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "messages", sa.Column("question_topic", sa.String(length=100), nullable=True)
    )
    op.add_column("messages", sa.Column("question_reason", sa.Text(), nullable=True))
    op.add_column(
        "messages",
        sa.Column("question_answer_mode", sa.String(length=24), nullable=True),
    )
    op.add_column(
        "messages",
        sa.Column("question_source_references_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "messages", sa.Column("suggested_answers_text", sa.Text(), nullable=True)
    )
    op.add_column("messages", sa.Column("is_required", sa.Boolean(), nullable=True))

    op.add_column(
        "executions", sa.Column("provider_key", sa.String(length=60), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("model_name", sa.String(length=120), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("prompt_version", sa.String(length=80), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("input_token_count", sa.Integer(), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("output_token_count", sa.Integer(), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("latency_ms", sa.Integer(), nullable=True)
    )
    op.add_column(
        "executions", sa.Column("error_code", sa.String(length=80), nullable=True)
    )

    op.create_foreign_key(
        "fk_messages_reply_to_message_id_messages",
        "messages",
        "messages",
        ["reply_to_message_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_messages_generated_by_execution_id_executions",
        "messages",
        "executions",
        ["generated_by_execution_id"],
        ["id"],
    )
    op.create_index(
        "ix_messages_reply_to_message_id",
        "messages",
        ["reply_to_message_id"],
        unique=False,
    )
    op.create_index(
        "ix_messages_generated_by_execution_id",
        "messages",
        ["generated_by_execution_id"],
        unique=False,
    )
    op.create_index(
        "ix_messages_conversation_question_batch",
        "messages",
        ["conversation_id", "question_batch_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_messages_conversation_question_batch",
        table_name="messages",
    )
    op.drop_index(
        "ix_messages_generated_by_execution_id",
        table_name="messages",
    )
    op.drop_index("ix_messages_reply_to_message_id", table_name="messages")
    op.drop_constraint(
        "fk_messages_generated_by_execution_id_executions",
        "messages",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_messages_reply_to_message_id_messages",
        "messages",
        type_="foreignkey",
    )

    for column_name in (
        "error_code",
        "latency_ms",
        "output_token_count",
        "input_token_count",
        "prompt_version",
        "model_name",
        "provider_key",
    ):
        op.drop_column("executions", column_name)
    for column_name in (
        "is_required",
        "suggested_answers_text",
        "question_source_references_text",
        "question_answer_mode",
        "question_reason",
        "question_topic",
        "question_batch_id",
        "generated_by_execution_id",
        "reply_to_message_id",
    ):
        op.drop_column("messages", column_name)
