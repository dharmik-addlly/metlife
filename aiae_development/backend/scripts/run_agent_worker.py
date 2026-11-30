"""Run the durable asynchronous AI workflow worker as a dedicated process.

The command connects application storage, PostgreSQL, and LangGraph once, then claims
renewable jobs until process shutdown leaves unfinished work available for recovery.
"""

import asyncio
import os
import socket
from contextlib import asynccontextmanager
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import agent_graph
from core.v1.services.agents.jobs import AgentRunWorker
from core.v1.storage.dependencies import get_artifact_storage
from utils.v1.connections import database

_provider = asynccontextmanager(get_ai_provider)


async def run() -> None:
    """Connect worker infrastructure and process durable commands until shutdown."""
    await database.connect()
    try:
        await database.check_connection()
        await agent_graph.connect()
        worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4().hex[:8]}"
        worker = AgentRunWorker(
            database,
            agent_graph,
            _provider,
            get_artifact_storage(),
            worker_id=worker_id,
            lease_seconds=agent_run_config.AIAE_AGENT_RUN_LEASE_SECONDS,
            poll_seconds=agent_run_config.AIAE_AGENT_RUN_POLL_SECONDS,
        )
        await worker.run_forever()
    finally:
        await agent_graph.disconnect()
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(run())
