"""Execute, stream, resume, and retry compiled AIAE agent graphs."""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from typing import cast

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, Interrupt

from core.v1.services.agents.graph_resume import (
    prepare_answers_resume,
    prepare_decision_resume,
    prepare_requirements_decision_resume,
)
from core.v1.services.agents.graph_validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.state import (
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
)
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from model.api.v1.requirements import DecideRequirementsAction, DecideTestCasesAction
from utils.v1.errors import ConflictError


@dataclass(frozen=True, slots=True)
class AgentGraphRun:
    """One graph invocation plus request-local response objects."""

    state: ContextAgentState
    results: AgentResultSink
    interrupts: tuple[dict[str, object], ...]


class AgentGraphExecution:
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

    def _require_graph(self) -> CompiledStateGraph:
        if self._graph is None:
            raise RuntimeError("Agent graph is not connected.")
        return self._graph

    @staticmethod
    def _updates(
        graph: CompiledStateGraph,
        input_value: ContextAgentState | Command | None,
        config: dict[str, object],
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        return cast(
            AsyncIterator[dict[str, object]],
            graph.astream(
                input_value,
                config=config,
                context=runtime_context,
                stream_mode="updates",
            ),
        )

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
