"""Seed the fixed workspace and local development administrator.

This command runs one controlled backend setup operation and reports failures
through the normal application configuration.
"""

import asyncio

from config.v1.foundation_config import foundation_config
from core.v1.services.foundation import FoundationSeedService
from utils.v1.connections import database


async def seed_foundation() -> None:
    """Create required foundation records when they are missing."""
    await database.connect()
    try:
        async with database.session() as session:
            result = await FoundationSeedService.seed(session, foundation_config)
        action = "created" if result.created else "already present"
        print(f"Foundation {action}: workspace={foundation_config.AIAE_WORKSPACE_KEY}")
    finally:
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(seed_foundation())
