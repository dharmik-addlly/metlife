"""Governed source-artifact endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from core.v1.services.auth import get_current_principal
from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    extract_source,
)
from core.v1.services.source import ArtifactService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse, ArtifactResponse, Page
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db
from utils.v1.constant import (
    DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
)
from utils.v1.enum import ArtifactClassification, ArtifactScanStatus
from utils.v1.errors import BadRequestError
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.get(
    "/{system_id}/artifacts",
    response_model=APIResponse[Page[ArtifactResponse]],
)
async def list_artifacts(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[ArtifactResponse]]:
    """Return the source files available to a system."""
    artifacts = await ArtifactService.list_visible(
        session,
        principal,
        system_id,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        success=True,
        message="Sources loaded.",
        data=artifacts,
        status_code=status.HTTP_200_OK,
    )


@router.get(
    "/{system_id}/artifacts/{artifact_id}/content",
    response_class=StreamingResponse,
)
async def download_artifact(
    system_id: UUID,
    artifact_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> StreamingResponse:
    """Download the stored content of one artifact."""
    download = await ArtifactService.get_content(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
    )
    encoded_filename = quote(download.filename, safe="")
    return StreamingResponse(
        download.content,
        media_type=download.content_type,
        headers={
            "Content-Disposition": (f"attachment; filename*=UTF-8''{encoded_filename}")
        },
    )


@router.get(
    "/{system_id}/artifacts/{artifact_id}/preview",
)
async def preview_artifact(
    system_id: UUID,
    artifact_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> dict[str, str]:
    """Show bounded, inert text from an uploaded project document."""
    artifact = await ArtifactService.get_visible(
        session, principal, system_id, artifact_id
    )
    if artifact.kind != "source_document":
        raise BadRequestError("Open this output from its project stage.")
    if artifact.scan_status != ArtifactScanStatus.CLEAN:
        raise BadRequestError(
            "A preview is available once the file passes its document check."
        )
    download = await ArtifactService.get_content(
        session, principal, system_id, artifact_id, storage
    )
    data = bytearray()
    async for chunk in download.content:
        if len(data) + len(chunk) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
            raise BadRequestError(
                "This file is too large to preview. Download the original to open it."
            )
        data.extend(chunk)
    try:
        preview = await run_in_threadpool(
            extract_source,
            download.filename,
            bytes(data),
            max_output_characters=40000,
            extract_pdf_text=True,
        )
    except SourceExtractionError as error:
        raise BadRequestError(
            "A text preview is unavailable. Download the original to open it."
        ) from error
    return {"text": preview if isinstance(preview, str) else ""}


@router.get(
    "/{system_id}/artifacts/{artifact_id}",
    response_model=APIResponse[ArtifactResponse],
)
async def get_artifact(
    system_id: UUID,
    artifact_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ArtifactResponse]:
    """Return the saved details of one artifact."""
    artifact = await ArtifactService.get_visible(
        session,
        principal,
        system_id,
        artifact_id,
    )
    return APIResponse(
        success=True,
        message="Artifact loaded.",
        data=artifact,
        status_code=status.HTTP_200_OK,
    )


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
    origin_message_id: Annotated[UUID | None, Form()] = None,
    classification: Annotated[ArtifactClassification, Form()] = (
        ArtifactClassification.INTERNAL
    ),
) -> APIResponse[ArtifactResponse]:
    """Upload a source file and link it to a system version."""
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
        origin_message_id=origin_message_id,
    )
    return APIResponse(
        success=True,
        message="Source uploaded.",
        data=artifact,
        status_code=status.HTTP_201_CREATED,
    )
