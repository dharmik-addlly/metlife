"""Bind the current signed session to FastAPI's authentication boundary.

The principal service owns account and workspace lookup and is re-exported here
for existing service consumers.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.auth_config import PasswordAuthConfig, get_password_auth_config
from core.v1.services.auth.password_service import session_principal
from core.v1.services.auth.principal_service import AuthService as AuthService
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

jwt_bearer = HTTPBearer(
    scheme_name="AIAEJWT",
    bearerFormat="JWT",
    auto_error=False,
    description=(
        "Sign in through the login API and paste data.access_token here. "
        "Browser clients can also authenticate with their HttpOnly session cookie."
    ),
)


async def get_current_principal(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[PasswordAuthConfig, Depends(get_password_auth_config)],
    _credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(jwt_bearer)],
) -> CurrentPrincipal:
    """Require a real JWT for HTTP access; never fall back to a development user."""
    return await session_principal(request, session, settings)
