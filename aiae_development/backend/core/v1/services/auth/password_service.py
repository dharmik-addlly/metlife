"""Authenticate provisioned workspace users with Argon2 passwords and short JWTs.

The browser uses an HttpOnly JWT cookie; API clients may use the returned Bearer
token. Every authenticated request rechecks current user and workspace assignments.
"""

import asyncio
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from uuid import UUID, uuid4

import jwt
from fastapi import Request
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.auth_config import PasswordAuthConfig
from config.v1.foundation_config import foundation_config
from config.v1.jwt_config import JWT_ALGORITHM, JWTConfig
from core.v1.services.auth.principal_service import AuthService
from model.api.v1.auth import CurrentPrincipal, LoginRequest, LoginResponse
from model.database.v1 import AccessAssignment, RefreshSession, User, Workspace
from utils.v1.auth import (
    SESSION_COOKIE as SESSION_COOKIE,
)
from utils.v1.auth import (
    check_browser_origin as check_browser_origin,
)
from utils.v1.auth import (
    verify_session_token,
)
from utils.v1.enum import AssignmentStatus, UserStatus, WorkspaceStatus
from utils.v1.errors import AuthenticationError, BadRequestError, LoginRateLimitError

PASSWORDS = PasswordHash.recommended()
DUMMY_HASH = PASSWORDS.hash("aiae-nonexistent-account-timing-control")
_verification_slots = asyncio.BoundedSemaphore(4)


async def hash_password(password: str) -> str:
    """Hash a bounded valid password off the async request/event loop."""
    try:
        if not 8 <= len(password) <= 128:
            raise ValueError
        password.encode("utf-8")
    except (ValueError, UnicodeError) as error:
        raise BadRequestError(
            "Password must contain 8–128 valid Unicode characters."
        ) from error
    return await asyncio.to_thread(PASSWORDS.hash, password)


async def _verify_password(password: str, encoded: str) -> bool:
    """Keep admission occupied until the worker finishes, even after cancellation."""
    if _verification_slots.locked():
        raise LoginRateLimitError(retry_after=1)
    await _verification_slots.acquire()
    task = asyncio.create_task(asyncio.to_thread(PASSWORDS.verify, password, encoded))

    def release(completed: asyncio.Task[bool]) -> None:
        """Free the slot only after hashing ends and consume abandoned errors."""
        _verification_slots.release()
        if not completed.cancelled():
            completed.exception()

    task.add_done_callback(release)
    return await asyncio.shield(task)


async def login(
    session: AsyncSession, payload: LoginRequest, settings: PasswordAuthConfig
) -> tuple[LoginResponse, str]:
    """Verify credentials without revealing whether an account exists or has access."""
    users = (
        await session.scalars(
            select(User)
            .join(AccessAssignment, AccessAssignment.user_id == User.id)
            .join(Workspace, Workspace.id == AccessAssignment.workspace_id)
            .where(
                User.email == str(payload.email)
                if payload.email is not None
                else User.username == payload.username,
                User.status == UserStatus.ACTIVE,
                AccessAssignment.system_id.is_(None),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
                Workspace.workspace_key == foundation_config.AIAE_WORKSPACE_KEY,
                Workspace.environment == foundation_config.AIAE_WORKSPACE_ENVIRONMENT,
                Workspace.status == WorkspaceStatus.ACTIVE,
            )
            .distinct()
        )
    ).all()
    user = users[0] if len(users) == 1 else None
    encoded = user.password_hash if user and user.password_hash else DUMMY_HASH
    try:
        valid = await _verify_password(payload.password.get_secret_value(), encoded)
    except ValueError, PwdlibError:
        valid = False
    if not user or not user.password_hash or not valid:
        raise AuthenticationError("Invalid username, email or password.")
    try:
        principal = await AuthService(foundation_config).resolve_current_principal(
            session, user.id
        )
    except AuthenticationError as error:
        raise AuthenticationError("Invalid username, email or password.") from error
    now = datetime.now(UTC)
    refresh_token = token_urlsafe(32)
    refresh_session = RefreshSession(
        id=uuid4(),
        user_id=user.id,
        token_digest=sha256(refresh_token.encode()).hexdigest(),
        password_version=user.password_version,
        expires_at=now + timedelta(seconds=settings.AUTH_REFRESH_TTL_SECONDS),
    )
    result = LoginResponse(
        access_token=_access_token(user, refresh_session.id, settings),
        expires_in=settings.AUTH_JWT_TTL_SECONDS,
        principal=principal,
    )
    await session.execute(
        delete(RefreshSession).where(
            RefreshSession.user_id == user.id,
            RefreshSession.expires_at <= now,
        )
    )
    session.add(refresh_session)
    user.last_login_at = now
    await session.commit()
    return result, refresh_token


def _access_token(user: User, session_id: UUID, settings: JWTConfig) -> str:
    """Issue a short-lived token bound to a revocable browser session."""
    now = int(time())
    return jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "nbf": now,
            "exp": now + settings.AUTH_JWT_TTL_SECONDS,
            "iss": settings.AUTH_JWT_ISSUER,
            "aud": settings.AUTH_JWT_AUDIENCE,
            "ver": user.password_version,
            "sid": str(session_id),
        },
        settings.signing_key,
        algorithm=JWT_ALGORITHM,
    )


def _refresh_digest(token: str | None) -> str | None:
    """Derive the stored refresh-token digest without exposing the token."""
    if token is None or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return sha256(token.encode()).hexdigest()


async def refresh_access_token(
    session: AsyncSession, token: str | None, settings: JWTConfig
) -> str:
    """Renew access for a live browser session and current workspace member."""
    digest = _refresh_digest(token)
    error = "Session is invalid or expired. Sign in again."
    if digest is None:
        raise AuthenticationError(error)
    row = (
        await session.execute(
            select(RefreshSession, User)
            .join(User, User.id == RefreshSession.user_id)
            .where(
                RefreshSession.token_digest == digest,
                RefreshSession.expires_at > datetime.now(UTC),
                RefreshSession.password_version == User.password_version,
                User.password_hash.is_not(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise AuthenticationError(error)
    refresh_session, user = row
    await AuthService(foundation_config).resolve_current_principal(session, user.id)
    return _access_token(user, refresh_session.id, settings)


async def revoke_refresh_session(session: AsyncSession, token: str | None) -> None:
    """Revoke the named browser session, including any outstanding access JWTs."""
    digest = _refresh_digest(token)
    if digest is None:
        return
    await session.execute(
        delete(RefreshSession).where(RefreshSession.token_digest == digest)
    )
    await session.commit()


async def session_principal(
    request: Request, session: AsyncSession, settings: JWTConfig
) -> CurrentPrincipal:
    """Verify exact token claims, password version and current workspace access."""
    claims = getattr(request.state, "aiae_jwt_claims", None)
    if claims is None:
        claims = verify_session_token(request, settings)
    user_id = UUID(claims["sub"])
    query = select(User).where(User.id == user_id)
    if "sid" in claims:
        query = query.join(RefreshSession, RefreshSession.user_id == User.id).where(
            RefreshSession.id == UUID(claims["sid"]),
            RefreshSession.expires_at > datetime.now(UTC),
        )
    user = await session.scalar(query)
    if not user or not user.password_hash or user.password_version != claims["ver"]:
        raise AuthenticationError("Session is invalid or expired. Sign in again.")
    return await AuthService(foundation_config).resolve_current_principal(
        session, user_id
    )
