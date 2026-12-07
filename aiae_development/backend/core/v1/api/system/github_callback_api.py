"""Public GitHub redirects and signed webhook ingress for a regional deployment.

Redirects require one-time browser state; webhooks require HMAC verification of the
bounded raw body. Neither endpoint obtains authority from the development identity.
"""

from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import foundation_config
from config.v1.github_config import GitHubConfig, get_github_config
from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.github import GitHubService
from utils.v1.connections import get_db
from utils.v1.errors import ConflictError

router = APIRouter()
Session = Annotated[AsyncSession, Depends(get_db)]
Settings = Annotated[GitHubConfig, Depends(get_github_config)]
Client = Annotated[GitHubClient, Depends(get_github_client)]
FlowState = Annotated[str, Query(min_length=100, max_length=256)]
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


@router.get("/setup")
async def setup(
    request: Request,
    state: FlowState,
    installation_id: Annotated[int, Query(gt=0, lt=2**63)],
    session: Session,
    settings: Settings,
) -> RedirectResponse:
    """Continue from an untrusted installation ID to verified user authorization."""
    if not settings.GITHUB_ENABLED:
        raise ConflictError("GitHub integration is not enabled.")
    url = await GitHubService.setup(
        session, settings, state, installation_id, request.cookies
    )
    return RedirectResponse(url, status_code=303, headers=HEADERS)


@router.get("/callback")
async def callback(
    request: Request,
    state: FlowState,
    code: Annotated[str, Query(min_length=1, max_length=512)],
    session: Session,
    client: Client,
) -> Response:
    """Verify installation membership before returning an opaque flow identifier."""
    flow_id = await GitHubService.authorize(
        session, client, state, code, request.cookies
    )
    destination = client.settings.GITHUB_FRONTEND_RETURN_URL
    if destination:
        return RedirectResponse(
            destination + "?" + urlencode({"github_flow": str(flow_id)}),
            status_code=303,
            headers=HEADERS,
        )
    return JSONResponse(
        {
            "success": True,
            "message": "Return to AIAE to complete the GitHub connection.",
            "data": {"flow_id": str(flow_id), "stage": "verified"},
            "status_code": 200,
        },
        headers=HEADERS,
    )


@router.post("/webhook", status_code=202)
async def webhook(
    request: Request,
    session: Session,
    settings: Settings,
    signature: Annotated[str, Header(alias="X-Hub-Signature-256", max_length=80)] = "",
    delivery_id: Annotated[UUID | None, Header(alias="X-GitHub-Delivery")] = None,
    event_type: Annotated[
        str, Header(alias="X-GitHub-Event", min_length=1, max_length=50)
    ] = "",
) -> dict:
    """Bound the streamed body before signature validation and durable receipt."""
    if delivery_id is None or not event_type:
        raise HTTPException(
            status_code=400, detail="GitHub delivery headers are required."
        )
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > settings.GITHUB_WEBHOOK_MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail="GitHub webhook exceeds the configured size limit.",
            )
        raw.extend(chunk)
    data = await GitHubService.receive(
        session,
        settings,
        foundation_config,
        bytes(raw),
        signature,
        delivery_id,
        event_type,
    )
    return {"success": True, "data": data, "status_code": 202}
