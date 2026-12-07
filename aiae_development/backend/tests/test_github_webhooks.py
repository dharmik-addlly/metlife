"""Verify signed delivery receipts, idempotency and access invalidation behavior."""

import hashlib
import hmac
import json
from uuid import uuid4

from sqlalchemy import func, select

from core.v1.services.github import GitHubService
from model.database.v1 import GitHubConnection, GitHubWebhookDelivery
from tests.github_fixture import GitHubDatabaseCase
from utils.v1.errors import AuthorizationError, BadRequestError, ConflictError


class GitHubWebhookTests(GitHubDatabaseCase):
    def signature(self, raw):
        return (
            "sha256="
            + hmac.new(
                self.settings.GITHUB_WEBHOOK_SECRET.get_secret_value().encode(),
                raw,
                hashlib.sha256,
            ).hexdigest()
        )

    async def deliver(
        self, payload, event="installation_repositories", identifier=None
    ):
        raw = json.dumps(payload).encode()
        return await GitHubService.receive(
            self.session,
            self.settings,
            self.foundation_config,
            raw,
            self.signature(raw),
            identifier or uuid4(),
            event,
        )

    async def test_access_change_invalidates_without_expanding_repository_grant(self):
        await self.connected()
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        revision = value.access_revision
        await self.deliver(
            {
                "action": "added",
                "installation": {"id": 55},
                "repositories_added": [{"id": 202}],
            }
        )
        await self.session.refresh(value)
        self.assertEqual(value.status, "verification_required")
        self.assertEqual(value.authorized_repository_ids, [101])
        self.assertEqual(value.access_revision, revision + 1)
        self.assertEqual(
            [
                r.id
                for r in await GitHubService.repositories(
                    self.session, self.principal, self.system.id, self.github
                )
            ],
            [101],
        )

    async def test_duplicate_receipt_does_not_invalidate_twice(self):
        await self.connected()
        identifier = uuid4()
        payload = {"action": "removed", "installation": {"id": 55}}
        self.assertFalse(
            (await self.deliver(payload, identifier=identifier))["duplicate"]
        )
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        revision = value.access_revision
        self.assertTrue(
            (await self.deliver(payload, identifier=identifier))["duplicate"]
        )
        await self.session.refresh(value)
        self.assertEqual(value.access_revision, revision)
        self.assertEqual(
            await self.session.scalar(
                select(func.count())
                .select_from(GitHubWebhookDelivery)
                .where(GitHubWebhookDelivery.delivery_id == identifier)
            ),
            1,
        )

    async def test_reused_delivery_with_changed_body_is_rejected(self):
        identifier = uuid4()
        await self.deliver({"action": "created"}, identifier=identifier)
        with self.assertRaises(ConflictError):
            await self.deliver({"action": "deleted"}, identifier=identifier)

    async def test_invalid_signature_or_malformed_json_writes_no_receipt(self):
        identifiers = []
        for raw, signature, expected in (
            (b"{}", "sha256=wrong", AuthorizationError),
            (b"not-json", self.signature(b"not-json"), BadRequestError),
        ):
            identifier = uuid4()
            identifiers.append(identifier)
            with self.assertRaises(expected):
                await GitHubService.receive(
                    self.session,
                    self.settings,
                    self.foundation_config,
                    raw,
                    signature,
                    identifier,
                    "installation",
                )
        self.assertEqual(
            await self.session.scalar(
                select(func.count())
                .select_from(GitHubWebhookDelivery)
                .where(GitHubWebhookDelivery.delivery_id.in_(identifiers))
            ),
            0,
        )

    async def test_disconnected_project_cannot_be_reactivated_by_delayed_webhook(self):
        await self.connected()
        await GitHubService.disconnect(
            self.session, self.principal, self.system.id, self.settings, uuid4()
        )
        await self.deliver(
            {"action": "created", "installation": {"id": 55}}, "installation"
        )
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        await self.session.refresh(value)
        self.assertEqual(value.status, "disconnected")
        self.assertEqual(value.authorized_repository_ids, [])

    async def test_revoked_user_authorization_disconnects_without_installation_id(self):
        await self.connected()
        await self.deliver(
            {"action": "revoked", "sender": {"id": 909}}, "github_app_authorization"
        )
        value = await self.session.scalar(
            select(GitHubConnection).where(GitHubConnection.system_id == self.system.id)
        )
        await self.session.refresh(value)
        self.assertEqual(value.status, "disconnected")
        self.assertEqual(value.authorized_repository_ids, [])

    async def test_check_events_are_sanitized_and_do_not_trigger_remote_writes(self):
        await self.connected()
        calls = len(self.transport.requests)
        identifier = uuid4()
        await self.deliver(
            {
                "action": "completed",
                "installation": {"id": 55},
                "repository": {"id": 101},
                "check_run": {
                    "head_sha": "a" * 40,
                    "status": "completed",
                    "conclusion": "success",
                    "output": {"text": "sensitive-log"},
                },
            },
            "check_run",
            identifier=identifier,
        )
        receipt = await self.session.scalar(
            select(GitHubWebhookDelivery).where(
                GitHubWebhookDelivery.delivery_id == identifier
            )
        )
        self.assertNotIn("sensitive-log", str(receipt.summary))
        self.assertEqual(receipt.summary["check_run"]["conclusion"], "success")
        self.assertEqual(len(self.transport.requests), calls)

    async def test_api_enforces_streamed_size_and_signature(self):
        url = "/api/v1/integrations/github/webhook"
        headers = {"X-GitHub-Delivery": str(uuid4()), "X-GitHub-Event": "ping"}
        rejected = await self.browser.post(url, content=b"{}", headers=headers)
        self.assertEqual(rejected.status_code, 403)
        self.settings.GITHUB_WEBHOOK_MAX_BYTES = 1024
        large = await self.browser.post(url, content=b"a" * 1025, headers=headers)
        self.assertEqual(large.status_code, 413)
        headers["X-Hub-Signature-256"] = self.signature(b"{}")
        accepted = await self.browser.post(url, content=b"{}", headers=headers)
        self.assertEqual(accepted.status_code, 202, accepted.text)
        self.assertEqual(list(accepted.json())[-1], "status_code")
