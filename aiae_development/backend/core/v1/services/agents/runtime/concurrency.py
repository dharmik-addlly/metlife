"""Run independent calls that must succeed together.

Preserve input order and drain active jobs before another workflow attempt starts.
"""

import asyncio
from collections.abc import Callable, Coroutine, Iterable

from config.v1.metiq_config import gemini_config


async def gather_ordered[T](calls: Iterable[Coroutine[object, object, T]]) -> list[T]:
    """Return results in input order, draining siblings before propagating a failure."""
    tasks = []
    try:
        for call in calls:
            tasks.append(asyncio.create_task(call))
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


async def run_independent[T](
    jobs: Iterable[Callable[[], Coroutine[object, object, T]]],
    *,
    limit: int | None = None,
) -> list[T]:
    """Start ready jobs as slots free up. Preserve input order and task-local state."""
    width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY if limit is None else limit
    if width < 1:
        raise ValueError("Concurrency must be positive")
    pending = enumerate(jobs)
    running: dict[asyncio.Task[T], int] = {}
    results: dict[int, T] = {}
    try:
        while True:
            while len(running) < width:
                item = next(pending, None)
                if item is None:
                    break
                index, job = item
                running[asyncio.create_task(job())] = index
            if not running:
                return [results[i] for i in range(len(results))]
            done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                results[running.pop(task)] = task.result()
    finally:
        for task in running:
            task.cancel()
        if running:
            await asyncio.gather(*running, return_exceptions=True)
