"""Expose measured stage and step observations under project visibility checks."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.telemetry.metrics import (
    DEFAULT_HISTORY_LIMIT,
    MAX_HISTORY_LIMIT,
    project_token_usage,
    workflow_metrics,
)
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

router = APIRouter()


@router.get("/{system_id}/workflow-metrics")
async def read_workflow_metrics(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_HISTORY_LIMIT)] = DEFAULT_HISTORY_LIMIT,
    offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0,
) -> dict:
    """Return latency, logical attempts, revisions and recorded review outcomes."""
    return await workflow_metrics(
        system_id, principal, session, limit=limit, offset=offset
    )


@router.get("/{system_id}/model-usage")
async def read_project_token_usage(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Return project and stage token measurements across all saved versions."""
    return await project_token_usage(system_id, principal, session)
