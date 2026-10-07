"""Application-specific exception types."""


class InternalServerException(Exception):
    """Raise when an internal server error should be returned."""

    def __init__(self, message: str | None = None) -> None:
        self.message = message
        super().__init__(message)
