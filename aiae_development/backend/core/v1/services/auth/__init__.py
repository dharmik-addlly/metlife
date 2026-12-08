"""Public authentication service interface.

API routes import authentication dependencies and services from this stable package
interface. Principal lookup and JWT authentication live in separate modules.
"""

from core.v1.services.auth.auth_service import (
    AuthService,
    get_current_principal,
)
from core.v1.services.auth.login_admission import admit_login
from core.v1.services.auth.password_service import (
    SESSION_COOKIE,
    check_browser_origin,
    hash_password,
    login,
    refresh_access_token,
    revoke_refresh_session,
)

__all__ = [
    "AuthService",
    "get_current_principal",
    "SESSION_COOKIE",
    "admit_login",
    "check_browser_origin",
    "hash_password",
    "login",
    "refresh_access_token",
    "revoke_refresh_session",
]
