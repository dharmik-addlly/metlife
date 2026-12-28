import unittest
from uuid import uuid4

from fastapi import FastAPI

from core.v1.services.foundation import FoundationSeedService
from model.api.v1.system import (
    SystemCreateRequest,
    SystemMemberCreateRequest,
    SystemOwnerInput,
    SystemVersionCreateRequest,
)
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import AccessAssignment, SystemVersion
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    AssignmentStatus,
    RoleKey,
    SystemVersionStatus,
)
from utils.v1.errors import AuthorizationError, BadRequestError, NotFoundError


class SystemMembershipAndVersionTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService
        from core.v1.services.system import SystemService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
            ),
            uuid4(),
        )

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_system_member_list_uses_one_query(self) -> None:
        from core.v1.services.workspace import AccessService

        self.reset_statement_count()
        members = await AccessService.list_system_members(
            self.session,
            self.principal,
            self.system.id,
        )

        self.assertEqual(self.executed_statements, 1)
        self.assertEqual(len(members), 1)
        self.assertEqual(members[0].role_key, RoleKey.TECHNICAL_OWNER)

    async def test_system_member_requires_active_workspace_access(self) -> None:
        from core.v1.services.workspace import AccessService

        with self.assertRaises(BadRequestError):
            await AccessService.add_system_member(
                self.session,
                self.principal,
                self.system.id,
                SystemMemberCreateRequest(
                    user_id=uuid4(),
                    role_key=RoleKey.REVIEWER,
                ),
                uuid4(),
            )

    async def test_primary_owner_can_add_and_reactivate_member(self) -> None:
        from core.v1.services.system import SystemService
        from core.v1.services.workspace import AccessService

        owner = await self._add_workspace_member(RoleKey.BUSINESS_OWNER)
        target = await self._add_workspace_member(RoleKey.REVIEWER)
        owned_system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"owned-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=owner.user_id,
                        role_key=RoleKey.BUSINESS_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )
        owner_principal = self.principal.model_copy(
            update={
                "user_id": owner.user_id,
                "email": owner.email,
                "workspace_role": RoleKey.BUSINESS_OWNER,
                "is_workspace_admin": False,
            }
        )
        request = SystemMemberCreateRequest(
            user_id=target.user_id,
            role_key=RoleKey.REVIEWER,
        )

        added = await AccessService.add_system_member(
            self.session,
            owner_principal,
            owned_system.id,
            request,
            uuid4(),
        )
        assignment = await self.session.get(AccessAssignment, added.assignment_id)
        assignment.status = AssignmentStatus.REVOKED
        await self.session.flush()
        reactivated = await AccessService.add_system_member(
            self.session,
            owner_principal,
            owned_system.id,
            request,
            uuid4(),
        )

        self.assertEqual(reactivated.assignment_id, added.assignment_id)
        self.assertEqual(reactivated.status, AssignmentStatus.ACTIVE)

    async def test_system_membership_management_requires_owner_or_admin(self) -> None:
        from core.v1.services.system import SystemService
        from core.v1.services.workspace import AccessService

        member = await self._add_workspace_member(RoleKey.BUSINESS_OWNER)
        admin = self.principal.model_copy(
            update={"user_id": member.user_id, "email": member.email}
        )
        # An admin can manage the project even before assignment.
        await SystemService._require_system_manager(self.session, admin, self.system.id)
        owner = self.principal.model_copy(
            update={
                "workspace_role": RoleKey.BUSINESS_OWNER,
                "is_workspace_admin": False,
            }
        )
        # The creator has a primary technical owner assignment.
        await AccessService.add_system_member(
            self.session,
            owner,
            self.system.id,
            SystemMemberCreateRequest(
                user_id=member.user_id, role_key=RoleKey.REVIEWER, is_primary=True
            ),
            uuid4(),
        )
        reviewer = owner.model_copy(
            update={"user_id": member.user_id, "email": member.email}
        )
        with self.assertRaises(AuthorizationError):
            await SystemService._require_system_manager(
                self.session, reviewer, self.system.id
            )

    async def test_non_primary_member_cannot_manage_members(self) -> None:
        from core.v1.services.workspace import AccessService

        reviewer = await self._add_workspace_member(RoleKey.REVIEWER)
        target = await self._add_workspace_member(RoleKey.DATA_OWNER)
        self.session.add(
            AccessAssignment(
                user_id=reviewer.user_id,
                workspace_id=None,
                system_id=self.system.id,
                role_key=RoleKey.REVIEWER,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.flush()
        reviewer_principal = self.principal.model_copy(
            update={
                "user_id": reviewer.user_id,
                "email": reviewer.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

        with self.assertRaises(AuthorizationError):
            await AccessService.add_system_member(
                self.session,
                reviewer_principal,
                self.system.id,
                SystemMemberCreateRequest(
                    user_id=target.user_id,
                    role_key=RoleKey.DATA_OWNER,
                ),
                uuid4(),
            )

    async def test_hidden_system_member_list_returns_not_found(self) -> None:
        from core.v1.services.workspace import AccessService

        reviewer = await self._add_workspace_member(RoleKey.REVIEWER)
        reviewer_principal = self.principal.model_copy(
            update={
                "user_id": reviewer.user_id,
                "email": reviewer.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

        with self.assertRaisesRegex(NotFoundError, "System not found"):
            await AccessService.list_system_members(
                self.session,
                reviewer_principal,
                self.system.id,
            )

    async def test_versions_are_ordered_and_preserve_lineage(self) -> None:
        from core.v1.services.system.version_service import VersionService

        first = await VersionService.list_versions(
            self.session,
            self.principal,
            self.system.id,
        )
        second = await VersionService.create_version(
            self.session,
            self.principal,
            self.system.id,
            SystemVersionCreateRequest(based_on_id=first[0].id),
            uuid4(),
        )
        third = await VersionService.create_version(
            self.session,
            self.principal,
            self.system.id,
            SystemVersionCreateRequest(based_on_id=second.id),
            uuid4(),
        )
        versions = await VersionService.list_versions(
            self.session,
            self.principal,
            self.system.id,
        )

        self.assertEqual([item.version_no for item in versions], [3, 2, 1])
        self.assertEqual(third.based_on_id, second.id)

    async def test_version_allocation_locks_parent_system(self) -> None:
        from core.v1.services.system.version_service import VersionService

        self.reset_statement_count()
        await VersionService.create_version(
            self.session,
            self.principal,
            self.system.id,
            SystemVersionCreateRequest(),
            uuid4(),
        )

        self.assertTrue(any("FOR UPDATE" in sql for sql in self.executed_sql))

    async def test_base_version_must_belong_to_same_system(self) -> None:
        from core.v1.services.system import SystemService
        from core.v1.services.system.version_service import VersionService

        other = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"other-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
            ),
            uuid4(),
        )

        with self.assertRaises(BadRequestError):
            await VersionService.create_version(
                self.session,
                self.principal,
                self.system.id,
                SystemVersionCreateRequest(based_on_id=other.working_version_id),
                uuid4(),
            )

    async def test_only_eligible_version_can_be_activated(self) -> None:
        from core.v1.services.system.version_service import VersionService

        created = await VersionService.create_version(
            self.session,
            self.principal,
            self.system.id,
            SystemVersionCreateRequest(),
            uuid4(),
        )
        active = await VersionService.activate_working_version(
            self.session,
            self.principal,
            self.system.id,
            created.id,
            uuid4(),
        )
        self.assertTrue(active.is_working_version)

        version = await self.session.get(SystemVersion, created.id)
        version.status = SystemVersionStatus.RELEASED
        await self.session.flush()
        with self.assertRaises(BadRequestError):
            await VersionService.activate_working_version(
                self.session,
                self.principal,
                self.system.id,
                created.id,
                uuid4(),
            )

    async def test_nested_routes_are_exposed(self) -> None:
        from core.v1.api.system.system_member_api import router as member_router
        from core.v1.api.system.system_version_api import router as version_router

        app = FastAPI()
        app.include_router(member_router, prefix="/api/v1/systems")
        app.include_router(version_router, prefix="/api/v1/systems")
        paths = {
            (path, method.upper())
            for path, operations in app.openapi()["paths"].items()
            for method in operations
        }
        expected = {
            ("/api/v1/systems/{system_id}/members", "GET"),
            ("/api/v1/systems/{system_id}/members", "POST"),
            ("/api/v1/systems/{system_id}/versions", "GET"),
            ("/api/v1/systems/{system_id}/versions", "POST"),
            (
                "/api/v1/systems/{system_id}/versions/{version_id}/activate",
                "POST",
            ),
        }
        self.assertTrue(expected.issubset(paths))

    async def _add_workspace_member(self, role: RoleKey):
        from core.v1.services.workspace import AccessService

        suffix = uuid4().hex
        return await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id=f"tenant-{suffix}",
                object_id=f"object-{suffix}",
                email=f"member-{suffix}@metlife.com",
                role_key=role,
            ),
            uuid4(),
        )


if __name__ == "__main__":
    unittest.main()
