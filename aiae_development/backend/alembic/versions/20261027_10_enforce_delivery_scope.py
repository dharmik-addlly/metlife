"""Enforce system ownership across code, monitoring, and resource controls.

Revision ID: 20261027_10
Revises: 20261027_09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_10"
down_revision: str | Sequence[str] | None = "20261027_09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FOREIGN_KEYS = (
    (
        "fk_code_runs_version_system",
        "code_runs",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_code_runs_context_artifact_system",
        "code_runs",
        "artifacts",
        ["context_package_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_code_runs_execution_system",
        "code_runs",
        "executions",
        ["execution_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_code_runs_repository_integration_system",
        "code_runs",
        "integrations",
        ["repository_integration_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_version_system",
        "delivery_candidates",
        "system_versions",
        ["system_version_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_code_run_system",
        "delivery_candidates",
        "code_runs",
        ["code_run_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_config_artifact_system",
        "delivery_candidates",
        "artifacts",
        ["config_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_lock_artifact_system",
        "delivery_candidates",
        "artifacts",
        ["dependency_lock_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_fixture_artifact_system",
        "delivery_candidates",
        "artifacts",
        ["fixture_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_delivery_candidates_evaluation_artifact_system",
        "delivery_candidates",
        "artifacts",
        ["evaluation_set_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_execution_operations_execution_system",
        "execution_operations",
        "executions",
        ["execution_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_execution_operations_integration_system",
        "execution_operations",
        "integrations",
        ["integration_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_execution_operations_evidence_artifact_system",
        "execution_operations",
        "artifacts",
        ["evidence_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_monitoring_observations_integration_system",
        "monitoring_observations",
        "integrations",
        ["integration_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_monitoring_observations_release_system",
        "monitoring_observations",
        "releases",
        ["release_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_recommendations_release_system",
        "recommendations",
        "releases",
        ["release_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_managed_resources_system_workspace",
        "managed_resources",
        "systems",
        ["system_id", "workspace_id"],
        ["id", "workspace_id"],
    ),
    (
        "fk_managed_resources_policy_workspace",
        "managed_resources",
        "data_retention_policies",
        ["retention_policy_id", "workspace_id"],
        ["id", "workspace_id"],
    ),
    (
        "fk_managed_resources_execution_system",
        "managed_resources",
        "executions",
        ["execution_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_managed_resources_integration_system",
        "managed_resources",
        "integrations",
        ["integration_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_managed_resources_deletion_approval_system",
        "managed_resources",
        "approvals",
        ["deletion_approval_id", "system_id"],
        ["id", "system_id"],
    ),
    (
        "fk_managed_resources_evidence_artifact_system",
        "managed_resources",
        "artifacts",
        ["evidence_artifact_id", "system_id"],
        ["id", "system_id"],
    ),
)


def upgrade() -> None:
    for name, source, target, local, remote in FOREIGN_KEYS:
        op.create_foreign_key(name, source, target, local, remote)


def downgrade() -> None:
    for name, source, _target, _local, _remote in reversed(FOREIGN_KEYS):
        op.drop_constraint(name, source, type_="foreignkey")
