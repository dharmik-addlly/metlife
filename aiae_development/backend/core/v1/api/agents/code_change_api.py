"""Read code runs and replay their durable events.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.api.agents.event_stream import Page, replay
from core.v1.services.auth import get_current_principal
from core.v1.services.code_change import CodeChangeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import CodeReviewResponse, CodeRunResponse
from utils.v1.connections import get_db
from utils.v1.connections.signals import code_key

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]


@router.get("/{system_id}/code-runs/{run_id}", response_model=CodeRunResponse)
async def get_code_run(
    system_id: UUID, run_id: UUID, principal: Principal, session: Session
) -> CodeRunResponse:
    """Read one version-bound code run and its current state."""
    return await CodeChangeService.read(session, principal, system_id, run_id)


@router.get("/{system_id}/code-runs/{run_id}/review", response_model=CodeReviewResponse)
async def review_code_run(
    system_id: UUID, run_id: UUID, principal: Principal, session: Session
) -> CodeReviewResponse:
    """Return the candidate diff, changed paths, check results, and limits."""
    return await CodeChangeService.review(session, principal, system_id, run_id)


@router.get("/{system_id}/code-runs/{run_id}/events/stream")
async def stream_code_events(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
    after: int = Query(default=0, ge=0),
) -> StreamingResponse:
    """Replay ordered code events over SSE on a bounded connection."""
    await CodeChangeService.read(session, principal, system_id, run_id)
    await session.rollback()
    header = request.headers.get("last-event-id")
    if header and header.isdecimal():
        after = max(after, int(header))

    async def page(cursor: int) -> Page:
        """Read only events still visible to the connected principal."""
        events = await CodeChangeService.events(
            session, principal, system_id, run_id, cursor
        )
        return events, False, len(events) == 200

    return StreamingResponse(
        replay(
            request, session, code_key(run_id), after, page, seconds=30, poll_interval=1
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
