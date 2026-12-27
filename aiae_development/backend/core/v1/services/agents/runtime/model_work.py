"""Coordinate concurrent structured model calls within one authorized workflow.

Only identical requests inside the same node and recovery scope may share work.
The caller owns validation, durable checkpoints, and all changes to project state.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, replace
from random import uniform

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from utils.v1.errors import ProviderUnavailableError

# A speculative draft shares the worker and project budget with its caller.
# Count its retries separately, even when both use the same review schema.
preparation_scope: ContextVar[str | None] = ContextVar(
    "preparation_scope", default=None
)


class PendingPreparations:
    """Keep admitted work inside the owning worker's provider and journal lifetime."""

    def __init__(self) -> None:
        self.tasks: dict[str, asyncio.Task] = {}
        self.events: list[dict] = []

    async def drain(self, *, completed: bool) -> None:
        if not self.tasks:
            return
        tasks = list(self.tasks.values())
        try:
            if completed:
                await asyncio.wait(tasks, timeout=45)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


pending_preparations: ContextVar[PendingPreparations | None] = ContextVar(
    "pending_preparations", default=None
)


def defer_preparation(task: asyncio.Task) -> bool:
    """Transfer an unfinished preparation to the worker, if it owns the stream."""
    pending = pending_preparations.get()
    if pending is None or task.done() or not task.get_name().startswith("prepare_"):
        return False
    if task.get_name() in pending.tasks:
        return False
    pending.tasks[task.get_name()] = task
    return True


@dataclass
class _PendingCall:
    """A running request and the metadata needed to record its usage."""

    task: asyncio.Task[AIResult]
    readers: int = 0
    counted: bool = False


class ModelWork:
    """Own in-flight calls only. A later request always gets a fresh response."""

    def __init__(self) -> None:
        """Keep in-flight requests private to the observed provider instance."""
        self._calls: dict[tuple, _PendingCall] = {}
        # Only a count survives completion. A later standalone request starts
        # from the new count and cannot inherit a previous batch's retry.
        self._completed: dict[tuple[str, str | None], int] = {}

    async def _invoke(
        self,
        scope: tuple[str, str | None],
        completed: int,
        request: AIRequest,
        send: Callable[[AIRequest], Awaitable[AIResult]],
    ) -> AIResult:
        """Recover one interrupted member of a batch without restarting its peers."""
        try:
            result = await send(request)
        except ProviderUnavailableError as exc:
            if request.recovery:
                raise
            peer_finished = self._completed.get(scope, 0) > completed
            if exc.error_code == "provider_timeout":
                # Only recover the straggler when a peer succeeded. Keep
                # explicit per-request deadlines and avoid retrying outages.
                if request.timeout_seconds is not None or not peer_finished:
                    raise
            elif exc.error_code != "provider_unavailable" or not (
                peer_finished
                or any(
                    key[0] == scope
                    and op.task is not asyncio.current_task()
                    and not op.task.done()
                    for key, op in self._calls.items()
                )
            ):
                raise
            # Release workflow and worker slots during backoff. Re-enter
            # normal admission and metering, including the recovery limit.
            await asyncio.sleep(uniform(1, 2))
            result = await send(replace(request, recovery=True))
        self._completed[scope] = self._completed.get(scope, 0) + 1
        return result

    async def run(
        self,
        node: str,
        request: AIRequest,
        send: Callable[[AIRequest], Awaitable[AIResult]],
    ) -> AIResult:
        """Isolate readers and allow cancellation without abandoning other callers."""
        scope = (node, request.recovery_task)
        key = (scope, request.work_key())
        pending = self._calls.get(key)
        if pending is None or pending.task.done():
            pending = _PendingCall(
                asyncio.create_task(
                    self._invoke(scope, self._completed.get(scope, 0), request, send)
                )
            )
            self._calls[key] = pending
        pending.readers += 1
        try:
            result = await asyncio.shield(pending.task)
            # Callers validate and normalize outputs independently. Charge only
            # the first surviving consumer, even if the original caller cancelled.
            if pending.counted:
                return result.shared_copy()
            pending.counted = True
            return (
                replace(result, output=deepcopy(result.output))
                if pending.readers > 1
                else result
            )
        finally:
            pending.readers -= 1
            if not pending.readers:
                if self._calls.get(key) is pending:
                    del self._calls[key]
                if not pending.task.done():
                    pending.task.cancel()
                    await asyncio.gather(pending.task, return_exceptions=True)
                elif not pending.task.cancelled():
                    # The last reader can be cancelled as a failed call finishes.
                    # Retrieve that exception even if shield never delivered it.
                    pending.task.exception()
