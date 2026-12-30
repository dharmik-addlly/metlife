"""Expose post-approval feedback and exact-version revision requests.

Lifecycle services enforce visibility, scope and audit requirements before saving.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.data_design.display_labels import (
    FlowLabelEdit,
    design_checks,
    flow_for_display,
    rename_flow_label,
)
from core.v1.services.lifecycle import change_requests, review_answers
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ChangeRequestCreate, ChangeRequestResponse
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
_ARTIFACT_REQUESTS = "/{system_id}/artifacts/{artifact_id}/change-requests"


@router.get("/{system_id}/review-questions")
async def list_project_questions(
    system_id: UUID,
    principal: Principal,
    session: Session,
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    """Read open and answered review questions across this working project."""
    return await review_answers.list_project_questions(
        session, principal, system_id, storage
    )


@router.get("/{system_id}/change-requests")
async def list_project_change_requests(
    system_id: UUID, principal: Principal, session: Session
) -> list[dict]:
    """Return saved feedback on the project's deliverables for conversation history."""
    return await change_requests.list_project_change_requests(
        session, principal, system_id
    )


@router.get("/{system_id}/artifacts/{artifact_id}/review-answers")
async def list_review_answers(
    system_id: UUID, artifact_id: UUID, principal: Principal, session: Session
) -> list[dict]:
    """Read recorded user answers for the exact visible deliverable revision."""
    return await review_answers.list_review_answers(
        session, principal, system_id, artifact_id
    )


@router.get(_ARTIFACT_REQUESTS, response_model=list[ChangeRequestResponse])
async def list_change_requests(
    system_id: UUID, artifact_id: UUID, principal: Principal, session: Session
) -> list[ChangeRequestResponse]:
    """Read feedback for the visible artifact revision."""
    return await change_requests.list_change_requests(
        session, principal, system_id, artifact_id
    )


@router.post(_ARTIFACT_REQUESTS, response_model=ChangeRequestResponse, status_code=201)
async def request_artifact_changes(
    system_id: UUID,
    artifact_id: UUID,
    payload: ChangeRequestCreate,
    principal: Principal,
    session: Session,
    request: Request,
) -> ChangeRequestResponse:
    """Record post-approval feedback for later review."""
    return await change_requests.request_artifact_changes(
        session,
        principal,
        system_id,
        artifact_id,
        payload,
        get_request_correlation_id(request),
    )


@router.post(
    _ARTIFACT_REQUESTS + "/{request_id}/draft",
    response_model=AgentRunSubmissionResponse,
    status_code=202,
)
async def draft_saved_requirement_change(
    system_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    principal: Principal,
    session: Session,
    request: Request,
) -> AgentRunSubmissionResponse:
    """Start a reviewable Requirements revision from an exact saved request."""
    return await change_requests.draft_saved_requirement_change(
        session,
        principal,
        system_id,
        artifact_id,
        request_id,
        get_request_correlation_id(request),
    )


@router.get("/{system_id}/artifacts/{artifact_id}/design-checks")
async def artifact_design_checks(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    """Read the saved Design checks for this artifact revision."""
    return await design_checks(session, principal, system_id, artifact_id, storage)


@router.get("/{system_id}/data-flows/{artifact_id}/review")
async def flow_review(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict:
    """Read the signed diagram with its separately governed captions."""
    return await flow_for_display(session, principal, system_id, artifact_id, storage)


@router.put("/{system_id}/data-flows/{artifact_id}/label")
async def edit_flow_label(
    system_id: UUID,
    artifact_id: UUID,
    payload: FlowLabelEdit,
    principal: Principal,
    session: Session,
    request: Request,
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict[str, str]:
    """Record a display edit without queuing generation or revising the artifact."""
    return await rename_flow_label(
        session,
        principal,
        system_id,
        artifact_id,
        payload,
        get_request_correlation_id(request),
        storage,
    )
