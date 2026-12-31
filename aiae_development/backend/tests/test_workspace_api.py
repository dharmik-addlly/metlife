import unittest
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from core.v1.services.foundation import FoundationSeedService
from model.api.v1.workspace import (
    LifecycleScreen,
    RoleScreensUpdate,
    WorkspaceMemberCreateRequest,
    WorkspaceMemberUpdateRequest,
)
from model.database.v1 import AccessAssignment, AuditEvent, User, Workspace
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.enum import AssignmentStatus, RoleKey, UserStatus
from utils.v1.errors import AuthorizationError, ConflictError


class WorkspaceServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        self.seed = await FoundationSeedService.seed(
            self.session,
            self.foundation_config,
        )
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_current_workspace_is_returned(self) -> None:
        from core.v1.services.workspace import WorkspaceService

        workspace = await WorkspaceService.get_current(
            self.session,
            self.principal,
        )

        self.assertEqual(workspace.id, self.seed.workspace_id)
        self.assertEqual(
            workspace.workspace_key,
            self.foundation_config.AIAE_WORKSPACE_KEY,
        )
        self.assertEqual(workspace.current_user_role, RoleKey.WORKSPACE_ADMIN)

    async def test_member_list_uses_two_queries_for_many_members(self) -> None:
        from core.v1.services.workspace import AccessService

        for index in range(4):
            user = User(
                tenant_id=f"tenant-{index}-{uuid4().hex}",
                object_id=f"object-{index}-{uuid4().hex}",
                email=f"member-{index}-{uuid4().hex}@metlife.com",
                status=UserStatus.ACTIVE,
            )
            self.session.add(user)
            await self.session.flush()
            self.session.add(
                AccessAssignment(
                    user_id=user.id,
                    workspace_id=self.seed.workspace_id,
                    system_id=None,
                    role_key=RoleKey.REVIEWER,
                    is_primary=False,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=self.seed.user_id,
                )
            )
        await self.session.flush()

        self.reset_statement_count()
        page = await AccessService.list_workspace_members(
            self.session,
            self.principal,
            limit=3,
            offset=0,
        )

        self.assertEqual(self.executed_statements, 2)
        self.assertEqual(len(page.items), 3)
        self.assertEqual(page.total, 5)

    async def test_add_reuses_identity_and_records_audit_event(self) -> None:
        from core.v1.services.workspace import AccessService

        existing = User(
            tenant_id=f"tenant-{uuid4().hex}",
            object_id=f"object-{uuid4().hex}",
            email=f"member-{uuid4().hex}@metlife.com",
            status=UserStatus.ACTIVE,
        )
        self.session.add(existing)
        await self.session.flush()
        request = WorkspaceMemberCreateRequest(
            password="Workspace test password!42",
            tenant_id=existing.tenant_id,
            object_id=existing.object_id,
            email=existing.email,
            role_key=RoleKey.DATA_OWNER,
        )

        member = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            request,
            uuid4(),
        )

        self.assertEqual(member.user_id, existing.id)
        self.assertEqual(member.role_key, RoleKey.DATA_OWNER)
        audit_count = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.subject_id == member.assignment_id,
                AuditEvent.event_type == "workspace.member_added",
            )
        )
        self.assertEqual(audit_count, 1)

    async def test_conflicting_identity_email_is_rejected(self) -> None:
        from core.v1.services.workspace import AccessService

        existing = User(
            tenant_id=f"tenant-{uuid4().hex}",
            object_id=f"object-{uuid4().hex}",
            email=f"member-{uuid4().hex}@metlife.com",
            status=UserStatus.ACTIVE,
        )
        self.session.add(existing)
        await self.session.flush()
        request = WorkspaceMemberCreateRequest(
            password="Workspace test password!42",
            tenant_id=existing.tenant_id,
            object_id=existing.object_id,
            email=f"different-{uuid4().hex}@metlife.com",
            role_key=RoleKey.REVIEWER,
        )

        with self.assertRaises(ConflictError):
            await AccessService.add_workspace_member(
                self.session,
                self.principal,
                request,
                uuid4(),
            )

    async def test_revoked_assignment_is_reactivated(self) -> None:
        from core.v1.services.workspace import AccessService

        user, assignment = await self._add_direct_member(
            role=RoleKey.REVIEWER,
            status=AssignmentStatus.REVOKED,
        )
        request = WorkspaceMemberCreateRequest(
            password="Workspace test password!42",
            email=user.email,
            role_key=RoleKey.BUSINESS_OWNER,
            is_primary=True,
        )

        member = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            request,
            uuid4(),
        )

        self.assertEqual(member.user_id, user.id)
        self.assertEqual(member.assignment_id, assignment.id)
        self.assertEqual(member.status, AssignmentStatus.ACTIVE)
        self.assertEqual(member.role_key, RoleKey.BUSINESS_OWNER)
        self.assertTrue(member.is_primary)

    async def test_add_cannot_replace_credentials_used_by_another_workspace(self):
        from core.v1.services.auth import hash_password
        from core.v1.services.workspace import AccessService

        user, assignment = await self._add_direct_member(
            role=RoleKey.REVIEWER, status=AssignmentStatus.REVOKED
        )
        user.password_hash = await hash_password("Existing account password!42")
        original_hash = user.password_hash
        user_id, assignment_id = user.id, assignment.id
        other = Workspace(
            workspace_key=f"other-{uuid4().hex}",
            region_code="IN",
            environment="development",
            status="active",
        )
        self.session.add(other)
        await self.session.flush()
        self.session.add(
            AccessAssignment(
                user_id=user.id,
                workspace_id=other.id,
                system_id=None,
                role_key=RoleKey.REVIEWER,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        request = WorkspaceMemberCreateRequest(
            password="New admin supplied password!42",
            tenant_id=user.tenant_id,
            object_id=user.object_id,
            email=user.email,
            role_key=RoleKey.REVIEWER,
        )
        with self.assertRaisesRegex(ConflictError, "another workspace"):
            await AccessService.add_workspace_member(
                self.session, self.principal, request, uuid4()
            )
        self.assertEqual(
            (await self.session.get(User, user_id)).password_hash, original_hash
        )
        self.assertEqual(
            (await self.session.get(AccessAssignment, assignment_id)).status,
            AssignmentStatus.REVOKED,
        )

    async def test_update_changes_role_status_and_records_audit(self) -> None:
        from core.v1.services.workspace import AccessService

        _user, assignment = await self._add_direct_member(
            role=RoleKey.REVIEWER,
        )
        request = WorkspaceMemberUpdateRequest(
            role_key=RoleKey.OPERATIONS_OWNER,
            is_primary=True,
            status=AssignmentStatus.PENDING,
        )

        member = await AccessService.update_workspace_member(
            self.session,
            self.principal,
            assignment.id,
            request,
            uuid4(),
        )

        self.assertEqual(member.role_key, RoleKey.OPERATIONS_OWNER)
        self.assertTrue(member.is_primary)
        self.assertEqual(member.status, AssignmentStatus.PENDING)
        audit_count = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.subject_id == assignment.id,
                AuditEvent.event_type == "workspace.member_updated",
            )
        )
        self.assertEqual(audit_count, 1)

    async def test_revoke_is_idempotent(self) -> None:
        from core.v1.services.workspace import AccessService

        _user, assignment = await self._add_direct_member(
            role=RoleKey.REVIEWER,
        )

        first = await AccessService.revoke_workspace_member(
            self.session,
            self.principal,
            assignment.id,
            uuid4(),
        )
        second = await AccessService.revoke_workspace_member(
            self.session,
            self.principal,
            assignment.id,
            uuid4(),
        )

        self.assertEqual(first.assignment_id, second.assignment_id)
        self.assertEqual(second.status, AssignmentStatus.REVOKED)

    async def test_only_admin_cannot_revoke_self(self) -> None:
        from core.v1.services.workspace import AccessService

        with self.assertRaises(ConflictError):
            await AccessService.revoke_workspace_member(
                self.session,
                self.principal,
                self.seed.assignment_id,
                uuid4(),
            )

    async def test_non_admin_cannot_write_members(self) -> None:
        from core.v1.services.workspace import AccessService

        non_admin = self.principal.model_copy(
            update={
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        request = WorkspaceMemberCreateRequest(
            password="Workspace test password!42",
            tenant_id=f"tenant-{uuid4().hex}",
            object_id=f"object-{uuid4().hex}",
            email=f"member-{uuid4().hex}@metlife.com",
            role_key=RoleKey.REVIEWER,
        )

        with self.assertRaises(AuthorizationError):
            await AccessService.add_workspace_member(
                self.session,
                non_admin,
                request,
                uuid4(),
            )

    async def _add_direct_member(
        self,
        *,
        role: RoleKey,
        status: AssignmentStatus = AssignmentStatus.ACTIVE,
    ) -> tuple[User, AccessAssignment]:
        suffix = uuid4().hex
        user = User(
            tenant_id=f"tenant-{suffix}",
            object_id=f"object-{suffix}",
            email=f"member-{suffix}@metlife.com",
            status=UserStatus.ACTIVE,
        )
        self.session.add(user)
        await self.session.flush()
        assignment = AccessAssignment(
            user_id=user.id,
            workspace_id=self.seed.workspace_id,
            system_id=None,
            role_key=role,
            is_primary=False,
            status=status,
            assigned_by_id=self.seed.user_id,
        )
        self.session.add(assignment)
        await self.session.flush()
        return user, assignment

    async def test_role_visibility_is_scoped_and_rejects_stale_writes(self) -> None:
        from core.v1.services.workspace import WorkspaceService

        update = RoleScreensUpdate(
            workspace_id=self.seed.workspace_id,
            expected=set(LifecycleScreen),
            screens={LifecycleScreen.CASES},
        )
        role = RoleKey.REVIEWER
        reviewer = self.principal.model_copy(
            update={"workspace_role": role, "is_workspace_admin": False}
        )
        with self.assertRaises(AuthorizationError):
            await WorkspaceService.update_role_screens(
                self.session, reviewer, role, update, uuid4()
            )
        with self.assertRaises(ConflictError):
            await WorkspaceService.update_role_screens(
                self.session,
                self.principal,
                role,
                update.model_copy(update={"workspace_id": uuid4()}),
                uuid4(),
            )
        await WorkspaceService.update_role_screens(
            self.session, self.principal, role, update, uuid4()
        )
        saved = await WorkspaceService.get_current(self.session, reviewer)
        self.assertEqual(saved.role_screens, {role: [LifecycleScreen.CASES]})
        with self.assertRaises(ConflictError):
            await WorkspaceService.update_role_screens(
                self.session, self.principal, role, update, uuid4()
            )
        audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.event_type == "workspace.role_screens_updated",
                AuditEvent.subject_id == self.seed.workspace_id,
            )
        )
        self.assertEqual(audit.details["after"], ["cases/cases"])


class WorkspaceRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        self.seed = await FoundationSeedService.seed(
            self.session,
            self.foundation_config,
        )
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_workspace_router_exposes_expected_endpoints(self) -> None:
        from core.v1.api.workspace.workspace_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/workspace")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal

        paths = {
            (path, method.upper())
            for path, operations in app.openapi()["paths"].items()
            for method in operations
        }
        self.assertEqual(
            paths,
            {
                ("/api/v1/workspace", "GET"),
                ("/api/v1/workspace/role-access/{role}", "PUT"),
                ("/api/v1/workspace/approvals", "GET"),
                ("/api/v1/workspace/build-alerts", "GET"),
                ("/api/v1/workspace/workflow-alerts", "GET"),
                ("/api/v1/workspace/members", "GET"),
                ("/api/v1/workspace/members", "POST"),
                ("/api/v1/workspace/members/{assignment_id}", "PATCH"),
                (
                    "/api/v1/workspace/members/{assignment_id}/revoke",
                    "POST",
                ),
            },
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/workspace")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"]["workspace_key"],
            self.foundation_config.AIAE_WORKSPACE_KEY,
        )


if __name__ == "__main__":
    unittest.main()
