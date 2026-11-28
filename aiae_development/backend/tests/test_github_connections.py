"""Check persisted GitHub authorization, browser cookies and project boundaries."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from core.v1.services.github import GitHubService
from model.api.v1.github import GitHubBindRequest
from model.database.v1 import AccessAssignment, GitHubAuthFlow, GitHubConnection
from tests.github_fixture import GitHubDatabaseCase
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


class GitHubConnectionTests(GitHubDatabaseCase):
    async def test_installation_id_without_user_membership_is_rejected(self):
        self.transport.user_installations = [999]
        with self.assertRaisesRegex(AuthorizationError, "cannot authorize"):
            await self.verified()
        self.assertIsNone(
            await self.session.scalar(
                select(GitHubConnection).where(
                    GitHubConnection.system_id == self.system.id
                )
            )
        )

    async def test_readonly_github_user_cannot_grant_installation(self):
        self.transport.user_repositories = []
        with self.assertRaisesRegex(AuthorizationError, "no repositories"):
            await self.verified()

    async def test_callback_requires_initiating_browser_and_rotates_state(self):
        await self.verified()
        for cookies, state in (
            ({}, self.oauth_state),
            (self.cookies, self.install_state),
            (self.cookies, self.oauth_state),
        ):
            with (
                self.subTest(cookies=bool(cookies), state=state[-5:]),
                self.assertRaises(AuthorizationError),
            ):
                await GitHubService.authorize(
                    self.session, self.github, state, "code", cookies
                )

    async def test_expired_or_already_completed_flow_is_rejected(self):
        await self.verified()
        flow = await self.session.get(GitHubAuthFlow, self.flow_id)
        flow.created_at = datetime.now(UTC) - timedelta(hours=2)
        flow.expires_at = datetime.now(UTC) - timedelta(hours=1)
        await self.session.flush()
        with self.assertRaises(AuthorizationError):
            await GitHubService.complete(
                self.session,
                self.principal,
                self.system.id,
                self.flow_id,
                self.cookies,
                self.github,
                uuid4(),
            )

    async def test_flow_is_single_use_after_completion(self):
        await self.connected()
        with self.assertRaises(AuthorizationError):
            await GitHubService.complete(
                self.session,
                self.principal,
                self.system.id,
                self.flow_id,
                self.cookies,
                self.github,
                uuid4(),
            )

    async def test_other_aiae_user_cannot_complete_flow(self):
        await self.verified()
        other = self.principal.model_copy(update={"user_id": uuid4()})
        with self.assertRaises(AuthorizationError):
            await GitHubService.complete(
                self.session,
                other,
                self.system.id,
                self.flow_id,
                self.cookies,
                self.github,
                uuid4(),
            )

    async def test_revoked_project_role_cannot_complete_flow(self):
        await self.verified()
        assignments = (
            await self.session.scalars(
                select(AccessAssignment).where(
                    AccessAssignment.user_id == self.principal.user_id,
                    AccessAssignment.system_id == self.system.id,
                )
            )
        ).all()
        for assignment in assignments:
            assignment.status = "revoked"
        await self.session.flush()
        ordinary = self.principal.model_copy(update={"is_workspace_admin": False})
        with self.assertRaises((AuthorizationError, NotFoundError)):
            await GitHubService.complete(
                self.session,
                ordinary,
                self.system.id,
                self.flow_id,
                self.cookies,
                self.github,
                uuid4(),
            )

    async def test_cross_workspace_project_is_inaccessible(self):
        other = self.principal.model_copy(update={"workspace_id": uuid4()})
        with self.assertRaises(NotFoundError):
            await GitHubService.status(
                self.session, other, self.system.id, self.settings
            )

    async def test_cannot_bind_repository_outside_verified_user_grant(self):
        await self.connected()
        with self.assertRaises(AuthorizationError):
            await GitHubService.bind(
                self.session,
                self.principal,
                self.system.id,
                GitHubBindRequest(repository_id=202),
                self.github,
                uuid4(),
            )

    async def test_removed_or_suspended_installation_is_rechecked(self):
        await self.connected()
        self.transport.repositories = []
        with self.assertRaises(AuthorizationError):
            await GitHubService.bind(
                self.session,
                self.principal,
                self.system.id,
                GitHubBindRequest(repository_id=101),
                self.github,
                uuid4(),
            )
        self.transport.suspended = True
        with self.assertRaises(AuthorizationError):
            await GitHubService.repositories(
                self.session, self.principal, self.system.id, self.github
            )

    async def test_archived_or_insufficient_app_permission_cannot_bind(self):
        await self.connected()
        self.transport.repositories[0]["archived"] = True
        with self.assertRaises(ConflictError):
            await GitHubService.bind(
                self.session,
                self.principal,
                self.system.id,
                GitHubBindRequest(repository_id=101),
                self.github,
                uuid4(),
            )
        self.transport.repositories[0]["archived"] = False
        self.transport.permissions["contents"] = "read"
        with self.assertRaises(ConflictError):
            await GitHubService.bind(
                self.session,
                self.principal,
                self.system.id,
                GitHubBindRequest(repository_id=101),
                self.github,
                uuid4(),
            )

    async def test_disconnect_invalidates_pending_flows_without_uninstall(self):
        await self.connected()
        await self.verified()
        calls = len(self.transport.requests)
        disconnected = await GitHubService.disconnect(
            self.session, self.principal, self.system.id, self.settings, uuid4()
        )
        self.assertFalse(disconnected.connected)
        self.assertEqual(len(self.transport.requests), calls)
        self.assertIsNone(
            await self.session.scalar(
                select(GitHubAuthFlow).where(GitHubAuthFlow.id == self.flow_id)
            )
        )
        with self.assertRaises(ConflictError):
            await GitHubService.repositories(
                self.session, self.principal, self.system.id, self.github
            )
