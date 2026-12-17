"""Exercise persisted approval gates, safe PR identity and delivery retries."""

import json
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select

from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.client import GitHubClient
from core.v1.services.build.validation import files_hash
from core.v1.services.github.delivery import deliver_build, delivery_status
from core.v1.services.github.delivery_naming import delivery_names
from core.v1.services.github.pat import connect_pat
from model.api.v1.github import GitHubPATRequest
from model.database.v1 import GitHubDelivery
from tests.agent_stream_fakes import parse_sse
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.errors import ConflictError


class GitHubDeliveryCase(BuildLifecycleCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.output.checks[0].project_sha256 = files_hash(self.output.project.files)
        self.output.checks[0].verification_sha256 = files_hash(
            self.output.verification.files
        )
        self.settings_git = GitHubConfig(
            _env_file=None,
            GITHUB_PAT_ENABLED=True,
            GITHUB_TOKEN_ENCRYPTION_KEY=Fernet.generate_key().decode(),
        )
        self.operations = []
        self.pull_head = "c" * 40
        self.development = "b" * 40
        self.artifact_id = None
        self.pr_created = False
        self.pr_merged = False
        self.pull_list_timeouts = 0
        self.timeout_after_create = False
        self.timeout_after_merge = False

        def transport(request):
            self.operations.append((request.method, request.url.path))
            path = request.url.path
            if path == "/user":
                return httpx.Response(200, json={"id": 909})
            if path == "/repos/example/project":
                return httpx.Response(
                    200,
                    json={
                        "id": 101,
                        "full_name": "example/project",
                        "permissions": {"push": True},
                        "default_branch": "main",
                    },
                )
            if path.endswith("/branches/development"):
                return httpx.Response(
                    200,
                    json={"name": "development", "commit": {"sha": self.development}},
                )
            if path.endswith("/pulls") and request.method == "GET":
                if self.pull_list_timeouts:
                    self.pull_list_timeouts -= 1
                    raise httpx.ReadTimeout("List response timed out")
                return httpx.Response(
                    200, json=[{"number": 1}] if self.pr_created else []
                )
            if path.endswith("/pulls") and request.method == "POST":
                self.pr_created = True
                if self.timeout_after_create:
                    self.timeout_after_create = False
                    raise httpx.ReadTimeout("Create response timed out")
                return httpx.Response(201, json={"number": 1})
            if path.endswith("/pulls/1"):
                return httpx.Response(
                    200,
                    json={
                        "number": 1,
                        "state": "closed" if self.pr_merged else "open",
                        "merged": self.pr_merged,
                        "merge_commit_sha": self.development
                        if self.pr_merged
                        else None,
                        "html_url": "https://github.com/example/project/pull/1",
                        "head": {
                            "sha": self.pull_head,
                            "ref": getattr(self, "expected_branch", None)
                            or delivery_names(self.output, str(self.artifact_id))[0],
                            "repo": {"id": 101},
                        },
                        "base": {"ref": "development", "repo": {"id": 101}},
                    },
                )
            if path.endswith("/merge"):
                self.development = getattr(self, "next_merge_sha", "d" * 40)
                self.pr_merged = True
                if self.timeout_after_merge:
                    self.timeout_after_merge = False
                    raise httpx.ReadTimeout("Merge response timed out")
                return httpx.Response(
                    200, json={"merged": True, "sha": self.development}
                )
            return httpx.Response(404, json={})

        self.git_http = httpx.AsyncClient(transport=httpx.MockTransport(transport))
        self.addAsyncCleanup(self.git_http.aclose)
        self.git_client = GitHubClient(self.settings_git, self.git_http)
        await connect_pat(
            self.session,
            self.principal,
            self.system.id,
            GitHubPATRequest(
                token="github_pat_" + "test123" * 12,
                repository_full_name="example/project",
            ),
            self.git_client,
            uuid4(),
        )

    async def candidate(self, approve=False):
        _, artifact = await self.start_build()
        self.artifact_id = UUID(artifact)
        if approve:
            decision = await self._stream(
                dict(action="decide_build", artifact_id=artifact, decision="approve")
            )
            self.assertEqual(decision.status_code, 200, decision.text)
            self.assertNotIn(
                "workflow_failed", [name for name, _ in parse_sse(decision.text)]
            )
        self.operations.clear()
        return self.artifact_id

    async def deliver(self):
        return await deliver_build(
            self.session,
            self.principal,
            self.system.id,
            self.artifact_id,
            self.storage,
            self.git_client,
            uuid4(),
        )


class BuildGitHubDeliveryTests(GitHubDeliveryCase):
    async def test_ambiguous_create_and_merge_reconcile_without_duplicate_writes(self):
        await self.candidate(approve=True)
        self.timeout_after_create = self.timeout_after_merge = True
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value={
                "base_sha": self.development,
                "head_sha": self.pull_head,
                "source_sha256": files_hash(self.output.project.files),
            },
        ) as publish:
            result = await self.deliver()
        self.assertEqual(result["status"], "merged")
        self.assertEqual(publish.await_count, 2)
        self.assertEqual(
            self.operations.count(("POST", "/repos/example/project/pulls")), 1
        )
        self.assertEqual(
            self.operations.count(("PUT", "/repos/example/project/pulls/1/merge")), 1
        )

    async def test_repeated_git_timeout_leaves_passed_snapshot_pending(self):
        await self.candidate(approve=True)
        self.pull_list_timeouts = 10
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value={
                "base_sha": self.development,
                "head_sha": self.pull_head,
                "source_sha256": files_hash(self.output.project.files),
            },
        ):
            result = await self.deliver()
        self.assertEqual(result["status"], "pending")
        self.assertTrue(result["tests_gate_passed"])
        self.assertEqual(self.pull_list_timeouts, 7)
        self.assertFalse(
            any(method in {"POST", "PUT"} for method, _ in self.operations)
        )
        self.assertEqual(
            await delivery_status(
                self.session, self.principal, self.system.id, self.artifact_id
            ),
            result,
        )

    async def test_successful_retry_clears_previous_delivery_error(self):
        await self.candidate(approve=True)
        published = {
            "base_sha": "b" * 40,
            "head_sha": "c" * 40,
            "source_sha256": files_hash(self.output.project.files),
        }
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value=published,
        ):
            self.pull_head = "e" * 40
            blocked = await self.deliver()
            self.assertEqual(blocked["status"], "blocked")
            self.assertIn("message", blocked)
            self.pull_head = "c" * 40
            merged = await self.deliver()
            self.assertEqual(merged["status"], "merged")
            self.assertNotIn("message", merged)

    async def test_unapproved_or_stale_build_never_reaches_git(self):
        await self.candidate()
        with patch(
            "core.v1.services.github.delivery.publish_snapshot", new_callable=AsyncMock
        ) as publish:
            with self.assertRaises(ConflictError):
                await self.deliver()
            publish.assert_not_awaited()
            self.assertEqual(self.operations, [])

    async def test_merge_binds_tested_head_and_repeated_delivery_has_no_writes(self):
        await self.candidate(approve=True)
        published = {
            "base_sha": "b" * 40,
            "head_sha": "c" * 40,
            "source_sha256": files_hash(self.output.project.files),
            "development_created": False,
        }
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value=published,
        ) as publish:
            result = await self.deliver()
            self.assertEqual(result["status"], "merged")
            self.assertTrue(result["tests_gate_passed"])
            self.assertEqual(
                result["tests_gate_source_sha256"], published["source_sha256"]
            )
            # Older merged receipts could already contain a failed attempt's message.
            receipt = await self.session.scalar(
                select(GitHubDelivery).where(
                    GitHubDelivery.artifact_id == self.artifact_id
                )
            )
            receipt.receipt = {**receipt.receipt, "message": "Previous delivery failed"}
            await self.session.commit()
            first_ops = list(self.operations)
            repeated = await self.deliver()
            self.assertEqual(repeated["head_sha"], "c" * 40)
            self.assertNotIn("message", repeated)
            publish.assert_awaited_once()
            self.assertEqual(self.operations, first_ops)
        status = await delivery_status(
            self.session, self.principal, self.system.id, self.artifact_id
        )
        self.assertEqual(status["merge_sha"], "d" * 40)
        self.assertNotIn("message", status)
        self.assertFalse(any("/branches/main" in path for _, path in self.operations))

    async def test_changed_pr_head_blocks_merge(self):
        await self.candidate(approve=True)
        self.pull_head = "e" * 40
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value={
                "base_sha": "b" * 40,
                "head_sha": "c" * 40,
                "source_sha256": files_hash(self.output.project.files),
            },
        ):
            result = await self.deliver()
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(any(method == "PUT" for method, _ in self.operations))
        self.assertNotIn("github_pat_", json.dumps(result))

    async def test_changed_development_blocks_merge(self):
        await self.candidate(approve=True)
        self.development = "f" * 40
        with patch(
            "core.v1.services.github.delivery.publish_snapshot",
            new_callable=AsyncMock,
            return_value={
                "base_sha": "b" * 40,
                "head_sha": "c" * 40,
                "source_sha256": files_hash(self.output.project.files),
            },
        ):
            result = await self.deliver()
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(any(method == "PUT" for method, _ in self.operations))

    async def test_changed_plan_after_approval_blocks_every_remote_operation(self):
        await self.candidate(approve=True)
        await self.add_build_input("implementation_plan", "Changed plan after approval")
        await self.session.commit()
        with self.assertRaises(ConflictError):
            await self.deliver()
        self.assertEqual(self.operations, [])
