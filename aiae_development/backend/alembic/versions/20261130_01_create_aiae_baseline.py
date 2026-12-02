"""create AIAE baseline

Revision ID: 20261130_01
Revises:
Create Date: 2026-11-30 18:56:24.175777

"""

import re
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "20261130_01"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_TABLES = (
    "access_assignments",
    "agent_run_events",
    "agent_runs",
    "approval_inputs",
    "approvals",
    "artifact_objects",
    "artifacts",
    "audit_events",
    "code_check_results",
    "code_file_changes",
    "code_run_events",
    "code_runs",
    "conversations",
    "data_retention_policies",
    "evidence_links",
    "execution_operations",
    "executions",
    "github_auth_flows",
    "github_connections",
    "github_deliveries",
    "github_webhook_deliveries",
    "managed_resources",
    "messages",
    "source_categories",
    "system_versions",
    "systems",
    "users",
    "work_item_dependencies",
    "work_items",
    "workspaces",
)
_FUNCTIONS = (
    "aiae_current_workspace_id()",
    "aiae_guard_approval()",
    "aiae_guard_artifact_object()",
    "aiae_guard_code_run_state()",
    "aiae_guard_execution_state()",
    "aiae_reject_mutation()",
    "aiae_validate_artifact_deletion()",
    "aiae_validate_resource_deletion()",
)


def upgrade() -> None:
    """Create the application schema, including PostgreSQL governance objects."""
    op.execute("SET LOCAL search_path TO public")
    schema = (
        Path(__file__).with_name("20261130_01_baseline.sql").read_text(encoding="utf-8")
    )
    for statement in re.split(r"^-- Name: [^\n]*\n", schema, flags=re.MULTILINE)[1:]:
        op.execute(statement.strip().removesuffix(";"))


def downgrade() -> None:
    """Drop only AIAE-owned objects, leaving shared database extensions intact."""
    op.execute("DROP TABLE " + ", ".join(f"public.{name}" for name in _TABLES))
    for name in _FUNCTIONS:
        op.execute(f"DROP FUNCTION public.{name}")
