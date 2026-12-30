"""Typed, checkpoint-safe state for the AIAE Context graph.

Durable state contains identifiers and lifecycle values that can safely be checkpointed
as JSON. Request-scoped objects such as database sessions, providers and artifact
storage stay in AgentRuntimeContext and are never persisted.
"""

from dataclasses import dataclass, field
from typing import Literal, TypedDict, TypeVar
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.budget import ProjectBudget
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal

AgentOperation = Literal[
    "context_intake",
    "context_refresh",
    "lifecycle",
    "revision",
    "chat",
    "requirements",
    "requirements_revision",
    "test_cases",
    "test_cases_revision",
    "data_sources",
    "data_sources_revision",
    "data_design_revising",
    "data_mapping_revision",
    "data_flow_revision",
    "data_model_revision",
    "final_tests",
    "architecture",
    "architecture_revision",
    "synthetic_data",
    "synthetic_data_revision",
    "planning",
    "planning_revision",
    "prototype",
    "prototype_revision",
    "build",
    "build_revision",
]
AgentPhase = Literal[
    "revision_started",
    "architecture_started",
    "waiting_for_architecture_approval",
    "architecture_revision",
    "waiting_for_synthetic_data_approval",
    "synthetic_data_revision",
    "waiting_for_final_tests_approval",
    "final_tests_failed",
    "starting",
    "clarification_started",
    "waiting_for_answers",
    "context_draft_started",
    "waiting_for_approval",
    "revision_discussion",
    "requirements_started",
    "chat_started",
    "chat_completed",
    "completed",
    "waiting_for_requirements_approval",
    "requirements_revision",
    "test_cases_started",
    "waiting_for_test_case_approval",
    "test_cases_revision",
    "data_design_revising",
    "data_sources_check",
    "data_sources_started",
    "waiting_for_data_sources",
    "data_sources_revision",
    "data_mapping_started",
    "waiting_for_data_mapping_approval",
    "data_mapping_revision",
    "data_mapping_repair",
    "data_flow_repair",
    "data_flow_started",
    "waiting_for_data_flow_approval",
    "data_flow_revision",
    "data_model_started",
    "waiting_for_data_model_approval",
    "data_model_revision",
    "failed",
    "waiting_for_planning_approval",
    "planning_revision",
    "waiting_for_prototype_approval",
    "waiting_for_build_approval",
    "build_revision",
    "prototype_revision",
]


class ContextAgentState(TypedDict, total=False):
    """Durable graph data; never place source or generated content here."""

    operation: AgentOperation
    phase: AgentPhase
    workspace_id: str
    system_id: str
    system_version_id: str
    conversation_id: str
    actor_id: str
    correlation_id: str
    artifact_ids: list[str]
    data_design_source_ids: list[str] | None
    generated_write_reference: dict | None
    flow_write_blocker: str | None
    flow_write_repair_sha256: str
    data_mapping_blocker: str | None
    data_mapping_repair_sha256: str
    mapping_repair_steps: list[str]
    blocked_model_reference: str | None
    question_batch_id: str
    single_optional_question: bool
    exact_choice_reply_ids: list[str]
    permission_scope_follow_up: bool
    context_package_artifact_id: str
    replaces_context_package_id: str | None
    refresh_base_artifact_id: str | None
    refresh_source_artifact_id: str | None
    refresh_replaced_source_id: str | None
    refresh_feedback_id: str | None
    context_package_direct: bool
    requirement_baseline_artifact_id: str
    final_tests_artifact_id: str
    architecture_artifact_id: str
    synthetic_data_artifact_id: str
    test_case_baseline_artifact_id: str
    implementation_plan_artifact_id: str
    build_artifact_id: str
    github_delivery_status: str
    prototype_artifact_id: str
    data_design_step: str
    data_design_artifact_id: str
    approval_ids: list[str]
    remaining_roles: list[str]
    approval_id: str
    decision: str
    review_comment: str
    request_message_id: str
    review_intent: Literal["answer", "suggest"] | None
    review_artifact_id: str | None
    review_section_kind: str | None
    chat_message_id: str
    updated_display_artifact_id: str
    last_execution_id: str
    error_code: str


ResultT = TypeVar("ResultT")


@dataclass
class BuildRetryOrigin:
    """Bind a plain retry to the failed graph state it was authorized to resume."""

    checkpoint_id: str | None = None
    prior_command: str | None = None


@dataclass(slots=True)
class AgentResultSink:
    """Hold response objects for one request without checkpointing them."""

    _values: dict[str, object] = field(default_factory=dict)

    def set(self, key: str, value: object) -> None:
        """Set agent result sink for the current operation."""
        self._values[key] = value

    def take(self, key: str, result_type: type[ResultT]) -> ResultT | None:
        """Consume an optional handoff between nodes in the same invocation."""
        if key not in self._values:
            return None
        value = self.require(key, result_type)
        del self._values[key]
        return value

    def require(self, key: str, result_type: type[ResultT]) -> ResultT:
        """Return the required value for agent result sink or raise an error."""
        try:
            value = self._values[key]
        except KeyError as exc:
            raise LookupError(f"Agent result {key!r} is unavailable.") from exc
        if not isinstance(value, result_type):
            raise TypeError(f"Agent result {key!r} has an unexpected type.")
        return value


@dataclass(frozen=True, slots=True)
class AgentRuntimeContext:
    """Request-scoped dependencies supplied to nodes but never persisted."""

    session: AsyncSession
    principal: CurrentPrincipal
    provider: AIProvider | None
    storage: ArtifactStorage
    correlation_id: UUID
    results: AgentResultSink
    approved_plan_id: UUID | None = None
    agent_run_id: UUID | None = None
    data_review_origin: tuple[str, UUID] | None = None
    budget: ProjectBudget | None = None


def require_agent_context(context: AgentRuntimeContext | None) -> AgentRuntimeContext:
    """Return the request dependencies required by a running graph node."""
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    return context


def create_context_state(
    *,
    operation: AgentOperation,
    workspace_id: UUID,
    system_id: UUID,
    system_version_id: UUID,
    conversation_id: UUID,
    actor_id: UUID,
    correlation_id: UUID,
    artifact_ids: list[UUID] | None = None,
    request_message_id: UUID | None = None,
) -> ContextAgentState:
    """Create a JSON-serializable initial state for one graph invocation."""

    state = ContextAgentState(
        operation=operation,
        phase="starting",
        workspace_id=str(workspace_id),
        system_id=str(system_id),
        system_version_id=str(system_version_id),
        conversation_id=str(conversation_id),
        actor_id=str(actor_id),
        correlation_id=str(correlation_id),
    )
    if artifact_ids is not None:
        state["artifact_ids"] = [str(artifact_id) for artifact_id in artifact_ids]
    if request_message_id is not None:
        state["request_message_id"] = str(request_message_id)
    return state


def lifecycle_thread_id(conversation_id: UUID) -> str:
    """Build the lifecycle checkpoint thread ID for thread id."""
    return f"context:{conversation_id}"


def chat_thread_id(conversation_id: UUID) -> str:
    """Validate and return the grounded chat output for thread id."""
    return f"context-chat:{conversation_id}"
