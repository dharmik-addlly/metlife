"""Context Package Agent LangGraph node.

This node asks the Context Package service to create the reviewable Context artifact. It
returns the generated artifact identifiers needed by the approval gate.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_package_service import (
    ContextPackageService,
    PermissionClarificationRequired,
)
from core.v1.services.context.large_source_evidence import PreparedDocuments
from model.api.v1.context import (
    ClarificationGenerateRequest,
    ContextPackageGenerateRequest,
)


async def context_package_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Create an immutable Context Package and pending approval."""

    context = require_agent_context(runtime.context)
    selected = state.get("artifact_ids")
    artifact_ids = None if selected is None else [UUID(value) for value in selected]
    revision = state["operation"] == "revision"
    refresh_base = state.get("refresh_base_artifact_id")
    refresh_source = state.get("refresh_source_artifact_id")
    superseded_source = state.get("refresh_replaced_source_id")
    feedback = state.get("refresh_feedback_id") if refresh_base else None
    replacement = state.get("replaces_context_package_id")
    # Refresh runs after Context closes, when the answer gate cannot open.
    if refresh_base:
        permission_scope = "repair"
    elif state.get("permission_scope_follow_up"):
        permission_scope = "defer"
    else:
        permission_scope = "clarify"
    try:
        response = await ContextPackageService.generate(
            context.session,
            context.principal,
            UUID(state["system_id"]),
            UUID(state["conversation_id"]),
            ContextPackageGenerateRequest(artifact_ids=artifact_ids),
            context.provider,
            context.storage,
            context.correlation_id,
            revision=revision,
            feedback_id=UUID(feedback) if feedback else None,
            direct_intake=state["operation"] == "context_intake",
            replaces_package_id=UUID(replacement) if replacement else None,
            refresh_base_id=UUID(refresh_base) if refresh_base else None,
            refresh_source_id=UUID(refresh_source) if refresh_source else None,
            replaced_source_id=UUID(superseded_source) if superseded_source else None,
            progress=runtime.stream_writer,
            documents=context.results.take(
                "clarification_documents", PreparedDocuments
            ),
            permission_scope=permission_scope,
            permission_batch_id=UUID(state["question_batch_id"])
            if permission_scope == "defer" and state.get("question_batch_id")
            else None,
        )
    except PermissionClarificationRequired as error:
        if context.provider is None:
            raise
        clarification = await ClarificationService.generate(
            context.session,
            context.principal,
            UUID(state["system_id"]),
            UUID(state["conversation_id"]),
            ClarificationGenerateRequest(artifact_ids=artifact_ids),
            context.provider,
            context.storage,
            context.correlation_id,
            progress=runtime.stream_writer,
            focused_questions=error.questions,
        )
        context.results.set("clarification", clarification)
        return {
            "question_batch_id": str(clarification.question_batch_id),
            "permission_scope_follow_up": True,
            "phase": "waiting_for_answers",
        }
    context.results.set("context_package", response)
    return {
        "context_package_artifact_id": str(response.artifact_id),
        "context_package_direct": True,
        "replaces_context_package_id": None,
        "permission_scope_follow_up": False,
        **(
            {
                "refresh_base_artifact_id": None,
                "refresh_source_artifact_id": None,
                "refresh_replaced_source_id": None,
                "refresh_feedback_id": None,
            }
            if refresh_base
            else {}
        ),
        "approval_id": str(response.approval_id),
        "phase": "waiting_for_approval" if response.changed else "completed",
    }
