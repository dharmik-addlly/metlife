"""Expose lifecycle progress, artifact history, and stage-specific editing routes.

The router composes domain services without querying persistence models directly.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.api.agents.build_decision_api import router as build_decision_router
from core.v1.api.agents.change_request_api import router as change_request_router
from core.v1.api.agents.requirements_edit_api import router as requirements_edit_router
from core.v1.services.auth import get_current_principal
from core.v1.services.conversation import ConversationScopeService
from core.v1.services.lifecycle import (
    load_lifecycle_summary,
    load_review_versions,
    load_revision_impact,
)
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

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
    system_id: UUID, artifact_id: UUID, principal: Principal, session: Session
) -> list[dict]:
    """Preview exact downstream approval dependencies before starting a change."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    return await load_revision_impact(session, system_id, scope.version.id, artifact_id)
