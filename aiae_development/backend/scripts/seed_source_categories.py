"""Synchronize the controlled source-category reference values."""

import asyncio

from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from utils.v1.connections import database


async def seed_source_categories() -> None:
    await database.connect()
    try:
        async with database.session() as session:
            count = await SourceCategorySeedService.seed(session)
        print(f"Source categories synchronized: {count}")
    finally:
        await database.disconnect()


if __name__ == "__main__":
    asyncio.run(seed_source_categories())
