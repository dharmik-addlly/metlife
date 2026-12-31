"""Finish an owned operation before releasing resources on cancellation.

Shielding alone lets the caller exit while the task still uses its database
session or file handle. Shared jobs have a separate lifetime and must not use this.
"""

import asyncio
from collections.abc import Coroutine
from typing import Any


async def finish_before_cancel[T](operation: Coroutine[Any, Any, T]) -> T:
    """Drain the operation even on repeated cancellation, then propagate the stop."""
    pending = asyncio.create_task(operation)
    cancellation = None
    while True:
        try:
            result = await asyncio.shield(pending)
            break
        except asyncio.CancelledError as exc:
            if pending.cancelled():
                raise
            cancellation = exc
    if cancellation is not None:
        raise cancellation
    return result
