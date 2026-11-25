import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from sqlalchemy import Column, Constraint
from sqlalchemy.engine import URL, make_url

from model.database.v1 import (
    AGENT_RUN_TABLE_NAMES,
    AIAE_TABLE_NAMES,
    CODE_CHANGE_TABLE_NAMES,
    DELIVERY_CONTROL_TABLE_NAMES,
    GITHUB_TABLE_NAMES,
    LANGGRAPH_TABLE_NAMES,
    Base,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
INITIAL_REVISION = "20261014_01"
CONTEXT_REVISION = "20261015_01"
CONVERSATION_CREATED_AT_REVISION = "20261015_02"
EXECUTION_SOURCE_SELECTION_REVISION = "20261015_03"
HEAD_REVISION = "20261118_21"
CONSOLIDATED_TABLES = {"tool_invocations", "code_run_workspaces", "execution_budgets"}


class AlembicSchemaTests(unittest.TestCase):
    def run_alembic(self, *arguments: str) -> str:
        environment = os.environ.copy()
        environment.setdefault("POSTGRES_PASSWORD", "offline-test-password")
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", *arguments],
            cwd=BACKEND_ROOT,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_sync_url_conversion_preserves_all_connection_values(self) -> None:
        from config.v1.migration_config import to_sync_database_url

        password = "p@ss:/?#[] with spaces"
        source = URL.create(
            "postgresql+asyncpg",
            username="aiae-user",
            password=password,
            host="db.internal",
            port=5544,
            database="aiae-test",
            query={"sslmode": "require"},
        )
        captured_output = io.StringIO()

        with contextlib.redirect_stdout(captured_output):
            converted = to_sync_database_url(source)

        parsed = make_url(converted)
        self.assertEqual(parsed.drivername, "postgresql+psycopg")
        self.assertEqual(parsed.username, "aiae-user")
        self.assertEqual(parsed.password, password)
        self.assertEqual(parsed.host, "db.internal")
        self.assertEqual(parsed.port, 5544)
        self.assertEqual(parsed.database, "aiae-test")
        self.assertEqual(parsed.query, {"sslmode": "require"})
        self.assertEqual(captured_output.getvalue(), "")

    def test_offline_upgrade_creates_only_aiae_tables(self) -> None:
        sql = self.run_alembic("upgrade", "head", "--sql")
        created_tables = set(re.findall(r"CREATE TABLE ([a-z_]+)", sql))
        dropped_tables = set(re.findall(r"DROP TABLE ([a-z_]+)", sql))
        application_tables = created_tables - dropped_tables - {"alembic_version"}

        self.assertIn("alembic_version", created_tables)
        self.assertEqual(application_tables, set(AIAE_TABLE_NAMES))
        for table_name in LANGGRAPH_TABLE_NAMES:
            self.assertNotIn(f"CREATE TABLE {table_name}", sql)
        self.assertNotIn("CREATE TABLE blob_storage", sql)

    def test_offline_upgrade_contains_required_types_and_constraints(self) -> None:
        sql = self.run_alembic("upgrade", "head", "--sql")

        self.assertIn("CREATE EXTENSION IF NOT EXISTS citext", sql)
        self.assertRegex(sql, r"\bUUID\b")
        self.assertRegex(sql, r"\bCITEXT\b")
        self.assertRegex(sql, r"TEXT\[\]")
        for constraint_name in (
            "uq_users_tenant_object",
            "uq_users_tenant_email",
            "ck_access_assignments_exactly_one_scope",
            "uq_systems_workspace_key",
            "uq_system_versions_system_version",
            "uq_messages_conversation_sequence",
            "uq_work_items_version_type_key_revision",
            "uq_artifact_objects_storage_version",
            "fk_systems_working_version_id_system_versions",
            "fk_systems_live_version_id_system_versions",
        ):
            self.assertIn(constraint_name, sql)

    def test_offline_downgrade_drops_all_application_tables(self) -> None:
        sql = self.run_alembic("downgrade", f"{HEAD_REVISION}:base", "--sql")
        dropped_tables = re.findall(r"DROP TABLE ([a-z_]+)", sql)

        recreated_tables = set(re.findall(r"CREATE TABLE ([a-z_]+)", sql))
        self.assertEqual(set(dropped_tables) - recreated_tables, set(AIAE_TABLE_NAMES))
        self.assertEqual(recreated_tables, CONSOLIDATED_TABLES)
        self.assertLess(
            sql.index("DROP TABLE audit_events"),
            sql.index("DROP TABLE workspaces"),
        )
        self.assertNotIn("DROP EXTENSION", sql)

    def test_initial_migration_matches_model_metadata(self) -> None:
        migration_path = (
            BACKEND_ROOT
            / "alembic"
            / "versions"
            / "20261014_01_create_aiae_application_schema.py"
        )
        spec = importlib.util.spec_from_file_location(
            "aiae_initial_migration", migration_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        class OperationRecorder:
            def __init__(self) -> None:
                self.tables: dict[str, set[str]] = {}
                self.constraints: set[str] = set()
                self.indexes: set[str] = set()

            def execute(self, _statement: str) -> None:
                return None

            def create_table(self, name: str, *items) -> None:
                self.tables[name] = {
                    item.name for item in items if isinstance(item, Column)
                }
                self.constraints.update(
                    item.name
                    for item in items
                    if isinstance(item, Constraint) and item.name is not None
                )

            def create_index(self, name: str, *_args, **_kwargs) -> None:
                self.indexes.add(name)

            def create_foreign_key(self, name: str, *_args, **_kwargs) -> None:
                self.constraints.add(name)

        recorder = OperationRecorder()
        migration.op = recorder
        migration.upgrade()

        context_message_columns = {
            "reply_to_message_id",
            "generated_by_execution_id",
            "question_batch_id",
            "question_topic",
            "question_reason",
            "question_answer_mode",
            "question_source_references_text",
            "suggested_answers_text",
            "is_required",
        }
        context_execution_columns = {
            "provider_key",
            "model_name",
            "prompt_version",
            "input_token_count",
            "output_token_count",
            "latency_ms",
            "error_code",
        }
        model_tables = {
            table.name: set(table.columns.keys())
            for table in Base.metadata.tables.values()
        }
        for name in (
            *GITHUB_TABLE_NAMES,
            *CODE_CHANGE_TABLE_NAMES,
            *DELIVERY_CONTROL_TABLE_NAMES,
            *AGENT_RUN_TABLE_NAMES,
        ):
            model_tables.pop(name)
        model_tables["messages"] -= context_message_columns
        model_tables["executions"] -= context_execution_columns
        model_tables["executions"].remove("source_selection_text")
        model_tables["conversations"].remove("created_at")
        model_tables["source_categories"].add("extraction_strategy")
        model_tables["tool_invocations"] = {
            "id",
            "execution_id",
            "integration_id",
            "tool_key",
            "operation",
            "request_hash",
            "response_hash",
            "status",
            "started_at",
            "completed_at",
        }
        for table_name, columns in {
            "approvals": {
                "authority_assignment_id",
                "subject_hash",
                "input_fingerprint",
                "scope_text",
                "conditions_text",
                "decision_revision",
                "valid_from",
                "valid_until",
                "invalidated_at",
                "superseded_by_id",
            },
            "artifact_objects": {
                "legal_hold",
                "deletion_approval_id",
                "deleted_at",
            },
            "executions": {
                "state_version",
                "retry_count",
                "last_verified_step",
                "last_verified_at",
                "max_attempts",
                "timeout_seconds",
                "token_limit",
                "spend_limit",
                "currency",
                "reserved_amount",
                "actual_amount",
                "budget_input_tokens",
                "budget_output_tokens",
                "budget_updated_at",
            },
            "users": {"password_hash", "password_version", "username"},
            "test_runs": {"candidate_id"},
            "test_results": {"system_version_id"},
            "releases": {"candidate_id"},
        }.items():
            model_tables[table_name] -= columns
        model_constraints = {
            constraint.name
            for table in Base.metadata.tables.values()
            for constraint in table.constraints
            if constraint.name is not None
        }
        model_constraints -= {
            constraint.name
            for name in (
                *GITHUB_TABLE_NAMES,
                *CODE_CHANGE_TABLE_NAMES,
                *AGENT_RUN_TABLE_NAMES,
            )
            for constraint in Base.metadata.tables[name].constraints
            if constraint.name is not None
        }
        recorder.constraints -= {
            "fk_tool_invocations_execution_id_executions",
            "fk_tool_invocations_integration_id_integrations",
        }
        model_constraints -= {
            "fk_messages_reply_to_message_id_messages",
            "fk_messages_generated_by_execution_id_executions",
        }
        model_indexes = {
            index.name
            for table in Base.metadata.tables.values()
            for index in table.indexes
        }
        model_indexes -= {
            index.name
            for name in (
                *GITHUB_TABLE_NAMES,
                *CODE_CHANGE_TABLE_NAMES,
                *AGENT_RUN_TABLE_NAMES,
            )
            for index in Base.metadata.tables[name].indexes
        }
        recorder.indexes.discard("ix_tool_invocations_execution_status")
        model_indexes -= {
            "ix_messages_reply_to_message_id",
            "ix_messages_generated_by_execution_id",
            "ix_messages_conversation_question_batch",
            "ix_conversations_version_created",
        }

        self.assertEqual(recorder.tables, model_tables)
        self.assertTrue(recorder.constraints.issubset(model_constraints))
        self.assertTrue(recorder.indexes.issubset(model_indexes))

    def test_context_migration_adds_nullable_columns_and_named_lookups(self) -> None:
        migration_path = (
            BACKEND_ROOT
            / "alembic"
            / "versions"
            / "20261015_01_add_context_conversation_fields.py"
        )
        spec = importlib.util.spec_from_file_location(
            "aiae_context_conversation_migration", migration_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        class OperationRecorder:
            def __init__(self) -> None:
                self.added_columns: list[tuple[str, str, bool]] = []
                self.created_foreign_keys: list[
                    tuple[str, str, str, tuple[str, ...], tuple[str, ...]]
                ] = []
                self.created_indexes: list[tuple[str, str, tuple[str, ...]]] = []
                self.dropped_indexes: list[str] = []
                self.dropped_constraints: list[str] = []
                self.dropped_columns: list[tuple[str, str]] = []

            def add_column(self, table: str, column: Column) -> None:
                self.added_columns.append((table, column.name, column.nullable))

            def create_foreign_key(
                self,
                name: str,
                source_table: str,
                referent_table: str,
                local_columns: list[str],
                remote_columns: list[str],
            ) -> None:
                self.created_foreign_keys.append(
                    (
                        name,
                        source_table,
                        referent_table,
                        tuple(local_columns),
                        tuple(remote_columns),
                    )
                )

            def create_index(
                self,
                name: str,
                table: str,
                columns: list[str],
                *,
                unique: bool,
            ) -> None:
                if unique:
                    raise AssertionError("Context lookup indexes are not unique")
                self.created_indexes.append((name, table, tuple(columns)))

            def drop_index(self, name: str, **_kwargs) -> None:
                self.dropped_indexes.append(name)

            def drop_constraint(
                self,
                name: str,
                _table_name: str,
                **_kwargs,
            ) -> None:
                self.dropped_constraints.append(name)

            def drop_column(self, table: str, column: str) -> None:
                self.dropped_columns.append((table, column))

        recorder = OperationRecorder()
        migration.op = recorder
        migration.upgrade()
        migration.downgrade()

        self.assertEqual(migration.revision, CONTEXT_REVISION)
        self.assertEqual(migration.down_revision, "20261014_02")
        self.assertEqual(
            set(recorder.added_columns),
            {
                ("messages", "reply_to_message_id", True),
                ("messages", "generated_by_execution_id", True),
                ("messages", "question_batch_id", True),
                ("messages", "question_topic", True),
                ("messages", "question_reason", True),
                ("messages", "question_answer_mode", True),
                ("messages", "question_source_references_text", True),
                ("messages", "suggested_answers_text", True),
                ("messages", "is_required", True),
                ("executions", "provider_key", True),
                ("executions", "model_name", True),
                ("executions", "prompt_version", True),
                ("executions", "input_token_count", True),
                ("executions", "output_token_count", True),
                ("executions", "latency_ms", True),
                ("executions", "error_code", True),
            },
        )
        self.assertEqual(
            set(recorder.created_foreign_keys),
            {
                (
                    "fk_messages_reply_to_message_id_messages",
                    "messages",
                    "messages",
                    ("reply_to_message_id",),
                    ("id",),
                ),
                (
                    "fk_messages_generated_by_execution_id_executions",
                    "messages",
                    "executions",
                    ("generated_by_execution_id",),
                    ("id",),
                ),
            },
        )
        self.assertEqual(
            set(recorder.created_indexes),
            {
                (
                    "ix_messages_reply_to_message_id",
                    "messages",
                    ("reply_to_message_id",),
                ),
                (
                    "ix_messages_generated_by_execution_id",
                    "messages",
                    ("generated_by_execution_id",),
                ),
                (
                    "ix_messages_conversation_question_batch",
                    "messages",
                    ("conversation_id", "question_batch_id"),
                ),
            },
        )
        self.assertEqual(
            set(recorder.dropped_indexes),
            {
                "ix_messages_reply_to_message_id",
                "ix_messages_generated_by_execution_id",
                "ix_messages_conversation_question_batch",
            },
        )
        self.assertEqual(
            set(recorder.dropped_constraints),
            {
                "fk_messages_reply_to_message_id_messages",
                "fk_messages_generated_by_execution_id_executions",
            },
        )
        self.assertEqual(
            set(recorder.dropped_columns),
            {(table, column) for table, column, _nullable in recorder.added_columns},
        )

    def test_conversation_created_at_migration_backfills_and_indexes(self) -> None:
        migration_path = (
            BACKEND_ROOT
            / "alembic"
            / "versions"
            / "20261015_02_add_conversation_created_at.py"
        )
        spec = importlib.util.spec_from_file_location(
            "aiae_conversation_created_at_migration", migration_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        class OperationRecorder:
            def __init__(self) -> None:
                self.added_columns: list[tuple[str, str, bool]] = []
                self.statements: list[str] = []
                self.altered_columns: list[tuple[str, str, bool]] = []
                self.created_indexes: list[tuple[str, str, tuple[str, ...]]] = []
                self.dropped_indexes: list[str] = []
                self.dropped_columns: list[tuple[str, str]] = []

            def add_column(self, table: str, column: Column) -> None:
                self.added_columns.append((table, column.name, column.nullable))

            def execute(self, statement) -> None:
                self.statements.append(str(statement))

            def alter_column(
                self,
                table: str,
                column: str,
                *,
                nullable: bool,
                **_kwargs,
            ) -> None:
                self.altered_columns.append((table, column, nullable))

            def create_index(
                self,
                name: str,
                table: str,
                columns: list[str],
                *,
                unique: bool,
            ) -> None:
                if unique:
                    raise AssertionError("Conversation ordering index is not unique")
                self.created_indexes.append((name, table, tuple(columns)))

            def drop_index(self, name: str, **_kwargs) -> None:
                self.dropped_indexes.append(name)

            def drop_column(self, table: str, column: str) -> None:
                self.dropped_columns.append((table, column))

        recorder = OperationRecorder()
        migration.op = recorder
        migration.upgrade()
        migration.downgrade()

        self.assertEqual(migration.revision, CONVERSATION_CREATED_AT_REVISION)
        self.assertEqual(migration.down_revision, CONTEXT_REVISION)
        self.assertEqual(
            recorder.added_columns,
            [("conversations", "created_at", True)],
        )
        self.assertEqual(len(recorder.statements), 1)
        backfill = recorder.statements[0]
        for required_sql in (
            "MIN(audit_event.occurred_at)",
            "audit_event.subject_type = 'conversation'",
            "audit_event.event_type = 'conversation.created'",
            "audit_event.subject_id = conversation.id",
            "audit_event.system_id = conversation.system_id",
            "audit_event.workspace_id = source_system.workspace_id",
            "CURRENT_TIMESTAMP",
        ):
            self.assertIn(required_sql, backfill)
        self.assertEqual(
            recorder.altered_columns,
            [("conversations", "created_at", False)],
        )
        self.assertEqual(
            recorder.created_indexes,
            [
                (
                    "ix_conversations_version_created",
                    "conversations",
                    ("system_version_id", "created_at", "id"),
                )
            ],
        )
        self.assertEqual(
            recorder.dropped_indexes,
            ["ix_conversations_version_created"],
        )
        self.assertEqual(
            recorder.dropped_columns,
            [("conversations", "created_at")],
        )

    def test_execution_source_selection_migration_is_nullable(self) -> None:
        migration_path = (
            BACKEND_ROOT
            / "alembic"
            / "versions"
            / "20261015_03_add_execution_source_selection.py"
        )
        spec = importlib.util.spec_from_file_location(
            "aiae_execution_source_selection_migration", migration_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        class OperationRecorder:
            def __init__(self) -> None:
                self.added_columns: list[tuple[str, str, bool]] = []
                self.dropped_columns: list[tuple[str, str]] = []

            def add_column(self, table: str, column: Column) -> None:
                self.added_columns.append((table, column.name, column.nullable))

            def drop_column(self, table: str, column: str) -> None:
                self.dropped_columns.append((table, column))

        recorder = OperationRecorder()
        migration.op = recorder
        migration.upgrade()
        migration.downgrade()

        self.assertEqual(migration.revision, EXECUTION_SOURCE_SELECTION_REVISION)
        self.assertEqual(migration.down_revision, CONVERSATION_CREATED_AT_REVISION)
        self.assertEqual(
            recorder.added_columns,
            [("executions", "source_selection_text", True)],
        )
        self.assertEqual(
            recorder.dropped_columns,
            [("executions", "source_selection_text")],
        )

    def test_access_assignment_migration_has_exact_partial_indexes(self) -> None:
        migration_path = (
            BACKEND_ROOT
            / "alembic"
            / "versions"
            / "20261014_02_unique_access_assignments.py"
        )
        spec = importlib.util.spec_from_file_location(
            "aiae_access_assignment_migration", migration_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        class OperationRecorder:
            def __init__(self) -> None:
                self.created: list[tuple[str, tuple[str, ...], str]] = []
                self.dropped: list[str] = []

            def create_index(
                self,
                name: str,
                _table: str,
                columns: list[str],
                *,
                unique: bool,
                postgresql_where,
            ) -> None:
                self.assert_unique(unique)
                self.created.append((name, tuple(columns), str(postgresql_where)))

            def drop_index(self, name: str, **_kwargs) -> None:
                self.dropped.append(name)

            @staticmethod
            def assert_unique(unique: bool) -> None:
                if not unique:
                    raise AssertionError("Expected a unique index")

        recorder = OperationRecorder()
        migration.op = recorder
        migration.upgrade()
        migration.downgrade()

        self.assertEqual(
            recorder.created,
            [
                (
                    "uq_access_assignments_user_workspace_role",
                    ("user_id", "workspace_id", "role_key"),
                    "workspace_id IS NOT NULL",
                ),
                (
                    "uq_access_assignments_user_system_role",
                    ("user_id", "system_id", "role_key"),
                    "system_id IS NOT NULL",
                ),
            ],
        )
        self.assertEqual(
            recorder.dropped,
            [
                "uq_access_assignments_user_system_role",
                "uq_access_assignments_user_workspace_role",
            ],
        )


if __name__ == "__main__":
    unittest.main()
