"""Seed the fixed workspace and local development administrator."""

import asyncio

from config.v1.database import database
from config.v1.foundation_config import foundation_config
from core.v1.services.foundation_seed_service import FoundationSeedService


async def seed_foundation() -> None:
    await database.connect()
    try:
        async with database.session() as session:
            result = await FoundationSeedService.seed(session, foundation_config)
        action = "created" if result.created else "already present"
        print(
            f"Foundation {action}: "
            f"workspace={foundation_config.AIAE_WORKSPACE_KEY}"
        )
    finally:
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(seed_foundation())
