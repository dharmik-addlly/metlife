"""Verify encrypted PAT persistence, live authorization and project isolation."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select, update

from config.v1.github_config import GitHubConfig
from core.v1.services.github import GitHubService
from core.v1.services.github.pat import stored_token
from model.api.v1.github import GitHubPATRequest
from model.database.v1 import AgentRun, System
from model.database.v1.github import GitHubConnection
from tests.github_fixture import GitHubDatabaseCase
from utils.v1.enum import LifecycleStage
from utils.v1.errors import AuthorizationError, ConflictError


class GitHubPATTests(GitHubDatabaseCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.settings = GitHubConfig(
            _env_file=None,
            GITHUB_PAT_ENABLED=True,
            GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode(),
        )
        self.github.settings = self.settings
        self.token = "github_pat_" + "test123" * 12
        self.valid = True
        self.repo_id = 101
        self.requests = []

        def transport(request):
            self.requests.append(request)
            self.assertEqual(request.headers["authorization"], "Bearer " + self.token)
            if not self.valid:
                return httpx.Response(401, json={"message": "test token revoked"})
            if request.url.path == "/user":
                return httpx.Response(200, json={"id": 909})
            if request.url.path == "/repos/example/project":
                return httpx.Response(
                    200,
                    json={
                        "id": self.repo_id,
                        "full_name": "example/project",
                        "private": True,
                        "archived": False,
                        "permissions": {"push": True},
                    },
                )
            if request.url.path == "/repos/example/project/branches/development":
                return httpx.Response(
                    200, json={"name": "development", "commit": {"sha": "a" * 40}}
                )
            return httpx.Response(404, json={"message": "no access"})

        await self.http.aclose()
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        self.github.http = self.http

    def payload(self):
        return GitHubPATRequest(
            token=self.token, repository_full_name="example/project"
        )

    async def connect(self):
        return await GitHubService.connect_pat(
            self.session,
            self.principal,
            self.system.id,
            self.payload(),
            self.github,
            uuid4(),
        )

    async def test_planning_connection_checks_repository_without_starting_build(self):
        self.system.current_stage = LifecycleStage.PLANNING
        await self.session.commit()
        with patch("core.v1.services.github.connections.BuildConfig") as build:
            build.return_value.AIAE_BUILD_ENABLED = True
            build.return_value.requires_delivery.return_value = True
            status = await GitHubService.status(
                self.session, self.principal, self.system.id, self.settings
            )
            self.assertTrue(status.build_repository_required)
            self.assertFalse(status.connected)
            self.assertTrue((await self.connect()).connected)
            build.return_value.requires_delivery.return_value = False
            status = await GitHubService.status(
                self.session, self.principal, self.system.id, self.settings
            )
            self.assertFalse(status.build_repository_required)
            self.assertTrue(status.connected)
        self.assertIsNone(
            await self.session.scalar(
                select(AgentRun.id).where(
                    AgentRun.system_id == self.system.id,
                    AgentRun.action == "start_build",
                )
            )
        )

    async def test_late_connection_queues_approved_plan_once(self):
        system = await self.session.get(System, self.system.id)
        system.current_stage = LifecycleStage.BUILD
        await self.session.commit()
        module = "core.v1.services.lifecycle.artifact_decision_service"
        plan = SimpleNamespace(id=uuid4())
        with (
            patch(
                f"{module}.approved_input", new=AsyncMock(return_value=(plan, None))
            ) as approved,
            patch(
                f"{module}.BuildConfig",
                return_value=SimpleNamespace(
                    AIAE_BUILD_ENABLED=True,
                    requires_delivery=lambda _: True,
                ),
            ),
            patch(
                f"{module}.GitHubConfig",
                return_value=SimpleNamespace(GITHUB_AUTO_DELIVERY=True),
            ),
        ):
            self.assertTrue((await self.connect()).connected)
            self.assertTrue((await self.connect()).connected)
        approved.assert_awaited_once()
        runs = list(
            await self.session.scalars(
                select(AgentRun).where(
                    AgentRun.system_id == self.system.id,
                    AgentRun.action == "start_build",
                )
            )
        )
        self.assertEqual([run.status for run in runs], ["queued"])

    async def test_connect_uses_no_app_credentials_and_stores_only_bound_ciphertext(
        self,
    ):
        response = await self.browser.post(
            self.prefix + "/pat",
            json=self.payload().model_dump(mode="json") | {"token": self.token},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(self.token, response.text)
        self.assertNotIn("token_ciphertext", response.text)
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        self.assertEqual(value.auth_type, "pat")
        self.assertIsNone(value.app_id)
        self.assertIsNone(value.installation_id)
        self.assertNotIn(self.token, value.token_ciphertext)
        self.assertEqual(stored_token(value, self.settings), self.token)
        swapped = GitHubConnection(
            workspace_id=value.workspace_id,
            system_id=uuid4(),
            token_ciphertext=value.token_ciphertext,
        )
        with self.assertRaises(ConflictError):
            stored_token(swapped, self.settings)
        self.assertEqual([r.method for r in self.requests], ["GET", "GET", "GET"])
        self.assertTrue(all("main" not in str(r.url) for r in self.requests))
        status = await GitHubService.status(
            self.session, self.principal, self.system.id, self.settings
        )
        self.assertTrue(status.connected)
        self.assertTrue(status.pat_enabled)
        self.assertFalse(status.app_enabled)

    async def test_listing_and_binding_revalidate_and_never_expand_project_grant(self):
        await self.connect()
        items = await GitHubService.repositories(
            self.session, self.principal, self.system.id, self.github
        )
        self.assertEqual([x.id for x in items], [101])
        from model.api.v1.github import GitHubBindRequest

        with self.assertRaises(AuthorizationError):
            await GitHubService.bind(
                self.session,
                self.principal,
                self.system.id,
                GitHubBindRequest(repository_id=202),
                self.github,
                uuid4(),
            )
        self.repo_id = 202
        with self.assertRaises(AuthorizationError):
            await GitHubService.repositories(
                self.session, self.principal, self.system.id, self.github
            )

    async def test_connect_preserves_newer_binding_revision_during_remote_check(self):
        await self.connect()
        system_id = self.system.id
        self.reset_statement_count()
        send = self.github.request

        async def provider_call(method, path, token):
            if path == "/user":
                self.assertFalse(any("FOR UPDATE" in sql for sql in self.executed_sql))
                await self.session.execute(
                    update(GitHubConnection)
                    .where(GitHubConnection.system_id == system_id)
                    .values(access_revision=GitHubConnection.access_revision + 1)
                )
            return await send(method, path, token)

        with (
            patch.object(self.github, "request", side_effect=provider_call),
            self.assertRaisesRegex(ConflictError, "connection changed"),
        ):
            await self.connect()

    async def test_classic_pat_uses_the_same_encrypted_repository_binding(self):
        self.token = "ghp_" + "A1b2C3" * 6
        response = await self.browser.post(
            self.prefix + "/pat",
            json={"token": self.token, "repository_full_name": "example/project"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(self.token, response.text)
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        self.assertNotIn(self.token, value.token_ciphertext)
        self.assertEqual(stored_token(value, self.settings), self.token)
        self.assertEqual(value.authorized_repository_ids, [101])
        self.assertEqual(value.base_branch, "development")

    async def test_revoked_pat_blocks_access_and_disconnect_erases_ciphertext(
        self,
    ):
        await self.connect()
        self.valid = False
        with self.assertRaises(AuthorizationError):
            await GitHubService.repositories(
                self.session, self.principal, self.system.id, self.github
            )
        disconnected = await GitHubService.disconnect(
            self.session, self.principal, self.system.id, self.settings, uuid4()
        )
        self.assertTrue(disconnected.pat_enabled)
        self.assertFalse(disconnected.connected)
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        self.assertIsNone(value.token_ciphertext)
        self.assertEqual(value.status, "disconnected")

    async def test_bad_input_does_not_echo_token_or_persist_connection(self):
        response = await self.browser.post(
            self.prefix + "/pat",
            json={"token": self.token, "repository_full_name": "../other/project"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(self.token, response.text)
        self.assertNotIn('"input"', response.text)
        response = await self.browser.post(
            self.prefix + "/pat",
            json={
                "token": "ghp_super_secret_classic",
                "repository_full_name": "example/project",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("ghp_super_secret_classic", response.text)
        self.assertIsNone(
            await self.session.scalar(
                select(GitHubConnection).where(
                    GitHubConnection.system_id == self.system.id
                )
            )
        )

    async def test_project_authorization_precedes_remote_token_use(self):
        with (
            patch(
                "core.v1.services.github.pat.access",
                side_effect=AuthorizationError("Denied"),
            ),
            self.assertRaises(AuthorizationError),
        ):
            await self.connect()
        self.assertEqual(self.requests, [])

    async def test_disabled_pat_and_wrong_key_fail_closed(self):
        disabled = GitHubConfig(_env_file=None)
        self.github.settings = disabled
        with self.assertRaises(ConflictError):
            await self.connect()
        self.github.settings = self.settings
        await self.connect()
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        wrong = self.settings.model_copy(
            update={
                "GITHUB_TOKEN_ENCRYPTION_KEY": SecretStr(Fernet.generate_key().decode())
            }
        )
        with self.assertRaises(ConflictError):
            stored_token(value, wrong)
