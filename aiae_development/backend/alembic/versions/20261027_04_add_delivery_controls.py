"""Add versioned dependencies, approval inputs, operations, and budgets."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_04"
down_revision: str | Sequence[str] | None = "20261027_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def _add_identity_constraints() -> None:
    constraints = (
        ("uq_systems_id_workspace", "systems", ["id", "workspace_id"]),
        ("uq_system_versions_id_system", "system_versions", ["id", "system_id"]),
        ("uq_work_items_id_version", "work_items", ["id", "system_version_id"]),
        ("uq_approvals_id_system", "approvals", ["id", "system_id"]),
        ("uq_artifacts_id_system", "artifacts", ["id", "system_id"]),
        (
            "uq_artifact_objects_id_artifact",
            "artifact_objects",
            ["id", "artifact_id"],
        ),
        ("uq_integrations_id_system", "integrations", ["id", "system_id"]),
        ("uq_executions_id_system", "executions", ["id", "system_id"]),
        ("uq_releases_id_system", "releases", ["id", "system_id"]),
        ("uq_code_runs_id_system", "code_runs", ["id", "system_id"]),
    )
    for name, table, columns in constraints:
        op.create_unique_constraint(name, table, columns)


def upgrade() -> None:
    _add_identity_constraints()
    op.create_table(
        "work_item_dependencies",
        sa.Column("system_version_id", UUID, nullable=False),
        sa.Column("work_item_id", UUID, nullable=False),
        sa.Column("depends_on_work_item_id", UUID, nullable=False),
        sa.Column("dependency_type", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "system_version_id", "work_item_id", "depends_on_work_item_id"
        ),
        sa.ForeignKeyConstraint(["system_version_id"], ["system_versions.id"]),
        sa.ForeignKeyConstraint(["work_item_id"], ["work_items.id"]),
        sa.ForeignKeyConstraint(["depends_on_work_item_id"], ["work_items.id"]),
        sa.ForeignKeyConstraint(
            ["work_item_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_work_item_dependencies_item_version",
        ),
        sa.ForeignKeyConstraint(
            ["depends_on_work_item_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_work_item_dependencies_parent_version",
        ),
        sa.CheckConstraint(
            "work_item_id <> depends_on_work_item_id",
            name="ck_work_item_dependencies_not_self",
        ),
        sa.CheckConstraint(
            "dependency_type IN ('blocks','requires','validates','supersedes')",
            name="ck_work_item_dependencies_type",
        ),
    )
    op.create_index(
        "ix_work_item_dependencies_reverse",
        "work_item_dependencies",
        ["system_version_id", "depends_on_work_item_id"],
    )
    op.create_table(
        "approval_inputs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("system_id", UUID, sa.ForeignKey("systems.id"), nullable=False),
        sa.Column("approval_id", UUID, sa.ForeignKey("approvals.id"), nullable=False),
        sa.Column("artifact_id", UUID, sa.ForeignKey("artifacts.id"), nullable=False),
        sa.Column("artifact_object_id", UUID, sa.ForeignKey("artifact_objects.id")),
        sa.Column("input_role", sa.String(40), nullable=False),
        sa.Column("input_hash", sa.CHAR(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["approval_id", "system_id"],
            ["approvals.id", "approvals.system_id"],
            name="fk_approval_inputs_approval_system",
        ),
        sa.ForeignKeyConstraint(
            ["artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_approval_inputs_artifact_system",
        ),
        sa.ForeignKeyConstraint(
            ["artifact_object_id", "artifact_id"],
            ["artifact_objects.id", "artifact_objects.artifact_id"],
            name="fk_approval_inputs_object_artifact",
        ),
        sa.UniqueConstraint(
            "approval_id",
            "input_role",
            "artifact_id",
            "input_hash",
            name="uq_approval_inputs_exact_input",
        ),
    )
    op.create_index("ix_approval_inputs_system_id", "approval_inputs", ["system_id"])
    op.create_index(
        "ix_approval_inputs_artifact_object_id",
        "approval_inputs",
        ["artifact_object_id"],
    )
    _create_execution_controls()


def _create_execution_controls() -> None:
    op.create_table(
        "execution_operations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("system_id", UUID, sa.ForeignKey("systems.id"), nullable=False),
        sa.Column("execution_id", UUID, sa.ForeignKey("executions.id"), nullable=False),
        sa.Column("integration_id", UUID, sa.ForeignKey("integrations.id")),
        sa.Column("operation_key", sa.String(160), nullable=False),
        sa.Column("operation_type", sa.String(80), nullable=False),
        sa.Column("request_hash", sa.CHAR(64), nullable=False),
        sa.Column("response_hash", sa.CHAR(64)),
        sa.Column("expected_revision", sa.String(160)),
        sa.Column("external_reference", sa.Text()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("reconciliation_state", sa.String(24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True)),
        sa.Column("evidence_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "execution_id", "operation_key", name="uq_execution_operations_key"
        ),
        sa.CheckConstraint(
            "attempt_count >= 0", name="ck_execution_operations_attempt_count"
        ),
        sa.CheckConstraint(
            "status IN ('reserved','running','uncertain','succeeded','failed','cancelled')",  # noqa: E501
            name="ck_execution_operations_status",
        ),
        sa.CheckConstraint(
            "reconciliation_state IN ('pending','verified','conflict','not_required')",
            name="ck_execution_operations_reconciliation",
        ),
    )
    for name, columns in (
        ("ix_execution_operations_status_updated", ["status", "updated_at"]),
        ("ix_execution_operations_external_reference", ["external_reference"]),
    ):
        op.create_index(name, "execution_operations", columns)
    op.create_table(
        "execution_budgets",
        sa.Column(
            "execution_id", UUID, sa.ForeignKey("executions.id"), primary_key=True
        ),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("token_limit", sa.Integer(), nullable=False),
        sa.Column("spend_limit", sa.Numeric(18, 6), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("reserved_amount", sa.Numeric(18, 6), nullable=False),
        sa.Column("actual_amount", sa.Numeric(18, 6), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("execution_budgets")
    op.drop_table("execution_operations")
    op.drop_table("approval_inputs")
    op.drop_table("work_item_dependencies")
    for name, table in reversed(
        (
            ("uq_systems_id_workspace", "systems"),
            ("uq_system_versions_id_system", "system_versions"),
            ("uq_work_items_id_version", "work_items"),
            ("uq_approvals_id_system", "approvals"),
            ("uq_artifacts_id_system", "artifacts"),
            ("uq_artifact_objects_id_artifact", "artifact_objects"),
            ("uq_integrations_id_system", "integrations"),
            ("uq_executions_id_system", "executions"),
            ("uq_releases_id_system", "releases"),
            ("uq_code_runs_id_system", "code_runs"),
        )
    ):
        op.drop_constraint(name, table, type_="unique")
