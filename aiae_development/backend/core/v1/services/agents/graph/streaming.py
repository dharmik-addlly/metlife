"""Validate and stream compiled AIAE graph work.

This facade handles new runs, approved resumes, retries, and checkpoint-safe updates
before the workflow layer converts them into public events."""

import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import aclosing
from uuid import UUID

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy import select

from core.v1.services.agents.graph.resume import (
    prepare_answers_resume,
    prepare_data_design_decision_resume,
    prepare_data_sources_resume,
    prepare_decision_resume,
    prepare_requirements_decision_resume,
)
from core.v1.services.agents.graph.validation import (
    graph_config,
    require_checkpoint_scope,
    require_initial_scope,
    require_phase,
)
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    BuildRetryOrigin,
    ContextAgentState,
)
from core.v1.services.lifecycle.evidence_queries import approved_input
from model.api.v1.build import DecideBuildAction
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
    RetryCurrentStepAction,
)
from model.api.v1.data_design import DecideDataDesignAction, StartDataDesignAction
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    DecideFinalTestsAction,
    DecideSyntheticDataAction,
)
from model.api.v1.planning import DecidePlanningAction
from model.api.v1.prototype import DecidePrototypeAction
from model.api.v1.requirements import DecideRequirementsAction, DecideTestCasesAction
from model.database.v1 import AuditEvent, System
from utils.v1.enum import LifecycleStage
from utils.v1.errors import ConflictError, ProviderUnavailableError
from utils.v1.section_access import require_command_editor

logger = logging.getLogger(__name__)
_RECOVERY_COMMAND = "aiae_workflow_correlation_id"

# These nodes generate an artifact and can be resumed before a result is saved.
_RECOVERABLE_GENERATION_NODES = {
    "clarification_agent",
    "context_package_agent",
    "requirements_agent",
    "test_cases_agent",
    "data_sources_agent",
    "data_mapping_agent",
    "data_flow_agent",
    "data_model_agent",
    "architecture_agent",
    "synthetic_data_agent",
    "planning_agent",
    "prototype_agent",
}


async def _checkpoint_update(
    update: dict[str, object],
) -> AsyncIterator[dict[str, object]]:
    """Replay a settled checkpoint without executing its paused graph nodes."""
    yield update


class AgentGraphStreaming:
    """Prepare and stream new runs, decisions, answers, and retries."""

    _graph: CompiledStateGraph | None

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
            "data_sources_revision": "data_sources_revision",
            "data_mapping_revision": "data_mapping_revision",
            "data_flow_revision": "data_flow_revision",
            "data_model_revision": "data_model_revision",
            "architecture_revision": "architecture_revision",
            "synthetic_data_revision": "synthetic_data_revision",
            "planning_revision": "planning_revision",
            "prototype_revision": "prototype_revision",
            "build_revision": "build_revision",
        }
        if state["operation"] in revision_phases:
            snapshot = await graph.aget_state(config)
            require_checkpoint_scope(snapshot.values, state, runtime_context)
            if (
                state["operation"]
                == snapshot.values.get("operation")
                == "requirements_revision"
                and not snapshot.interrupts
                and len(snapshot.tasks) == 1
                and snapshot.tasks[0].name == "requirements_agent"
                and snapshot.tasks[0].error is not None
            ):
                return self._updates(graph, None, config, runtime_context)
            # A reviewed ER can identify an independently owned record that only
            # Field Mapping may add. Resume at mapping on an explicit revision.
            if (
                state["operation"] == "data_mapping_revision"
                and snapshot.values.get("phase") == "data_model_started"
                and len(snapshot.tasks) == 1
                and snapshot.tasks[0].name == "data_model_agent"
                and (
                    str(snapshot.tasks[0].error).startswith("MappingRevisionRequired(")
                    # Checkpoints saved before typed ER blockers used ConflictError.
                    or str(snapshot.tasks[0].error).startswith(
                        (
                            "ConflictError('Update and approve Field Mapping before ",
                            'ConflictError("Update and approve Field Mapping before ',
                        )
                    )
                )
            ):
                flow, _ = await approved_input(
                    runtime_context.session,
                    UUID(state["system_id"]),
                    UUID(state["system_version_id"]),
                    "data_flow_design",
                )
                if str(flow.id) != snapshot.values.get("data_design_artifact_id"):
                    raise ConflictError("Open the review for the latest approved flow.")
                state["data_mapping_blocker"] = str(snapshot.tasks[0].error)
                return self._updates(graph, state, config, runtime_context)
            if state["operation"] == "data_model_revision" and snapshot.values.get(
                "phase"
            ) in {
                "waiting_for_architecture_approval",
                "architecture_started",
                "completed",
            }:
                system_id, version_id = (
                    UUID(state["system_id"]),
                    UUID(state["system_version_id"]),
                )
                system = await runtime_context.session.get(System, system_id)
                if (
                    system
                    and system.current_stage == LifecycleStage.DATA_DESIGN
                    and system.working_version_id == version_id
                ):
                    er, _ = await approved_input(
                        runtime_context.session,
                        system_id,
                        version_id,
                        "entity_relationship_design",
                    )
                    if str(er.id) == snapshot.values.get(
                        "data_design_artifact_id"
                    ) and await runtime_context.session.scalar(
                        select(AuditEvent.id)
                        .where(
                            AuditEvent.system_id == system_id,
                            AuditEvent.subject_id == er.id,
                            AuditEvent.event_type == "data_model.reopened_for_qa",
                        )
                        .limit(1)
                    ):
                        return self._updates(graph, state, config, runtime_context)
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
        *,
        recovery_checkpoint_id: str | None = None,
        resume_interrupted_build: bool = False,
        revision_approval_id: UUID | None = None,
        build_retry_origin: BuildRetryOrigin | None = None,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume failed work or replay the current approval/completion state."""

        require_initial_scope(expected_state, runtime_context)
        graph = self._require_graph()
        config = graph_config(expected_state)
        snapshot = await graph.aget_state(config)
        checkpoint_command = (snapshot.metadata or {}).get(_RECOVERY_COMMAND)
        command_id = str(runtime_context.correlation_id)
        failed_tasks = [task for task in snapshot.tasks if task.error is not None]
        checkpoint_id = (
            (snapshot.config or {}).get("configurable", {}).get("checkpoint_id")
            if build_retry_origin or recovery_checkpoint_id
            else None
        )
        if recovery_checkpoint_id and (
            checkpoint_id != recovery_checkpoint_id
            or checkpoint_command not in {None, command_id}
        ):
            raise ConflictError("A newer workflow has superseded this recovery.")
        if resume_interrupted_build and checkpoint_command != command_id:
            if build_retry_origin:
                # LangGraph retains the original failure while its retry is running.
                # Legacy commands can prove only the immediately preceding failure.
                valid = (
                    len(failed_tasks) == 1
                    and not snapshot.interrupts
                    and (
                        bool(
                            build_retry_origin.checkpoint_id
                            and build_retry_origin.checkpoint_id == checkpoint_id
                        )
                        or bool(
                            build_retry_origin.prior_command
                            and build_retry_origin.prior_command == checkpoint_command
                            and failed_tasks[0].name == "build_agent"
                        )
                    )
                )
            else:
                valid = checkpoint_command is None
            if not valid:
                raise ConflictError("A newer workflow has superseded this recovery.")
        if revision_approval_id is not None:
            revision_generation = (
                len(snapshot.tasks) == 1
                and snapshot.tasks[0].name == "build_agent"
                and snapshot.values.get("phase") == "revision_started"
            )
            waiting_review = (
                len(snapshot.tasks) == 1
                and snapshot.tasks[0].name == "build_decision_gate"
                and snapshot.interrupts
                and snapshot.values.get("phase") == "waiting_for_build_approval"
            )
            if (
                checkpoint_command != command_id
                or snapshot.values.get("approval_id") != str(revision_approval_id)
                or not (revision_generation or waiting_review)
            ):
                raise ConflictError(
                    "The workflow checkpoint no longer matches this Build revision."
                )
        actor_changed = snapshot.values.get("actor_id") != expected_state.get(
            "actor_id"
        )
        # The worker reauthorizes the original command on every claim. A reviewer
        # resuming that exact command can finish generation triggered by their
        # approval even when the next section belongs to another reviewer.
        same_command_recovery = (
            bool(recovery_checkpoint_id or revision_approval_id)
            and checkpoint_command == command_id
        )
        if actor_changed and not same_command_recovery:
            await require_command_editor(
                runtime_context.session,
                runtime_context.principal,
                UUID(expected_state["system_id"]),
                RetryCurrentStepAction(
                    action="retry_current_step",
                    conversation_id=UUID(expected_state["conversation_id"]),
                ),
            )
        require_checkpoint_scope(
            snapshot.values,
            expected_state,
            runtime_context,
            allow_actor_change=actor_changed,
        )
        if snapshot.interrupts and not failed_tasks:
            return _checkpoint_update({"__interrupt__": snapshot.interrupts})
        if not snapshot.tasks and snapshot.values.get("phase") == "completed":
            return _checkpoint_update({"__completed__": True})
        interrupted_build = (
            resume_interrupted_build
            and checkpoint_command == command_id
            and len(snapshot.tasks) == 1
            and snapshot.tasks[0].name == "build_agent"
        )
        if snapshot.interrupts or (not interrupted_build and len(failed_tasks) != 1):
            raise ConflictError("The workflow has no failed agent step to retry.")
        if build_retry_origin and not build_retry_origin.checkpoint_id and failed_tasks:
            build_retry_origin.checkpoint_id = checkpoint_id
        return self._updates(graph, None, config, runtime_context)

    async def prepare_requirements_decision_stream(
        self,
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
    ) -> AsyncIterator[dict[str, object]]:
        """Prepare requirements decision stream for the next backend operation."""
        graph = self._require_graph()
        config, command = await prepare_requirements_decision_resume(
            graph, expected_state, request, runtime_context
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_data_design_decision_stream(
        self,
        expected_state: ContextAgentState,
        request: DecideDataDesignAction,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Prepare a validated resume for one Data Design approval gate."""
        graph = self._require_graph()
        config, command = await prepare_data_design_decision_resume(
            graph, expected_state, request, runtime_context
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_data_sources_stream(
        self,
        expected_state: ContextAgentState,
        request: StartDataDesignAction,
        runtime_context: AgentRuntimeContext,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume uploaded sources or start Data Design on an unused thread."""
        graph = self._require_graph()
        config = graph_config(expected_state)
        snapshot = await graph.aget_state(config)
        if snapshot.values.get("phase") == "waiting_for_data_sources":
            config, command = await prepare_data_sources_resume(
                graph, expected_state, request, runtime_context
            )
            return self._updates(graph, command, config, runtime_context)
        require_initial_scope(expected_state, runtime_context)
        expected_state["data_design_source_ids"] = (
            [str(item) for item in request.source_artifact_ids]
            if request.source_artifact_ids is not None
            else None
        )
        return self._updates(graph, expected_state, config, runtime_context)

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
            # A reviewer can resume a thread another user opened. Track the command
            # in checkpoint metadata without writing to the interrupted graph state.
            command_id = str(runtime_context.correlation_id)
            stream = graph.astream(
                input_value,
                config={**config, "metadata": {_RECOVERY_COMMAND: command_id}},
                context=runtime_context,
                stream_mode=["updates", "custom"],
            )
            try:
                async with aclosing(stream):
                    async for mode, value in stream:
                        if mode == "updates" and isinstance(value, Mapping):
                            yield dict(value)
                        elif mode == "custom" and isinstance(value, Mapping):
                            yield {"__progress__": dict(value)}
            except ProviderUnavailableError as error:
                if error.retryable_generation:
                    try:
                        snapshot = await graph.aget_state(config)
                        if (
                            len(snapshot.tasks) == 1
                            and snapshot.tasks[0].name in _RECOVERABLE_GENERATION_NODES
                            and snapshot.tasks[0].error is not None
                            and not snapshot.interrupts
                            and (snapshot.metadata or {}).get(_RECOVERY_COMMAND)
                            == command_id
                        ):
                            error.recovery_checkpoint_id = snapshot.config[
                                "configurable"
                            ].get("checkpoint_id")
                    except Exception:
                        logger.warning(
                            "Could not identify a checkpoint for automatic recovery.",
                            exc_info=True,
                        )
                raise

        return iterate()
