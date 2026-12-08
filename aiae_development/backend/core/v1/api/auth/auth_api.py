"""Username or email/password login and current JWT identity endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.api_config import api_config
from config.v1.auth_config import PasswordAuthConfig, get_password_auth_config
from config.v1.foundation_config import foundation_config
from core.v1.services.auth import (
    SESSION_COOKIE,
    AuthService,
    admit_login,
    check_browser_origin,
    get_current_principal,
    login,
    refresh_access_token,
    revoke_refresh_session,
)
from model.api.v1 import APIResponse
from model.api.v1.auth import (
    CurrentPrincipal,
    CurrentUserResponse,
    LoginRequest,
    LoginResponse,
)
from utils.v1.auth.middleware import REFRESH_COOKIE
from utils.v1.connections import get_db

router = APIRouter()
REFRESH_PATH = api_config.API_VER_STR_V1.rstrip("/") + "/auth"


def _set_access_cookie(
    response: Response, token: str, settings: PasswordAuthConfig
) -> None:
    """Set the short-lived access cookie and prevent caching of its response."""
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.AUTH_JWT_TTL_SECONDS,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=api_config.API_VER_STR_V1,
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/login", response_model=APIResponse[LoginResponse])
async def sign_in(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[PasswordAuthConfig, Depends(get_password_auth_config)],
) -> APIResponse[LoginResponse]:
    """Verify account credentials and set a short-lived HttpOnly JWT cookie."""
    check_browser_origin(request)
    admit_login(request, payload)
    data, refresh_token = await login(session, payload, settings)
    _set_access_cookie(response, data.access_token, settings)
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=settings.AUTH_REFRESH_TTL_SECONDS,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=REFRESH_PATH,
    )
    return APIResponse(success=True, message="Signed in.", data=data, status_code=200)


@router.post("/refresh", response_model=APIResponse[None])
async def refresh_session(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[PasswordAuthConfig, Depends(get_password_auth_config)],
) -> APIResponse[None]:
    """Renew the access cookie using a valid browser refresh session."""
    check_browser_origin(request)
    token = await refresh_access_token(
        session, request.cookies.get(REFRESH_COOKIE), settings
    )
    _set_access_cookie(response, token, settings)
    return APIResponse(
        success=True, message="Session renewed.", data=None, status_code=200
    )


@router.post("/logout")
async def sign_out(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[PasswordAuthConfig, Depends(get_password_auth_config)],
) -> APIResponse[None]:
    """Clear the browser cookie even when its short-lived session has expired."""
    check_browser_origin(request)
    await revoke_refresh_session(session, request.cookies.get(REFRESH_COOKIE))
    for cookie, path in (
        (SESSION_COOKIE, api_config.API_VER_STR_V1),
        (REFRESH_COOKIE, REFRESH_PATH),
    ):
        response.delete_cookie(
            cookie,
            path=path,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )
    response.headers["Cache-Control"] = "no-store"
    return APIResponse(success=True, message="Signed out.", data=None, status_code=200)


@router.get(
    "/me",
    response_model=APIResponse[CurrentUserResponse],
    status_code=status.HTTP_200_OK,
)
async def get_current_user(
    response: Response,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[CurrentUserResponse]:
    """Return the signed-in user and their accessible system count."""
    response.headers["Cache-Control"] = "no-store"
    system_count = await AuthService(foundation_config).count_accessible_systems(
        session, principal
    )
    return APIResponse(
        success=True,
        message="Current user loaded.",
        data=CurrentUserResponse(
            principal=principal,
            accessible_system_count=system_count,
        ),
        status_code=status.HTTP_200_OK,
    )
