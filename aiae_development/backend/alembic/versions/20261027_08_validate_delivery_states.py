"""Validate code evidence, candidate reviews, tests, and monitoring records.

Revision ID: 20261027_08
Revises: 20261027_07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_08"
down_revision: str | Sequence[str] | None = "20261027_07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHECKS = {
    "code_runs": (
        ("ck_code_runs_event_sequence", "event_sequence >= 0"),
        ("ck_code_runs_base_sha", "length(base_sha) IN (40, 64)"),
        ("ck_code_runs_plan_hash", "length(plan_hash) = 64"),
        (
            "ck_code_runs_context_fingerprint",
            "context_fingerprint IS NULL OR length(context_fingerprint) = 64",
        ),
        (
            "ck_code_runs_state",
            "state IN ('created','context_ready','planning','awaiting_plan_approval',"
            "'workspace_ready','coding','edits_ready','integrating','local_build',"
            "'repair_ready','repairing','review_ready','reviewing',"
            "'awaiting_review_approval','awaiting_pr_ci','ready_for_pr_ci',"
            "'ready_for_sit','blocked','paused','stuck','failed','cancelled','completed')",
        ),
    ),
    "code_run_events": (
        ("ck_code_run_events_sequence", "sequence >= 1"),
        (
            "ck_code_run_events_not_self_caused",
            "causation_event_id IS NULL OR causation_event_id <> id",
        ),
    ),
    "code_run_workspaces": (
        (
            "ck_code_run_workspaces_cleanup_state",
            "cleanup_state IN ('retained','cleanup_pending','cleaned','cleanup_failed')",  # noqa: E501
        ),
        (
            "ck_code_run_workspaces_cleaned_at",
            "cleanup_state <> 'cleaned' OR cleaned_at IS NOT NULL",
        ),
    ),
    "code_file_changes": (
        ("ck_code_file_changes_change_no", "change_no >= 1"),
        (
            "ck_code_file_changes_hashes",
            "length(expected_hash) = 64 AND length(before_hash) = 64 "
            "AND length(after_hash) = 64",
        ),
        ("ck_code_file_changes_path", "length(path) > 0"),
    ),
    "code_check_results": (
        ("ck_code_check_results_sequence", "sequence >= 1"),
        (
            "ck_code_check_results_status",
            "status IN ('running','passed','failed','timeout','not_run','cancelled')",
        ),
        (
            "ck_code_check_results_time",
            "completed_at IS NULL OR completed_at >= started_at",
        ),
    ),
    "code_review_packages": (
        (
            "ck_code_review_packages_candidate_sha",
            "candidate_sha IS NULL OR length(candidate_sha) IN (40, 64)",
        ),
        (
            "ck_code_review_packages_status",
            "status IN ('ready','approved','changes_requested','rejected','superseded')",  # noqa: E501
        ),
    ),
    "test_runs": (
        (
            "ck_test_runs_status",
            "status IN ('queued','running','passed','failed','blocked','accepted')",
        ),
        ("ck_test_runs_time", "completed_at IS NULL OR completed_at >= started_at"),
    ),
    "test_results": (
        (
            "ck_test_results_status",
            "status IN ('passed','failed','blocked','not_run')",
        ),
    ),
    "releases": (
        (
            "ck_releases_status",
            "status IN ('authorized','deploying','live','rolled_back','failed')",
        ),
        ("ck_releases_live_time", "status <> 'live' OR released_at IS NOT NULL"),
    ),
    "monitoring_observations": (
        ("ck_monitoring_observations_window", "window_end >= window_start"),
        (
            "ck_monitoring_observations_value",
            "numeric_value IS NOT NULL OR text_value IS NOT NULL",
        ),
        (
            "ck_monitoring_observations_freshness",
            "freshness_status IN ('fresh','stale','incomplete','unavailable')",
        ),
    ),
    "recommendations": (
        (
            "ck_recommendations_type",
            "recommendation_type IN ('technical','business')",
        ),
        (
            "ck_recommendations_status",
            "status IN ('draft','pending_review','approved','changes_requested',"
            "'rejected','implemented')",
        ),
    ),
}


def upgrade() -> None:
    for table, checks in CHECKS.items():
        for name, expression in checks:
            op.create_check_constraint(name, table, expression)
    op.create_index(
        "ix_code_runs_system_state_updated",
        "code_runs",
        ["system_id", "state", "updated_at"],
    )
    op.create_unique_constraint(
        "uq_code_review_packages_run_diff",
        "code_review_packages",
        ["run_id", "diff_sha256"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_code_review_packages_run_diff", "code_review_packages", type_="unique"
    )
    op.drop_index("ix_code_runs_system_state_updated", table_name="code_runs")
    for table, checks in reversed(tuple(CHECKS.items())):
        for name, _expression in reversed(checks):
            op.drop_constraint(name, table, type_="check")
