"""Durable LangGraph orchestration for the governed Context stage."""

import asyncio
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, Interrupt, interrupt

from config.v1.database_config import db_config
from core.v1.services.agents.nodes import (
    clarification_agent,
    context_chat_agent,
    context_package_agent,
    understanding_agent,
)
from core.v1.services.agents.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    chat_thread_id,
    lifecycle_thread_id,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_approval_service import ContextApprovalService
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from utils.v1.enum import ContextDecision
from utils.v1.errors import ConflictError

_SCOPE_FIELDS = (
    "actor_id",
    "workspace_id",
    "system_id",
    "system_version_id",
    "conversation_id",
)


@dataclass(frozen=True, slots=True)
class AgentGraphRun:
    """One graph invocation plus request-local response objects."""

    state: ContextAgentState
    results: AgentResultSink
    interrupts: tuple[dict[str, object], ...]


def _require_runtime(
    runtime: Runtime[AgentRuntimeContext],
) -> AgentRuntimeContext:
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    return context


async def _answer_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Pause for answers, then persist them through the governed service."""

    payload = interrupt(
        {
            "kind": "clarification_answers",
            "question_batch_id": state["question_batch_id"],
        }
    )
    request = ClarificationAnswersRequest.model_validate(payload)
    context = _require_runtime(runtime)
    response = await ClarificationService.save_answers(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
    )
    context.results.set("answers", response)
    return {
        "answer_message_ids": [str(answer.id) for answer in response.answers],
        "phase": "understanding_started",
    }


async def _decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Pause for the same user's approval or request-for-changes decision."""

    payload = interrupt(
        {
            "kind": "data_owner_decision",
            "package_artifact_id": state["context_package_artifact_id"],
        }
    )
    request = ContextPackageDecisionRequest.model_validate(payload)
    context = _require_runtime(runtime)
    response = await ContextApprovalService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
    )
    context.results.set("decision", response)
    phase = (
        "completed"
        if request.decision is ContextDecision.APPROVE
        else "revision_discussion"
    )
    update: dict[str, object] = {
        "approval_id": str(response.approval_id),
        "decision": request.decision.value,
        "phase": phase,
    }
    if request.comment is not None:
        update["review_comment"] = request.comment
    return update


def _route_operation(state: ContextAgentState) -> AgentOperation:
    return state["operation"]


def _after_understanding(state: ContextAgentState) -> str:
    if state["operation"] == "understanding":
        return "end"
    return "context_package_agent"


def _after_context_package(state: ContextAgentState) -> str:
    if state["operation"] == "context_package":
        return "end"
    return "decision_gate"


def _build_graph(
    checkpointer: BaseCheckpointSaver[Any],
) -> CompiledStateGraph:
    builder = StateGraph(
        ContextAgentState,
        context_schema=AgentRuntimeContext,
    )
    builder.add_node("clarification_agent", clarification_agent)
    builder.add_node("answer_gate", _answer_gate)
    builder.add_node("understanding_agent", understanding_agent)
    builder.add_node("context_package_agent", context_package_agent)
    builder.add_node("decision_gate", _decision_gate)
    builder.add_node("context_chat_agent", context_chat_agent)

    builder.add_conditional_edges(
        START,
        _route_operation,
        {
            "lifecycle": "clarification_agent",
            "revision": "understanding_agent",
            "chat": "context_chat_agent",
            "understanding": "understanding_agent",
            "context_package": "context_package_agent",
        },
    )
    builder.add_edge("clarification_agent", "answer_gate")
    builder.add_edge("answer_gate", "understanding_agent")
    builder.add_conditional_edges(
        "understanding_agent",
        _after_understanding,
        {"context_package_agent": "context_package_agent", "end": END},
    )
    builder.add_conditional_edges(
        "context_package_agent",
        _after_context_package,
        {"decision_gate": "decision_gate", "end": END},
    )
    builder.add_edge("decision_gate", END)
    builder.add_edge("context_chat_agent", END)
    return builder.compile(checkpointer=checkpointer, name="aiae-context")


class AgentGraphManager:
    """Own the compiled graph and its PostgreSQL checkpoint lifecycle."""

    def __init__(
        self,
        *,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._supplied_checkpointer = checkpointer
        self._checkpoint_context: (
            AbstractAsyncContextManager[AsyncPostgresSaver] | None
        ) = None
        self._graph: CompiledStateGraph | None = None
        self._lifecycle_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return self._graph is not None

    async def connect(self) -> None:
        """Open the durable saver and compile the graph exactly once."""

        async with self._lifecycle_lock:
            if self._graph is not None:
                return
            if self._supplied_checkpointer is not None:
                self._graph = _build_graph(self._supplied_checkpointer)
                return

            checkpoint_context = AsyncPostgresSaver.from_conn_string(
                db_config.get_psycopg_connection_string()
            )
            checkpointer = await checkpoint_context.__aenter__()
            try:
                await checkpointer.setup()
                graph = _build_graph(checkpointer)
            except BaseException:
                await checkpoint_context.__aexit__(*sys.exc_info())
                raise
            self._checkpoint_context = checkpoint_context
            self._graph = graph

    async def disconnect(self) -> None:
        """Close the owned saver; supplied test savers remain reusable."""

        async with self._lifecycle_lock:
            checkpoint_context = self._checkpoint_context
            self._checkpoint_context = None
            self._graph = None
            if checkpoint_context is not None:
                await checkpoint_context.__aexit__(None, None, None)

    async def invoke(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Run one operation until completion or its next human gate."""

        self._require_initial_scope(state, runtime_context)
        graph = self._require_graph()
        config = self._config(state)
        if state["operation"] == "revision":
            checkpoint = await graph.aget_state(config)
            self._require_checkpoint_scope(checkpoint.values, state, runtime_context)
            self._require_phase(checkpoint.values, "revision_discussion")
        output = await graph.ainvoke(state, config=config, context=runtime_context)
        return self._run_result(output, runtime_context.results)

    async def resume_answers(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Resume the lifecycle only when it is waiting for this user's answers."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state, runtime_context
        )
        self._require_phase(checkpoint, "waiting_for_answers")
        if checkpoint.get("question_batch_id") != str(request.question_batch_id):
            raise ConflictError("Answers must target the current question batch.")
        output = await graph.ainvoke(
            Command(
                resume=request.model_dump(
                    mode="json",
                    exclude={"action", "conversation_id"},
                )
            ),
            config=config,
            context=runtime_context,
        )
        return self._run_result(output, runtime_context.results)

    async def resume_decision(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Resume the lifecycle only for the exact pending package and actor."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state, runtime_context
        )
        self._require_phase(checkpoint, "waiting_for_approval")
        if checkpoint.get("context_package_artifact_id") != str(
            request.package_artifact_id
        ):
            raise ConflictError("Decision must target the current Context Package.")
        output = await graph.ainvoke(
            Command(
                resume=request.model_dump(
                    mode="json",
                    exclude={"action", "conversation_id"},
                )
            ),
            config=config,
            context=runtime_context,
        )
        return self._run_result(output, runtime_context.results)

    async def stream(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream node updates for API adapters without exposing graph internals."""

        self._require_initial_scope(state, runtime_context)
        graph = self._require_graph()
        async for update in graph.astream(
            state,
            config=self._config(state),
            context=runtime_context,
            stream_mode="updates",
        ):
            yield cast(dict[str, object], update)

    async def prepare_stream(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate a new or revision run before response headers are sent."""

        self._require_initial_scope(state, runtime_context)
        graph = self._require_graph()
        config = self._config(state)
        if state["operation"] == "revision":
            snapshot = await graph.aget_state(config)
            self._require_checkpoint_scope(
                snapshot.values,
                state,
                runtime_context,
            )
            self._require_phase(snapshot.values, "revision_discussion")
        return cast(
            AsyncIterator[dict[str, object]],
            graph.astream(
                state,
                config=config,
                context=runtime_context,
                stream_mode="updates",
            ),
        )

    async def prepare_answers_stream(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate an answer resume before response headers are sent."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state,
            runtime_context,
        )
        self._require_phase(checkpoint, "waiting_for_answers")
        if checkpoint.get("question_batch_id") != str(request.question_batch_id):
            raise ConflictError("Answers must target the current question batch.")
        return cast(
            AsyncIterator[dict[str, object]],
            graph.astream(
                Command(
                    resume=request.model_dump(
                        mode="json",
                        exclude={"action", "conversation_id"},
                    )
                ),
                config=config,
                context=runtime_context,
                stream_mode="updates",
            ),
        )

    async def prepare_decision_stream(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate a decision resume before response headers are sent."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state,
            runtime_context,
        )
        self._require_phase(checkpoint, "waiting_for_approval")
        if checkpoint.get("context_package_artifact_id") != str(
            request.package_artifact_id
        ):
            raise ConflictError("Decision must target the current Context Package.")
        return cast(
            AsyncIterator[dict[str, object]],
            graph.astream(
                Command(
                    resume=request.model_dump(
                        mode="json",
                        exclude={"action", "conversation_id"},
                    )
                ),
                config=config,
                context=runtime_context,
                stream_mode="updates",
            ),
        )

    async def prepare_retry_stream(
        self,
        expected_state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume only the failed pending task in the current lifecycle thread."""

        self._require_initial_scope(expected_state, runtime_context)
        graph = self._require_graph()
        config = self._config(expected_state)
        snapshot = await graph.aget_state(config)
        self._require_checkpoint_scope(
            snapshot.values,
            expected_state,
            runtime_context,
        )
        failed_tasks = [task for task in snapshot.tasks if task.error is not None]
        if snapshot.interrupts or len(failed_tasks) != 1:
            raise ConflictError("The workflow has no failed agent step to retry.")
        return cast(
            AsyncIterator[dict[str, object]],
            graph.astream(
                None,
                config=config,
                context=runtime_context,
                stream_mode="updates",
            ),
        )

    async def stream_answers(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream the governed work triggered by one complete answer batch."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state, runtime_context
        )
        self._require_phase(checkpoint, "waiting_for_answers")
        if checkpoint.get("question_batch_id") != str(request.question_batch_id):
            raise ConflictError("Answers must target the current question batch.")
        async for update in graph.astream(
            Command(
                resume=request.model_dump(
                    mode="json",
                    exclude={"action", "conversation_id"},
                )
            ),
            config=config,
            context=runtime_context,
            stream_mode="updates",
        ):
            yield cast(dict[str, object], update)

    async def stream_decision(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream the result of the same user's exact-package decision."""

        graph, config, checkpoint = await self._resume_checkpoint(
            expected_state, runtime_context
        )
        self._require_phase(checkpoint, "waiting_for_approval")
        if checkpoint.get("context_package_artifact_id") != str(
            request.package_artifact_id
        ):
            raise ConflictError("Decision must target the current Context Package.")
        async for update in graph.astream(
            Command(
                resume=request.model_dump(
                    mode="json",
                    exclude={"action", "conversation_id"},
                )
            ),
            config=config,
            context=runtime_context,
            stream_mode="updates",
        ):
            yield cast(dict[str, object], update)

    async def _resume_checkpoint(
        self,
        expected_state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> tuple[CompiledStateGraph, dict[str, object], Mapping[str, object]]:
        self._require_initial_scope(expected_state, runtime_context)
        graph = self._require_graph()
        config = self._config(expected_state)
        snapshot = await graph.aget_state(config)
        self._require_checkpoint_scope(
            snapshot.values,
            expected_state,
            runtime_context,
        )
        return graph, config, snapshot.values

    def _require_graph(self) -> CompiledStateGraph:
        if self._graph is None:
            raise RuntimeError("Agent graph is not connected.")
        return self._graph

    @staticmethod
    def _require_initial_scope(
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> None:
        if state.get("actor_id") != str(runtime_context.principal.user_id) or state.get(
            "workspace_id"
        ) != str(runtime_context.principal.workspace_id):
            raise ConflictError("Agent request does not match the authenticated scope.")

    @staticmethod
    def _require_checkpoint_scope(
        checkpoint: Mapping[str, object],
        expected_state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> None:
        if not checkpoint or any(
            checkpoint.get(field) != expected_state.get(field)
            for field in _SCOPE_FIELDS
        ):
            raise ConflictError("Agent checkpoint scope does not match this request.")
        AgentGraphManager._require_initial_scope(expected_state, runtime_context)

    @staticmethod
    def _require_phase(
        checkpoint: Mapping[str, object],
        expected_phase: str,
    ) -> None:
        if checkpoint.get("phase") != expected_phase:
            readable_phase = expected_phase.replace("_", " ")
            raise ConflictError(f"The workflow is not {readable_phase}.")

    @staticmethod
    def _config(state: ContextAgentState) -> dict[str, object]:
        conversation_id = UUID(state["conversation_id"])
        operation = state["operation"]
        if operation == "chat":
            thread_id = chat_thread_id(conversation_id)
        elif operation in {"understanding", "context_package"}:
            thread_id = f"context-recovery:{operation}:{conversation_id}"
        else:
            thread_id = lifecycle_thread_id(conversation_id)
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _run_result(
        output: Mapping[str, object],
        results: AgentResultSink,
    ) -> AgentGraphRun:
        raw_interrupts = output.get("__interrupt__", ())
        interrupts: list[dict[str, object]] = []
        if isinstance(raw_interrupts, (list, tuple)):
            for item in raw_interrupts:
                value = item.value if isinstance(item, Interrupt) else item
                if isinstance(value, Mapping):
                    interrupts.append(dict(value))
        state = ContextAgentState(
            **{key: value for key, value in output.items() if key != "__interrupt__"}
        )
        return AgentGraphRun(
            state=state,
            results=results,
            interrupts=tuple(interrupts),
        )


agent_graph = AgentGraphManager()


def get_agent_graph() -> AgentGraphManager:
    """Return the application-owned graph manager for FastAPI injection."""

    return agent_graph
