"""Add exact candidate identity, retention policy, and resource lifecycle.

Revision ID: 20261027_05
Revises: 20261027_04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_05"
down_revision: str | Sequence[str] | None = "20261027_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "delivery_candidates",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("system_id", UUID, sa.ForeignKey("systems.id"), nullable=False),
        sa.Column(
            "system_version_id",
            UUID,
            sa.ForeignKey("system_versions.id"),
            nullable=False,
        ),
        sa.Column("code_run_id", UUID, sa.ForeignKey("code_runs.id")),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("image_digest", sa.String(160)),
        sa.Column("config_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("dependency_lock_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("fixture_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("evaluation_set_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("model_version", sa.String(120)),
        sa.Column("prompt_version", sa.String(80)),
        sa.Column("toolchain_version", sa.String(120)),
        sa.Column("policy_version", sa.String(80)),
        sa.Column("identity_hash", sa.CHAR(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("frozen_at", sa.DateTime(timezone=True)),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "system_id", "identity_hash", name="uq_delivery_candidates_identity"
        ),
        sa.UniqueConstraint(
            "id", "system_version_id", name="uq_delivery_candidates_id_version"
        ),
        sa.UniqueConstraint(
            "id",
            "system_id",
            "system_version_id",
            name="uq_delivery_candidates_id_system_version",
        ),
        sa.UniqueConstraint(
            "id", "code_run_id", name="uq_delivery_candidates_id_code_run"
        ),
        sa.CheckConstraint(
            "length(commit_sha) IN (40, 64)", name="ck_delivery_candidates_commit_sha"
        ),
        sa.CheckConstraint(
            "status IN ('candidate','frozen','rejected','superseded','released')",
            name="ck_delivery_candidates_status",
        ),
    )
    op.create_index(
        "ix_delivery_candidates_system_version_status",
        "delivery_candidates",
        ["system_id", "system_version_id", "status"],
    )
    op.create_index(
        "ix_delivery_candidates_code_run_id", "delivery_candidates", ["code_run_id"]
    )
    op.create_table(
        "data_retention_policies",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("record_type", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("disposition", sa.String(24), nullable=False),
        sa.Column("legal_basis", sa.Text(), nullable=False),
        sa.Column("approved_by_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "id", "workspace_id", name="uq_data_retention_policies_id_workspace"
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "record_type",
            "version",
            name="uq_data_retention_policies_version",
        ),
        sa.CheckConstraint("version >= 1", name="ck_data_retention_policies_version"),
        sa.CheckConstraint(
            "retention_days >= 0", name="ck_data_retention_policies_days"
        ),
        sa.CheckConstraint(
            "disposition IN ('review','archive','delete','retain')",
            name="ck_data_retention_policies_disposition",
        ),
    )
    op.create_index(
        "ix_data_retention_policies_workspace_status",
        "data_retention_policies",
        ["workspace_id", "status"],
    )
    _create_managed_resources()


def _create_managed_resources() -> None:
    op.create_table(
        "managed_resources",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("system_id", UUID, sa.ForeignKey("systems.id"), nullable=False),
        sa.Column("execution_id", UUID, sa.ForeignKey("executions.id")),
        sa.Column("integration_id", UUID, sa.ForeignKey("integrations.id")),
        sa.Column(
            "retention_policy_id",
            UUID,
            sa.ForeignKey("data_retention_policies.id"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_ref", sa.Text(), nullable=False),
        sa.Column("isolation_scope", sa.String(16), nullable=False),
        sa.Column("lifecycle_state", sa.String(24), nullable=False),
        sa.Column("legal_hold", sa.Boolean(), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True)),
        sa.Column("review_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deletion_approval_id", UUID, sa.ForeignKey("approvals.id")),
        sa.Column("evidence_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("last_verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "system_id", "resource_ref", name="uq_managed_resources_system_ref"
        ),
        sa.CheckConstraint(
            "isolation_scope IN ('shared','dedicated')",
            name="ck_managed_resources_isolation",
        ),
        sa.CheckConstraint(
            "lifecycle_state IN "
            "('requested','active','paused','retained','deletion_pending','deleted')",
            name="ck_managed_resources_state",
        ),
        sa.CheckConstraint(
            "lifecycle_state <> 'deleted' OR "
            "(deletion_approval_id IS NOT NULL AND legal_hold = false)",
            name="ck_managed_resources_deletion",
        ),
    )
    op.create_index(
        "ix_managed_resources_state_review",
        "managed_resources",
        ["lifecycle_state", "review_due_at"],
    )
    op.create_index(
        "ix_managed_resources_retention_until",
        "managed_resources",
        ["retention_until"],
    )


def downgrade() -> None:
    op.drop_table("managed_resources")
    op.drop_table("data_retention_policies")
    op.drop_table("delivery_candidates")
