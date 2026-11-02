"""Validate and stream updates from compiled AIAE agent graphs.

This module opens asynchronous graph streams for new work and approved resume
operations. It applies bounded retry behavior and yields durable state updates to the
workflow event layer.
"""

from collections.abc import AsyncIterator, Mapping

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from core.v1.services.agents.graph.resume import (
    prepare_answers_resume,
    prepare_decision_resume,
    prepare_requirements_decision_resume,
)
from core.v1.services.agents.graph.validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from model.api.v1.requirements import DecideRequirementsAction, DecideTestCasesAction
from utils.v1.errors import ConflictError


class AgentGraphStreaming:
    """Prepare and stream new runs, decisions, answers, and retries."""

    _graph: CompiledStateGraph | None

    async def stream(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream node updates for API adapters without exposing graph internals."""

        updates = await self.prepare_stream(state, runtime_context)
        async for update in updates:
            yield update

    async def prepare_stream(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate a new or revision run before response headers are sent."""

        require_initial_scope(state, runtime_context)
        graph = self._require_graph()
        config = graph_config(state)
        revision_phases = {
            "revision": "revision_discussion",
            "requirements_revision": "requirements_revision",
            "test_cases_revision": "test_cases_revision",
        }
        if state["operation"] in revision_phases:
            snapshot = await graph.aget_state(config)
            require_checkpoint_scope(snapshot.values, state, runtime_context)
            require_phase(snapshot.values, revision_phases[state["operation"]])
        return self._updates(graph, state, config, runtime_context)

    async def prepare_answers_stream(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate an answer resume before response headers are sent."""

        graph = self._require_graph()
        config, command = await prepare_answers_resume(
            graph,
            expected_state,
            request,
            runtime_context,
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_decision_stream(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate a decision resume before response headers are sent."""

        graph = self._require_graph()
        config, command = await prepare_decision_resume(
            graph,
            expected_state,
            request,
            runtime_context,
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_retry_stream(
        self,
        expected_state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume only the failed pending task in the current lifecycle thread."""

        require_initial_scope(expected_state, runtime_context)
        graph = self._require_graph()
        config = graph_config(expected_state)
        snapshot = await graph.aget_state(config)
        require_checkpoint_scope(
            snapshot.values,
            expected_state,
            runtime_context,
        )
        failed_tasks = [task for task in snapshot.tasks if task.error is not None]
        if snapshot.interrupts or len(failed_tasks) != 1:
            raise ConflictError("The workflow has no failed agent step to retry.")
        return self._updates(graph, None, config, runtime_context)

    async def prepare_requirements_decision_stream(
        self,
        expected_state: ContextAgentState,
        request: DecideRequirementsAction | DecideTestCasesAction,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Prepare requirements decision stream for the next backend operation."""
        graph = self._require_graph()
        config, command = await prepare_requirements_decision_resume(
            graph, expected_state, request, runtime_context
        )
        return self._updates(graph, command, config, runtime_context)

    async def stream_answers(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream the governed work triggered by one complete answer batch."""

        updates = await self.prepare_answers_stream(
            expected_state,
            request,
            runtime_context,
        )
        async for update in updates:
            yield update

    async def stream_decision(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Stream the result of the same user's exact-package decision."""

        updates = await self.prepare_decision_stream(
            expected_state,
            request,
            runtime_context,
        )
        async for update in updates:
            yield update

    @staticmethod
    def _updates(
        graph: CompiledStateGraph,
        input_value: ContextAgentState | Command | None,
        config: dict[str, object],
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Combine durable state changes with live, user-facing progress."""

        async def iterate() -> AsyncIterator[dict[str, object]]:
            """Yield normalized state updates and custom progress milestones."""
            stream = graph.astream(
                input_value,
                config=config,
                context=runtime_context,
                stream_mode=["updates", "custom"],
            )
            async for mode, value in stream:
                if mode == "updates" and isinstance(value, Mapping):
                    yield dict(value)
                elif mode == "custom" and isinstance(value, Mapping):
                    yield {"__progress__": dict(value)}

        return iterate()
