"""Request-scoped identifiers shared by audit-producing services.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from uuid import UUID, uuid4

from starlette.requests import Request


def get_request_correlation_id(request: Request) -> UUID:
    """Return request correlation identifier."""
    request_id = getattr(request.state, "request_id", None)
    if request_id is None:
        return uuid4()
    try:
        return UUID(str(request_id))
    except ValueError:
        return uuid4()
