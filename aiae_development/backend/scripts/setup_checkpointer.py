"""Prepare LangGraph checkpoint tables during deployment, before serving traffic."""

import asyncio

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from config.v1.database_config import db_config


async def setup_checkpointer() -> None:
    """Apply the checkpointer's own versioned schema migrations once."""
    async with AsyncPostgresSaver.from_conn_string(
        db_config.get_psycopg_connection_string()
    ) as saver:
        await saver.setup()


if __name__ == "__main__":
    asyncio.run(setup_checkpointer())
