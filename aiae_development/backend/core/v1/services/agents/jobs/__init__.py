"""Public interface for durable asynchronous agent command execution.

API routes submit and inspect runs through AgentRunService, while the dedicated worker
uses AgentRunWorker to claim commands and execute the existing governed workflow.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.v1.services.agents.jobs.worker import AgentRunWorker

from core.v1.services.agents.jobs.service import AgentRunService

__all__ = ["AgentRunService", "AgentRunWorker"]


def __getattr__(name: str) -> type[AgentRunWorker]:
    """Load the graph only for consumers that execute commands."""
    if name == "AgentRunWorker":
        from core.v1.services.agents.jobs.worker import AgentRunWorker

        return AgentRunWorker
    raise AttributeError(name)
