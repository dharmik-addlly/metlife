"""Consolidate tool calls, execution budgets, and code workspaces.

Revision ID: 20261111_17
Revises: 20261103_16

Copies existing records before dropping their former tables. Conflicting workspace
baselines, identifiers, or nontrivial decision revisions abort the transaction.
Historical events remain untouched; their check output is copied into result rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "20261111_17"
down_revision: str | Sequence[str] | None = "20261103_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BUDGET_COLUMNS = (
    ("max_attempts", sa.Integer()),
    ("timeout_seconds", sa.Integer()),
    ("token_limit", sa.Integer()),
    ("spend_limit", sa.Numeric(18, 6)),
    ("currency", sa.CHAR(3)),
    ("reserved_amount", sa.Numeric(18, 6)),
    ("actual_amount", sa.Numeric(18, 6)),
    ("budget_input_tokens", sa.Integer()),
    ("budget_output_tokens", sa.Integer()),
    ("budget_updated_at", sa.DateTime(timezone=True)),
)
WORKTREE_COLUMNS = (
    ("worktree_id", UUID()),
    ("worktree_created_at", sa.DateTime(timezone=True)),
    ("branch_name", sa.String(240)),
    ("candidate_sha", sa.String(64)),
    ("cleanup_state", sa.String(24)),
    ("cleaned_at", sa.DateTime(timezone=True)),
)
TOOL_COLUMNS = (
    ("tool_key", sa.String(80)),
    ("tool_status", sa.String(24)),
    ("started_at", sa.DateTime(timezone=True)),
    ("completed_at", sa.DateTime(timezone=True)),
)
BUDGET_CHECKS = {
    "complete": (
        "(max_attempts IS NULL AND timeout_seconds IS NULL AND token_limit IS NULL "
        "AND spend_limit IS NULL AND currency IS NULL AND reserved_amount IS NULL "
        "AND actual_amount IS NULL AND budget_input_tokens IS NULL "
        "AND budget_output_tokens IS NULL AND budget_updated_at IS NULL) OR "
        "(max_attempts IS NOT NULL AND timeout_seconds IS NOT NULL "
        "AND token_limit IS NOT NULL AND spend_limit IS NOT NULL "
        "AND currency IS NOT NULL AND reserved_amount IS NOT NULL "
        "AND actual_amount IS NOT NULL AND budget_input_tokens IS NOT NULL "
        "AND budget_output_tokens IS NOT NULL AND budget_updated_at IS NOT NULL)"
    ),
    "attempts": "max_attempts >= 0",
    "timeout": "timeout_seconds > 0",
    "token_limit": "token_limit >= 0",
    "amounts": "spend_limit >= 0 AND reserved_amount >= 0 AND actual_amount >= 0",
    "cap": "reserved_amount <= spend_limit AND actual_amount <= spend_limit",
    "tokens": "budget_input_tokens >= 0 AND budget_output_tokens >= 0",
}
WORKTREE_CHECKS = {
    "cleanup_state": (
        "cleanup_state IN ('retained','cleanup_pending','cleaned','cleanup_failed')"
    ),
    "cleaned_at": "cleanup_state <> 'cleaned' OR cleaned_at IS NOT NULL",
    "worktree_complete": (
        "(worktree_path IS NULL AND worktree_id IS NULL "
        "AND worktree_created_at IS NULL AND cleanup_state IS NULL "
        "AND branch_name IS NULL AND candidate_sha IS NULL AND cleaned_at IS NULL) "
        "OR (worktree_path IS NOT NULL AND worktree_id IS NOT NULL "
        "AND worktree_created_at IS NOT NULL AND cleanup_state IS NOT NULL)"
    ),
}


def upgrade() -> None:
    """Move owned records onto their parents while preserving existing evidence."""
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (
            SELECT 1 FROM code_run_workspaces w JOIN code_runs r ON r.id = w.run_id
            WHERE w.repository_ref IS DISTINCT FROM r.repo_path
               OR w.base_sha IS DISTINCT FROM r.base_sha
               OR (r.worktree_path IS NOT NULL
                   AND w.worktree_path IS DISTINCT FROM r.worktree_path)
               OR (w.integration_id IS NOT NULL
                   AND r.repository_integration_id IS NOT NULL
                   AND w.integration_id <> r.repository_integration_id)
          ) THEN
            RAISE EXCEPTION 'Workspace conflicts with its code run; reconcile first';
          END IF;
          IF EXISTS (
            SELECT 1 FROM tool_invocations t JOIN execution_operations o ON o.id = t.id
          ) THEN
            RAISE EXCEPTION 'Tool invocation IDs conflict with operation IDs';
          END IF;
          IF EXISTS (SELECT 1 FROM approvals WHERE decision_revision <> 1) THEN
            RAISE EXCEPTION 'Preserve revised approval history before consolidation';
          END IF;
          IF EXISTS (
            SELECT 1 FROM code_check_results c JOIN code_run_events e
              ON e.run_id = c.run_id AND e.sequence = c.sequence
            WHERE e.event_type = 'CheckFinished'
              AND (c.status IS DISTINCT FROM e.payload::jsonb->>'status'
                OR c.exit_code IS DISTINCT FROM
                   (e.payload::jsonb->>'exit_code')::integer)
          ) THEN
            RAISE EXCEPTION 'Check result conflicts with its event; reconcile first';
          END IF;
        END $$
        """
    )
    _merge_budgets()
    _merge_workspaces()
    _merge_tools()
    _backfill_check_output()
    op.drop_column("source_categories", "extraction_strategy")
    op.drop_constraint("ck_approvals_decision_revision", "approvals", type_="check")
    op.drop_column("approvals", "decision_revision")


def _merge_budgets() -> None:
    """Preserve both budget accounting totals and per-call provider usage."""
    for name, data_type in BUDGET_COLUMNS:
        op.add_column("executions", sa.Column(name, data_type, nullable=True))
    op.execute(
        """
        UPDATE executions e SET
          max_attempts = b.max_attempts, timeout_seconds = b.timeout_seconds,
          token_limit = b.token_limit, spend_limit = b.spend_limit,
          currency = b.currency, reserved_amount = b.reserved_amount,
          actual_amount = b.actual_amount, budget_input_tokens = b.input_tokens,
          budget_output_tokens = b.output_tokens, budget_updated_at = b.updated_at
        FROM execution_budgets b WHERE e.id = b.execution_id
        """
    )
    for suffix, expression in BUDGET_CHECKS.items():
        op.create_check_constraint(
            f"ck_executions_budget_{suffix}", "executions", expression
        )
    op.drop_table("execution_budgets")


def _merge_workspaces() -> None:
    """Keep the single workspace and its original identity on its code run."""
    for name, data_type in WORKTREE_COLUMNS:
        op.add_column("code_runs", sa.Column(name, data_type, nullable=True))
    op.execute(
        """
        UPDATE code_runs r SET
          worktree_id = w.id, worktree_path = w.worktree_path,
          worktree_created_at = w.created_at, branch_name = w.branch_name,
          candidate_sha = w.candidate_sha, cleanup_state = w.cleanup_state,
          cleaned_at = w.cleaned_at,
          repository_integration_id = COALESCE(r.repository_integration_id,
                                               w.integration_id)
        FROM code_run_workspaces w WHERE r.id = w.run_id
        """
    )
    op.execute(
        """
        UPDATE code_runs SET worktree_id = gen_random_uuid(),
          worktree_created_at = created_at, cleanup_state = 'retained'
        WHERE worktree_path IS NOT NULL AND worktree_id IS NULL
        """
    )
    op.create_unique_constraint(
        "uq_code_runs_worktree_id", "code_runs", ["worktree_id"]
    )
    op.create_index("ix_code_runs_cleanup_state", "code_runs", ["cleanup_state"])
    for suffix, expression in WORKTREE_CHECKS.items():
        op.create_check_constraint(f"ck_code_runs_{suffix}", "code_runs", expression)
    op.drop_table("code_run_workspaces")


def _merge_tools() -> None:
    """Use stable legacy IDs and retain raw tool outcomes beside normalized state."""
    for name, data_type in TOOL_COLUMNS:
        op.add_column("execution_operations", sa.Column(name, data_type, nullable=True))
    op.alter_column(
        "execution_operations",
        "operation_type",
        existing_type=sa.String(80),
        type_=sa.String(100),
    )
    op.execute(
        """
        INSERT INTO execution_operations
          (id, system_id, execution_id, integration_id, operation_key, operation_type,
           tool_key, tool_status, request_hash, response_hash, status,
           reconciliation_state, attempt_count, started_at, completed_at,
           created_at, updated_at)
        SELECT t.id, e.system_id, t.execution_id, t.integration_id,
          'tool-invocation:' || t.id::text, t.operation, t.tool_key, t.status,
          t.request_hash, t.response_hash,
          CASE lower(t.status)
            WHEN 'pending' THEN 'reserved' WHEN 'queued' THEN 'reserved'
            WHEN 'reserved' THEN 'reserved' WHEN 'running' THEN 'running'
            WHEN 'started' THEN 'running' WHEN 'success' THEN 'succeeded'
            WHEN 'succeeded' THEN 'succeeded' WHEN 'completed' THEN 'succeeded'
            WHEN 'failed' THEN 'failed' WHEN 'error' THEN 'failed'
            WHEN 'cancelled' THEN 'cancelled' ELSE 'uncertain'
          END,
          'pending', 1, t.started_at, t.completed_at,
          t.started_at, COALESCE(t.completed_at, t.started_at)
        FROM tool_invocations t JOIN executions e ON e.id = t.execution_id
        """
    )
    op.create_check_constraint(
        "ck_execution_operations_tool_time",
        "execution_operations",
        "completed_at IS NULL OR "
        "(started_at IS NOT NULL AND completed_at >= started_at)",
    )
    op.drop_table("tool_invocations")


def _backfill_check_output() -> None:
    """Copy old event output without modifying append-only historical events."""
    op.add_column(
        "code_check_results",
        sa.Column("details", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )
    op.execute(
        "ALTER TABLE code_check_results "
        "DISABLE TRIGGER trg_code_check_results_append_only"
    )
    op.execute(
        """
        UPDATE code_check_results c SET details =
          (e.payload::jsonb - 'status' - 'exit_code')::json
        FROM code_run_events e
        WHERE e.run_id = c.run_id AND e.sequence = c.sequence
          AND e.event_type = 'CheckFinished'
        """
    )
    op.execute(
        "ALTER TABLE code_check_results "
        "ENABLE TRIGGER trg_code_check_results_append_only"
    )
    op.execute(
        """
        INSERT INTO code_check_results
          (id, run_id, sequence, check_profile, command_text, exit_code, status,
           started_at, completed_at, details)
        SELECT e.id, e.run_id, e.sequence, 'legacy_event',
          (SELECT string_agg(
             chr(39) || replace(a.value, chr(39),
               chr(39) || chr(34) || chr(39) || chr(34) || chr(39)) || chr(39),
             ' ' ORDER BY a.ordinal)
           FROM jsonb_array_elements_text(e.payload::jsonb->'argv')
             WITH ORDINALITY AS a(value, ordinal)),
          (e.payload::jsonb->>'exit_code')::integer, e.payload::jsonb->>'status',
          e.created_at, e.created_at,
          ((e.payload::jsonb - 'status' - 'exit_code') ||
             jsonb_build_object('timing_source', 'legacy_event_timestamp'))::json
        FROM code_run_events e
        WHERE e.event_type = 'CheckFinished' AND NOT EXISTS (
          SELECT 1 FROM code_check_results c
          WHERE c.run_id = e.run_id AND c.sequence = e.sequence)
        """
    )
    op.alter_column("code_check_results", "details", server_default=None)


def downgrade() -> None:
    """Restore the former tables from consolidated parent records."""
    op.add_column(
        "source_categories",
        sa.Column(
            "extraction_strategy",
            sa.String(40),
            nullable=False,
            server_default="deferred",
        ),
    )
    op.alter_column("source_categories", "extraction_strategy", server_default=None)
    op.add_column(
        "approvals",
        sa.Column(
            "decision_revision", sa.Integer(), nullable=False, server_default="1"
        ),
    )
    op.alter_column("approvals", "decision_revision", server_default=None)
    op.create_check_constraint(
        "ck_approvals_decision_revision", "approvals", "decision_revision >= 1"
    )
    # New events reference result rows. Restore their output before removing details
    # so the previous application can still replay checks after a rollback.
    op.execute(
        "ALTER TABLE code_run_events DISABLE TRIGGER trg_code_run_events_append_only"
    )
    op.execute(
        """
        UPDATE code_run_events e SET payload =
          (c.details::jsonb || e.payload::jsonb ||
           jsonb_build_object('argv', COALESCE(c.details::jsonb->'argv',
                                              e.payload::jsonb->'argv'),
                              'status', c.status, 'exit_code', c.exit_code))::json
        FROM code_check_results c
        WHERE e.run_id = c.run_id AND e.sequence = c.sequence
          AND e.event_type = 'CheckFinished'
          AND e.payload::jsonb ? 'check_result_id'
        """
    )
    op.execute(
        "ALTER TABLE code_run_events ENABLE TRIGGER trg_code_run_events_append_only"
    )
    op.drop_column("code_check_results", "details")
    _restore_tools()
    _restore_workspaces()
    _restore_budgets()


def _restore_policy(table: str, predicate: str) -> None:
    """Restore the previous workspace boundary on a recreated table."""
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY workspace_isolation ON {table} "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def _restore_tools() -> None:
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM execution_operations
                     WHERE tool_key IS NOT NULL AND integration_id IS NULL) THEN
            RAISE EXCEPTION 'Previous tool schema cannot represent internal tool calls';
          END IF;
          IF EXISTS (SELECT 1 FROM execution_operations
                     WHERE length(operation_type) > 80
                       AND operation_key <> 'tool-invocation:' || id::text) THEN
            RAISE EXCEPTION 'Previous operation schema cannot represent long names';
          END IF;
        END $$
        """
    )
    op.create_table(
        "tool_invocations",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "execution_id",
            UUID(),
            sa.ForeignKey(
                "executions.id", name="fk_tool_invocations_execution_id_executions"
            ),
            nullable=False,
        ),
        sa.Column(
            "integration_id",
            UUID(),
            sa.ForeignKey(
                "integrations.id",
                name="fk_tool_invocations_integration_id_integrations",
            ),
            nullable=False,
        ),
        sa.Column("tool_key", sa.String(80), nullable=False),
        sa.Column("operation", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.CHAR(64), nullable=False),
        sa.Column("response_hash", sa.CHAR(64)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.execute(
        """
        INSERT INTO tool_invocations
          (id, execution_id, integration_id, tool_key, operation, request_hash,
           response_hash, status, started_at, completed_at)
        SELECT id, execution_id, integration_id, tool_key, operation_type,
          request_hash, response_hash, COALESCE(tool_status, status),
          COALESCE(started_at, created_at), completed_at
        FROM execution_operations
        WHERE tool_key IS NOT NULL AND integration_id IS NOT NULL
        """
    )
    op.create_index(
        "ix_tool_invocations_execution_status",
        "tool_invocations",
        ["execution_id", "status"],
    )
    _restore_policy(
        "tool_invocations",
        "EXISTS (SELECT 1 FROM executions e JOIN systems s "
        "ON s.id = e.system_id WHERE e.id = tool_invocations.execution_id "
        "AND s.workspace_id = aiae_current_workspace_id())",
    )
    op.execute(
        "DELETE FROM execution_operations "
        "WHERE operation_key = 'tool-invocation:' || id::text"
    )
    op.drop_constraint(
        "ck_execution_operations_tool_time", "execution_operations", type_="check"
    )
    op.alter_column(
        "execution_operations",
        "operation_type",
        existing_type=sa.String(100),
        type_=sa.String(80),
    )
    for name, _ in reversed(TOOL_COLUMNS):
        op.drop_column("execution_operations", name)


def _restore_workspaces() -> None:
    op.create_table(
        "code_run_workspaces",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("run_id", UUID(), sa.ForeignKey("code_runs.id"), nullable=False),
        sa.Column("integration_id", UUID(), sa.ForeignKey("integrations.id")),
        sa.Column("repository_ref", sa.Text(), nullable=False),
        sa.Column("worktree_path", sa.Text(), nullable=False),
        sa.Column("branch_name", sa.String(240)),
        sa.Column("base_sha", sa.String(40), nullable=False),
        sa.Column("candidate_sha", sa.String(40)),
        sa.Column("cleanup_state", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cleaned_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("run_id", name="uq_code_run_workspaces_run_id"),
        sa.CheckConstraint(
            WORKTREE_CHECKS["cleanup_state"],
            name="ck_code_run_workspaces_cleanup_state",
        ),
        sa.CheckConstraint(
            WORKTREE_CHECKS["cleaned_at"], name="ck_code_run_workspaces_cleaned_at"
        ),
    )
    op.execute(
        """
        INSERT INTO code_run_workspaces
          (id, run_id, integration_id, repository_ref, worktree_path, branch_name,
           base_sha, candidate_sha, cleanup_state, created_at, cleaned_at)
        SELECT worktree_id, id, repository_integration_id, repo_path, worktree_path,
          branch_name, base_sha, candidate_sha, cleanup_state,
          worktree_created_at, cleaned_at
        FROM code_runs WHERE worktree_id IS NOT NULL
        """
    )
    op.create_index(
        "ix_code_run_workspaces_cleanup_state", "code_run_workspaces", ["cleanup_state"]
    )
    _restore_policy(
        "code_run_workspaces",
        "EXISTS (SELECT 1 FROM code_runs r JOIN systems s "
        "ON s.id = r.system_id WHERE r.id = code_run_workspaces.run_id "
        "AND s.workspace_id = aiae_current_workspace_id())",
    )
    for suffix in WORKTREE_CHECKS:
        op.drop_constraint(f"ck_code_runs_{suffix}", "code_runs", type_="check")
    op.drop_constraint("uq_code_runs_worktree_id", "code_runs", type_="unique")
    op.drop_index("ix_code_runs_cleanup_state", table_name="code_runs")
    for name, _ in reversed(WORKTREE_COLUMNS):
        op.drop_column("code_runs", name)


def _restore_budgets() -> None:
    op.create_table(
        "execution_budgets",
        sa.Column(
            "execution_id", UUID(), sa.ForeignKey("executions.id"), primary_key=True
        ),
        *(
            sa.Column(name, data_type, nullable=False)
            for name, data_type in BUDGET_COLUMNS[:7]
        ),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *(
            sa.CheckConstraint(
                expression.replace("budget_input_tokens", "input_tokens").replace(
                    "budget_output_tokens", "output_tokens"
                ),
                name=f"ck_execution_budgets_{suffix}",
            )
            for suffix, expression in BUDGET_CHECKS.items()
            if suffix != "complete"
        ),
    )
    op.execute(
        """
        INSERT INTO execution_budgets
          (execution_id, max_attempts, timeout_seconds, token_limit, spend_limit,
           currency, reserved_amount, actual_amount, input_tokens, output_tokens,
           updated_at)
        SELECT id, max_attempts, timeout_seconds, token_limit, spend_limit,
          currency, reserved_amount, actual_amount, budget_input_tokens,
          budget_output_tokens, budget_updated_at
        FROM executions WHERE budget_updated_at IS NOT NULL
        """
    )
    _restore_policy(
        "execution_budgets",
        "EXISTS (SELECT 1 FROM executions e JOIN systems s "
        "ON s.id = e.system_id WHERE e.id = execution_budgets.execution_id "
        "AND s.workspace_id = aiae_current_workspace_id())",
    )
    for suffix in BUDGET_CHECKS:
        op.drop_constraint(
            f"ck_executions_budget_{suffix}", "executions", type_="check"
        )
    for name, _ in reversed(BUDGET_COLUMNS):
        op.drop_column("executions", name)
