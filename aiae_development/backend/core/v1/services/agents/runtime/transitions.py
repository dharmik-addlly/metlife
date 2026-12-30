"""Node transitions and live progress for one execution.

Only the control state crosses a durable boundary. A writer, provider and resume
payload live for a single step and are never attached to a stored transition.
"""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from core.v1.services.agents.runtime.stage_time import stage_clock


class Admission(BaseModel):
    """Logical failure admitted for retry, independent of the changing write fence."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    id: str
    command: str
    error: str


class Transition(BaseModel):
    """One durable successor including the identity needed to reject stale writes."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    version: Literal[1] = 1
    id: str = Field(default_factory=lambda: str(uuid4()))
    thread: str
    command: str
    origin: str | None = None
    admission: Admission | None = None
    kind: Literal["started", "advanced", "waiting", "failed", "cancelled", "completed"]
    node: str | None
    values: dict[str, JsonValue]
    gate: dict[str, JsonValue] | None = None
    error: str | None = None


class Progress(BaseModel):
    """Reject non-JSON live payloads before they can reach a run stream."""

    model_config = ConfigDict(strict=True, extra="forbid")
    kind: Literal["workflow_progress", "workflow_observation", "chat_delta"]
    data: dict[str, JsonValue]


@dataclass(frozen=True, slots=True)
class Step:
    """Expose request dependencies and progress only to the running handler."""

    context: object
    name: str
    stream_writer: Callable[[dict], None]
    answer: dict | None
    publish: Callable[[dict], Awaitable[None]] | None = None


current_step: ContextVar[Step | None] = ContextVar("current_step", default=None)


class Pause(Exception):
    """Suspend a node before any action requiring a human decision."""

    def __init__(self, gate: dict) -> None:
        """Capture a validated gate description without the response."""
        self.gate = gate
        super().__init__("Input required")


async def execute_step(
    name: str,
    handler: Callable,
    values: dict,
    context: object,
    answer: dict | None,
    timeout: float,
) -> AsyncIterator[tuple[str, dict]]:
    """Drain progress in order and join the child before returning its session."""
    buffer: deque[tuple[Progress, asyncio.Future[None] | None]] = deque()
    space = asyncio.Event()
    ready = asyncio.Event()

    def emit(data: dict) -> None:
        """Buffer progress within a fixed per-step bound."""
        event = Progress(kind=data["kind"], data=data)
        if len(buffer) >= 4096:
            previous, ack = buffer[-1]
            if (
                ack is None
                and event.kind == previous.kind == "workflow_progress"
                and data.get("status") == "running"
                and {k: v for k, v in previous.data.items() if k != "message"}
                == {k: v for k, v in event.data.items() if k != "message"}
            ):
                buffer[-1] = (event, None)
                return
            raise BufferError("Agent event consumer is too slow")
        buffer.append((event, None))
        ready.set()

    async def publish(data: dict) -> None:
        """Wait for downstream acceptance before starting metered work."""
        event = Progress(kind=data["kind"], data=data)
        while len(buffer) >= 4096:
            space.clear()
            await space.wait()
        ack = asyncio.get_running_loop().create_future()
        buffer.append((event, ack))
        ready.set()
        await ack

    async def run() -> dict:
        """Scope the current writer and deadline to this child task."""
        step = Step(
            context,
            name,
            emit,
            answer,
            publish if getattr(context, "agent_run_id", None) is not None else None,
        )
        with current_step.set(step):
            async with asyncio.timeout(timeout), stage_clock():
                return await handler(values, step)

    task = asyncio.create_task(run(), name=name)
    task.add_done_callback(lambda _: ready.set())
    try:
        while True:
            await ready.wait()
            ready.clear()
            while buffer:
                event, ack = buffer.popleft()
                space.set()
                yield "custom", event.data
                if ack is not None and not ack.done():
                    ack.set_result(None)
            if task.done():
                yield "result", task.result()
                return
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
