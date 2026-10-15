"""Stable FastAPI dependency facade for AIAE agent graph orchestration."""

from core.v1.services.agents.graph_execution import AgentGraphRun
from core.v1.services.agents.graph_manager import AgentGraphManager

agent_graph = AgentGraphManager()


def get_agent_graph() -> AgentGraphManager:
    """Return the application-owned graph manager for FastAPI injection."""

    return agent_graph


__all__ = ["AgentGraphManager", "AgentGraphRun", "get_agent_graph"]
