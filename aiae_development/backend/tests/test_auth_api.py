import unittest

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from core.v1.services.foundation_seed_service import FoundationSeedService
from model.database.v1 import AccessAssignment, System, User
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    RoleKey,
    SystemStatus,
    UserStatus,
)
from utils.v1.errors import AuthenticationError


class AuthServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        self.seed = await FoundationSeedService.seed(
            self.session,
            self.foundation_config,
        )

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_active_identity_is_resolved_with_one_query(self) -> None:
        from core.v1.services.auth.auth_service import AuthService

        self.reset_statement_count()
        principal = await AuthService(self.foundation_config).resolve_current_principal(
            self.session
        )

        self.assertEqual(self.executed_statements, 1)
        self.assertEqual(principal.user_id, self.seed.user_id)
        self.assertEqual(principal.workspace_id, self.seed.workspace_id)
        self.assertEqual(principal.workspace_role, RoleKey.WORKSPACE_ADMIN)
        self.assertTrue(principal.is_workspace_admin)

    async def test_inactive_identity_is_rejected(self) -> None:
        from core.v1.services.auth.auth_service import AuthService

        user = await self.session.get(User, self.seed.user_id)
        user.status = UserStatus.SUSPENDED
        await self.session.flush()

        with self.assertRaises(AuthenticationError):
            await AuthService(self.foundation_config).resolve_current_principal(
                self.session
            )

    async def test_revoked_workspace_assignment_is_rejected(self) -> None:
        from core.v1.services.auth.auth_service import AuthService

        assignment = await self.session.get(
            AccessAssignment,
            self.seed.assignment_id,
        )
        assignment.status = AssignmentStatus.REVOKED
        await self.session.flush()

        with self.assertRaises(AuthenticationError):
            await AuthService(self.foundation_config).resolve_current_principal(
                self.session
            )

    async def test_missing_seed_is_rejected(self) -> None:
        from config.v1.foundation_config import FoundationConfig
        from core.v1.services.auth.auth_service import AuthService

        missing_config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"missing-{self.foundation_config.AIAE_WORKSPACE_KEY}",
            DEV_IDENTITY_TENANT_ID="missing-tenant",
            DEV_IDENTITY_OBJECT_ID="missing-object",
            DEV_IDENTITY_EMAIL="missing@dev.metlife.com",
        )

        with self.assertRaises(AuthenticationError):
            await AuthService(missing_config).resolve_current_principal(self.session)

    async def test_ambiguous_active_workspace_assignments_are_rejected(self) -> None:
        from core.v1.services.auth.auth_service import AuthService

        self.session.add(
            AccessAssignment(
                user_id=self.seed.user_id,
                workspace_id=self.seed.workspace_id,
                system_id=None,
                role_key=RoleKey.REVIEWER,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.seed.user_id,
            )
        )
        await self.session.flush()

        with self.assertRaises(AuthenticationError):
            await AuthService(self.foundation_config).resolve_current_principal(
                self.session
            )


class AuthRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        self.seed = await FoundationSeedService.seed(
            self.session,
            self.foundation_config,
        )
        self.session.add_all(
            [
                System(
                    workspace_id=self.seed.workspace_id,
                    created_by_id=self.seed.user_id,
                    system_key="system-one",
                    market_code="IN",
                    status=SystemStatus.ACTIVE,
                    current_stage=LifecycleStage.INTAKE,
                    lifecycle_template_key="standard",
                ),
                System(
                    workspace_id=self.seed.workspace_id,
                    created_by_id=self.seed.user_id,
                    system_key="system-two",
                    market_code="IN",
                    status=SystemStatus.PAUSED,
                    current_stage=LifecycleStage.TEST,
                    lifecycle_template_key="standard",
                ),
            ]
        )
        await self.session.flush()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_current_user_route_returns_standard_contract(self) -> None:
        from core.v1.api.auth.auth_api import router
        from core.v1.services.auth.auth_service import (
            AuthService,
            get_current_principal,
        )

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/auth")
        app.dependency_overrides[get_db] = self.database_override

        async def principal_override():
            return await AuthService(self.foundation_config).resolve_current_principal(
                self.session
            )

        app.dependency_overrides[get_current_principal] = principal_override

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/auth/me")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body),
            {"success", "message", "data", "status_code"},
        )
        self.assertTrue(body["success"])
        self.assertEqual(body["status_code"], 200)
        self.assertEqual(body["data"]["accessible_system_count"], 2)
        self.assertEqual(
            body["data"]["principal"]["workspace_role"],
            "workspace_admin",
        )


if __name__ == "__main__":
    unittest.main()
