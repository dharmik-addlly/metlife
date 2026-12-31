"""Coordinate concurrent structured model calls within one authorized workflow.

Only identical requests inside the same node and recovery scope may share work.
The caller owns validation, durable checkpoints, and all changes to project state.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextvars import Context, ContextVar
from copy import deepcopy
from dataclasses import dataclass, replace
from random import uniform
from typing import TYPE_CHECKING
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AIResult
from utils.v1.errors import ProviderUnavailableError

if TYPE_CHECKING:
    from core.v1.services.lifecycle.evidence_service import ApprovedEvidence

# A speculative draft shares the worker and project budget with its caller.
# Count its retries separately, even when both use the same review schema.
preparation_scope: ContextVar[str | None] = ContextVar(
    "preparation_scope", default=None
)
logical_request: ContextVar[str | None] = ContextVar("logical_request", default=None)


class PendingPreparations:
    """Keep admitted work inside the owning worker's provider and journal lifetime."""

    grace_seconds = 45

    def __init__(
        self,
        start_contract: Callable[[ApprovedEvidence, PendingPreparations], asyncio.Task]
        | None = None,
        *,
        start_synthetic: Callable[..., Awaitable[asyncio.Task | None]] | None = None,
    ) -> None:
        """Track active preparations and their deferred progress events."""
        self.tasks: dict[str, asyncio.Task] = {}
        self.mapping: tuple[str, asyncio.Task[AIResult]] | None = None
        self.events: list[dict] = []
        self.start_contract = start_contract
        self.start_synthetic = start_synthetic

    def release_planning(self) -> None:
        """Release the Planning command while its worker finishes admitted calls."""
        if self.start_contract is None:
            return
        task = self.tasks.pop("prepare_build_contract", None)
        if task is not None and not task.done():
            timer = asyncio.get_running_loop().call_later(
                self.grace_seconds, task.cancel, context=Context()
            )
            task.add_done_callback(lambda _: timer.cancel(), context=Context())

    async def drain(self, *, completed: bool) -> None:
        """Bound the final wait and cancel any remaining speculative work."""
        if self.mapping is not None:
            _, task = self.mapping
            self.mapping = None
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if not self.tasks:
            return
        tasks = list(self.tasks.values())
        try:
            if completed:
                await asyncio.wait(tasks, timeout=self.grace_seconds)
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
        """Link recovery attempts to one logical request across slot releases."""
        with logical_request.set(str(uuid4())):
            return await self._attempt(scope, completed, request, send)

    async def _attempt(
        self,
        scope: tuple[str, str | None],
        completed: int,
        request: AIRequest,
        send: Callable[[AIRequest], Awaitable[AIResult]],
    ) -> AIResult:
        """Retry one transient failure outside the model and worker slots."""
        try:
            result = await send(request)
        except ProviderUnavailableError as exc:
            if (
                request.timeout_seconds is not None
                or exc.retry_stopped
                or exc.retry_after_seconds > 5
            ):
                raise
            peer_finished = self._completed.get(scope, 0) > completed
            # A repaired batch can lose one response before any frames arrive.
            # Retry just that member while its completed peers remain available.
            # A semantic retry, a stalled stream or an isolated request must
            # still return to its caller. Admission checks the shared budget.
            if request.recovery and not (
                request.recovery_task and exc.first_frame_timeout and peer_finished
            ):
                raise
            # Without a transport diagnosis, require evidence of a healthy peer.
            peer_available = peer_finished or any(
                key[0] == scope
                and op.task is not asyncio.current_task()
                and not op.task.done()
                for key, op in self._calls.items()
            )
            if not (
                exc.retry_locally
                or (exc.error_code == "provider_timeout" and peer_finished)
                or (exc.error_code == "provider_unavailable" and peer_available)
            ):
                raise
            if request.split_on_first_frame_timeout and exc.first_frame_timeout:
                # The caller can split this review without losing a verdict.
                # Keep the same retry eligibility and backoff as transport retry.
                await asyncio.sleep(max(exc.retry_after_seconds, uniform(1, 2)))
                exc.retry_locally = True
                raise
            # Release workflow and worker slots during backoff. Re-enter
            # normal admission and metering, including the recovery limit.
            await asyncio.sleep(max(exc.retry_after_seconds, uniform(1, 2)))
            result = await send(replace(request, recovery=True))
        self._completed[scope] = self._completed.get(scope, 0) + 1
        return result

    async def run(
        self,
        node: str,
        request: AIRequest,
        send: Callable[[AIRequest], Awaitable[AIResult]],
        *,
        share: bool = True,
        on_shared: Callable[[], None] | None = None,
    ) -> AIResult:
        """Isolate readers and allow cancellation without abandoning other callers."""
        scope = (node, request.recovery_task)
        if not share:
            # A chat stream belongs to its single subscriber. A visible answer
            # permanently stops recovery, even if the terminal frame is lost.
            return await self._invoke(
                scope, self._completed.get(scope, 0), request, send
            )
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
                if on_shared is not None:
                    on_shared()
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
