"""Pinned GitHub reads reject stale, incomplete, unsafe and tampered source."""

import base64
import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.github.source_snapshot import (
    require_development_head,
    source_snapshot,
)
from utils.v1.errors import ConflictError


class SourceSnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def test_post_regression_uses_only_head_and_detects_drift(self):
        client = AsyncMock()
        base = "a" * 40
        bound = SimpleNamespace(
            status="connected",
            base_branch="development",
            base_sha=base,
            repository_full_name="owner/project",
        )
        with patch(
            "core.v1.services.github.source_snapshot._bound_token",
            AsyncMock(return_value="fixture"),
        ):
            client.request.return_value = {"commit": {"sha": base}}
            await require_development_head(client, bound, base)
            client.request.assert_awaited_once_with(
                "GET", "/repos/owner/project/branches/development", "fixture"
            )
            client.request.return_value = {"commit": {"sha": "b" * 40}}
            with self.assertRaisesRegex(ConflictError, "Development changed"):
                await require_development_head(client, bound, base)

    def client(self, content=b"print('existing source')\n", path="app.py"):
        base, tree = "a" * 40, "b" * 40
        blob = hashlib.sha1(
            b"blob " + str(len(content)).encode() + b"\0" + content
        ).hexdigest()
        self.entry = dict(
            path=path, type="blob", mode="100644", size=len(content), sha=blob
        )
        self.tree = dict(sha=tree, truncated=False, tree=[self.entry])
        self.blob = dict(
            sha=blob, encoding="base64", content=base64.b64encode(content).decode()
        )
        self.branch_calls = 0

        async def request(method, endpoint, token, **kwargs):
            if endpoint.endswith("/branches/development"):
                self.branch_calls += 1
                return {
                    "commit": {
                        "sha": base if self.branch_calls == 1 else self.after_base
                    }
                }
            if "/git/commits/" in endpoint:
                return {"sha": base, "tree": {"sha": self.tree["sha"]}}
            if "/git/trees/" in endpoint:
                return self.tree
            if "/git/blobs/" in endpoint:
                return self.blob
            raise AssertionError(endpoint)

        self.after_base = base
        client = AsyncMock()
        client.request.side_effect = request
        return client, base

    async def test_reads_exact_bytes_and_checks_development_again(self):
        client, base = self.client()
        result = await source_snapshot(
            client, "owner/project", "evaluation-token", base
        )
        self.assertEqual(result[0].content, "print('existing source')\n")
        self.assertEqual(self.branch_calls, 2)
        self.after_base = "c" * 40
        self.branch_calls = 0
        with self.assertRaisesRegex(ConflictError, "Development changed"):
            await source_snapshot(client, "owner/project", "evaluation-token", base)

    async def test_incomplete_or_unsupported_source_stops_before_download(
        self,
    ):
        for kind in ("truncated", "symlink", "secret", "duplicate", "overflow"):
            with self.subTest(kind=kind):
                client, base = self.client()
                if kind == "truncated":
                    self.tree["truncated"] = True
                elif kind == "symlink":
                    self.entry["mode"] = "120000"
                elif kind == "secret":
                    self.entry["path"] = ".env"
                elif kind == "duplicate":
                    self.tree["tree"] *= 81
                else:
                    self.entry["size"] = 1_500_001
                with self.assertRaises(ConflictError):
                    await source_snapshot(
                        client, "owner/project", "evaluation-token", base
                    )
                self.assertFalse(
                    any(
                        "/git/blobs/" in c.args[1]
                        for c in client.request.await_args_list
                    )
                )

    async def test_all_81_pinned_files_are_loaded_with_their_modes(self):
        client, base = self.client()
        self.tree["tree"] = [dict(self.entry, path=f"docs/{n}.md") for n in range(81)]
        self.tree["tree"][-1]["mode"] = "100755"
        files = await source_snapshot(client, "owner/project", "evaluation-token", base)
        self.assertEqual(
            [f.path for f in files], [item["path"] for item in self.tree["tree"]]
        )
        self.assertTrue(files[-1].executable)
        self.assertEqual(self.branch_calls, 2)

    async def test_tampered_bytes_binary_content_and_credentials_never_reach_the_model(
        self,
    ):
        for content in (
            b"binary\x00data",
            b"evaluation-token",
            b"ghp_" + b"x" * 32,
            b"normal",
        ):
            with self.subTest(content=content):
                client, base = self.client(content)
                if content == b"normal":
                    self.blob["content"] = base64.b64encode(b"tampered").decode()
                with self.assertRaises(ConflictError):
                    await source_snapshot(
                        client, "owner/project", "evaluation-token", base
                    )

    async def test_empty_development_uses_no_remote_request(self):
        client = AsyncMock()
        self.assertEqual(
            await source_snapshot(client, "owner/project", "evaluation-token", None), []
        )
        client.request.assert_not_awaited()

    async def test_pinned_empty_tree_skips_only_the_tree_download(self):
        client, base = self.client()
        self.tree = {"sha": "4b825dc642cb6eb9a060e54bf8d69288fbee4904", "tree": []}
        self.assertEqual(
            await source_snapshot(client, "owner/project", "evaluation-token", base), []
        )
        self.assertEqual(self.branch_calls, 2)
        self.assertFalse(
            any(
                "/git/trees/" in call.args[1] for call in client.request.await_args_list
            )
        )
        self.after_base = "c" * 40
        self.branch_calls = 0
        with self.assertRaisesRegex(ConflictError, "Development changed"):
            await source_snapshot(client, "owner/project", "evaluation-token", base)
