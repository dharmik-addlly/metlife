import ast
import contextlib
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from sqlalchemy.engine import URL, make_url

from model.database.v1 import AIAE_TABLE_NAMES, LANGGRAPH_TABLE_NAMES

BACKEND_ROOT = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "20261130_01"


class AlembicSchemaTests(unittest.TestCase):
    def test_migration_revision_ids_are_unique(self) -> None:
        revisions = {}
        for path in (BACKEND_ROOT / "alembic/versions").glob("*.py"):
            for node in ast.parse(path.read_text()).body:
                if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "revision"
                    for target in node.targets
                ):
                    revision = ast.literal_eval(node.value)
                    self.assertNotIn(
                        revision, revisions, f"Duplicate revision in {path.name}"
                    )
                    revisions[revision] = path.name
        self.assertTrue(revisions)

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

    def test_offline_upgrade_creates_only_application_tables(self) -> None:
        sql = self.run_alembic("upgrade", "head", "--sql")
        tables = set(re.findall(r"CREATE TABLE (?:public\.)?([a-z_]+)", sql))
        self.assertEqual(tables, set(AIAE_TABLE_NAMES) | {"alembic_version"})
        self.assertTrue(tables.isdisjoint(LANGGRAPH_TABLE_NAMES))
        self.assertIn(f"VALUES ('{BASELINE_REVISION}')", sql)

    def test_offline_upgrade_includes_identity_and_lineage_constraints(self) -> None:
        sql = self.run_alembic("upgrade", "head", "--sql")
        for fragment in (
            "CREATE EXTENSION IF NOT EXISTS citext",
            "public.citext",
            "uuid",
            "text[]",
            "uq_users_tenant_object",
            "uq_users_tenant_email",
            "ck_access_assignments_exactly_one_scope",
            "uq_systems_workspace_key",
            "CREATE UNIQUE INDEX uq_systems_workspace_live_key "
            "ON systems (workspace_id, system_key) WHERE status <> 'deleted'",
            "ALTER TABLE systems DROP CONSTRAINT uq_systems_workspace_key",
            "uq_system_versions_system_version",
            "uq_messages_conversation_sequence",
            "uq_work_items_version_type_key_revision",
            "uq_artifact_objects_storage_version",
            "fk_systems_working_version_id_system_versions",
        ):
            self.assertIn(fragment, sql)

    def test_offline_downgrade_drops_only_application_objects(self) -> None:
        sql = self.run_alembic("downgrade", "head:base", "--sql")
        tables = {
            table.strip().removeprefix("public.")
            for statement in re.findall(r"DROP TABLE ([^;]+);", sql)
            for table in statement.split(",")
        }
        self.assertEqual(tables, set(AIAE_TABLE_NAMES))
        self.assertNotIn("CASCADE", sql)
        self.assertNotIn("DROP EXTENSION", sql)
