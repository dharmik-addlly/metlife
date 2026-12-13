"""Exercise actual password/JWT login, cookie security and current access checks."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import time
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
from sqlalchemy import select

import fastapi_application
from config.v1.auth_config import PasswordAuthConfig, get_password_auth_config
from core.v1.services.auth import hash_password
from model.database.v1 import AccessAssignment, RefreshSession, User
from tests.application_integration_fixture import FoundationApplicationCase
from utils.v1.connections import get_db
from utils.v1.enum import AssignmentStatus, UserStatus


class PasswordLoginTests(FoundationApplicationCase):
    exercise_authentication_middleware = True

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.password = "A test password with spaces!"
        self.settings = PasswordAuthConfig(
            _env_file=None,
            AUTH_JWT_SECRET="test-only-signing-secret-with-more-than-32-bytes",
        )
        middleware_settings = patch(
            "utils.v1.auth.middleware.get_password_auth_config",
            side_effect=lambda: self.settings,
        )
        middleware_settings.start()
        self.addCleanup(middleware_settings.stop)
        user = await self.session.get(User, self.principal.user_id)
        user.username = "qa.account"
        user.password_hash = await hash_password(self.password)
        await self.session.commit()
        self.config_patch = patch(
            "core.v1.services.auth.password_service.foundation_config",
            self.foundation_config,
        )
        self.config_patch.start()
        app = fastapi_application.application
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_password_auth_config] = lambda: self.settings
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"Origin": "http://test"},
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        self.config_patch.stop()
        await super().asyncTearDown()

    async def sign_in(self, **overrides):
        payload = {
            "email": str(self.principal.email).upper(),
            "password": self.password,
        }
        payload.update(overrides)
        return await self.client.post("/api/v1/auth/login", json=payload)

    async def test_admin_add_person_requires_password_and_person_can_sign_in(self):
        self.assertEqual((await self.sign_in()).status_code, 200)
        suffix = uuid4().hex
        payload = {
            "email": f"added-{suffix}@example.com",
            "role_key": "reviewer",
        }
        missing = await self.client.post("/api/v1/workspace/members", json=payload)
        self.assertEqual(missing.status_code, 422)
        password = "  Admin provided password!42  "
        response = await self.client.post(
            "/api/v1/workspace/members", json={**payload, "password": password}
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertNotIn("password", response.text.lower())
        user = await self.session.scalar(
            select(User).where(User.email == payload["email"])
        )
        self.assertTrue(user.password_hash.startswith("$argon2"))
        self.assertNotEqual(user.password_hash, password)
        self.assertEqual(user.password_version, 1)
        self.assertEqual(user.tenant_id, self.principal.tenant_id)
        self.assertTrue(user.object_id)
        self.assertEqual(len(user.object_id), 32)
        original_hash = user.password_hash
        duplicate = await self.client.post(
            "/api/v1/workspace/members",
            json={
                **payload,
                "email": payload["email"].upper(),
                "password": "A different test password!42",
            },
        )
        self.assertEqual(duplicate.status_code, 409)
        await self.session.refresh(user)
        self.assertEqual(user.password_hash, original_hash)

        await self.client.post("/api/v1/auth/logout")
        login = await self.sign_in(email=payload["email"], password=password)
        self.assertEqual(login.status_code, 200, login.text)
        current = await self.client.get("/api/v1/auth/me")
        self.assertEqual(current.json()["data"]["principal"]["email"], payload["email"])
        self.assertFalse(current.json()["data"]["principal"]["is_workspace_admin"])

    async def test_real_login_cookie_reload_logout_and_no_development_fallback(self):
        response = await self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 401)
        response = await self.sign_in()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        token = response.json()["data"]["access_token"]
        claims = jwt.decode(
            token,
            self.settings.signing_key,
            algorithms=["HS256"],
            issuer="aiae",
            audience="aiae-browser",
        )
        self.assertEqual(claims["exp"] - claims["iat"], 900)
        self.assertEqual(claims["sub"], str(self.principal.user_id))
        for _ in range(2):
            current = await self.client.get("/api/v1/auth/me")
            self.assertEqual(current.status_code, 200)
            self.assertEqual(
                current.json()["data"]["principal"]["email"], self.principal.email
            )
        response = await self.client.post("/api/v1/auth/logout")
        self.assertEqual(response.status_code, 200)
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)

    async def test_refresh_restores_an_expired_cookie_and_logout_revokes_the_session(
        self,
    ):
        response = await self.sign_in()
        self.assertEqual(response.status_code, 200, response.text)
        refresh_token = self.client.cookies.get("aiae_refresh")
        self.assertIsNotNone(refresh_token)
        refresh_cookie = next(
            header
            for header in response.headers.get_list("set-cookie")
            if header.startswith("aiae_refresh=")
        )
        self.assertIn("HttpOnly", refresh_cookie)
        self.assertIn("Path=/api/v1/auth", refresh_cookie)
        self.assertIn(
            f"Max-Age={self.settings.AUTH_REFRESH_TTL_SECONDS}", refresh_cookie
        )
        self.assertNotIn(refresh_token, response.text)
        stored = await self.session.scalar(
            select(RefreshSession).where(
                RefreshSession.user_id == self.principal.user_id
            )
        )
        self.assertEqual(
            stored.token_digest, sha256(refresh_token.encode()).hexdigest()
        )
        expires_at = stored.expires_at

        self.client.cookies.delete("aiae_session")
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        refresh = "/api/v1/auth/refresh"
        denied = await self.client.post(
            refresh, headers={"Origin": "https://foreign.test"}
        )
        self.assertEqual(denied.status_code, 403)
        renewed = await self.client.post(refresh)
        self.assertEqual(renewed.status_code, 200, renewed.text)
        self.assertEqual(renewed.headers["cache-control"], "no-store")
        self.assertNotIn("aiae_refresh=", renewed.headers["set-cookie"])
        await self.session.refresh(stored)
        self.assertEqual(stored.expires_at, expires_at)
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 200)
        renewed_token = self.client.cookies.get("aiae_session")

        self.client.cookies.delete("aiae_session")
        self.assertEqual(
            (await self.client.post("/api/v1/auth/logout")).status_code, 200
        )
        self.assertIsNone(self.client.cookies.get("aiae_refresh"))
        self.client.cookies.set("aiae_refresh", refresh_token, path="/api/v1/auth")
        self.assertEqual((await self.client.post(refresh)).status_code, 401)
        replay = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {renewed_token}"}
        )
        self.assertEqual(replay.status_code, 401)

    async def test_refresh_rejects_password_changes_and_expired_refresh_sessions(self):
        self.assertEqual((await self.sign_in()).status_code, 200)
        user = await self.session.get(User, self.principal.user_id)
        user.password_version += 1
        await self.session.commit()
        self.assertEqual(
            (await self.client.post("/api/v1/auth/refresh")).status_code, 401
        )

        self.assertEqual((await self.sign_in()).status_code, 200)
        token = self.client.cookies.get("aiae_refresh")
        recorded = await self.session.scalar(
            select(RefreshSession).where(
                RefreshSession.token_digest == sha256(token.encode()).hexdigest()
            )
        )
        recorded.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.assertEqual(
            (await self.client.post("/api/v1/auth/refresh")).status_code, 401
        )

    async def test_username_and_email_resolve_same_user_and_identifiers_are_exclusive(
        self,
    ):
        email_login = await self.sign_in()
        username_login = await self.client.post(
            "/api/v1/auth/login",
            json={"username": "  QA.ACCOUNT  ", "password": self.password},
        )
        self.assertEqual(username_login.status_code, 200, username_login.text)
        self.assertEqual(
            username_login.json()["data"]["principal"],
            email_login.json()["data"]["principal"],
        )
        self.assertEqual(
            username_login.json()["data"]["principal"]["username"], "qa.account"
        )
        unknown = await self.client.post(
            "/api/v1/auth/login",
            json={"username": "unknown.account", "password": self.password},
        )
        wrong = await self.sign_in(password="wrong password")
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(unknown.json(), wrong.json())
        for identifiers in (
            {},
            {"username": "qa.account", "email": str(self.principal.email)},
            {"username": "bad name"},
        ):
            response = await self.client.post(
                "/api/v1/auth/login", json={**identifiers, "password": self.password}
            )
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(self.password, response.text)

    async def test_unknown_wrong_password_and_suspended_user_have_same_error(self):
        wrong = await self.sign_in(password="Wrong valid password!")
        unknown = await self.sign_in(email="missing@example.com")
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.json(), unknown.json())
        user = await self.session.get(User, self.principal.user_id)
        user.status = UserStatus.SUSPENDED
        await self.session.commit()
        inactive = await self.sign_in()
        self.assertEqual(inactive.json(), unknown.json())

    async def test_invalid_token_claims_signatures_and_types_are_rejected(self):
        response = await self.sign_in()
        valid = response.json()["data"]["access_token"]
        claims = jwt.decode(
            valid,
            self.settings.signing_key,
            algorithms=["HS256"],
            audience="aiae-browser",
        )
        # Replacing a signature suffix could accidentally leave a valid token
        # unchanged. Sign the same test claims with a different test key.
        wrong_signature = jwt.encode(
            claims, self.settings.signing_key + "-other", algorithm="HS256"
        )
        invalid = [
            ("malformed encoding", valid + "!!!!"),
            ("wrong signing key", wrong_signature),
            ("missing segment", "bad.token"),
            ("empty", ""),
        ]
        for key, value in (
            ("exp", int(time()) - 1),
            ("iat", True),
            ("nbf", False),
            ("ver", True),
            ("iss", "other"),
            ("aud", "other"),
            ("sub", str(uuid4())),
            ("sub", True),
            ("sub", None),
        ):
            invalid.append(
                (
                    f"invalid {key} ({type(value).__name__})",
                    jwt.encode(
                        {**claims, key: value},
                        self.settings.signing_key,
                        algorithm="HS256",
                    ),
                )
            )
        for token_kind, token in invalid:
            with self.subTest(token_kind=token_kind):
                response = await self.client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + token}
                )
                self.assertEqual(response.status_code, 401, response.text)
        missing = dict(claims)
        missing.pop("ver")
        token = jwt.encode(missing, self.settings.signing_key, algorithm="HS256")
        self.assertEqual(
            (
                await self.client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + token}
                )
            ).status_code,
            401,
        )

    async def test_password_version_and_current_role_revocation_reject_old_jwt(self):
        self.assertEqual((await self.sign_in()).status_code, 200)
        user = await self.session.get(User, self.principal.user_id)
        self.assertTrue(user.password_hash.startswith("$argon2"))
        self.assertNotIn(self.password, user.password_hash)
        user.password_version += 1
        await self.session.commit()
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        self.assertEqual((await self.sign_in()).status_code, 200)
        assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.user_id == user.id,
                AccessAssignment.workspace_id == self.principal.workspace_id,
                AccessAssignment.system_id.is_(None),
            )
        )
        assignment.status = AssignmentStatus.REVOKED
        await self.session.commit()
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)

    async def test_credentials_not_reflected_and_cookie_writes_reject_other_origins(
        self,
    ):
        secret = "sensitive-password-value"
        response = await self.client.post(
            "/api/v1/auth/login",
            json={"email": "bad", "password": secret, "otp": "not-required"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(secret, response.text)
        self.assertNotIn('"input"', response.text)
        response = await self.client.post(
            "/api/v1/auth/login",
            content=json.dumps(
                {"email": str(self.principal.email), "password": "\ud800bad-password"}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual((await self.sign_in()).status_code, 200)
        response = await self.client.post(
            "/api/v1/auth/logout", headers={"Origin": "https://untrusted.example"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 200)

    async def test_missing_secret_blocks_login_without_creating_default_credentials(
        self,
    ):
        self.settings = PasswordAuthConfig(_env_file=None, AUTH_JWT_SECRET=None)
        response = await self.sign_in()
        self.assertEqual(response.status_code, 409)
        self.assertNotIn(self.password, response.text)
