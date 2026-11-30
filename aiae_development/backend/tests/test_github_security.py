"""Check revocation races and the database's independent workspace boundary."""

import hashlib
import hmac
import json
from uuid import uuid4

from sqlalchemy import select, text

from core.v1.services.github import GitHubService
from model.database.v1 import GitHubAuthFlow
from tests.github_fixture import GitHubDatabaseCase
from utils.v1.errors import AuthorizationError


class GitHubSecurityTests(GitHubDatabaseCase):
    async def test_revocation_cancels_already_verified_pending_confirmation(self):
        await self.verified()
        raw = json.dumps({"action": "revoked", "sender": {"id": 909}}).encode()
        signature = (
            "sha256="
            + hmac.new(
                self.settings.GITHUB_WEBHOOK_SECRET.get_secret_value().encode(),
                raw,
                hashlib.sha256,
            ).hexdigest()
        )
        await GitHubService.receive(
            self.session,
            self.settings,
            self.foundation_config,
            raw,
            signature,
            uuid4(),
            "github_app_authorization",
        )
        self.assertIsNone(
            await self.session.scalar(
                select(GitHubAuthFlow).where(GitHubAuthFlow.id == self.flow_id)
            )
        )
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

    async def test_completion_rejects_different_browser_even_after_verification(self):
        await self.verified()
        for cookies in ({}, {GitHubService.cookie_name(self.flow_id): "other-browser"}):
            with self.assertRaises(AuthorizationError):
                await GitHubService.complete(
                    self.session,
                    self.principal,
                    self.system.id,
                    self.flow_id,
                    cookies,
                    self.github,
                    uuid4(),
                )

    async def test_connection_and_flow_rls_hide_rows_from_other_workspace(self):
        await self.connected()
        # The surrounding transaction rolls back the temporary role and grants.
        role = "github_qa_" + uuid4().hex
        await self.session.execute(text(f'CREATE ROLE "{role}" NOLOGIN'))
        await self.session.execute(text(f'GRANT USAGE ON SCHEMA public TO "{role}"'))
        await self.session.execute(
            text(
                "GRANT SELECT ON github_connections, github_auth_flows, systems, "
                "workspaces "
                f'TO "{role}"'
            )
        )
        role_scope = await self.session.begin_nested()
        await self.session.execute(text(f'SET LOCAL ROLE "{role}"'))
        try:
            await self.session.execute(
                text("SELECT set_config('aiae.workspace_key', :key, true)"),
                {"key": self.foundation_config.AIAE_WORKSPACE_KEY},
            )
            self.assertEqual(
                await self.session.scalar(
                    text("SELECT count(*) FROM github_connections")
                ),
                1,
            )
            self.assertEqual(
                await self.session.scalar(
                    text("SELECT count(*) FROM github_auth_flows")
                ),
                1,
            )
            self.assertEqual(
                await self.session.scalar(text("SELECT count(*) FROM systems")),
                1,
            )
            await self.session.execute(
                text("SELECT set_config('aiae.workspace_key', :key, true)"),
                {"key": "another-region-" + uuid4().hex},
            )
            self.assertEqual(
                await self.session.scalar(
                    text("SELECT count(*) FROM github_connections")
                ),
                0,
            )
            self.assertEqual(
                await self.session.scalar(
                    text("SELECT count(*) FROM github_auth_flows")
                ),
                0,
            )
            self.assertEqual(
                await self.session.scalar(text("SELECT count(*) FROM systems")),
                0,
            )
        finally:
            await role_scope.rollback()
