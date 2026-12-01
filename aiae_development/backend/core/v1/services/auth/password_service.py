"""Authenticate provisioned workspace users with Argon2 passwords and short JWTs.

The browser uses an HttpOnly JWT cookie; API clients may use the returned Bearer
token. Every authenticated request rechecks current user and workspace assignments.
"""

import asyncio
from datetime import UTC, datetime
from time import time
from uuid import UUID

import jwt
from fastapi import Request
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import foundation_config
from config.v1.jwt_config import JWT_ALGORITHM, JWTConfig
from core.v1.services.auth.principal_service import AuthService
from model.api.v1.auth import CurrentPrincipal, LoginRequest, LoginResponse
from model.database.v1 import AccessAssignment, User, Workspace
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
    session: AsyncSession, payload: LoginRequest, settings: JWTConfig
) -> LoginResponse:
    """Verify credentials without revealing whether an account exists or has access."""
    key = settings.signing_key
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
    now = int(time())
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "nbf": now,
            "exp": now + settings.AUTH_JWT_TTL_SECONDS,
            "iss": settings.AUTH_JWT_ISSUER,
            "aud": settings.AUTH_JWT_AUDIENCE,
            "ver": user.password_version,
        },
        key,
        algorithm=JWT_ALGORITHM,
    )
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    return LoginResponse(
        access_token=token,
        expires_in=settings.AUTH_JWT_TTL_SECONDS,
        principal=principal,
    )


async def session_principal(
    request: Request, session: AsyncSession, settings: JWTConfig
) -> CurrentPrincipal:
    """Verify exact token claims, password version and current workspace access."""
    claims = getattr(request.state, "aiae_jwt_claims", None)
    if claims is None:
        claims = verify_session_token(request, settings)
    user_id = UUID(claims["sub"])
    user = await session.get(User, user_id)
    if not user or not user.password_hash or user.password_version != claims["ver"]:
        raise AuthenticationError("Session is invalid or expired. Sign in again.")
    return await AuthService(foundation_config).resolve_current_principal(
        session, user_id
    )
