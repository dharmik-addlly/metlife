"""Persist controller transitions in short transactions independent of node work.

Serialize competing writes by head identity. Existing legacy threads retain
their original executor even after the default changes during rollout.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, aclosing
from uuid import UUID

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot
from sqlalchemy import literal, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.claim import current_claim, require_claim
from core.v1.services.agents.graph.boundary import Snapshot, snapshot
from core.v1.services.agents.graph.native import NativeGraph, native_graph
from core.v1.services.agents.runtime.state import AgentRuntimeContext
from core.v1.services.agents.runtime.transitions import Transition
from model.database.v1 import AgentHead
from utils.v1.connections import database
from utils.v1.errors import ConflictError


class PostgresStore:
    """Use the application pool and enforced workspace policy for each head."""

    def __init__(
        self,
        session_factory: Callable[
            [], AbstractAsyncContextManager[AsyncSession]
        ] = database.session,
    ) -> None:
        """Inject the short-lived SQLAlchemy session factory."""
        self.session = session_factory

    async def read(self, thread: str) -> Transition | None:
        """Check stored scope and identity before yielding a durable head."""
        async with self.session() as session:
            row = await session.get(AgentHead, thread)
            return self.decode(thread, row)

    @staticmethod
    def decode(thread: str, row: AgentHead | None) -> Transition | None:
        """Verify the JSON projection against the indexed workspace and version."""
        if row is None:
            return None
        head = Transition.model_validate(row.body)
        if (
            thread != head.thread
            or str(row.checkpoint_id) != head.id
            or str(row.workspace_id) != head.values["workspace_id"]
        ):
            raise ConflictError("Inconsistent agent checkpoint.")
        return head

    async def save(self, head: Transition, previous: str | None) -> None:
        """Atomically insert or advance only a matching thread and workspace."""
        workspace = UUID(head.values["workspace_id"])
        values = {"checkpoint_id": UUID(head.id), "body": head.model_dump(mode="json")}
        if previous is None:
            stmt = (
                insert(AgentHead)
                .values(thread_id=head.thread, workspace_id=workspace, **values)
                .on_conflict_do_nothing()
            )
        else:
            stmt = (
                update(AgentHead)
                .where(
                    AgentHead.thread_id == head.thread,
                    AgentHead.workspace_id == workspace,
                    AgentHead.checkpoint_id == UUID(previous),
                )
                .values(**values)
            )
        async with self.session() as session:
            if claim := current_claim.get():
                await require_claim(session, claim, UUID(head.values["system_id"]))
            if await session.scalar(stmt.returning(AgentHead.checkpoint_id)) is None:
                raise ConflictError("The workflow has advanced.")
            await session.commit()


class ThreadRouter:
    """Choose the owner from durable state, including after an operator rollback."""

    def __init__(self, legacy: CompiledStateGraph, store: PostgresStore) -> None:
        """Bind both adapters once for the lifetime of the manager."""
        self.legacy = legacy
        self.native = native_graph(store)
        self.store = store

    async def resolve(
        self, config: dict
    ) -> tuple[NativeGraph | CompiledStateGraph, Transition | None]:
        """Find ownership and fetch the native head in the same database snapshot."""
        thread = config["configurable"]["thread_id"]
        requested = select(literal(thread).label("thread_id")).subquery()
        query = (
            select(
                AgentHead,
                text("EXISTS(SELECT 1 FROM checkpoints WHERE thread_id=:thread)"),
            )
            .select_from(requested)
            .outerjoin(AgentHead, AgentHead.thread_id == requested.c.thread_id)
        )
        async with self.store.session() as session:
            row, legacy = (await session.execute(query, {"thread": thread})).one()
            head = self.store.decode(thread, row)
        if head and legacy:
            raise ConflictError("Multiple checkpoint owners. Reconcile this workflow.")
        if head or (not legacy and agent_run_config.AIAE_AGENT_ENGINE == "native"):
            return self.native, head
        return self.legacy, None

    async def aget_state(self, config: dict) -> Snapshot | StateSnapshot:
        """Read the native projection or delegate to the legacy owner."""
        owner, head = await self.resolve(config)
        if owner is self.native:
            return snapshot(head)
        return await owner.aget_state(config)

    async def aupdate_state(self, config: dict, values: dict, *, as_node: str) -> dict:
        """Reopen an authorized manual edit at the next review gate."""
        owner, head = await self.resolve(config)
        if owner is self.native:
            return await self.native.update_from(head, config, values, as_node=as_node)
        return await owner.aupdate_state(config, values, as_node=as_node)

    async def ainvoke(
        self,
        value: dict | Command | None,
        *,
        config: dict,
        context: AgentRuntimeContext,
    ) -> dict:
        """Execute through the next durable boundary and collect its state."""
        owner, head = await self.resolve(config)
        if owner is self.native:
            return await self.native.invoke_from(head, value, config, context)
        return await owner.ainvoke(value, config=config, context=context)

    async def astream(
        self,
        value: dict | Command | None,
        *,
        config: dict,
        context: AgentRuntimeContext,
        stream_mode: list[str],
    ) -> AsyncIterator:
        """Stream progress and updates in execution order, closing on disconnect."""
        owner, head = await self.resolve(config)
        updates = (
            self.native.stream_from(head, value, config, context, stream_mode)
            if owner is self.native
            else owner.astream(
                value, config=config, context=context, stream_mode=stream_mode
            )
        )
        async with aclosing(updates) as stream:
            async for item in stream:
                yield item


type WorkflowGraph = CompiledStateGraph | NativeGraph | ThreadRouter
