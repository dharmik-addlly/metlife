"""Reject unauthenticated HTTP requests before business API dispatch.

This pure ASGI middleware keeps event streams intact and shares one JWT verifier
with route dependencies. Only explicit public entry points bypass JWT validation.
Active-user and project authorization remain enforced by the protected routers.
"""

import re
from uuid import UUID

import jwt
from fastapi import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from config.v1.api_config import api_config
from config.v1.auth_config import get_password_auth_config
from config.v1.jwt_config import JWT_ALGORITHM, JWTConfig
from utils.v1.errors import AuthenticationError, AuthorizationError, DomainError

SESSION_COOKIE = "aiae_session"
REFRESH_COOKIE = "aiae_refresh"
API_PREFIX = api_config.API_VER_STR_V1.rstrip("/")
PUBLIC_ROUTES = frozenset(
    {
        ("POST", f"{API_PREFIX}/auth/login"),
        ("POST", f"{API_PREFIX}/auth/refresh"),
        ("POST", f"{API_PREFIX}/auth/logout"),
        ("GET", f"{API_PREFIX}/integrations/github/setup"),
        ("GET", f"{API_PREFIX}/integrations/github/callback"),
        ("POST", f"{API_PREFIX}/integrations/github/webhook"),
        ("GET", "/health-check"),
        ("GET", "/ready-check"),
        ("GET", "/docs"),
        ("GET", "/docs/oauth2-redirect"),
        ("GET", "/redoc"),
        ("GET", "/openapi.json"),
    }
)


def check_browser_origin(request: Request) -> None:
    """Reject cross-origin cookie writes while allowing configured browser origins."""
    origin = request.headers.get("origin")
    allowed = set(api_config.cors_origins)
    allowed.add(str(request.base_url).rstrip("/"))
    if origin is not None and origin not in allowed:
        raise AuthorizationError("Browser origin is not permitted.")
    if origin is None and (
        request.cookies.get(SESSION_COOKIE) or request.cookies.get(REFRESH_COOKIE)
    ):
        raise AuthorizationError(
            "Cookie-authenticated writes require an Origin header."
        )


def verify_session_token(request: Request, settings: JWTConfig) -> dict:
    """Verify Bearer/cookie syntax, signature, expiry and required claim types."""
    header = request.headers.get("authorization")
    if header is not None:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token or " " in token:
            raise AuthenticationError("A valid Bearer token is required.")
    else:
        token = request.cookies.get(SESSION_COOKIE, "")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and token:
            check_browser_origin(request)
    if (
        not token
        or len(token) > 4096
        or not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token)
    ):
        raise AuthenticationError("Sign in to continue.")
    try:
        claims = jwt.decode(
            token,
            settings.signing_key,
            algorithms=[JWT_ALGORITHM],
            audience=settings.AUTH_JWT_AUDIENCE,
            issuer=settings.AUTH_JWT_ISSUER,
            options={"require": ["sub", "iat", "nbf", "exp", "iss", "aud", "ver"]},
        )
        if any(type(claims[k]) is not int for k in ("iat", "nbf", "exp", "ver")):
            raise ValueError
        if (
            not 0 < claims["exp"] - claims["iat"] <= settings.AUTH_JWT_TTL_SECONDS
            or claims["nbf"] != claims["iat"]
        ):
            raise ValueError
        if not isinstance(claims["sub"], str):
            raise ValueError
        UUID(claims["sub"])
        if "sid" in claims:
            if not isinstance(claims["sid"], str):
                raise ValueError
            UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError) as error:
        raise AuthenticationError(
            "Session is invalid or expired. Sign in again."
        ) from error
    return claims


class AuthenticationMiddleware:
    """Validate JWTs before dispatch without buffering HTTP bodies or SSE streams."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the downstream ASGI application with the authentication boundary."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Reject invalid HTTP sessions or forward traffic without buffering."""
        if scope["type"] == "http":
            request = Request(scope)
            if (request.method, request.url.path) not in PUBLIC_ROUTES:
                try:
                    claims = verify_session_token(request, get_password_auth_config())
                    scope.setdefault("state", {})["aiae_jwt_claims"] = claims
                except DomainError as error:
                    headers = {"Cache-Control": "no-store"}
                    if error.status_code == 401:
                        headers["WWW-Authenticate"] = "Bearer"
                    response = JSONResponse(
                        status_code=error.status_code,
                        headers=headers,
                        content={
                            "success": False,
                            "message": error.message,
                            "data": None,
                            "status_code": error.status_code,
                        },
                    )
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)
