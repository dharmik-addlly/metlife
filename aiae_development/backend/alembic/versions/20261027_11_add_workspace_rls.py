"""Add PostgreSQL row-level workspace isolation to governed data.

Revision ID: 20261027_11
Revises: 20261027_10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_11"
down_revision: str | Sequence[str] | None = "20261027_10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WORKSPACE = "aiae_current_workspace_id()"

DIRECT_WORKSPACE = (
    "systems",
    "audit_events",
    "data_retention_policies",
    "managed_resources",
)

DIRECT_SYSTEM = (
    "system_versions",
    "conversations",
    "approvals",
    "approval_inputs",
    "artifacts",
    "evidence_links",
    "integrations",
    "executions",
    "execution_operations",
    "releases",
    "monitoring_observations",
    "recommendations",
    "code_runs",
    "delivery_candidates",
)

VERSION_SCOPED = (
    "work_items",
    "work_item_dependencies",
    "test_runs",
    "test_results",
)

RUN_SCOPED = (
    "code_run_events",
    "code_run_workspaces",
    "code_file_changes",
    "code_check_results",
    "code_review_packages",
)


def _policy(table: str, predicate: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY workspace_isolation ON {table} "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def upgrade() -> None:
    op.execute(
        "CREATE FUNCTION aiae_current_workspace_id() RETURNS uuid "
        "LANGUAGE sql STABLE AS $$ "
        "SELECT NULLIF(current_setting('aiae.workspace_id', true), '')::uuid $$"
    )
    for table in DIRECT_WORKSPACE:
        _policy(table, f"{table}.workspace_id = {WORKSPACE}")
    for table in DIRECT_SYSTEM:
        _policy(
            table,
            f"EXISTS (SELECT 1 FROM systems s WHERE s.id = {table}.system_id "
            f"AND s.workspace_id = {WORKSPACE})",
        )
    for table in VERSION_SCOPED:
        _policy(
            table,
            "EXISTS (SELECT 1 FROM system_versions sv JOIN systems s "
            f"ON s.id = sv.system_id WHERE sv.id = {table}.system_version_id "
            f"AND s.workspace_id = {WORKSPACE})",
        )
    _policy(
        "messages",
        "EXISTS (SELECT 1 FROM conversations c JOIN systems s ON s.id = c.system_id "
        f"WHERE c.id = messages.conversation_id AND s.workspace_id = {WORKSPACE})",
    )
    _policy(
        "artifact_objects",
        "EXISTS (SELECT 1 FROM artifacts a JOIN systems s ON s.id = a.system_id "
        f"WHERE a.id = artifact_objects.artifact_id AND s.workspace_id = {WORKSPACE})",
    )
    _policy(
        "tool_invocations",
        "EXISTS (SELECT 1 FROM executions e JOIN systems s ON s.id = e.system_id "
        f"WHERE e.id = tool_invocations.execution_id AND s.workspace_id = {WORKSPACE})",
    )
    _policy(
        "recommendation_evidence",
        "EXISTS (SELECT 1 FROM recommendations r JOIN systems s ON s.id = r.system_id "
        "WHERE r.id = recommendation_evidence.recommendation_id "
        f"AND s.workspace_id = {WORKSPACE})",
    )
    for table in RUN_SCOPED:
        _policy(
            table,
            "EXISTS (SELECT 1 FROM code_runs r JOIN systems s ON s.id = r.system_id "
            f"WHERE r.id = {table}.run_id AND s.workspace_id = {WORKSPACE})",
        )
    _policy(
        "code_file_change_requirements",
        "EXISTS (SELECT 1 FROM code_file_changes f JOIN code_runs r ON r.id = f.run_id "
        "JOIN systems s ON s.id = r.system_id "
        "WHERE f.id = code_file_change_requirements.file_change_id "
        f"AND s.workspace_id = {WORKSPACE})",
    )
    _policy(
        "code_check_requirements",
        "EXISTS (SELECT 1 FROM code_check_results c JOIN code_runs r ON r.id = c.run_id "  # noqa: E501
        "JOIN systems s ON s.id = r.system_id "
        "WHERE c.id = code_check_requirements.check_result_id "
        f"AND s.workspace_id = {WORKSPACE})",
    )
    _policy(
        "execution_budgets",
        "EXISTS (SELECT 1 FROM executions e JOIN systems s ON s.id = e.system_id "
        f"WHERE e.id = execution_budgets.execution_id AND s.workspace_id = {WORKSPACE})",  # noqa: E501
    )


def downgrade() -> None:
    tables = (
        *DIRECT_WORKSPACE,
        *DIRECT_SYSTEM,
        *VERSION_SCOPED,
        "messages",
        "artifact_objects",
        "tool_invocations",
        "recommendation_evidence",
        *RUN_SCOPED,
        "code_file_change_requirements",
        "code_check_requirements",
        "execution_budgets",
    )
    for table in reversed(tables):
        op.execute(f"DROP POLICY workspace_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION aiae_current_workspace_id()")
