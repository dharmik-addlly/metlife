"""Adapt native checkpoints to the existing lifecycle and review interface.

The application owns operation names and allowed state fields. The controller
only knows how to run a registered step, suspend it and publish its successor.
"""

from collections.abc import AsyncIterator
from contextlib import aclosing

from langgraph.types import Command

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.graph.boundary import Snapshot, snapshot, validate
from core.v1.services.agents.graph.definition import register_routes
from core.v1.services.agents.graph.validation import graph_config
from core.v1.services.agents.runtime.controller import Controller, Routes, Store
from core.v1.services.agents.runtime.state import AgentRuntimeContext
from core.v1.services.agents.runtime.transitions import Transition
from utils.v1.errors import ConflictError, MappingRevisionRequired


class NativeGraph:
    """Bind native dispatch to the AIAE workflow facade."""

    def __init__(self, controller: Controller) -> None:
        """Bind this adapter to its execution dependencies."""
        self.controller = controller

    def _check(self, config: dict, head: Transition | None) -> None:
        """Require the expected thread and optional checkpoint fence."""
        options = config["configurable"]
        if options.get("checkpoint_id") and (
            not head or options.get("fence", options["checkpoint_id"]) != head.id
        ):
            raise ConflictError("The workflow has advanced.")
        if (
            head
            and graph_config(head.values)["configurable"]["thread_id"]
            != options["thread_id"]
        ):
            raise ConflictError("The workflow scope has changed.")

    async def aget_state(self, config: dict) -> Snapshot:
        """Read the latest outcome, including after consuming a pinned gate."""
        return snapshot(
            await self.controller.store.read(config["configurable"]["thread_id"])
        )

    async def aupdate_state(self, config: dict, values: dict, *, as_node: str) -> dict:
        """Reopen an authorized manual edit at the next review gate."""
        head = await self.controller.store.read(config["configurable"]["thread_id"])
        return await self.update_from(head, config, values, as_node=as_node)

    async def update_from(
        self, head: Transition | None, config: dict, values: dict, *, as_node: str
    ) -> dict:
        """Fence manual edits against the same snapshot that established ownership."""
        self._check(config, head)
        if not head:
            raise ConflictError("Missing workflow for manual review.")
        updated = validate({**head.values, **values})
        new = Transition(
            thread=head.thread,
            command=config.get("metadata", {}).get(
                "aiae_workflow_correlation_id", head.command
            ),
            kind="advanced",
            node=self.controller.routes.successor(as_node, updated),
            values=updated,
        )
        await self.controller.store.save(new, head.id)
        return snapshot(new).config

    async def astream(
        self,
        value: dict | Command | None,
        *,
        config: dict,
        context: AgentRuntimeContext,
        stream_mode: list[str],
    ) -> AsyncIterator:
        """Stream progress and updates in execution order, closing on disconnect."""
        thread = config["configurable"]["thread_id"]
        head = await self.controller.store.read(thread)
        async with aclosing(
            self.stream_from(head, value, config, context, stream_mode)
        ) as stream:
            async for item in stream:
                yield item

    async def stream_from(
        self,
        head: Transition | None,
        value: dict | Command | None,
        config: dict,
        context: AgentRuntimeContext,
        stream_mode: list[str],
    ) -> AsyncIterator:
        """Consume the head fetched by the owner query without a second round trip."""
        thread = config["configurable"]["thread_id"]
        self._check(config, head)
        initial = value if isinstance(value, dict) else None
        answer = value.resume if initial is None and value is not None else None
        if initial is not None:
            if graph_config(initial)["configurable"]["thread_id"] != thread:
                raise ConflictError("Incorrect conversation thread.")
            if head and any(
                head.values[k] != initial[k]
                for k in (
                    "system_id",
                    "workspace_id",
                    "system_version_id",
                    "conversation_id",
                )
            ):
                raise ConflictError("The workflow scope has changed.")
        stream = self.controller.run(
            thread,
            str(context.correlation_id),
            head,
            context,
            initial=initial,
            answer=answer,
        )
        async with aclosing(stream):
            async for mode, data in stream:
                if mode in stream_mode:
                    yield mode, data

    async def ainvoke(
        self,
        value: dict | Command | None,
        *,
        config: dict,
        context: AgentRuntimeContext,
    ) -> dict:
        """Execute through the next durable boundary and collect its state."""
        head = await self.controller.store.read(config["configurable"]["thread_id"])
        return await self.invoke_from(head, value, config, context)

    async def invoke_from(
        self,
        head: Transition | None,
        value: dict | Command | None,
        config: dict,
        context: AgentRuntimeContext,
    ) -> dict:
        """Start from the routed snapshot and read back the published result."""
        async with aclosing(
            self.stream_from(head, value, config, context, [])
        ) as stream:
            async for _ in stream:
                pass
        state = await self.aget_state(config)
        return {**state.values, "__interrupt__": state.interrupts}


def describe_error(error: BaseException) -> str:
    """Retain only the verified ER blocker needed by mapping repair."""
    return (
        repr(error)
        if isinstance(error, MappingRevisionRequired)
        else type(error).__name__
    )


def native_graph(store: Store) -> NativeGraph:
    """Load the same stage and approval routes as existing conversations."""
    routes = Routes()
    register_routes(routes)
    return NativeGraph(
        Controller(
            routes,
            store,
            steps=agent_run_config.AIAE_AGENT_MAX_STEPS,
            seconds=agent_run_config.AIAE_AGENT_TIMEOUT_SECONDS,
            validate=validate,
            describe_error=describe_error,
            no_replay=frozenset({"build_delivery"}),
        )
    )
