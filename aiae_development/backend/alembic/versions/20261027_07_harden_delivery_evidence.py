"""Bind test and review evidence to candidates and validate delivery states.

Revision ID: 20261027_07
Revises: 20261027_06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_07"
down_revision: str | Sequence[str] | None = "20261027_06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    _candidate_links()
    _budget_checks()


def _candidate_links() -> None:
    op.create_unique_constraint(
        "uq_test_runs_id_version", "test_runs", ["id", "system_version_id"]
    )
    op.add_column("test_runs", sa.Column("candidate_id", UUID))
    op.create_foreign_key(
        "fk_test_runs_candidate",
        "test_runs",
        "delivery_candidates",
        ["candidate_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_test_runs_candidate_version",
        "test_runs",
        "delivery_candidates",
        ["candidate_id", "system_version_id"],
        ["id", "system_version_id"],
    )
    op.create_index(
        "ix_test_runs_candidate_status", "test_runs", ["candidate_id", "status"]
    )
    op.add_column("test_results", sa.Column("system_version_id", UUID))
    op.execute(
        "UPDATE test_results r SET system_version_id = t.system_version_id "
        "FROM test_runs t WHERE t.id = r.test_run_id"
    )
    op.alter_column("test_results", "system_version_id", nullable=False)
    op.create_foreign_key(
        "fk_test_results_system_version",
        "test_results",
        "system_versions",
        ["system_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_test_results_run_version",
        "test_results",
        "test_runs",
        ["test_run_id", "system_version_id"],
        ["id", "system_version_id"],
    )
    op.create_foreign_key(
        "fk_test_results_scenario_version",
        "test_results",
        "work_items",
        ["scenario_work_item_id", "system_version_id"],
        ["id", "system_version_id"],
    )
    op.add_column("releases", sa.Column("candidate_id", UUID))
    op.create_foreign_key(
        "fk_releases_candidate",
        "releases",
        "delivery_candidates",
        ["candidate_id"],
        ["id"],
    )
    op.create_index("ix_releases_candidate_id", "releases", ["candidate_id"])
    op.add_column("code_review_packages", sa.Column("candidate_id", UUID))
    op.create_foreign_key(
        "fk_code_review_packages_candidate",
        "code_review_packages",
        "delivery_candidates",
        ["candidate_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_code_review_packages_candidate_run",
        "code_review_packages",
        "delivery_candidates",
        ["candidate_id", "run_id"],
        ["id", "code_run_id"],
    )
    op.create_index(
        "ix_code_review_packages_candidate_id", "code_review_packages", ["candidate_id"]
    )
    op.alter_column(
        "code_review_packages",
        "candidate_sha",
        type_=sa.String(64),
        existing_nullable=True,
    )


def _budget_checks() -> None:
    for name, expression in (
        ("ck_execution_budgets_attempts", "max_attempts >= 0"),
        ("ck_execution_budgets_timeout", "timeout_seconds > 0"),
        ("ck_execution_budgets_token_limit", "token_limit >= 0"),
        (
            "ck_execution_budgets_amounts",
            "spend_limit >= 0 AND reserved_amount >= 0 AND actual_amount >= 0",
        ),
        (
            "ck_execution_budgets_cap",
            "reserved_amount <= spend_limit AND actual_amount <= spend_limit",
        ),
        ("ck_execution_budgets_tokens", "input_tokens >= 0 AND output_tokens >= 0"),
    ):
        op.create_check_constraint(name, "execution_budgets", expression)


def downgrade() -> None:
    for name in (
        "ck_execution_budgets_tokens",
        "ck_execution_budgets_cap",
        "ck_execution_budgets_amounts",
        "ck_execution_budgets_token_limit",
        "ck_execution_budgets_timeout",
        "ck_execution_budgets_attempts",
    ):
        op.drop_constraint(name, "execution_budgets", type_="check")
    op.alter_column(
        "code_review_packages",
        "candidate_sha",
        type_=sa.String(40),
        existing_nullable=True,
    )
    op.drop_index(
        "ix_code_review_packages_candidate_id", table_name="code_review_packages"
    )
    op.drop_constraint(
        "fk_code_review_packages_candidate_run",
        "code_review_packages",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_code_review_packages_candidate", "code_review_packages", type_="foreignkey"
    )
    op.drop_column("code_review_packages", "candidate_id")
    op.drop_index("ix_releases_candidate_id", table_name="releases")
    op.drop_constraint("fk_releases_candidate", "releases", type_="foreignkey")
    op.drop_column("releases", "candidate_id")
    op.drop_constraint(
        "fk_test_results_scenario_version", "test_results", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_test_results_run_version", "test_results", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_test_results_system_version", "test_results", type_="foreignkey"
    )
    op.drop_column("test_results", "system_version_id")
    op.drop_index("ix_test_runs_candidate_status", table_name="test_runs")
    op.drop_constraint(
        "fk_test_runs_candidate_version", "test_runs", type_="foreignkey"
    )
    op.drop_constraint("fk_test_runs_candidate", "test_runs", type_="foreignkey")
    op.drop_column("test_runs", "candidate_id")
    op.drop_constraint("uq_test_runs_id_version", "test_runs", type_="unique")
