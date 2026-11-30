"""Prepare validated commands that resume interrupted agent workflows.

Each helper loads the saved checkpoint, verifies its scope and phase, and builds the
next LangGraph command. Invalid, stale or mismatched resume requests fail before the
graph continues.
"""

from collections.abc import Mapping

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from core.v1.services.agents.graph.validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from model.api.v1.build import DecideBuildAction
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from model.api.v1.data_design import (
    DataDesignDecisionRequest,
    DecideDataDesignAction,
    StartDataDesignAction,
)
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    DecideFinalTestsAction,
    DecideSyntheticDataAction,
    DecideUnderstandingAction,
)
from model.api.v1.planning import DecidePlanningAction
from model.api.v1.prototype import DecidePrototypeAction
from model.api.v1.requirements import (
    DecideRequirementsAction,
    DecideTestCasesAction,
    RequirementsDecisionRequest,
)
from utils.v1.errors import ConflictError


async def prepare_answers_resume(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    request: ClarificationAnswersRequest,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Validate an answer batch and build its checkpoint resume command."""

    config, checkpoint = await _load_checkpoint(
        graph,
        expected_state,
        runtime_context,
    )
    require_phase(checkpoint, "waiting_for_answers")
    if checkpoint.get("question_batch_id") != str(request.question_batch_id):
        raise ConflictError("Answers must target the current question batch.")
    return config, _resume_command(request)


async def prepare_decision_resume(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    request: ContextPackageDecisionRequest,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Validate a package decision and build its checkpoint resume command."""

    config, checkpoint = await _load_checkpoint(
        graph,
        expected_state,
        runtime_context,
    )
    require_phase(checkpoint, "waiting_for_approval")
    if checkpoint.get("context_package_artifact_id") != str(
        request.package_artifact_id
    ):
        raise ConflictError("Decision must target the current Context Package.")
    return config, _resume_command(request)


async def prepare_requirements_decision_resume(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    request: DecideRequirementsAction
    | DecideTestCasesAction
    | DecidePrototypeAction
    | DecidePlanningAction
    | DecideBuildAction
    | DecideArchitectureAction
    | DecideSyntheticDataAction
    | DecideFinalTestsAction
    | DecideUnderstandingAction,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Prepare requirements decision resume for the next backend operation."""
    config, checkpoint = await _load_checkpoint(
        graph,
        expected_state,
        runtime_context,
        allow_actor_change=isinstance(
            request,
            (
                DecidePrototypeAction,
                DecidePlanningAction,
                DecideBuildAction,
                DecideArchitectureAction,
                DecideFinalTestsAction,
                DecideUnderstandingAction,
                DecideSyntheticDataAction,
            ),
        ),
    )
    if isinstance(request, (DecideFinalTestsAction, DecideUnderstandingAction)):
        stage = (
            "final_tests"
            if isinstance(request, DecideFinalTestsAction)
            else "understanding"
        )
        require_phase(checkpoint, "waiting_for_" + stage + "_approval")
        field = stage + "_artifact_id"
    elif isinstance(request, (DecideArchitectureAction, DecideSyntheticDataAction)):
        stage = (
            "architecture"
            if isinstance(request, DecideArchitectureAction)
            else "synthetic_data"
        )
        require_phase(checkpoint, "waiting_for_" + stage + "_approval")
        field = stage + "_artifact_id"
    elif isinstance(request, DecideRequirementsAction):
        require_phase(checkpoint, "waiting_for_requirements_approval")
        field = "requirement_baseline_artifact_id"
    elif isinstance(request, DecideBuildAction):
        require_phase(checkpoint, "waiting_for_build_approval")
        field = "build_artifact_id"
    elif isinstance(request, DecidePlanningAction):
        require_phase(checkpoint, "waiting_for_planning_approval")
        field = "implementation_plan_artifact_id"
    elif isinstance(request, DecidePrototypeAction):
        require_phase(checkpoint, "waiting_for_prototype_approval")
        field = "prototype_artifact_id"
    else:
        require_phase(checkpoint, "waiting_for_test_case_approval")
        field = "test_case_baseline_artifact_id"
    if checkpoint.get(field) != str(request.artifact_id):
        raise ConflictError("Decision must target the current baseline.")
    return config, _resume_command(request)


async def prepare_data_design_decision_resume(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    request: DecideDataDesignAction,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Validate a Data Design decision against the exact active gate."""
    config, checkpoint = await _load_checkpoint(graph, expected_state, runtime_context)
    require_phase(checkpoint, f"waiting_for_data_{request.step.value}_approval")
    if checkpoint.get("data_design_step") != request.step.value:
        raise ConflictError("Decision must target the current Data Design step.")
    if checkpoint.get("data_design_artifact_id") != str(request.artifact_id):
        raise ConflictError("Decision must target the current Data Design artifact.")
    return config, _resume_command(request)


async def prepare_data_sources_resume(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    request: StartDataDesignAction,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Resume the lifecycle after source documents have been uploaded."""
    config, checkpoint = await _load_checkpoint(graph, expected_state, runtime_context)
    require_phase(checkpoint, "waiting_for_data_sources")
    return config, _resume_command(request)


async def _load_checkpoint(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    runtime_context: AgentRuntimeContext,
    *,
    allow_actor_change: bool = False,
) -> tuple[dict[str, object], Mapping[str, object]]:
    """Load checkpoint from its authoritative source."""
    require_initial_scope(expected_state, runtime_context)
    config = graph_config(expected_state)
    snapshot = await graph.aget_state(config)
    require_checkpoint_scope(
        snapshot.values,
        expected_state,
        runtime_context,
        allow_actor_change=allow_actor_change,
    )
    return config, snapshot.values


def _resume_command(
    request: (
        ClarificationAnswersRequest
        | ContextPackageDecisionRequest
        | RequirementsDecisionRequest
        | DataDesignDecisionRequest
        | StartDataDesignAction
    ),
) -> Command:
    """Resume command from its saved checkpoint."""
    return Command(
        resume=request.model_dump(
            mode="json",
            exclude={"action", "conversation_id"},
        )
    )
