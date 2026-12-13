"""Read and update only the signed-in person's authorized notifications."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.notifications import recipient_key, service, signals
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.notification import (
    NotificationCounts,
    NotificationDetail,
    NotificationPage,
)
from utils.v1.connections import get_db

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]


class ReadRequest(BaseModel):
    """Read status to apply to the selected notice and its grouped items."""

    model_config = ConfigDict(extra="forbid")
    is_read: bool = True
    notification_ids: list[UUID] = Field(default_factory=list, max_length=100)


class ReadAllRequest(BaseModel):
    """Optional project scope for marking a recipient's notifications as read."""

    model_config = ConfigDict(extra="forbid")
    system_id: UUID | None = None


@router.get("", response_model=NotificationPage)
async def notifications(
    principal: Principal,
    session: Session,
    system_id: UUID | None = None,
    unread_only: bool = False,
    view: Literal["inbox", "history"] = "inbox",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> service.NotificationPagePayload:
    """List the signed-in user's inbox or history, optionally filtered by project."""
    return await service.list_notifications(
        session,
        principal,
        system_id=system_id,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
        view=view,
    )


@router.get("/unread-count", response_model=NotificationCounts)
async def unread_count(
    principal: Principal, session: Session, system_id: UUID | None = None
) -> dict[str, int]:
    """Count unread notification groups and groups that require action."""
    return await service.counts(session, principal, system_id)


@router.get("/events")
async def notification_events(
    principal: Principal, session: Session
) -> StreamingResponse:
    """Refresh only the signed-in recipient's notification data."""
    key = recipient_key(principal.workspace_id, principal.user_id)
    # The request's authentication transaction must not hold a pooled connection.
    await session.rollback()
    return StreamingResponse(
        signals.stream(key),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.patch("/{notification_id}/read", status_code=204)
async def read_notification(
    notification_id: UUID, payload: ReadRequest, principal: Principal, session: Session
) -> Response:
    """Update the read status of visible notifications for the signed-in user."""
    await service.mark_read(
        session, principal, notification_id, payload.is_read, payload.notification_ids
    )
    return Response(status_code=204)


@router.post("/read-all", status_code=204)
async def mark_all_read(
    payload: ReadAllRequest, principal: Principal, session: Session
) -> Response:
    """Mark the signed-in user's inbox as read across a project or workspace."""
    await service.read_all(session, principal, payload.system_id)
    return Response(status_code=204)


@router.get("/{notification_id}", response_model=NotificationDetail)
async def notification_details(
    notification_id: UUID,
    principal: Principal,
    session: Session,
) -> service.NotificationPayload:
    """Read a visible notification and its available project action."""
    return await service.notification_detail(session, principal, notification_id)
