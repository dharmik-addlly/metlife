"""Governed, reviewable code-change run endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.auth import get_current_principal
from core.v1.services.code_change.service import CodeChangeService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeDecision,
    CodeEventResponse,
    CodeReviewResponse,
    CodeRunCreate,
    CodeRunResponse,
)
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]


@router.post("/{system_id}/code-runs", response_model=CodeRunResponse, status_code=201)
async def create_code_run(
    system_id: UUID,
    payload: CodeRunCreate,
    request: Request,
    principal: Principal,
    session: Session,
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> CodeRunResponse:
    """Plan a code change from an approved Context Package and pinned Git commit."""
    return await CodeChangeService.create(
        session,
        principal,
        system_id,
        payload,
        provider,
        storage,
        get_request_correlation_id(request),
    )


@router.get("/{system_id}/code-runs/{run_id}", response_model=CodeRunResponse)
async def get_code_run(
    system_id: UUID, run_id: UUID, principal: Principal, session: Session
) -> CodeRunResponse:
    """Read one version-bound code run and its current state."""
    return await CodeChangeService.read(session, principal, system_id, run_id)


@router.get(
    "/{system_id}/code-runs/{run_id}/events", response_model=list[CodeEventResponse]
)
async def get_code_events(
    system_id: UUID,
    run_id: UUID,
    principal: Principal,
    session: Session,
    after: int = Query(default=0, ge=0),
) -> list[CodeEventResponse]:
    """Replay durable run events after a sequence number."""
    return await CodeChangeService.events(session, principal, system_id, run_id, after)


@router.post(
    "/{system_id}/code-runs/{run_id}/plan-decision", response_model=CodeRunResponse
)
async def decide_code_plan(
    system_id: UUID,
    run_id: UUID,
    payload: CodeDecision,
    request: Request,
    principal: Principal,
    session: Session,
) -> CodeRunResponse:
    """Record a Technical Owner decision for the exact plan hash."""
    return await CodeChangeService.decide(
        session,
        principal,
        system_id,
        run_id,
        payload,
        get_request_correlation_id(request),
    )


@router.post("/{system_id}/code-runs/{run_id}/edit", response_model=CodeRunResponse)
async def edit_code_run(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
) -> CodeRunResponse:
    """Ask the AIAE editor to propose exact, hash-checked file edits."""
    return await CodeChangeService.edit(
        session,
        principal,
        system_id,
        run_id,
        provider,
        get_request_correlation_id(request),
    )


@router.post("/{system_id}/code-runs/{run_id}/check", response_model=CodeRunResponse)
async def check_code_run(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
) -> CodeRunResponse:
    """Run the approved local check profile and retain bounded output."""
    return await CodeChangeService.check(
        session, principal, system_id, run_id, get_request_correlation_id(request)
    )


@router.get("/{system_id}/code-runs/{run_id}/review", response_model=CodeReviewResponse)
async def review_code_run(
    system_id: UUID, run_id: UUID, principal: Principal, session: Session
) -> CodeReviewResponse:
    """Return the candidate diff, changed paths, check results, and limits."""
    return await CodeChangeService.review(session, principal, system_id, run_id)


@router.post("/{system_id}/code-runs/{run_id}/pause", response_model=CodeRunResponse)
async def pause_code_run(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
) -> CodeRunResponse:
    """Pause a code run at its current durable state."""
    return await CodeChangeService.pause(
        session, principal, system_id, run_id, get_request_correlation_id(request)
    )


@router.post("/{system_id}/code-runs/{run_id}/resume", response_model=CodeRunResponse)
async def resume_code_run(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
) -> CodeRunResponse:
    """Resume a paused code run after validating its source and context."""
    return await CodeChangeService.resume(
        session, principal, system_id, run_id, get_request_correlation_id(request)
    )


@router.post("/{system_id}/code-runs/{run_id}/cancel", response_model=CodeRunResponse)
async def cancel_code_run(
    system_id: UUID,
    run_id: UUID,
    request: Request,
    principal: Principal,
    session: Session,
) -> CodeRunResponse:
    """Cancel a code run and close any pending plan decision."""
    return await CodeChangeService.cancel(
        session, principal, system_id, run_id, get_request_correlation_id(request)
    )
