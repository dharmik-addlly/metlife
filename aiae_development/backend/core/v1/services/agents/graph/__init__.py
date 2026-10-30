"""Stable FastAPI dependency facade for AIAE agent graph orchestration.

Callers use this module to obtain the graph manager without depending on its internal
construction or checkpoint code. It also owns the application-wide graph dependency and
shutdown hook.
"""

from core.v1.services.agents.graph.execution import AgentGraphRun
from core.v1.services.agents.graph.manager import AgentGraphManager

agent_graph = AgentGraphManager()


def get_agent_graph() -> AgentGraphManager:
    """Return the application-owned graph manager for FastAPI injection."""

    return agent_graph


__all__ = ["AgentGraphManager", "AgentGraphRun", "get_agent_graph"]
