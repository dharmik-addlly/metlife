"""Native single-successor workflow controller.

Routes are assembled by trusted application code. A conditional head write
precedes execution and every next action, so a stale controller cannot advance.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing, suppress
from time import monotonic
from typing import Protocol

from core.v1.services.agents.runtime.budget import BudgetExhausted
from core.v1.services.agents.runtime.transitions import (
    Admission,
    Pause,
    Transition,
    execute_step,
)
from utils.v1.errors import ConflictError


class Store(Protocol):
    """Keep a single versioned execution head per thread."""

    async def read(self, thread: str) -> Transition | None:
        """Return an isolated snapshot of the latest committed head."""
        ...

    async def save(self, head: Transition, previous: str | None) -> None:
        """Replace only the expected predecessor or reject a stale writer."""
        ...


class MemoryStore:
    """In-process store with the same serialization and compare-and-swap rules."""

    def __init__(self) -> None:
        """Allocate storage private to this test session."""
        self.rows: dict[str, bytes] = {}

    async def read(self, thread: str) -> Transition | None:
        """Return an isolated snapshot of the latest committed head."""
        data = self.rows.get(thread)
        return Transition.model_validate_json(data) if data else None

    async def save(self, head: Transition, previous: str | None) -> None:
        """Replace only the expected predecessor or reject a stale writer."""
        old = await self.read(head.thread)
        if (old.id if old else None) != previous:
            raise ConflictError("The workflow has advanced.")
        self.rows[head.thread] = head.model_dump_json().encode()


class Routes:
    """A trusted registry of asynchronous handlers and deterministic transitions."""

    def __init__(self) -> None:
        """Start with no actions or transitions."""
        self.nodes: dict[str, Callable] = {}
        self.edges: dict[str, Callable] = {}

    def add_node(self, name: str, handler: Callable) -> None:
        """Register an action under a unique workflow name."""
        if name in self.nodes:
            raise ValueError(f"Duplicate node {name}")
        self.nodes[name] = handler

    def add_edge(self, name: str, target: str) -> None:
        """Register one unconditional successor."""
        self.add_conditional_edges(name, lambda _: target, {target: target})

    def add_conditional_edges(
        self, name: str, choose: Callable, targets: dict[str, str]
    ) -> None:
        """Allow only declared outcomes from this routing function."""
        if name in self.edges:
            raise ValueError(f"Duplicate route {name}")
        destinations = dict(targets)
        self.edges[name] = lambda state: destinations[choose(state)]

    def successor(self, name: str, state: dict) -> str | None:
        """Resolve an action or stop at the terminal route."""
        target = self.edges[name](state)
        if target == "__end__":
            return None
        if target not in self.nodes:
            raise ValueError(f"Unknown node {target}")
        return target


class Controller:
    """Own one serial stream per invocation without shared execution state."""

    def __init__(
        self,
        routes: Routes,
        store: Store,
        *,
        steps: int,
        seconds: float,
        validate: Callable[[dict], dict],
        describe_error: Callable[[BaseException], str],
        no_replay: frozenset[str] = frozenset(),
    ) -> None:
        """Bind the registered workflow, persistence and invocation limits."""
        self.describe_error = describe_error
        self.routes, self.store = routes, store
        self.steps, self.seconds = steps, seconds
        self.validate, self.no_replay = validate, no_replay

    async def run(
        self,
        thread: str,
        command: str,
        head: Transition | None,
        context: object,
        *,
        initial: dict | None = None,
        answer: dict | None = None,
    ) -> AsyncIterator[tuple[str, dict]]:
        """Claim a boundary and advance until completion, failure or a human gate."""
        deadline = monotonic() + self.seconds
        origin = None
        admission = None
        if initial is not None:
            values = self.validate({**(head.values if head else {}), **initial})
            node = self.routes.successor("__start__", values)
        else:
            if not head or not head.node or (head.gate is None) != (answer is None):
                raise ConflictError("The requested checkpoint is no longer active.")
            values, node = head.values, head.node
            if answer is None:
                origin = head.origin or head.command
                admission = head.admission
                if admission is None and head.error:
                    admission = Admission(
                        id=head.id, command=head.command, error=head.error
                    )
            if node in self.no_replay:
                raise ConflictError("Reconcile the external action before resuming.")

        async def publish(
            kind: str, *, gate: dict | None = None, error: str | None = None
        ) -> None:
            """Fence the next step with a fresh checkpoint identifier."""
            nonlocal head
            new = Transition(
                thread=thread,
                command=command,
                origin=origin,
                admission=admission if kind in {"started", "cancelled"} else None,
                kind=kind,
                node=node,
                values=values,
                gate=gate,
                error=error,
            )
            await self.store.save(new, head.id if head else None)
            head = new

        # Preserve a pending gate until its authorized decision succeeds.
        await publish("started", gate=head.gate if answer is not None else None)
        for index in range(self.steps + 1):
            if not node:
                return
            project_deadline = None
            try:
                remaining = deadline - monotonic()
                if remaining <= 0 or index == self.steps:
                    raise TimeoutError("Agent execution limit reached")
                if budget := getattr(context, "budget", None):
                    allowance = await budget.remaining(node)
                    project_deadline = monotonic() + allowance
                    remaining = min(remaining, allowance)
                stream = execute_step(
                    node,
                    self.routes.nodes[node],
                    dict(values),
                    context=context,
                    answer=answer,
                    timeout=remaining,
                )
                async with aclosing(stream):
                    async for mode, data in stream:
                        if mode == "custom":
                            yield mode, data
                        else:
                            delta = data
                merged = self.validate({**values, **delta})
                successor = self.routes.successor(node, merged)
            except Pause as pause:
                await publish("waiting", gate=pause.gate)
                yield "updates", {"__interrupt__": (pause.gate,)}
                return
            except BaseException as exc:
                if (
                    isinstance(exc, TimeoutError)
                    and project_deadline is not None
                    and monotonic() >= project_deadline
                ):
                    expired = BudgetExhausted("elapsed time")
                    with suppress(Exception):
                        await publish(
                            "failed", gate=head.gate, error=self.describe_error(expired)
                        )
                    raise expired from exc
                interrupted = isinstance(exc, (asyncio.CancelledError, GeneratorExit))
                kind = "cancelled" if interrupted else "failed"
                with suppress(Exception):
                    await publish(kind, gate=head.gate, error=self.describe_error(exc))
                raise
            origin = None
            previous = node
            node, values, answer = successor, merged, None
            await publish("advanced" if node else "completed")
            yield "updates", {previous: delta}
