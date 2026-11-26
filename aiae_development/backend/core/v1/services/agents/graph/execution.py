"""Invoke and resume compiled AIAE agent graphs.

This module starts new runs, resumes saved runs and converts completed graph state into
stable results. It keeps execution behavior separate from graph construction and
streaming event formatting.
"""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Interrupt

from core.v1.services.agents.graph.resume import (
    prepare_answers_resume,
    prepare_decision_resume,
)
from core.v1.services.agents.graph.streaming import AgentGraphStreaming
from core.v1.services.agents.graph.validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.runtime.state import (
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
)
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)


@dataclass(frozen=True, slots=True)
class AgentGraphRun:
    """One graph invocation plus request-local response objects."""

    state: ContextAgentState
    results: AgentResultSink
    interrupts: tuple[dict[str, object], ...]


class AgentGraphExecution(AgentGraphStreaming):
    """Provide execution operations for a connected compiled graph."""

    _graph: CompiledStateGraph | None

    async def invoke(
        self,
        state: ContextAgentState,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Run one operation until completion or its next human gate."""

        require_initial_scope(state, runtime_context)
        graph = self._require_graph()
        config = graph_config(state)
        revision_phases = {
            "revision": "revision_discussion",
            "requirements_revision": "requirements_revision",
            "test_cases_revision": "test_cases_revision",
            "understanding_revision": "understanding_revision",
            "architecture_revision": "architecture_revision",
            "synthetic_data_revision": "synthetic_data_revision",
            "planning_revision": "planning_revision",
            "prototype_revision": "prototype_revision",
            "build_revision": "build_revision",
        }
        if state["operation"] in revision_phases:
            checkpoint = await graph.aget_state(config)
            require_checkpoint_scope(checkpoint.values, state, runtime_context)
            require_phase(checkpoint.values, revision_phases[state["operation"]])
        output = await graph.ainvoke(state, config=config, context=runtime_context)
        return self._run_result(output, runtime_context.results)

    async def resume_answers(
        self,
        expected_state: ContextAgentState,
        request: ClarificationAnswersRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Resume the lifecycle only when it is waiting for this user's answers."""

        graph = self._require_graph()
        config, command = await prepare_answers_resume(
            graph,
            expected_state,
            request,
            runtime_context,
        )
        output = await graph.ainvoke(
            command,
            config=config,
            context=runtime_context,
        )
        return self._run_result(output, runtime_context.results)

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

    async def resume_decision(
        self,
        expected_state: ContextAgentState,
        request: ContextPackageDecisionRequest,
        runtime_context: AgentRuntimeContext,
    ) -> AgentGraphRun:
        """Resume the lifecycle only for the exact pending package and actor."""

        graph = self._require_graph()
        config, command = await prepare_decision_resume(
            graph,
            expected_state,
            request,
            runtime_context,
        )
        output = await graph.ainvoke(
            command,
            config=config,
            context=runtime_context,
        )
        return self._run_result(output, runtime_context.results)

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

    def _require_graph(self) -> CompiledStateGraph:
        """Require graph before allowing the operation to continue."""
        if self._graph is None:
            raise RuntimeError("Agent graph is not connected.")
        return self._graph

    @staticmethod
    def _run_result(
        output: Mapping[str, object],
        results: AgentResultSink,
    ) -> AgentGraphRun:
        """Run result and return its outcome."""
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
