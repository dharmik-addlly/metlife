"""Clarification Agent LangGraph node.

This node asks the Context clarification service to generate the next question batch. It
stores the resulting batch identifier and lifecycle phase in graph state.
"""

from functools import partial
from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.context.clarification_service import ClarificationService
from model.api.v1.context import ClarificationGenerateRequest


async def clarification_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Generate one governed clarification batch from current evidence."""

    context = require_agent_context(runtime.context)
    selected = state.get("artifact_ids")
    artifact_ids = None if selected is None else [UUID(value) for value in selected]
    previous_batch = (
        state.get("question_batch_id")
        if state["phase"] == "clarification_started"
        else None
    )
    response = await ClarificationService.generate(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        ClarificationGenerateRequest(artifact_ids=artifact_ids),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
        after_batch_id=UUID(previous_batch) if previous_batch else None,
        exact_choice_reply_ids=frozenset(state.get("exact_choice_reply_ids", ())),
        on_complete_text=partial(context.results.set, "clarification_documents"),
    )
    context.results.set("clarification", response)
    return {
        "single_optional_question": (
            len(response.questions) == 1 and not response.questions[0].is_required
        ),
        **(
            {"question_batch_id": str(response.question_batch_id)}
            if response.questions or previous_batch is None
            else {}
        ),
        "phase": "waiting_for_answers"
        if response.questions
        else "context_draft_started",
    }
