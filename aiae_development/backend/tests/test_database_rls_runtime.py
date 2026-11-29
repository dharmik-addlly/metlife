"""Fail production startup when the database role can bypass workspace RLS."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tests.database_fakes import (
    FakeEngineFactory,
    FakeSessionFactoryBuilder,
    make_config,
)
from utils.v1.connections import DatabaseManager
from utils.v1.connections.schema import verify_rls_runtime


class DatabaseRlsRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_superuser_bypass_and_unforced_owner(self):
        connection = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock())
        for superuser, bypass, owner_count in (
            (True, False, 0),
            (False, True, 0),
            (False, False, 1),
        ):
            role = SimpleNamespace(rolsuper=superuser, rolbypassrls=bypass)
            connection.execute.return_value = SimpleNamespace(
                one_or_none=lambda role=role: role
            )
            connection.scalar.return_value = owner_count
            with self.assertRaisesRegex(RuntimeError, "row-level security"):
                await verify_rls_runtime(connection)

        connection.scalar.return_value = 0
        connection.execute.return_value = SimpleNamespace(
            one_or_none=lambda: SimpleNamespace(rolsuper=False, rolbypassrls=False),
            one=lambda: SimpleNamespace(total=1, configured=1),
        )
        await verify_rls_runtime(connection)

        connection.execute.return_value = SimpleNamespace(
            one_or_none=lambda: SimpleNamespace(rolsuper=False, rolbypassrls=False),
            one=lambda: SimpleNamespace(total=2, configured=1),
        )
        with self.assertRaisesRegex(RuntimeError, "configured active workspace"):
            await verify_rls_runtime(connection)

    async def test_production_connection_checks_rls_role(self):
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()
        with (
            patch(
                "utils.v1.connections.manager.foundation_config",
                SimpleNamespace(APP_ENVIRONMENT="production"),
            ),
            patch(
                "utils.v1.connections.manager.verify_rls_runtime",
                new_callable=AsyncMock,
            ) as check,
            patch(
                "utils.v1.connections.manager.verify_schema_compatibility",
                new_callable=AsyncMock,
            ),
        ):
            await manager.check_connection()
            check.assert_awaited_once()
