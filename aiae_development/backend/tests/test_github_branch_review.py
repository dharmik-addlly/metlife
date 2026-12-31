"""Exercise repository-scoped Code Review reads using in-memory GitHub responses."""

import base64
import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI

from core.v1.api.system.github_api import router
from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.github.branch_review import review_repository
from utils.v1.connections import get_db
from utils.v1.errors import AuthorizationError, ConflictError

BASE, HEAD, MERGE = ("a" * 40, "b" * 40, "c" * 40)
TOKEN = "fixture-sensitive-token"
SERVICE = "core.v1.services.github.branch_review"


class BranchReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.system_id = uuid4()
        self.principal = SimpleNamespace(workspace_id=uuid4())
        self.bound = SimpleNamespace(
            status="connected",
            workspace_id=self.principal.workspace_id,
            repository_id=101,
            authorized_repository_ids=[101],
            repository_full_name="example/project",
            base_branch="development",
            auth_type="app",
            installation_id=55,
            app_id=1234,
        )
        self.settings = SimpleNamespace(
            GITHUB_ENABLED=True,
            GITHUB_PAT_ENABLED=False,
            GITHUB_APP_ID=1234,
            GITHUB_API_VERSION="2022-11-28",
            GITHUB_MAX_REPOSITORY_PAGES=2,
        )
        self.requests = []
        self.blobs = {}
        self.trees = {
            MERGE: [
                self.blob("old.py", b"previous\n"),
                self.blob("deleted.py", b"gone\n"),
            ],
            HEAD: [
                self.blob("new.py", b"current\n"),
                self.blob("added.py", b"new\n"),
                self.blob(".env", b"sensitive"),
                self.blob("asset.png", b"binary\0"),
                self.blob("secret.py", TOKEN.encode()),
                self.blob("unrelated.py", b"outside comparison"),
            ],
            BASE: [self.blob("app.py", b"base branch\n")],
        }
        self.repository = dict(
            id=101, full_name="example/project", default_branch="main"
        )
        self.heads = {"development": BASE, "feature/one": HEAD, "main": BASE}
        self.comparison = dict(
            ahead_by=1,
            behind_by=2,
            total_commits=1,
            base_commit={"sha": BASE},
            merge_base_commit={"sha": MERGE},
            commits=[self.commit(HEAD)],
            files=[
                self.change("new.py", "renamed", previous_filename="old.py"),
                self.change("added.py", "added"),
                self.change("deleted.py", "removed"),
                self.change(".env", "added"),
                self.change("asset.png", "added"),
                self.change("secret.py", "added"),
            ],
        )
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.addAsyncCleanup(self.http.aclose)
        self.client = GitHubClient(self.settings, self.http)
        self.client.installation = AsyncMock(return_value={"app_id": 1234})
        self.client.installation_token = AsyncMock(return_value=TOKEN)
        self.access = self.enterContext(patch(SERVICE + ".access", AsyncMock()))
        self.enterContext(
            patch(SERVICE + ".connection", AsyncMock(return_value=self.bound))
        )
        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = lambda: None
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_github_client] = lambda: self.client
        self.api = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=f"http://localhost/api/v1/systems/{self.system_id}/github/",
        )
        self.addAsyncCleanup(self.api.aclose)

    def blob(self, path, data):
        sha = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        self.blobs[sha] = dict(
            sha=sha, encoding="base64", content=base64.b64encode(data).decode()
        )
        return dict(type="blob", mode="100644", path=path, size=len(data), sha=sha)

    def change(self, name, status, **extra):
        tree = self.trees[MERGE if status == "removed" else HEAD]
        sha = next(item["sha"] for item in tree if item["path"] == name)
        return dict(
            filename=name, status=status, additions=1, deletions=1, sha=sha, **extra
        )

    def commit(self, sha):
        return {
            "sha": sha,
            "commit": {
                "message": "Update",
                "author": {
                    "name": "Owner",
                    "date": "2026-12-30T00:00:00Z",
                    "email": "private@example.org",
                },
            },
        }

    def transport(self, request):
        self.requests.append(request)
        self.assertEqual(request.method, "GET")
        self.assertEqual(request.url.host, "api.github.com")
        self.assertEqual(request.headers["authorization"], f"Bearer {TOKEN}")
        prefix = "/repos/example/project"
        self.assertTrue(request.url.path.startswith(prefix))
        endpoint = request.url.path.removeprefix(prefix)
        if endpoint == "":
            data = self.repository
        elif endpoint == "/branches":
            data = [
                {"name": name, "commit": {"sha": sha}}
                for name, sha in self.heads.items()
            ]
        elif endpoint.startswith("/branches/"):
            data = {"commit": {"sha": self.heads[endpoint.removeprefix("/branches/")]}}
        elif endpoint == "/commits":
            data = [self.commit(request.url.params["sha"])]
        elif endpoint == f"/compare/{BASE}...{HEAD}":
            data = self.comparison
        elif endpoint.startswith("/git/commits/"):
            sha = endpoint.rsplit("/", 1)[-1]
            data = {"sha": sha, "tree": {"sha": sha}}
        elif endpoint.startswith("/git/trees/"):
            sha = endpoint.rsplit("/", 1)[-1]
            data = {"sha": sha, "truncated": False, "tree": self.trees[sha]}
        elif endpoint.startswith("/git/blobs/"):
            data = self.blobs[endpoint.rsplit("/", 1)[-1]]
        else:
            raise AssertionError(endpoint)
        return httpx.Response(200, json=data)

    async def data(self, endpoint, **params):
        result = await self.api.get(endpoint, params=params)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result.headers["cache-control"])
        self.assertNotIn(TOKEN, result.text)
        self.assertNotIn("private@example.org", result.text)
        return result.json()["data"]

    async def test_live_branches_source_and_recent_commits(self):
        branches = await self.data("branches")
        self.assertEqual(branches["default_branch"], "main")
        self.assertEqual(branches["development_branch"], "development")
        self.assertEqual(
            branches["branches"][1]["html_url"],
            "https://github.com/example/project/tree/feature/one",
        )
        files = await self.data("branch-source", sha=BASE)
        self.assertEqual(
            files,
            {
                "sha": BASE,
                "skipped_count": 0,
                "files": [{"path": "app.py", "content": "base branch\n"}],
            },
        )
        commits = await self.data("commits", sha=HEAD)
        self.assertEqual(commits["commits"][0]["sha"], HEAD)
        self.client.installation_token.assert_awaited_with(55, 101)
        self.access.assert_awaited_with(None, self.principal, self.system_id)

    async def test_branch_with_binary_and_private_files_still_shows_safe_text(self):
        result = await self.data("branch-source", sha=HEAD)
        self.assertEqual(result["skipped_count"], 3)
        self.assertEqual(
            [file["path"] for file in result["files"]],
            ["new.py", "added.py", "unrelated.py"],
        )
        private = next(item for item in self.trees[HEAD] if item["path"] == ".env")
        self.assertFalse(
            any(request.url.path.endswith(private["sha"]) for request in self.requests)
        )

    async def test_diverged_comparison_reads_only_verified_changed_blobs(self):
        diff = await self.data("compare", base=BASE, head=HEAD)
        self.assertEqual(diff["merge_base_sha"], MERGE)
        self.assertEqual(
            diff["html_url"],
            f"https://github.com/example/project/compare/{BASE}...{HEAD}",
        )
        changes = diff["files"]
        self.assertEqual(changes[0]["before"], "previous\n")
        self.assertEqual(changes[0]["after"], "current\n")
        self.assertEqual(changes[0]["previous_path"], "old.py")
        self.assertIsNone(changes[1]["before"])
        self.assertIsNone(changes[2]["after"])
        for item in changes[3:]:
            self.assertIsNone(item["before"])
            self.assertIsNone(item["after"])
            self.assertTrue(item["unavailable_reason"])
        paths = [request.url.path for request in self.requests]
        self.assertNotIn("/repos/example/project/git/commits/" + BASE, paths)
        for item in self.trees[HEAD]:
            if item["path"] in {"unrelated.py", ".env"}:
                self.assertNotIn(
                    "/repos/example/project/git/blobs/" + item["sha"], paths
                )

    async def test_rejects_unbound_or_stale_inputs_before_fetching_source(self):
        self.bound.authorized_repository_ids = [202]
        with self.assertRaises(ConflictError):
            await self.api.get("branches")
        self.client.installation_token.assert_not_awaited()
        self.bound.authorized_repository_ids = [101]
        self.repository["id"] = 202
        with self.assertRaises(AuthorizationError):
            await self.api.get("branches")
        self.repository["id"] = 101
        for endpoint, params in (
            ("branch-source", {"sha": MERGE}),
            ("commits", {"sha": MERGE}),
            ("compare", {"base": BASE, "head": MERGE}),
        ):
            with self.assertRaises(ConflictError):
                await self.api.get(endpoint, params=params)
        self.assertEqual(
            (
                await self.api.get("branch-source", params={"sha": "../other"})
            ).status_code,
            422,
        )
        self.assertFalse(any("/git/" in request.url.path for request in self.requests))

    async def test_incomplete_comparison_or_wrong_blob_fails_closed(self):
        self.comparison["total_commits"] = 2
        with self.assertRaises(ConflictError):
            await self.api.get("compare", params={"base": BASE, "head": HEAD})
        self.comparison["total_commits"] = 1
        self.comparison["files"][0]["sha"] = BASE
        with self.assertRaises(ConflictError):
            await self.api.get("compare", params={"base": BASE, "head": HEAD})
        self.assertFalse(
            any("/git/blobs/" in request.url.path for request in self.requests)
        )

    async def test_disabled_grants_and_same_head(self):
        self.bound.status = "verification_required"
        with self.assertRaises(ConflictError):
            await review_repository(None, self.principal, self.system_id, self.client)
        self.bound.status = "connected"
        result = await self.data("compare", base=BASE, head=BASE)
        self.assertEqual(result["commits"], [])
        self.assertEqual(result["files"], [])
        self.assertFalse(
            any("/compare/" in request.url.path for request in self.requests)
        )
