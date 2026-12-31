"""Public GitHub connection service boundary for browser and webhook APIs.

The existing project authorization rules remain authoritative. Only verified
installation metadata is persisted; signing keys and access tokens stay server-side.
"""

from core.v1.services.github.authorization import authorize, complete
from core.v1.services.github.branch_review import (
    SHA_PATTERN,
    ReviewRepository,
    review_repository,
)
from core.v1.services.github.connections import bind, disconnect, repositories, status
from core.v1.services.github.delivery import deliver_build, delivery_status
from core.v1.services.github.flows import begin, cookie_name, flow_status, setup
from core.v1.services.github.pat import connect_pat
from core.v1.services.github.task_delivery import TaskBuildReader
from core.v1.services.github.webhooks import receive


class GitHubService:
    """Expose the supported project connection lifecycle without transport concerns."""

    begin = staticmethod(begin)
    setup = staticmethod(setup)
    authorize = staticmethod(authorize)
    complete = staticmethod(complete)
    status = staticmethod(status)
    flow_status = staticmethod(flow_status)
    repositories = staticmethod(repositories)
    bind = staticmethod(bind)
    disconnect = staticmethod(disconnect)
    receive = staticmethod(receive)
    cookie_name = staticmethod(cookie_name)
    connect_pat = staticmethod(connect_pat)


__all__ = [
    "SHA_PATTERN",
    "GitHubService",
    "ReviewRepository",
    "TaskBuildReader",
    "deliver_build",
    "delivery_status",
    "review_repository",
]
