"""Verify middleware rejection before dispatch and preservation of ASGI streams."""

import unittest
from time import time
from unittest.mock import patch
from uuid import uuid4

import jwt

from config.v1.auth_config import PasswordAuthConfig
from utils.v1.auth import AuthenticationMiddleware


class AuthenticationMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = PasswordAuthConfig(
            _env_file=None,
            AUTH_JWT_SECRET="test-only-middleware-signing-key-at-least-32-bytes",
        )
        settings = patch(
            "utils.v1.auth.middleware.get_password_auth_config",
            return_value=self.settings,
        )
        settings.start()
        self.addCleanup(settings.stop)

    def scope(self, path="/api/v1/new-endpoint", token=None, method="POST"):
        return {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": (
                [(b"authorization", f"Bearer {token}".encode())] if token else []
            ),
            "server": ("test", 80),
            "client": ("127.0.0.1", 1),
        }

    async def test_missing_jwt_blocks_new_route_without_reading_body(self):
        async def forbidden(*_args):
            self.fail("Unauthenticated request reached the body reader or API handler.")

        messages = []

        async def send(message):
            messages.append(message)

        scope = self.scope()
        await AuthenticationMiddleware(forbidden)(scope, forbidden, send)
        self.assertEqual(messages[0]["status"], 401)
        self.assertIn((b"www-authenticate", b"Bearer"), messages[0]["headers"])
        self.assertNotIn("aiae_jwt_claims", scope.get("state", {}))

    async def test_valid_jwt_is_verified_once_and_stream_chunks_pass_through(self):
        now = int(time())
        claims = {
            "sub": str(uuid4()),
            "iat": now,
            "nbf": now,
            "exp": now + 900,
            "iss": "aiae",
            "aud": "aiae-browser",
            "ver": 0,
        }
        token = jwt.encode(claims, self.settings.signing_key, algorithm="HS256")
        chunks = [
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/event-stream")],
            },
            {
                "type": "http.response.body",
                "body": b"data: first\n\n",
                "more_body": True,
            },
            {
                "type": "http.response.body",
                "body": b"data: second\n\n",
                "more_body": False,
            },
        ]
        messages = []

        async def handler(scope, _receive, send):
            self.assertEqual(scope["state"]["aiae_jwt_claims"], claims)
            for chunk in chunks:
                await send(chunk)

        async def receive():
            self.fail("Middleware buffered the request body.")

        async def send(message):
            messages.append(message)

        with patch("utils.v1.auth.middleware.jwt.decode", wraps=jwt.decode) as decode:
            await AuthenticationMiddleware(handler)(
                self.scope(token=token), receive, send
            )
        decode.assert_called_once()
        self.assertEqual(messages, chunks)

    async def test_public_exemption_requires_exact_path_and_method(self):
        visited = []

        async def handler(scope, _receive, send):
            visited.append(scope["path"])
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def receive():
            self.fail("Middleware should not read the body.")

        messages = []

        async def send(message):
            messages.append(message)

        middleware = AuthenticationMiddleware(handler)
        await middleware(self.scope("/health-check", method="GET"), receive, send)
        await middleware(self.scope("/ready-check", method="GET"), receive, send)
        self.assertEqual(visited, ["/health-check", "/ready-check"])
        for path, method in (
            ("/health-check", "POST"),
            ("/api/v1/auth/login-extra", "POST"),
        ):
            messages.clear()
            await middleware(self.scope(path, method=method), receive, send)
            self.assertEqual(messages[0]["status"], 401)
        self.assertEqual(visited, ["/health-check", "/ready-check"])
