"""Shared authentication middleware and token validation helpers.

The HTTP boundary validates signed sessions before API dispatch; domain services
continue to enforce current account, workspace and project access.
"""

from utils.v1.auth.middleware import (
    SESSION_COOKIE,
    AuthenticationMiddleware,
    check_browser_origin,
    verify_session_token,
)

__all__ = [
    "SESSION_COOKIE",
    "AuthenticationMiddleware",
    "check_browser_origin",
    "verify_session_token",
]
