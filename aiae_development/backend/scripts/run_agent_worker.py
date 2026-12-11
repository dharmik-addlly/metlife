"""Run the durable asynchronous AI workflow worker as a dedicated process.

The command connects application storage, PostgreSQL, and LangGraph once, then claims
renewable jobs until process shutdown leaves unfinished work available for recovery.
"""

import asyncio
import logging
import os
import socket
from contextlib import asynccontextmanager
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.build_config import BuildConfig
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import agent_graph
from core.v1.services.agents.jobs import AgentRunWorker
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.build.checkpoint import expire_persisted_workspaces
from core.v1.storage.dependencies import get_artifact_storage
from utils.v1.connections import database

_provider = asynccontextmanager(get_ai_provider)
logger = logging.getLogger(__name__)


async def _sweep_build_scratch(settings: BuildConfig) -> None:
    """Sweep eligible scratch at startup and hourly when retention is configured."""
    days = settings.AIAE_BUILD_SCRATCH_RETENTION_DAYS
    if days is None:
        return
    while True:
        removed = await asyncio.to_thread(
            expire_persisted_workspaces, settings.AIAE_BUILD_ROOT, days
        )
        if removed:
            logger.info("Expired %d persisted Build workspaces.", removed)
        await asyncio.sleep(3600)


async def run() -> None:
    """Connect worker infrastructure and process durable commands until shutdown."""
    # Several stages first use this document only after a draft has failed review.
    # Load it into the process cache before any job can spend a model request.
    render_prompt("interactive_prototype/draft_cache_messages", "guidance_otherwise")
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
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(_sweep_build_scratch(BuildConfig()))
            await worker.run_forever()
    finally:
        await agent_graph.disconnect()
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(run())
