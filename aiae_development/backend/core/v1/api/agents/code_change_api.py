"""Read code runs and replay their durable events.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.code_change import CodeChangeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import CodeReviewResponse, CodeRunResponse
from utils.v1.connections import get_db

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
    """Replay ordered code events over SSE and poll for 30 seconds."""
    await CodeChangeService.read(session, principal, system_id, run_id)
    header = request.headers.get("last-event-id")
    if header and header.isdecimal():
        after = max(after, int(header))

    async def body() -> AsyncIterator[bytes]:
        """Build the response body returned for this operation."""
        cursor = after
        for _ in range(30):
            if await request.is_disconnected():
                break
            events = await CodeChangeService.events(
                session, principal, system_id, run_id, cursor
            )
            for event in events:
                cursor = event.sequence
                payload = json.dumps(
                    event.model_dump(mode="json"), separators=(",", ":")
                )
                frame = f"id: {cursor}\nevent: {event.event_type}\ndata: {payload}\n\n"
                yield frame.encode()
            await asyncio.sleep(1)

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
