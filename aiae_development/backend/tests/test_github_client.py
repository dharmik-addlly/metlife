"""Exercise signing, configuration, fixed-origin HTTP and safe upstream failures."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from time import time

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import ValidationError

from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.auth import app_jwt
from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from model.api.v1.github import GitHubBindRequest
from tests.github_fixture import settings_for
from utils.v1.errors import AuthorizationError, ConflictError


class GitHubClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.path = Path(self.temp.name) / "app.pem"
        self.path.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.settings = settings_for(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_integration_disabled_by_default_and_missing_settings_rejected(self):
        self.assertFalse(GitHubConfig(_env_file=None).GITHUB_ENABLED)
        with self.assertRaises(ValidationError):
            GitHubConfig(_env_file=None, GITHUB_ENABLED=True)

    def test_redirects_and_empty_secrets_fail_closed(self):
        for changes in (
            {"APP_ENVIRONMENT": "production"},
            {"GITHUB_CALLBACK_URL": "https://user:secret@example.com/callback"},
            {"GITHUB_FRONTEND_RETURN_URL": "https://example.com/?next=evil"},
            {"GITHUB_CALLBACK_URL": "http://example.com/callback"},
            {"GITHUB_CLIENT_SECRET": ""},
            {"GITHUB_WEBHOOK_SECRET": "short"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                settings_for(self.path, **changes)

    def test_signed_assertion_has_valid_rsa_signature_and_short_lifetime(self):
        token = app_jwt(self.settings)
        header, claims, signature = token.split(".")

        def decode(value):
            return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

        self.key.public_key().verify(
            decode(signature),
            f"{header}.{claims}".encode(),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        self.assertEqual(json.loads(decode(header))["alg"], "RS256")
        payload = json.loads(decode(claims))
        self.assertEqual(payload["iss"], "Iv1.test")
        self.assertLessEqual(payload["exp"] - payload["iat"], 600)
        self.assertLess(payload["iat"], time())

    def test_missing_signing_key_returns_safe_error(self):
        self.path.unlink()
        with self.assertRaisesRegex(ConflictError, "credentials are unavailable"):
            app_jwt(self.settings)

    def test_branch_policy_rejects_main_production_and_extra_fields(self):
        for payload in (
            {"base_branch": "main"},
            {"base_branch": "production"},
            {"merge": True},
            {"repository_id": -1},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                GitHubBindRequest.model_validate({"repository_id": 101, **payload})

    async def test_http_uses_fixed_origin_version_and_never_follows_redirects(self):
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(302, headers={"Location": "https://evil.example/"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            client = GitHubClient(self.settings, http)
            with self.assertRaises(GitHubUnavailableError):
                await client.request("GET", "/user", "secret-token")
            with self.assertRaises(ValueError):
                await client.request("GET", "//evil.example/user", "secret-token")
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].url.host, "api.github.com")
        self.assertEqual(requests[0].headers["X-GitHub-Api-Version"], "2026-03-10")

    async def test_errors_do_not_expose_upstream_tokens_or_body(self):
        for code, headers, expected in (
            (500, {}, GitHubUnavailableError),
            (403, {}, AuthorizationError),
            (403, {"x-ratelimit-remaining": "0"}, GitHubUnavailableError),
        ):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request, code=code, headers=headers: httpx.Response(
                        code, headers=headers, text="secret-provider-token"
                    )
                )
            ) as http:
                with self.assertRaises(expected) as caught:
                    await GitHubClient(self.settings, http).request(
                        "GET", "/user", "secret-token"
                    )
                self.assertNotIn("secret", str(caught.exception))

    async def test_discovery_tokens_are_read_only_and_repository_restricted(self):
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(201, json={"token": "any-length-is-valid"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            token = await GitHubClient(self.settings, http).installation_token(55, 101)
        self.assertEqual(token, "any-length-is-valid")
        self.assertEqual(
            json.loads(requests[0].content),
            {
                "repository_ids": [101],
                "permissions": {"metadata": "read", "contents": "read"},
            },
        )

    async def test_request_errors_identify_safe_retry_causes(self):
        for exception, message in (
            (httpx.ReadTimeout("secret-token"), "timed out"),
            (httpx.ConnectError("secret-token"), "Could not connect"),
        ):

            def fail(request, error=exception):
                raise error

            async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as http:
                with self.assertRaises(GitHubUnavailableError) as caught:
                    await GitHubClient(self.settings, http).request(
                        "GET", "/user", "secret-token"
                    )
                self.assertIn(message, str(caught.exception))
                self.assertNotIn("secret", str(caught.exception))
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(422, text="secret-provider-body")
            )
        ) as http:
            with self.assertRaises(GitHubUnavailableError) as caught:
                await GitHubClient(self.settings, http).request(
                    "POST", "/repos/example/project/pulls", "secret-token"
                )
            self.assertIn("HTTP 422", str(caught.exception))
            self.assertNotIn("secret", str(caught.exception))

    async def test_pagination_is_complete_and_bounded(self):
        pages = []

        def respond(request):
            page = int(request.url.params["page"])
            pages.append(page)
            return httpx.Response(
                200,
                json={
                    "repositories": [{"id": i} for i in range(100 if page == 1 else 1)]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            values = await GitHubClient(self.settings, http).collection(
                "/installation/repositories", "repositories", "test"
            )
            self.assertEqual(len(values), 101)
            limited = self.settings.model_copy(
                update={"GITHUB_MAX_REPOSITORY_PAGES": 1}
            )
            with self.assertRaises(ConflictError):
                await GitHubClient(limited, http).collection(
                    "/installation/repositories", "repositories", "test"
                )
        self.assertEqual(pages, [1, 2, 1])
