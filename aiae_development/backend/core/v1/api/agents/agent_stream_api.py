"""Server-sent events for the governed AIAE workflow.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Mapping
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.runtime import AIProvider
from core.v1.services.agents.workflow import (
    AgentStreamEvent,
    AgentWorkflowService,
    PreparedAgentStream,
)
from core.v1.services.auth import get_current_principal
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import AgentStreamRequest
from utils.v1.connections import get_db
from utils.v1.errors import DomainError
from utils.v1.request_context import get_request_correlation_id
from utils.v1.section_access import require_command_editor

logger = logging.getLogger(__name__)
router = APIRouter()
_STREAM_HEARTBEAT_SECONDS = 15


def _encode_event(name: str, data: Mapping[str, object]) -> bytes:
    """Convert event into its required output format."""
    serialized = json.dumps(data, separators=(",", ":"))
    return f"event: {name}\ndata: {serialized}\n\n".encode()


async def _event_body(
    request: Request,
    prepared: PreparedAgentStream,
    system_id: UUID,
) -> AsyncIterator[bytes]:
    """Build the durable event for body."""
    pending: asyncio.Task[AgentStreamEvent] | None = None
    try:
        events = aiter(prepared.events)
        while True:
            pending = asyncio.create_task(anext(events))
            while not pending.done():
                done, _ = await asyncio.wait(
                    {pending}, timeout=_STREAM_HEARTBEAT_SECONDS
                )
                if not done:
                    yield b": keepalive\n\n"
                    if await request.is_disconnected():
                        return
            try:
                event = pending.result()
            except StopAsyncIteration:
                break
            finally:
                pending = None
            yield _encode_event(event.name, event.data)
            if await request.is_disconnected():
                break
    except Exception as error:
        logger.error("Agent workflow stream failed: %s", type(error).__name__)
        yield _encode_event(
            "workflow_failed",
            {
                "system_id": str(system_id),
                **(
                    {"run_id": str(prepared.run_id)}
                    if prepared.run_id is not None
                    else {"conversation_id": str(prepared.conversation_id)}
                ),
                "error_code": "workflow_failed",
                "message": (
                    error.message
                    if isinstance(error, DomainError)
                    else "The workflow could not complete this action."
                ),
            },
        )
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await prepared.aclose()


@router.post(
    "/{system_id}/agent-stream",
    response_class=StreamingResponse,
)
async def stream_agent_workflow(
    system_id: UUID,
    payload: AgentStreamRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider | None, Depends(get_agent_stream_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> StreamingResponse:
    """Run or continue the AIAE workflow and send progress updates."""
    await require_command_editor(session, principal, system_id, payload)
    prepared = await AgentWorkflowService.prepare_stream(
        session=session,
        principal=principal,
        system_id=system_id,
        payload=payload,
        provider=provider,
        storage=storage,
        graph=graph,
        correlation_id=get_request_correlation_id(request),
    )
    return StreamingResponse(
        _event_body(request, prepared, system_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
