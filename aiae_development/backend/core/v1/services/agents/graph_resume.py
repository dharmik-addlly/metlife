"""Prepare validated commands that resume interrupted agent workflows."""

from collections.abc import Mapping

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from core.v1.services.agents.graph_validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.state import AgentRuntimeContext, ContextAgentState
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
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


async def _load_checkpoint(
    graph: CompiledStateGraph,
    expected_state: ContextAgentState,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Mapping[str, object]]:
    require_initial_scope(expected_state, runtime_context)
    config = graph_config(expected_state)
    snapshot = await graph.aget_state(config)
    require_checkpoint_scope(
        snapshot.values,
        expected_state,
        runtime_context,
    )
    return config, snapshot.values


def _resume_command(
    request: ClarificationAnswersRequest | ContextPackageDecisionRequest,
) -> Command:
    return Command(
        resume=request.model_dump(
            mode="json",
            exclude={"action", "conversation_id"},
        )
    )
