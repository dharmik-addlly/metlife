"""Prepare validated commands that resume interrupted agent workflows.

Each helper loads the saved checkpoint, verifies its scope and phase, and builds the
next LangGraph command. Invalid, stale or mismatched resume requests fail before the
graph continues.
"""

from collections.abc import Mapping
from uuid import UUID

from langgraph.types import Command
from sqlalchemy import select

from core.v1.services.agents.graph.boundary import Snapshot
from core.v1.services.agents.graph.checkpoints import WorkflowGraph
from core.v1.services.agents.graph.validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.lifecycle.decision_records import actor_approval
from core.v1.services.lifecycle.deliverable import PENDING_ARCHITECTURE_DECISIONS
from core.v1.services.lifecycle.evidence_queries import latest_artifact_object
from core.v1.services.lifecycle.review_draft import has_pending_review_questions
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
)
from model.api.v1.planning import DecidePlanningAction
from model.api.v1.prototype import DecidePrototypeAction
from model.api.v1.requirements import (
    DecideRequirementsAction,
    DecideTestCasesAction,
    RequirementsDecisionRequest,
)
from model.database.v1 import Artifact, Conversation, Execution
from utils.v1.enum import ContextDecision
from utils.v1.errors import ConflictError


async def prepare_answers_resume(
    graph: WorkflowGraph,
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
    if request.replaces_package_id is not None:
        require_phase(checkpoint, "waiting_for_approval")
        if checkpoint.get("context_package_artifact_id") != str(
            request.replaces_package_id
        ):
            raise ConflictError("Edit answers for the current Context Package.")
    else:
        require_phase(checkpoint, "waiting_for_answers")
    if checkpoint.get("question_batch_id") != str(request.question_batch_id):
        raise ConflictError("Answers must target the current question batch.")
    return config, _resume_command(request)


async def prepare_decision_resume(
    graph: WorkflowGraph,
    expected_state: ContextAgentState,
    request: ContextPackageDecisionRequest,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Validate a package decision and build its checkpoint resume command."""

    config, checkpoint = await _load_checkpoint(
        graph,
        expected_state,
        runtime_context,
        allow_actor_change=True,
    )
    require_phase(checkpoint, "waiting_for_approval")
    if checkpoint.get("context_package_artifact_id") != str(
        request.package_artifact_id
    ):
        raise ConflictError("Decision must target the current Context Package.")
    # Check authority before resuming the interrupt, and again under lock on write.
    session = runtime_context.session
    system_id = UUID(expected_state["system_id"])
    approval = await ContextApprovalService.pending_approval(
        session,
        system_id,
        UUID(expected_state["system_version_id"]),
        request.package_artifact_id,
    )
    await actor_approval(
        session,
        runtime_context.principal.user_id,
        system_id,
        [approval],
        request.decision,
    )
    if (
        checkpoint.get("context_package_direct")
        and request.decision is ContextDecision.APPROVE
    ):
        conversation = await session.get(
            Conversation, UUID(expected_state["conversation_id"])
        )
        package = await session.get(Artifact, request.package_artifact_id)
        if conversation is None or package is None:
            raise ConflictError("Context Package evidence is incomplete.")
        await ContextApprovalService.require_fresh_evidence(
            session, system_id, conversation, package
        )
    return config, _resume_command(request)


async def prepare_requirements_decision_resume(
    graph: WorkflowGraph,
    expected_state: ContextAgentState,
    request: DecideRequirementsAction
    | DecideTestCasesAction
    | DecidePrototypeAction
    | DecidePlanningAction
    | DecideBuildAction
    | DecideArchitectureAction
    | DecideSyntheticDataAction
    | DecideFinalTestsAction,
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
                DecideRequirementsAction,
                DecideTestCasesAction,
                DecidePrototypeAction,
                DecidePlanningAction,
                DecideBuildAction,
                DecideArchitectureAction,
                DecideFinalTestsAction,
                DecideSyntheticDataAction,
            ),
        ),
    )
    if isinstance(request, DecideFinalTestsAction):
        require_phase(checkpoint, "waiting_for_final_tests_approval")
        field = "final_tests_artifact_id"
    elif isinstance(request, (DecideArchitectureAction, DecideSyntheticDataAction)):
        stage = (
            "architecture"
            if isinstance(request, DecideArchitectureAction)
            else "synthetic_data"
        )
        require_phase(checkpoint, "waiting_for_" + stage + "_approval")
        field = stage + "_artifact_id"
    elif isinstance(request, DecideRequirementsAction):
        field = "requirement_baseline_artifact_id"
    elif isinstance(request, DecideBuildAction):
        require_phase(checkpoint, "waiting_for_build_approval")
        field = "build_artifact_id"
    elif isinstance(request, DecidePlanningAction):
        field = "implementation_plan_artifact_id"
    elif isinstance(request, DecidePrototypeAction):
        require_phase(checkpoint, "waiting_for_prototype_approval")
        field = "prototype_artifact_id"
    else:
        field = "test_case_baseline_artifact_id"
    manual = {
        DecideRequirementsAction: (
            "manual_requirements_edit",
            "requirement_baseline",
            "requirements_agent",
            "waiting_for_requirements_approval",
        ),
        DecideTestCasesAction: (
            "manual_test_case_edit",
            "test_case_baseline",
            "test_cases_agent",
            "waiting_for_test_case_approval",
        ),
        DecidePrototypeAction: (
            "manual_prototype_edit",
            "html_prototype",
            "prototype_agent",
            "waiting_for_prototype_approval",
        ),
        DecidePlanningAction: (
            "manual_plan_edit",
            "implementation_plan",
            "planning_agent",
            "waiting_for_planning_approval",
        ),
    }.get(type(request))
    stale = checkpoint.get(field) != str(request.artifact_id)
    reopen = manual is not None and checkpoint.get("phase") != manual[3]
    if stale or reopen:
        edit_key = manual[0] if manual else None
        edited = edit_key is not None and await runtime_context.session.scalar(
            select(Execution.id).where(
                Execution.system_id == UUID(expected_state["system_id"]),
                Execution.thread_id == str(request.conversation_id),
                Execution.output_artifact_id == request.artifact_id,
                Execution.agent_key == edit_key,
                Execution.status == "succeeded",
            )
        )
        if not edited:
            raise ConflictError("Decision must target the current baseline.")
        assert manual is not None
        if reopen or not isinstance(request, DecideRequirementsAction):
            _, kind, node, phase = manual
            latest = await latest_artifact_object(
                runtime_context.session,
                UUID(expected_state["system_id"]),
                UUID(expected_state["system_version_id"]),
                kind,
            )
            if not latest or latest[0].id != request.artifact_id:
                raise ConflictError("Decision must target the current baseline.")
            config = await graph.aupdate_state(
                config,
                {
                    field: str(request.artifact_id),
                    "phase": phase,
                },
                as_node=node,
            )
            await graph.ainvoke(None, config=config, context=runtime_context)
            config = graph_config(expected_state)
        elif stale:
            latest = await latest_artifact_object(
                runtime_context.session,
                UUID(expected_state["system_id"]),
                UUID(expected_state["system_version_id"]),
                manual[1],
            )
            if not latest or latest[0].id != request.artifact_id:
                raise ConflictError("Decision must target the current baseline.")
            config = await graph.aupdate_state(
                config,
                {field: str(request.artifact_id), "phase": manual[3]},
                as_node=manual[2],
            )
            await graph.ainvoke(None, config=config, context=runtime_context)
            config = graph_config(expected_state)
    if (
        isinstance(request, DecideArchitectureAction)
        and request.decision is ContextDecision.APPROVE
        and await has_pending_review_questions(
            runtime_context.session,
            UUID(expected_state["system_id"]),
            UUID(expected_state["system_version_id"]),
            request.artifact_id,
            PENDING_ARCHITECTURE_DECISIONS,
        )
    ):
        raise ConflictError(PENDING_ARCHITECTURE_DECISIONS)
    return config, _resume_command(request)


async def prepare_data_design_decision_resume(
    graph: WorkflowGraph,
    expected_state: ContextAgentState,
    request: DecideDataDesignAction,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Validate a Data Design decision against the exact active gate."""
    config, checkpoint = await _load_checkpoint(
        graph, expected_state, runtime_context, allow_actor_change=True
    )
    require_phase(checkpoint, f"waiting_for_data_{request.step.value}_approval")
    if checkpoint.get("data_design_step") != request.step.value:
        raise ConflictError("Decision must target the current Data Design step.")
    if checkpoint.get("data_design_artifact_id") != str(request.artifact_id):
        raise ConflictError("Decision must target the current Data Design artifact.")
    return config, _resume_command(request)


async def prepare_data_sources_resume(
    graph: WorkflowGraph,
    expected_state: ContextAgentState,
    request: StartDataDesignAction,
    runtime_context: AgentRuntimeContext,
) -> tuple[dict[str, object], Command]:
    """Resume the lifecycle with the files selected for Field Mapping."""
    config, checkpoint = await _load_checkpoint(
        graph, expected_state, runtime_context, allow_actor_change=True
    )
    require_phase(checkpoint, "waiting_for_data_sources")
    return config, _resume_command(request)


async def _load_checkpoint(
    graph: WorkflowGraph,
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
    # Pin validated native answers to this head even for direct manager callers.
    if isinstance(snapshot, Snapshot):
        config = snapshot.config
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
