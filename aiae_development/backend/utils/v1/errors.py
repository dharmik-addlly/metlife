"""Application-specific exception types."""


class InternalServerException(Exception):
    """Raise when an internal server error should be returned."""

    def __init__(self, message: str | None = None) -> None:
        self.message = message
        super().__init__(message)


class DomainError(Exception):
    """Expected application error safe to expose through the API."""

    status_code = 500

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class BadRequestError(DomainError):
    status_code = 400


class AuthenticationError(DomainError):
    status_code = 401


class AuthorizationError(DomainError):
    status_code = 403


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class ProviderUnavailableError(DomainError):
    """Safe provider failure with an internal operational code."""

    status_code = 503

    def __init__(self, error_code: str) -> None:
        self.error_code = error_code
        super().__init__("AI provider is temporarily unavailable.")
