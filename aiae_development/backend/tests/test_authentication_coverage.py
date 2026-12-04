"""Check the central login boundary against every registered business operation."""

import unittest
from time import time
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import jwt

import fastapi_application
from config.v1.auth_config import PasswordAuthConfig, get_password_auth_config
from core.v1.services.auth import get_current_principal
from core.v1.services.auth.login_admission import LoginAdmission
from utils.v1.errors import AuthenticationError

PUBLIC_OPERATIONS = {
    ("/api/v1/auth/login", "POST"),
    ("/api/v1/auth/refresh", "POST"),
    ("/api/v1/auth/logout", "POST"),
    ("/api/v1/integrations/github/setup", "GET"),
    ("/api/v1/integrations/github/callback", "GET"),
    ("/api/v1/integrations/github/webhook", "POST"),
}


class AuthenticationCoverageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from utils.v1.connections import get_db

        self.app = fastapi_application.application
        self.previous_overrides = self.app.dependency_overrides.copy()
        self.settings = PasswordAuthConfig(
            _env_file=None,
            AUTH_JWT_SECRET="test-only-authentication-coverage-secret-32-bytes",
        )
        middleware_settings = patch(
            "utils.v1.auth.middleware.get_password_auth_config",
            side_effect=lambda: self.settings,
        )
        middleware_settings.start()
        self.addCleanup(middleware_settings.stop)

        async def no_database_access():
            # Invalid sessions must be rejected before any database query or handler.
            yield None

        self.app.dependency_overrides[get_db] = no_database_access
        self.app.dependency_overrides[get_password_auth_config] = lambda: self.settings
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://test",
            headers={"Origin": "http://test"},
        )
        self.business_operations = [
            (path, method.upper())
            for path, methods in self.app.openapi()["paths"].items()
            if path.startswith("/api/v1/")
            for method in methods
            if (path, method.upper()) not in PUBLIC_OPERATIONS
        ]

    async def asyncTearDown(self):
        await self.client.aclose()
        self.app.dependency_overrides.clear()
        self.app.dependency_overrides.update(self.previous_overrides)

    async def test_login_rate_limit_runs_before_password_verification_and_resets(self):
        path = "/api/v1/auth/login"
        payload = {"username": "rate-test", "password": "test-password"}
        admit = LoginAdmission()
        with (
            patch.object(self.app.state, "login_admission", admit, create=True),
            patch("core.v1.services.auth.login_admission.monotonic") as clock,
            patch(
                "core.v1.api.auth.auth_api.login",
                new_callable=AsyncMock,
                side_effect=AuthenticationError("Invalid credentials."),
            ) as verify,
            patch("fastapi_application.logger"),
        ):
            clock.return_value = 100.0
            for _ in range(8):
                self.assertEqual(
                    (await self.client.post(path, json=payload)).status_code, 401
                )
            rejected = await self.client.post(path, json=payload)
            self.assertEqual(rejected.status_code, 429)
            self.assertEqual(rejected.headers["Retry-After"], "60")
            self.assertEqual(verify.await_count, 8)
            clock.return_value += 60
            self.assertEqual(
                (await self.client.post(path, json=payload)).status_code, 401
            )

    async def test_every_business_operation_rejects_missing_invalid_and_expired_jwt(
        self,
    ):
        now = int(time())
        claims = {
            "sub": str(uuid4()),
            "iat": now - 1000,
            "nbf": now - 1000,
            "exp": now - 100,
            "iss": "aiae",
            "aud": "aiae-browser",
            "ver": 0,
        }
        expired = jwt.encode(claims, self.settings.signing_key, algorithm="HS256")
        invalid = jwt.encode(
            {**claims, "iat": now, "nbf": now, "exp": now + 900},
            "different-test-signing-secret-of-at-least-32-bytes",
            algorithm="HS256",
        )
        self.assertGreaterEqual(len(self.business_operations), 48)
        with patch("fastapi_application.logger"):
            for token in (None, invalid, expired):
                for template, method in self.business_operations:
                    path = template
                    for part in template.split("/"):
                        if part.startswith("{"):
                            path = path.replace(part, str(uuid4()))
                    headers = {"Authorization": f"Bearer {token}"} if token else {}
                    with self.subTest(method=method, path=template, token=bool(token)):
                        response = await self.client.request(
                            method, path, headers=headers, json={}
                        )
                        self.assertEqual(response.status_code, 401, response.text)

    async def test_swagger_declares_jwt_on_every_protected_operation(self):
        schema = self.app.openapi()
        scheme = schema["components"]["securitySchemes"]["AIAEJWT"]
        self.assertEqual(scheme["type"], "http")
        self.assertEqual(scheme["scheme"], "bearer")
        self.assertEqual(scheme["bearerFormat"], "JWT")
        for path, method in self.business_operations:
            with self.subTest(path=path, method=method):
                self.assertEqual(
                    schema["paths"][path][method.lower()]["security"],
                    [{"AIAEJWT": []}],
                )
        for path, method in PUBLIC_OPERATIONS:
            with self.subTest(public=path):
                self.assertFalse(schema["paths"][path][method.lower()].get("security"))

    async def test_health_logout_and_documentation_remain_available_without_login(self):
        for path in ("/health-check", "/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                self.assertEqual((await self.client.get(path)).status_code, 200)
        self.assertEqual(
            (await self.client.post("/api/v1/auth/logout")).status_code, 200
        )

    async def test_router_and_endpoint_share_one_authentication_evaluation(self):
        principal = AsyncMock(return_value=None)

        async def current_principal():
            return await principal()

        self.app.dependency_overrides[get_current_principal] = current_principal
        with patch(
            "core.v1.services.source.SourceCategoryService.list_active",
            new=AsyncMock(return_value=[]),
        ):
            now = int(time())
            token = jwt.encode(
                {
                    "sub": str(uuid4()),
                    "iat": now,
                    "nbf": now,
                    "exp": now + 900,
                    "iss": "aiae",
                    "aud": "aiae-browser",
                    "ver": 0,
                },
                self.settings.signing_key,
                algorithm="HS256",
            )
            response = await self.client.get(
                "/api/v1/source-categories",
                headers={"Authorization": f"Bearer {token}"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        principal.assert_awaited_once()
