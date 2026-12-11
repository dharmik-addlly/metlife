"""Exercise recipient isolation and PostgreSQL commit-aware live delivery."""

import asyncio
import unittest
from contextlib import aclosing
from uuid import uuid4

import asyncpg
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.database_config import db_config
from core.v1.services.notifications.live import (
    CHANNEL,
    NotificationSignals,
    recipient_key,
    signal_recipient,
)


class NotificationLiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_refresh_events_only_reach_the_matching_recipient(self):
        hub = NotificationSignals()
        workspace, user = uuid4(), uuid4()
        key = recipient_key(workspace, user)
        async with aclosing(hub.stream(key, duration=3)) as stream:
            self.assertIn("event: notifications-changed", await anext(stream))
            next_event = asyncio.create_task(anext(stream))
            hub.received(None, 0, CHANNEL, recipient_key(uuid4(), user))
            hub.received(None, 0, CHANNEL, recipient_key(workspace, uuid4()))
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(asyncio.shield(next_event), timeout=0.05)
            hub.received(None, 0, CHANNEL, key)
            self.assertIn("event: notifications-changed", await next_event)

    async def test_postgres_does_not_push_a_rolled_back_change(self):
        hub = NotificationSignals()
        workspace, user = uuid4(), uuid4()
        listener = await asyncpg.connect(
            db_config.get_psycopg_connection_string(),
            **db_config.asyncpg_connect_args,
        )
        engine = create_async_engine(db_config.get_database_url())
        try:
            await listener.add_listener(CHANNEL, hub.received)
            with hub.subscribe(recipient_key(workspace, user)) as changed:
                async with AsyncSession(engine) as session:
                    await signal_recipient(session, workspace, user)
                    self.assertFalse(changed.is_set())
                    await session.rollback()
                    with self.assertRaises(TimeoutError):
                        await asyncio.wait_for(changed.wait(), timeout=0.05)
                    await signal_recipient(session, workspace, user)
                    await session.commit()
                    await asyncio.wait_for(changed.wait(), timeout=3)
        finally:
            await listener.close()
            await engine.dispose()
