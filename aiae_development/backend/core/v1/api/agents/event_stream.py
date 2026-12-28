"""Replay authorized pages and return pooled connections before client I/O."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.notifications import signals
from model.api.v1.agent_run import AgentRunEventResponse
from model.api.v1.code_change import CodeEventResponse

Page = tuple[Sequence[AgentRunEventResponse | CodeEventResponse], bool, bool]


async def replay(
    request: Request,
    session: AsyncSession,
    key: str,
    after: int,
    fetch: Callable[[int], Awaitable[Page]],
    *,
    seconds: float,
    poll_interval: float,
) -> AsyncIterator[bytes]:
    """Reauthorize on every page. Drain the backlog before waiting for hints."""
    cursor = after
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    keepalive = loop.time() + 15
    with signals.subscribe(key) as changed:
        while loop.time() < deadline and not await request.is_disconnected():
            changed.clear()
            events, terminal, more = await fetch(cursor)
            await session.rollback()
            for event in events:
                cursor = event.sequence
                payload = event.model_dump_json()
                yield (
                    f"id: {cursor}\nevent: {event.event_type}\ndata: {payload}\n\n"
                ).encode()
            if terminal and not more:
                break
            if events and more:
                continue
            now = loop.time()
            if events:
                keepalive = now + 15
            elif now >= keepalive:
                yield b": keepalive\n\n"
                keepalive = now + 15
            # Recover missed notifications and reauthorize idle streams.
            interval = 5.0 if signals.connected else poll_interval
            try:
                await asyncio.wait_for(
                    changed.wait(), min(interval, deadline - now, keepalive - now)
                )
            except TimeoutError:
                continue
