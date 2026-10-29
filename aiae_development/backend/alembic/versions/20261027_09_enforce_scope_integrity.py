"""Enforce workspace, system, version, conversation, and candidate ownership.

Revision ID: 20261027_09
Revises: 20261027_08
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_09"
down_revision: str | Sequence[str] | None = "20261027_08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UNIQUE_CONSTRAINTS = (
    ("uq_messages_id_conversation", "messages", ["id", "conversation_id"]),
    ("uq_executions_id_version", "executions", ["id", "system_version_id"]),
)

FOREIGN_KEYS = (
    (
        "fk_systems_working_version_system",
        "systems",
        "system_versions",
        ["working_version_id", "id"],
        ["id", "system_id"],
    ),
    (
        "fk_systems_live_version_system",
        "systems",
        "system_versions",
        ["live_version_id", "id"],
        ["id", "system_id"],
    ),
    (
        "fk_system_versions_base_system",
        "system_versions",
        "system_versions",
        ["based_on_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_conversations_version_system",
        "conversations",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_messages_reply_conversation",
        "messages",
        "messages",
        ["reply_to_message_id", "conversation_id"],
        ["id", "conversation_id"],
    ),
    (
        "fk_work_items_parent_version",
        "work_items",
        "work_items",
        ["parent_id", "system_version_id"],
        ["id", "system_version_id"],
    ),
    (
        "fk_approvals_version_system",
        "approvals",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_approvals_evidence_artifact_system",
        "approvals",
        "artifacts",
        ["evidence_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_artifacts_version_system",
        "artifacts",
        "system_versions",
        ["introduced_in_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_artifacts_work_item_version",
        "artifacts",
        "work_items",
        ["work_item_id", "introduced_in_version_id"],
        ["id", "system_version_id"],
    ),
    (
        "fk_evidence_links_artifact_system",
        "evidence_links",
        "artifacts",
        ["artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_evidence_links_object_artifact",
        "evidence_links",
        "artifact_objects",
        ["artifact_object_id", "artifact_id"],
        ["id", "artifact_id"],
    ),
    (
        "fk_integrations_config_artifact_system",
        "integrations",
        "artifacts",
        ["config_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_executions_version_system",
        "executions",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_executions_input_artifact_system",
        "executions",
        "artifacts",
        ["input_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_executions_output_artifact_system",
        "executions",
        "artifacts",
        ["output_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_test_runs_execution_version",
        "test_runs",
        "executions",
        ["execution_id", "system_version_id"],
        ["id", "system_version_id"],
    ),
    (
        "fk_releases_version_system",
        "releases",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_releases_execution_system",
        "releases",
        "executions",
        ["deployment_execution_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_releases_candidate_system_version",
        "releases",
        "delivery_candidates",
        ["candidate_id", "system_id", "system_version_id"],
        ["id", "system_id", "system_version_id"],
    ),
)


def upgrade() -> None:
    for name, table, columns in UNIQUE_CONSTRAINTS:
        op.create_unique_constraint(name, table, columns)
    for name, source, target, local, remote in FOREIGN_KEYS:
        op.create_foreign_key(name, source, target, local, remote)


def downgrade() -> None:
    for name, source, _target, _local, _remote in reversed(FOREIGN_KEYS):
        op.drop_constraint(name, source, type_="foreignkey")
    for name, table, _columns in reversed(UNIQUE_CONSTRAINTS):
        op.drop_constraint(name, table, type_="unique")
