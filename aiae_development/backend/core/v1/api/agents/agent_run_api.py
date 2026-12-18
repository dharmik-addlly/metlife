"""Submit and observe durable asynchronous Context and Requirements workflows.

Submission returns immediately with a run identifier. Read and SSE endpoints replay the
ordered event log independently of the worker process or the original HTTP connection.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs import AgentRunService
from core.v1.services.auth import get_current_principal
from model.api.v1.agent_run import (
    AgentRunEventResponse,
    AgentRunResponse,
    AgentRunSubmissionResponse,
    DurableAgentRequest,
)
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id
from utils.v1.section_access import require_command_editor

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
_TERMINAL = {"waiting_human", "completed", "failed", "cancelled"}
_STREAM_SECONDS = 30


@router.post(
    "/{system_id}/agent-runs",
    response_model=AgentRunSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_agent_run(
    system_id: UUID,
    payload: DurableAgentRequest,
    request: Request,
    principal: Principal,
    session: Session,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> AgentRunSubmissionResponse:
    """Queue a durable agent command and return without waiting for model work."""
    await require_command_editor(session, principal, system_id, payload)
    return await AgentRunService.submit(
        session,
        principal,
        system_id,
        payload,
        get_request_correlation_id(request),
        idempotency_key,
    )


@router.get("/{system_id}/agent-runs/{run_id}", response_model=AgentRunResponse)
async def get_agent_run(
    system_id: UUID,
    run_id: UUID,
    principal: Principal,
    session: Session,
) -> AgentRunResponse:
    """Return the current durable state of one visible agent run."""
    return await AgentRunService.read(session, principal, system_id, run_id)


@router.post(
    "/{system_id}/agent-runs/{run_id}/cancel",
    response_model=AgentRunResponse,
)
async def cancel_agent_run(
    system_id: UUID,
    run_id: UUID,
    principal: Principal,
    session: Session,
) -> AgentRunResponse:
    """Cancel queued work or request cooperative cancellation of running work."""
    return await AgentRunService.cancel(session, principal, system_id, run_id)


@router.get(
    "/{system_id}/agent-runs/{run_id}/events",
    response_model=list[AgentRunEventResponse],
)
async def list_agent_run_events(
    system_id: UUID,
    run_id: UUID,
    principal: Principal,
    session: Session,
    after: int = Query(default=0, ge=0),
) -> list[AgentRunEventResponse]:
    """Return an ordered page of persisted events after one sequence cursor."""
    return await AgentRunService.events(session, principal, system_id, run_id, after)


@router.get("/{system_id}/agent-runs/{run_id}/events/stream")
async def stream_agent_run_events(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
    after: int = Query(default=0, ge=0),
) -> StreamingResponse:
    """Replay durable events over bounded, reconnectable SSE connections."""
    run = await AgentRunService.read(session, principal, system_id, run_id)
    poll_interval = 0.2 if run.action == "chat" else 1
    header = request.headers.get("last-event-id")
    if header and header.isdecimal():
        after = max(after, int(header))

    async def body() -> AsyncIterator[bytes]:
        """Yield replayable events while releasing the database between polls."""
        cursor = after
        idle_polls = 0
        # A long-running worker must not keep an old API process draining forever
        # during reload. EventSource reconnects with Last-Event-ID; work continues.
        deadline = asyncio.get_running_loop().time() + _STREAM_SECONDS
        while (
            asyncio.get_running_loop().time() < deadline
            and not await request.is_disconnected()
        ):
            events, run_status, event_sequence = await AgentRunService.event_page(
                session, principal, system_id, run_id, cursor
            )
            await session.rollback()
            for event in events:
                cursor = event.sequence
                payload = json.dumps(
                    event.model_dump(mode="json"), separators=(",", ":")
                )
                yield (
                    f"id: {cursor}\nevent: {event.event_type}\ndata: {payload}\n\n"
                ).encode()
            if run_status in _TERMINAL and cursor >= event_sequence:
                break
            if events and cursor < event_sequence:
                continue
            idle_polls = idle_polls + 1 if not events else 0
            if idle_polls * poll_interval >= 15:
                yield b": keepalive\n\n"
                idle_polls = 0
            await asyncio.sleep(poll_interval)

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
