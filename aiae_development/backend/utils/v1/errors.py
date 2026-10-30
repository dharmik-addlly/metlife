"""Application-specific exception types.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""


class InternalServerException(Exception):
    """Raise when an internal server error should be returned."""

    def __init__(self, message: str | None = None) -> None:
        """Initialize the internal server exception with its required dependencies."""
        self.message = message
        super().__init__(message)


class DomainError(Exception):
    """Expected application error safe to expose through the API."""

    status_code = 500

    def __init__(self, message: str) -> None:
        """Initialize the domain error with its required dependencies."""
        self.message = message
        super().__init__(message)


class BadRequestError(DomainError):
    """Report a bad request error failure with a stable backend meaning."""

    status_code = 400


class AuthenticationError(DomainError):
    """Report a authentication error failure with a stable backend meaning."""

    status_code = 401


class AuthorizationError(DomainError):
    """Report a authorization error failure with a stable backend meaning."""

    status_code = 403


class NotFoundError(DomainError):
    """Report a not found error failure with a stable backend meaning."""

    status_code = 404


class ConflictError(DomainError):
    """Report a conflict error failure with a stable backend meaning."""

    status_code = 409


class ProviderUnavailableError(DomainError):
    """Safe provider failure with an internal operational code."""

    status_code = 503

    def __init__(self, error_code: str) -> None:
        """Initialize the provider unavailable error with its required dependencies."""
        self.error_code = error_code
        super().__init__("AI provider is temporarily unavailable.")
