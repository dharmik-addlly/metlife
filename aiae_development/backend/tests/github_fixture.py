"""Deterministic GitHub transport doubles for authorization boundary tests.

Only test responses are scripted. Production discovery and grants always come from
GitHub; these fixtures never require external credentials or mutate a remote repo.
"""

import json
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

import fastapi_application
from config.v1.github_config import GitHubConfig, get_github_config
from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.github import GitHubService
from core.v1.services.system import SystemService
from model.api.v1.system import SystemCreateRequest
from tests.application_integration_fixture import FoundationApplicationCase
from utils.v1.connections import get_db


def settings_for(path: Path, **changes) -> GitHubConfig:
    values = dict(
        GITHUB_ENABLED=True,
        GITHUB_APP_ID=1234,
        GITHUB_APP_SLUG="aiae-test",
        GITHUB_CLIENT_ID="Iv1.test",
        GITHUB_CLIENT_SECRET="test-client-secret",
        GITHUB_PRIVATE_KEY_PATH=path,
        GITHUB_WEBHOOK_SECRET="test-webhook-secret-" * 3,
        GITHUB_CALLBACK_URL="http://localhost:8000/api/v1/integrations/github/callback",
    )
    values.update(changes)
    return GitHubConfig(_env_file=None, **values)


class GitHubTransport:
    def __init__(self):
        self.requests = []
        self.installation_id = 55
        self.suspended = False
        self.permissions = {"contents": "write", "pull_requests": "write"}
        self.user_installations = [55]
        self.user_repositories = [101]
        self.repositories = [
            dict(
                id=101,
                full_name="example/project",
                private=True,
                default_branch="main",
                archived=False,
            ),
            dict(
                id=202,
                full_name="example/other",
                private=False,
                default_branch="main",
                archived=False,
            ),
        ]

    def __call__(self, request):
        self.requests.append(request)
        path = request.url.path
        if path == "/login/oauth/access_token":
            return httpx.Response(200, json={"access_token": "test-user-token"})
        if path == "/user":
            return httpx.Response(200, json={"id": 909})
        if path == "/user/installations":
            return httpx.Response(
                200,
                json={
                    "installations": [
                        {"id": value} for value in self.user_installations
                    ]
                },
            )
        if path == "/user/installations/55/repositories":
            return httpx.Response(
                200,
                json={
                    "repositories": [
                        dict(id=value, permissions={"push": True})
                        for value in self.user_repositories
                    ]
                },
            )
        if path == "/app/installations/55":
            return httpx.Response(
                200,
                json={
                    "id": 55,
                    "app_id": 1234,
                    "suspended_at": "2026-11-16T00:00:00Z" if self.suspended else None,
                    "account": {"login": "example"},
                    "permissions": self.permissions,
                },
            )
        if path == "/app/installations/55/access_tokens":
            return httpx.Response(201, json={"token": "test-installation-token"})
        if path == "/installation/repositories":
            return httpx.Response(200, json={"repositories": self.repositories})
        if path == "/repos/example/project/branches/development":
            return httpx.Response(
                200, json={"name": "development", "commit": {"sha": "a" * 40}}
            )
        return httpx.Response(404, json={"message": "not accessible"})


class GitHubDatabaseCase(FoundationApplicationCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.temp = tempfile.TemporaryDirectory()
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key_path = Path(self.temp.name) / "app.pem"
        key_path.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.settings = settings_for(key_path)
        self.transport = GitHubTransport()
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.github = GitHubClient(self.settings, self.http)
        self.system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key="github-" + uuid4().hex[:10],
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        app = fastapi_application.application
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_github_config] = lambda: self.settings
        app.dependency_overrides[get_github_client] = lambda: self.github
        self.browser = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost:8000"
        )
        self.prefix = f"/api/v1/systems/{self.system.id}/github"

    async def asyncTearDown(self):
        await self.browser.aclose()
        await self.http.aclose()
        self.temp.cleanup()
        await super().asyncTearDown()

    async def verified(self):
        data, secret = await GitHubService.begin(
            self.session, self.principal, self.system.id, self.settings, uuid4()
        )
        self.cookies = {GitHubService.cookie_name(data.flow_id): secret}
        self.flow_id = data.flow_id
        self.install_state = parse_qs(urlsplit(data.authorization_url).query)["state"][
            0
        ]
        url = await GitHubService.setup(
            self.session, self.settings, self.install_state, 55, self.cookies
        )
        self.oauth_state = parse_qs(urlsplit(url).query)["state"][0]
        await GitHubService.authorize(
            self.session, self.github, self.oauth_state, "one-time-code", self.cookies
        )
        return data

    async def connected(self):
        await self.verified()
        return await GitHubService.complete(
            self.session,
            self.principal,
            self.system.id,
            self.flow_id,
            self.cookies,
            self.github,
            uuid4(),
        )

    @staticmethod
    def body(request):
        return json.loads(request.content)
