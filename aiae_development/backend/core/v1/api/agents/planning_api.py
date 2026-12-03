"""Read immutable implementation plans and requirement-linked task detail.

Generation and human decisions use agent-stream or durable agent-runs. These routes
provide version history, traceable manifests and saved requirement-linked task plans.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.planning import PlanningReader
from core.v1.services.planning.editing import PlanTaskEdit, edit_plan_task
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.put(
    "/{system_id}/implementation-plans/{artifact_id}/tasks/{task_id}",
    response_model=RequirementsArtifactResponse,
    status_code=201,
)
async def revise_plan_task(
    system_id: UUID,
    artifact_id: UUID,
    task_id: str,
    edit: PlanTaskEdit,
    request: Request,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> RequirementsArtifactResponse:
    """Start a new review version from saved task edits."""
    return await edit_plan_task(
        session,
        principal,
        system_id,
        artifact_id,
        task_id,
        edit,
        storage,
        get_request_correlation_id(request),
    )


@router.get("/{system_id}/implementation-plans")
async def list_implementation_plans(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """Return current-version history and actual recorded reviewer decisions."""
    return await PlanningReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/implementation-plans/{artifact_id}")
async def get_planning(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> PlanningBundle:
    """Return the verified saved tasks, coverage and exact source manifest."""
    return await PlanningReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
