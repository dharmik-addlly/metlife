"""Expose lifecycle progress, artifact history, and stage-specific editing routes.

The router composes domain services without querying persistence models directly.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.api.agents.build_decision_api import router as build_decision_router
from core.v1.api.agents.change_request_api import router as change_request_router
from core.v1.api.agents.requirements_edit_api import router as requirements_edit_router
from core.v1.services.auth import get_current_principal
from core.v1.services.conversation import ConversationScopeService
from core.v1.services.lifecycle import (
    item_impact,
    load_lifecycle_summary,
    load_review_versions,
    load_revision_impact,
    reopen_artifact_for_qa,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ArtifactQAReopenRequest
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
router.include_router(build_decision_router)
router.include_router(change_request_router)
router.include_router(requirements_edit_router)
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]


@router.get("/{system_id}/lifecycle")
async def read_lifecycle(
    system_id: UUID, principal: Principal, session: Session
) -> dict:
    """Read the latest visible artifact per stage in the working system version."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    return await load_lifecycle_summary(
        session, system_id, scope.version.id, scope.system.current_stage
    )


@router.get("/{system_id}/lifecycle/{kind}/versions")
async def list_review_versions(
    system_id: UUID, kind: str, principal: Principal, session: Session
) -> list[dict]:
    """List saved revisions and decisions for the current visible project version."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    return await load_review_versions(session, system_id, scope.version.id, kind)


@router.get("/{system_id}/lifecycle/impact/{artifact_id}")
async def read_revision_impact(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    target: str | None = None,
) -> list[dict]:
    """Preview exact downstream approval dependencies before starting a change."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    affected = await load_revision_impact(
        session, system_id, scope.version.id, artifact_id
    )
    if target:
        return await item_impact(
            session, storage, system_id, scope.version.id, artifact_id, target, affected
        )
    return affected


@router.post("/{system_id}/entity-relationship-designs/{artifact_id}/reopen")
async def reopen_data_model_for_qa(
    system_id: UUID,
    artifact_id: UUID,
    payload: ArtifactQAReopenRequest,
    principal: Principal,
    session: Session,
    request: Request,
) -> dict:
    """Reopen the working ER model and dependent reviews for a scoped QA correction."""
    return await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        artifact_id,
        payload.comment,
        get_request_correlation_id(request),
        artifact_kind="entity_relationship_design",
    )
