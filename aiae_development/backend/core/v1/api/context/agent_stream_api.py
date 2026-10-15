"""Safe server-sent progress events for the governed Context graph."""

import json
import logging
from collections.abc import AsyncIterator, Mapping
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.invocation import create_agent_invocation
from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.auth import get_current_principal
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ContextAgentStreamRequest,
    ContextAnswersStreamRequest,
    ContextDecisionStreamRequest,
    ContextLifecycleStreamRequest,
    ContextRevisionStreamRequest,
)
from utils.v1.request_context import get_request_correlation_id

logger = logging.getLogger(__name__)
router = APIRouter()

_SAFE_UPDATE_KEYS = {
    "question_batch_id",
    "understanding_artifact_id",
    "context_package_artifact_id",
    "approval_id",
    "error_code",
}


def _encode_event(name: str, data: Mapping[str, object]) -> bytes:
    serialized = json.dumps(data, separators=(",", ":"))
    return f"event: {name}\ndata: {serialized}\n\n".encode()


def _safe_data(
    update: Mapping[str, object], system_id: UUID, conversation_id: UUID
) -> dict[str, object]:
    data: dict[str, object] = {
        "system_id": str(system_id),
        "conversation_id": str(conversation_id),
    }
    data.update({key: update[key] for key in _SAFE_UPDATE_KEYS if key in update})
    return data


def _events_for_update(
    operation: str,
    update: Mapping[str, object],
) -> list[tuple[str, Mapping[str, object]]]:
    if "__interrupt__" in update:
        event = (
            "waiting_for_answers"
            if operation == "lifecycle"
            else "waiting_for_approval"
        )
        return [(event, {})]
    events: list[tuple[str, Mapping[str, object]]] = []
    for node, raw_value in update.items():
        value = raw_value if isinstance(raw_value, Mapping) else {}
        phase = value.get("phase")
        if node == "clarification_agent":
            events.append(("clarification_completed", value))
        elif node == "understanding_agent":
            events.append(("understanding_completed", value))
        elif node == "context_package_agent":
            events.append(("context_package_completed", value))
            if operation == "revision":
                events.append(("revision_completed", value))
        elif node == "decision_gate" and phase == "revision_discussion":
            events.append(("revision_discussion", value))
        elif node == "decision_gate" and phase == "completed":
            events.append(("workflow_completed", value))
    return events


async def _event_body(
    request: Request,
    operation: str,
    updates: AsyncIterator[dict[str, object]],
    system_id: UUID,
    conversation_id: UUID,
) -> AsyncIterator[bytes]:
    started = {
        "lifecycle": "clarification_started",
        "answers": "understanding_started",
        "revision": "revision_started",
    }.get(operation)
    if started is not None:
        yield _encode_event(started, _safe_data({}, system_id, conversation_id))
    try:
        async for update in updates:
            if await request.is_disconnected():
                break
            for name, value in _events_for_update(operation, update):
                yield _encode_event(name, _safe_data(value, system_id, conversation_id))
    except Exception as error:
        logger.error("Context graph stream failed: %s", type(error).__name__)
        yield _encode_event(
            "workflow_failed",
            _safe_data({"error_code": "workflow_failed"}, system_id, conversation_id),
        )
    finally:
        close = getattr(updates, "aclose", None)
        if close is not None:
            await close()


@router.post(
    "/{system_id}/conversations/{conversation_id}/agent-events",
    response_class=StreamingResponse,
)
async def stream_context_agent_events(
    system_id: UUID,
    conversation_id: UUID,
    payload: ContextAgentStreamRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> StreamingResponse:
    operation = payload.operation
    graph_operation = "lifecycle" if operation in {"answers", "decision"} else operation
    artifact_ids = (
        payload.artifact_ids
        if isinstance(
            payload, (ContextLifecycleStreamRequest, ContextRevisionStreamRequest)
        )
        else None
    )
    invocation = await create_agent_invocation(
        operation=graph_operation,
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        provider=provider,
        storage=storage,
        correlation_id=get_request_correlation_id(request),
        artifact_ids=artifact_ids,
    )
    if isinstance(payload, ContextAnswersStreamRequest):
        updates = graph.stream_answers(invocation.state, payload, invocation.runtime)
    elif isinstance(payload, ContextDecisionStreamRequest):
        updates = graph.stream_decision(invocation.state, payload, invocation.runtime)
    else:
        updates = graph.stream(invocation.state, invocation.runtime)
    return StreamingResponse(
        _event_body(request, operation, updates, system_id, conversation_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
