"""Governed source-artifact endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.services.auth import get_current_principal
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse, ArtifactResponse
from model.api.v1.auth import CurrentPrincipal
from utils.v1.enum import ArtifactClassification
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/artifacts",
    response_model=APIResponse[ArtifactResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_artifact(
    system_id: UUID,
    request: Request,
    file: Annotated[UploadFile, File()],
    source_category_key: Annotated[str, Form()],
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    system_version_id: Annotated[UUID | None, Form()] = None,
    classification: Annotated[ArtifactClassification, Form()] = (
        ArtifactClassification.INTERNAL
    ),
) -> APIResponse[ArtifactResponse]:
    artifact = await ArtifactService.upload(
        session,
        principal,
        system_id,
        file,
        source_category_key,
        system_version_id,
        classification,
        get_request_correlation_id(request),
        storage,
    )
    return APIResponse(
        success=True,
        message="Source uploaded.",
        data=artifact,
        status_code=status.HTTP_201_CREATED,
    )
