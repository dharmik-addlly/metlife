"""Request-scoped identifiers shared by audit-producing services."""

from uuid import UUID, uuid4

from starlette.requests import Request


def get_request_correlation_id(request: Request) -> UUID:
    request_id = getattr(request.state, "request_id", None)
    if request_id is None:
        return uuid4()
    try:
        return UUID(str(request_id))
    except ValueError:
        return uuid4()
