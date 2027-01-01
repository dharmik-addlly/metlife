"""Validate and stream compiled AIAE graph work.

This facade handles new runs, approved resumes, retries, and checkpoint-safe updates
before the workflow layer converts them into public events."""

import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import aclosing, suppress
from dataclasses import replace
from uuid import UUID

from langgraph.types import Command, StateSnapshot
from sqlalchemy import select

from core.v1.services.agents.graph.boundary import Snapshot
from core.v1.services.agents.graph.checkpoints import WorkflowGraph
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
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    BuildRetryOrigin,
    ContextAgentState,
)
from core.v1.services.data_design.decision import DataDesignDecisionService
from core.v1.services.lifecycle.deliverable import PENDING_ARCHITECTURE_DECISIONS
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    require_current_draft,
)
from core.v1.services.lifecycle.review_draft import has_pending_review_questions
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
from model.database.v1 import AgentRun, Approval, AuditEvent, System
from utils.v1.enum import ApprovalStatus, ContextDecision, LifecycleStage
from utils.v1.errors import ConflictError, ProviderUnavailableError
from utils.v1.section_access import require_command_editor

logger = logging.getLogger(__name__)
_RECOVERY_COMMAND = "aiae_workflow_correlation_id"

_MAPPING_HANDOFF = {
    "data_sources_check": "data_source_readiness",
    "data_sources_started": "data_sources_agent",
    "data_mapping_started": "data_mapping_agent",
    "waiting_for_data_sources": "data_source_gate",
    "waiting_for_data_mapping_approval": "data_mapping_gate",
}


async def _require_mapping_checkpoint(
    snapshot: StateSnapshot | Snapshot,
    expected_state: ContextAgentState,
    runtime: AgentRuntimeContext,
) -> None:
    """Resume only the original command and the exact saved handoff artifact."""
    require_checkpoint_scope(
        snapshot.values, expected_state, runtime, allow_actor_change=True
    )
    phase = snapshot.values.get("phase")
    if (
        (snapshot.metadata or {}).get(_RECOVERY_COMMAND) != str(runtime.correlation_id)
        or len(snapshot.tasks) != 1
        or snapshot.tasks[0].name != _MAPPING_HANDOFF.get(phase)
        or (snapshot.interrupts and not phase.startswith("waiting_for_"))
    ):
        raise ConflictError("The Field Mapping handoff has changed.")
    if phase in {"data_mapping_started", "waiting_for_data_mapping_approval"}:
        artifact_id = snapshot.values.get("data_design_artifact_id")
        if not artifact_id:
            raise ConflictError("The Field Mapping checkpoint is incomplete.")
        await require_current_draft(
            runtime.session,
            UUID(expected_state["system_id"]),
            UUID(expected_state["system_version_id"]),
            "data_source_catalog"
            if phase == "data_mapping_started"
            else "data_mapping_feasibility",
            UUID(artifact_id),
        )


# These stages bind draft recovery to the interrupted command. Delivery and
# prototype stages opt in separately after verifying their own repair cache.
_REVIEW_REPAIR_NODES = {
    "context_package_agent",
    "requirements_agent",
    "test_cases_agent",
    "data_sources_agent",
    "data_mapping_agent",
    "data_model_agent",
}

# These nodes generate an artifact and can be resumed before a result is saved.
_RECOVERABLE_GENERATION_NODES = _REVIEW_REPAIR_NODES | {
    "clarification_agent",
    "data_flow_agent",
    "architecture_agent",
    "synthetic_data_agent",
    "planning_agent",
    "prototype_agent",
}


def _failed_generation(
    snapshot: StateSnapshot | Snapshot,
    *,
    review_repair: bool = False,
) -> tuple[str, str, str] | None:
    """Only a single failed generation can resume without another decision."""
    if snapshot.interrupts or len(snapshot.tasks) != 1:
        return None
    task = snapshot.tasks[0]
    metadata = snapshot.metadata or {}
    if review_repair and (
        task.name not in _REVIEW_REPAIR_NODES
        or not task.id
        or metadata.get("aiae_transition_kind", "failed") != "failed"
    ):
        return None
    owner = metadata.get(_RECOVERY_COMMAND)
    if (
        task.name not in _RECOVERABLE_GENERATION_NODES
        or task.error is None
        or not isinstance(owner, str)
        or not owner
    ):
        return None
    return owner, task.name, task.id


async def _checkpoint_update(
    update: dict[str, object],
) -> AsyncIterator[dict[str, object]]:
    """Replay a settled checkpoint without executing its paused graph nodes."""
    yield update


async def _blocked_architecture_review(
    snapshot: StateSnapshot | Snapshot, runtime: AgentRuntimeContext
) -> bool:
    """Recognize a saved human gate retained by an earlier rejected approval."""
    artifact = snapshot.values.get("architecture_artifact_id")
    if (
        not isinstance(snapshot, Snapshot)
        or snapshot.metadata.get("aiae_transition_kind") != "failed"
        or snapshot.values.get("phase") != "waiting_for_architecture_approval"
        or not artifact
        or snapshot.interrupts
        != ({"kind": "architecture_decision", "artifact_id": artifact},)
        or len(snapshot.tasks) != 1
        or snapshot.tasks[0].name != "architecture_decision_gate"
        or snapshot.tasks[0].error != "ConflictError"
    ):
        return False
    system = UUID(snapshot.values["system_id"])
    version = UUID(snapshot.values["system_version_id"])
    artifact_id = UUID(artifact)
    if runtime.agent_run_id and not await runtime.session.scalar(
        select(AgentRun.id)
        .where(
            AgentRun.system_id == system,
            AgentRun.system_version_id == version,
            AgentRun.conversation_id == UUID(snapshot.values["conversation_id"]),
            AgentRun.correlation_id == UUID(snapshot.metadata[_RECOVERY_COMMAND]),
            AgentRun.action == "decide_architecture",
            AgentRun.request_payload["artifact_id"].as_string() == artifact,
            AgentRun.request_payload["decision"].as_string() == "approve",
            AgentRun.status == "failed",
            AgentRun.current_message == PENDING_ARCHITECTURE_DECISIONS,
        )
        .limit(1)
    ):
        # A failed owner edit must keep its own diagnostic.
        return False
    if not await has_pending_review_questions(
        runtime.session, system, version, artifact_id, PENDING_ARCHITECTURE_DECISIONS
    ):
        return False
    await require_current_draft(
        runtime.session, system, version, "architecture_design", artifact_id
    )
    return True


async def _cancelled_generation(
    snapshot: Snapshot, runtime: AgentRuntimeContext
) -> bool:
    """Cancellation can fence the final write before the node records an error."""
    if (
        snapshot.interrupts
        or len(snapshot.tasks) != 1
        # Build persists its own durable checkpoint/journal, so manual retry
        # can resume a cancelled build_agent whose cancel fenced the head write.
        or snapshot.tasks[0].name
        not in (_RECOVERABLE_GENERATION_NODES | {"build_agent"})
        or snapshot.tasks[0].error is not None
        or not snapshot.config.get("configurable", {}).get("fence")
    ):
        return False
    owner = snapshot.metadata.get(_RECOVERY_COMMAND)
    if not owner:
        return False
    try:
        command = UUID(owner)
    except ValueError:
        return False
    state = snapshot.values
    return bool(
        await runtime.session.scalar(
            select(AgentRun.id)
            .join(System, System.id == AgentRun.system_id)
            .where(
                AgentRun.correlation_id == command,
                AgentRun.system_id == UUID(state["system_id"]),
                AgentRun.system_version_id == UUID(state["system_version_id"]),
                AgentRun.system_version_id == System.working_version_id,
                AgentRun.conversation_id == UUID(state["conversation_id"]),
                AgentRun.status == "cancelled",
                AgentRun.cancel_requested_at.is_not(None),
                AgentRun.attempt_count > 0,
            )
            .limit(1)
        )
    )


class AgentGraphStreaming:
    """Prepare and stream new runs, decisions, answers, and retries."""

    _graph: WorkflowGraph | None

    async def prepare_generation_reclaim(
        self,
        state: ContextAgentState,
        runtime: AgentRuntimeContext,
        answers: ClarificationAnswersRequest | None = None,
    ) -> AsyncIterator[dict[str, object]] | None:
        """Continue a reclaimed native command at its last published successor.

        A worker can die between publishing a transition and persisting the
        public event. Only the interrupted command owns that successor. Before
        its first transition the original request still needs normal admission.
        """
        require_initial_scope(state, runtime)
        graph = self._require_graph()
        saved = await graph.aget_state(graph_config(state))
        if not isinstance(saved, Snapshot) or not saved.values:
            return None
        if saved.metadata.get(_RECOVERY_COMMAND) != str(runtime.correlation_id):
            # A fresh revision or answer still has to validate its preceding
            # gate. A start_* command retried before publishing its first
            # transition (e.g. ConversationBusyError) also falls through to
            # normal admission when the prior head is settled.
            if (
                answers is not None
                or state["operation"].endswith("revision")
                or saved.metadata.get("aiae_transition_kind")
                in {"completed", "waiting"}
            ):
                return None
            raise ConflictError("A newer workflow has superseded this recovery.")
        require_checkpoint_scope(saved.values, state, runtime)
        kind = saved.metadata["aiae_transition_kind"]
        phase = saved.values.get("phase", "")
        if answers is not None:
            # Starting the gate retains its interrupt until the answer commits.
            if saved.interrupts and kind != "waiting":
                return None
            # A focused answer never initiates a replacement. Its checkpoint
            # may still carry the target of the earlier edit it is resuming.
            expected_replacement = (
                None
                if saved.values.get("permission_scope_follow_up")
                else saved.values.get("replaces_context_package_id")
            )
            if phase in {"clarification_started", "context_draft_started"} and (
                saved.values.get("question_batch_id") != str(answers.question_batch_id)
                or expected_replacement
                != (
                    str(answers.replaces_package_id)
                    if answers.replaces_package_id
                    else None
                )
            ):
                raise ConflictError("The saved answer batch has changed.")
        elif any(
            saved.values.get(field) != state[field]
            for field in ("operation", "artifact_ids", "correlation_id")
            if field in state
        ):
            raise ConflictError("The interrupted generation inputs have changed.")
        if kind == "waiting" and saved.interrupts:
            return _checkpoint_update({"__interrupt__": saved.interrupts})
        if kind == "completed" and phase == "completed" and not saved.tasks:
            return _checkpoint_update({"__completed__": True})
        if (
            not saved.interrupts
            and len(saved.tasks) == 1
            and kind in {"advanced", "started", "cancelled"}
        ):
            node = saved.tasks[0].name
            if (
                node in _RECOVERABLE_GENERATION_NODES
                or node in {"data_source_readiness", "final_tests_agent"}
                or (phase.startswith("waiting_for_") and node.endswith("_gate"))
            ):
                return self._updates(graph, None, saved.config, runtime)
        raise ConflictError("The interrupted generation cannot resume at this step.")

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
            # Answering during review consumes the decision gate before the
            # correction runs. Resume that exact failed node with its draft.
            step = snapshot.values.get("data_design_step")
            if (
                snapshot.values.get("phase") == "data_design_revising"
                and step in {"mapping", "flow", "model"}
                and state["operation"] == f"data_{step}_revision"
                and (origin := _failed_generation(snapshot))
                and origin[1] == f"data_{step}_agent"
            ):
                return await self.prepare_retry_stream(
                    state,
                    runtime_context,
                    recovery_checkpoint_id=snapshot.config["configurable"].get(
                        "checkpoint_id"
                    ),
                    recovery_origin=origin,
                )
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
            if state["operation"] in {
                "data_model_revision",
                "data_mapping_revision",
            } and snapshot.values.get("phase") in {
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
                    reopening = (
                        AuditEvent.event_type == "data_model.reopened_for_qa"
                        if state["operation"] == "data_model_revision"
                        else (
                            (AuditEvent.event_type == "data_model.field_rename")
                            & (
                                AuditEvent.correlation_id
                                == runtime_context.correlation_id
                            )
                        )
                    )
                    if str(er.id) == snapshot.values.get(
                        "data_design_artifact_id"
                    ) and await runtime_context.session.scalar(
                        select(AuditEvent.id)
                        .where(
                            AuditEvent.system_id == system_id,
                            AuditEvent.subject_id == er.id,
                            reopening,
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
        *,
        reclaim_approval: bool = False,
    ) -> AsyncIterator[dict[str, object]]:
        """Validate a decision or recover its already-approved Requirements step."""

        graph = self._require_graph()
        if reclaim_approval and request.decision is ContextDecision.APPROVE:
            require_initial_scope(expected_state, runtime_context)
            config = graph_config(expected_state)
            snapshot = await graph.aget_state(config)
            phase = snapshot.values.get("phase")
            if (
                (snapshot.metadata or {}).get(_RECOVERY_COMMAND)
                == str(runtime_context.correlation_id)
                and snapshot.values.get("context_package_artifact_id")
                == str(request.package_artifact_id)
                and snapshot.values.get("decision") == ContextDecision.APPROVE
                and phase
                in {"requirements_started", "waiting_for_requirements_approval"}
            ):
                require_checkpoint_scope(
                    snapshot.values,
                    expected_state,
                    runtime_context,
                    allow_actor_change=True,
                )
                artifact, _ = await approved_input(
                    runtime_context.session,
                    UUID(expected_state["system_id"]),
                    UUID(expected_state["system_version_id"]),
                    "context_package",
                )
                if artifact.id != request.package_artifact_id:
                    raise ConflictError("The approved Context Package changed.")
                if phase == "waiting_for_requirements_approval" and snapshot.interrupts:
                    return _checkpoint_update({"__interrupt__": snapshot.interrupts})
                if (
                    len(snapshot.tasks) == 1
                    and snapshot.tasks[0].name == "requirements_agent"
                    and not snapshot.interrupts
                ):
                    return self._updates(graph, None, config, runtime_context)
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
        recovery_origin: tuple[str, str, str] | None = None,
        resume_interrupted_build: bool = False,
        revision_approval_id: UUID | None = None,
        build_retry_origin: BuildRetryOrigin | None = None,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume failed work or replay the current approval/completion state."""

        require_initial_scope(expected_state, runtime_context)
        graph = self._require_graph()
        config = graph_config(expected_state)
        snapshot = await graph.aget_state(config)
        if isinstance(snapshot, Snapshot):
            config = snapshot.config
        checkpoint_command = (snapshot.metadata or {}).get(_RECOVERY_COMMAND)
        command_id = str(runtime_context.correlation_id)
        failed_tasks = [task for task in snapshot.tasks if task.error is not None]
        checkpoint_id = (
            (getattr(snapshot, "config", None) or {})
            .get("configurable", {})
            .get("checkpoint_id")
        )
        if recovery_origin is not None and (
            not recovery_checkpoint_id
            or _failed_generation(snapshot) != recovery_origin
        ):
            raise ConflictError("The failed task has changed since this retry.")
        if recovery_checkpoint_id and (
            checkpoint_id != recovery_checkpoint_id
            or (
                recovery_origin is None and checkpoint_command not in {None, command_id}
            )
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
        manual_retry = not (
            recovery_checkpoint_id
            or resume_interrupted_build
            or revision_approval_id
            or (
                build_retry_origin
                and (
                    build_retry_origin.checkpoint_id
                    or build_retry_origin.prior_command
                )
            )
        )
        if snapshot.interrupts and (
            not failed_tasks
            or (
                manual_retry
                and await _blocked_architecture_review(snapshot, runtime_context)
            )
        ):
            return _checkpoint_update({"__interrupt__": snapshot.interrupts})
        if not snapshot.tasks and snapshot.values.get("phase") == "completed":
            return _checkpoint_update({"__completed__": True})
        interrupted_build = (
            resume_interrupted_build
            and checkpoint_command == command_id
            and len(snapshot.tasks) == 1
            and snapshot.tasks[0].name == "build_agent"
        )
        resume_cancelled = (
            isinstance(snapshot, Snapshot)
            and manual_retry
            and not failed_tasks
            and await _cancelled_generation(snapshot, runtime_context)
        )
        if snapshot.interrupts or (
            not interrupted_build and not resume_cancelled and len(failed_tasks) != 1
        ):
            raise ConflictError("The workflow has no failed agent step to retry.")
        if build_retry_origin and not build_retry_origin.checkpoint_id and failed_tasks:
            build_retry_origin.checkpoint_id = checkpoint_id
        draft_origin = (snapshot.metadata or {}).get(
            "aiae_draft_origin"
        ) or checkpoint_command
        if failed_tasks and failed_tasks[0].name == "requirements_agent":
            # Older Requirements retries wrote their latest rejected draft
            # under the interrupted command, even when the original workflow
            # started earlier. Prefer that draft when resuming a retry chain.
            draft_origin = checkpoint_command or draft_origin
        if (
            failed_tasks
            and failed_tasks[0].name
            in {
                "data_sources_agent",
                "data_mapping_agent",
                "data_flow_agent",
                "data_model_agent",
                "requirements_agent",
                "test_cases_agent",
            }
            and draft_origin
            and draft_origin != command_id
        ):
            # A manual retry has a new audit identity. Only the cached draft
            # lookup uses the interrupted command, after scope validation.
            with suppress(ValueError):
                runtime_context = replace(
                    runtime_context,
                    data_review_origin=(
                        failed_tasks[0].name,
                        UUID(str(draft_origin)),
                    ),
                )
        # LangGraph keeps the original command on the failed checkpoint until
        # the node succeeds. Bind a manual retry only after the scope checks.
        retry_target = None
        if (
            checkpoint_id
            and checkpoint_command != command_id
            and not build_retry_origin
            and (origin := _failed_generation(snapshot))
        ):
            retry_target = (checkpoint_id, origin)
        return self._updates(
            graph, None, config, runtime_context, retry_target=retry_target
        )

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
        *,
        reclaim_approval: bool = False,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume a decision or its interrupted handoff to Field Mapping."""
        graph = self._require_graph()
        if (
            reclaim_approval
            and isinstance(request, DecideRequirementsAction)
            and request.decision is ContextDecision.APPROVE
        ):
            require_initial_scope(expected_state, runtime_context)
            config = graph_config(expected_state)
            snapshot = await graph.aget_state(config)
            phase = snapshot.values.get("phase")
            if phase in _MAPPING_HANDOFF:
                await _require_mapping_checkpoint(
                    snapshot, expected_state, runtime_context
                )
                if snapshot.values.get("requirement_baseline_artifact_id") != str(
                    request.artifact_id
                ):
                    raise ConflictError("The Requirements handoff has changed.")
                baseline, _ = await approved_input(
                    runtime_context.session,
                    UUID(expected_state["system_id"]),
                    UUID(expected_state["system_version_id"]),
                    "requirement_baseline",
                )
                approval_id = snapshot.values.get("approval_id")
                if (
                    baseline.id != request.artifact_id
                    or not approval_id
                    or not await runtime_context.session.scalar(
                        select(Approval.id).where(
                            Approval.id == UUID(approval_id),
                            Approval.subject_id == baseline.id,
                            Approval.status == ApprovalStatus.APPROVED,
                            Approval.invalidated_at.is_(None),
                            Approval.superseded_by_id.is_(None),
                        )
                    )
                ):
                    raise ConflictError("The approved requirements have changed.")
                if snapshot.interrupts:
                    return _checkpoint_update({"__interrupt__": snapshot.interrupts})
                return self._updates(graph, None, config, runtime_context)
        config, command = await prepare_requirements_decision_resume(
            graph, expected_state, request, runtime_context
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_data_design_decision_stream(
        self,
        expected_state: ContextAgentState,
        request: DecideDataDesignAction,
        runtime_context: AgentRuntimeContext,
        *,
        reclaim_revision: bool = False,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume a Data Design decision or its already accepted automatic edit."""
        graph = self._require_graph()
        if (
            reclaim_revision
            and not request.revise_after_request
            and request.decision is ContextDecision.APPROVE
            and runtime_context.agent_run_id
        ):
            require_initial_scope(expected_state, runtime_context)
            snapshot = await graph.aget_state(graph_config(expected_state))
            require_checkpoint_scope(
                snapshot.values,
                expected_state,
                runtime_context,
                allow_actor_change=True,
            )
            state = snapshot.values
            step = request.step.value
            gate_phase = f"waiting_for_data_{step}_approval"
            metadata = snapshot.metadata or {}
            owner = metadata.get("aiae_head_command", metadata.get(_RECOVERY_COMMAND))
            at_original_gate = state.get("phase") == gate_phase and state.get(
                "data_design_artifact_id"
            ) == str(request.artifact_id)
            if (
                not at_original_gate
                or metadata.get("aiae_transition_kind") in {"started", "cancelled"}
            ):
                if owner != str(runtime_context.correlation_id):
                    raise ConflictError(
                        "A newer workflow has superseded this approval."
                    )
                next_step = {
                    "mapping": "flow",
                    "flow": "model",
                    "model": "architecture",
                }.get(step)
                if (
                    next_step is None
                    or len(snapshot.tasks) != 1
                    or metadata.get("aiae_transition_kind") == "failed"
                ):
                    raise ConflictError(
                        "The interrupted Data Design approval cannot resume here."
                    )
                approval_id = state.get("approval_id")
                if not approval_id or not await runtime_context.session.scalar(
                    select(Approval.id).where(
                        Approval.id == UUID(approval_id),
                        Approval.subject_id == request.artifact_id,
                        Approval.status == ApprovalStatus.APPROVED,
                        Approval.invalidated_at.is_(None),
                        Approval.superseded_by_id.is_(None),
                    )
                ):
                    raise ConflictError(
                        "The approved Data Design artifact has changed."
                    )
                started_phase = (
                    "architecture_started"
                    if next_step == "architecture"
                    else f"data_{next_step}_started"
                )
                next_gate = (
                    "waiting_for_architecture_approval"
                    if next_step == "architecture"
                    else f"waiting_for_data_{next_step}_approval"
                )
                agent_node = (
                    "architecture_agent"
                    if next_step == "architecture"
                    else f"data_{next_step}_agent"
                )
                gate_node = (
                    "architecture_gate"
                    if next_step == "architecture"
                    else f"data_{next_step}_gate"
                )
                node = snapshot.tasks[0].name
                if (
                    state.get("phase") == next_gate
                    and node == gate_node
                    and snapshot.interrupts
                ):
                    return _checkpoint_update({"__interrupt__": snapshot.interrupts})
                if (
                    state.get("phase") == started_phase
                    and node == agent_node
                    and not snapshot.interrupts
                ):
                    return self._updates(graph, None, snapshot.config, runtime_context)
                raise ConflictError(
                    "The interrupted Data Design approval cannot resume here."
                )
        if (
            reclaim_revision
            and request.revise_after_request
            and runtime_context.agent_run_id
        ):
            require_initial_scope(expected_state, runtime_context)
            snapshot = await graph.aget_state(graph_config(expected_state))
            require_checkpoint_scope(
                snapshot.values,
                expected_state,
                runtime_context,
                allow_actor_change=True,
            )
            state = snapshot.values
            step = request.step.value
            gate_phase = f"waiting_for_data_{step}_approval"
            metadata = snapshot.metadata or {}
            owner = metadata.get("aiae_head_command", metadata.get(_RECOVERY_COMMAND))
            at_original_gate = state.get("phase") == gate_phase and state.get(
                "data_design_artifact_id"
            ) == str(request.artifact_id)
            # An untouched human gate belongs to the preceding command. Once
            # claimed, only the worker for that physical head may continue it.
            if (
                not at_original_gate
                or metadata.get("aiae_transition_kind") in {"started", "cancelled"}
            ) and owner != str(runtime_context.correlation_id):
                raise ConflictError("A newer workflow has superseded this revision.")
            # Before the gate publishes, its usual validated decision path is safe.
            if not at_original_gate:
                if (
                    state.get("data_design_step") != step
                    or len(snapshot.tasks) != 1
                    or metadata.get("aiae_transition_kind") == "failed"
                ):
                    raise ConflictError(
                        "The recorded Data Design revision has changed."
                    )
                current_id = (
                    await DataDesignDecisionService.revision_checkpoint_artifact(
                        runtime_context.session,
                        runtime_context.principal,
                        UUID(expected_state["system_id"]),
                        UUID(expected_state["system_version_id"]),
                        UUID(expected_state["conversation_id"]),
                        request,
                        runtime_context.correlation_id,
                        state.get("approval_id"),
                    )
                )
                node = snapshot.tasks[0].name
                revising = (
                    state.get("phase") == "data_design_revising"
                    and node == f"data_{step}_agent"
                    and state.get("data_design_artifact_id") == str(request.artifact_id)
                )
                at_gate = (
                    state.get("phase") == gate_phase
                    and node == f"data_{step}_gate"
                    and state.get("data_design_artifact_id") == str(current_id)
                    and current_id != request.artifact_id
                )
                if at_gate and snapshot.interrupts:
                    return _checkpoint_update({"__interrupt__": snapshot.interrupts})
                if (revising or at_gate) and not snapshot.interrupts:
                    return self._updates(graph, None, snapshot.config, runtime_context)
                raise ConflictError(
                    "The interrupted Data Design revision cannot resume here."
                )
        config, command = await prepare_data_design_decision_resume(
            graph, expected_state, request, runtime_context
        )
        return self._updates(graph, command, config, runtime_context)

    async def prepare_data_sources_stream(
        self,
        expected_state: ContextAgentState,
        request: StartDataDesignAction,
        runtime_context: AgentRuntimeContext,
        *,
        reclaim: bool = False,
    ) -> AsyncIterator[dict[str, object]]:
        """Resume uploaded sources or start Data Design on an unused thread."""
        graph = self._require_graph()
        config = graph_config(expected_state)
        snapshot = await graph.aget_state(config)
        phase = snapshot.values.get("phase")
        selection = (
            [str(item) for item in request.source_artifact_ids]
            if request.source_artifact_ids is not None
            else None
        )
        if reclaim and phase not in {None, "starting", "waiting_for_data_sources"}:
            await _require_mapping_checkpoint(snapshot, expected_state, runtime_context)
            if snapshot.values.get("data_design_source_ids") != selection:
                raise ConflictError("The Field Mapping source selection has changed.")
            if snapshot.interrupts:
                return _checkpoint_update({"__interrupt__": snapshot.interrupts})
            # A new graph input would regenerate the catalog and invalidate every
            # mapping batch and review checkpoint bound to its original object ID.
            return self._updates(graph, None, config, runtime_context)
        if phase == "waiting_for_data_sources":
            config, command = await prepare_data_sources_resume(
                graph, expected_state, request, runtime_context
            )
            return self._updates(graph, command, config, runtime_context)
        require_initial_scope(expected_state, runtime_context)
        expected_state["data_design_source_ids"] = selection
        return self._updates(graph, expected_state, config, runtime_context)

    @staticmethod
    def _updates(
        graph: WorkflowGraph,
        input_value: ContextAgentState | Command | None,
        config: dict[str, object],
        runtime_context: AgentRuntimeContext,
        *,
        retry_target: tuple[str, tuple[str, str, str]] | None = None,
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
                # A cached exception must never retain an earlier command's fence.
                error.recovery_checkpoint_id = None
                error.recovery_origin = None
                retry = error.retryable_generation
                if retry or (
                    isinstance(error, QualityReviewError)
                    and error.can_repair_checkpoint
                ):
                    try:
                        snapshot = await graph.aget_state(config)
                        failed = _failed_generation(snapshot, review_repair=not retry)
                        checkpoint_id = (
                            (snapshot.config or {})
                            .get("configurable", {})
                            .get("checkpoint_id")
                        )
                        if (
                            failed
                            and checkpoint_id
                            and (
                                failed[0] == command_id
                                or retry_target == (checkpoint_id, failed)
                            )
                        ):
                            error.recovery_checkpoint_id = checkpoint_id
                            # Pin even same-command review repairs to this exact
                            # node and task, rechecked before starting the retry.
                            if not retry or failed[0] != command_id:
                                error.recovery_origin = failed
                    except Exception:
                        logger.warning(
                            "Could not identify a checkpoint for automatic recovery.",
                            exc_info=True,
                        )
                raise

        return iterate()
