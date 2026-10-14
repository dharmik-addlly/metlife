import unittest
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from core.v1.services.foundation_seed_service import FoundationSeedService
from model.database.v1 import AccessAssignment, AuditEvent, User, Workspace
from utils.v1.errors import ConflictError


class FoundationSeedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        self.connection = await self.engine.connect()
        self.transaction = await self.connection.begin()
        self.session = AsyncSession(
            bind=self.connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        suffix = uuid4().hex
        self.config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"test-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.transaction.rollback()
        await self.connection.close()
        await self.engine.dispose()

    async def test_first_seed_creates_complete_foundation(self) -> None:
        result = await FoundationSeedService.seed(self.session, self.config)

        self.assertTrue(result.created)
        self.assertIsNotNone(result.workspace_id)
        self.assertIsNotNone(result.user_id)
        self.assertIsNotNone(result.assignment_id)

        workspace = await self.session.get(Workspace, result.workspace_id)
        user = await self.session.get(User, result.user_id)
        assignment = await self.session.get(
            AccessAssignment,
            result.assignment_id,
        )
        audit_count = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.workspace_id == result.workspace_id,
                AuditEvent.event_type == "workspace.seeded",
            )
        )

        self.assertEqual(workspace.workspace_key, self.config.AIAE_WORKSPACE_KEY)
        self.assertEqual(user.object_id, self.config.DEV_IDENTITY_OBJECT_ID)
        self.assertEqual(assignment.role_key, "workspace_admin")
        self.assertTrue(assignment.is_primary)
        self.assertEqual(assignment.status, "active")
        self.assertEqual(audit_count, 1)

    async def test_repeated_seed_is_idempotent(self) -> None:
        first = await FoundationSeedService.seed(self.session, self.config)
        second = await FoundationSeedService.seed(self.session, self.config)

        self.assertFalse(second.created)
        self.assertEqual(second.workspace_id, first.workspace_id)
        self.assertEqual(second.user_id, first.user_id)
        self.assertEqual(second.assignment_id, first.assignment_id)
        audit_count = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.workspace_id == first.workspace_id,
                AuditEvent.event_type == "workspace.seeded",
            )
        )
        self.assertEqual(audit_count, 1)

    async def test_conflicting_identity_does_not_change_existing_user(self) -> None:
        original = await FoundationSeedService.seed(self.session, self.config)
        conflicting = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=self.config.AIAE_WORKSPACE_KEY,
            DEV_IDENTITY_TENANT_ID=self.config.DEV_IDENTITY_TENANT_ID,
            DEV_IDENTITY_OBJECT_ID=self.config.DEV_IDENTITY_OBJECT_ID,
            DEV_IDENTITY_EMAIL=f"different-{uuid4().hex}@dev.metlife.com",
        )

        with self.assertRaises(ConflictError):
            await FoundationSeedService.seed(self.session, conflicting)

        user = await self.session.get(User, original.user_id)
        self.assertEqual(user.email, self.config.DEV_IDENTITY_EMAIL)


if __name__ == "__main__":
    unittest.main()
