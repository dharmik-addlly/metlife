"""Read real final regression outcomes and preview approved handover artifacts."""

import base64
import logging
import mimetypes
from pathlib import PurePosixPath
from time import perf_counter
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from core.v1.services.auth import get_current_principal
from core.v1.services.build import (
    AZURE_SETUP_GUIDE,
    BusinessUATPreparationRequired,
    FinalTestReader,
    FinalTestReport,
    handover_entry,
    handover_manifest,
    handover_package,
    prepare_handover_uat,
    spreadsheet_preview,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.get(
    "/reference/azure-setup.html",
    response_class=FileResponse,
    dependencies=[Depends(get_current_principal)],
)
async def azure_setup_guide() -> FileResponse:
    """Serve the same operator guide that ships in the handover package."""
    return FileResponse(AZURE_SETUP_GUIDE, media_type="text/html")


@router.get("/{system_id}/final-tests")
async def list_final_tests(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """List real final regression runs and QA decisions, including failed runs."""
    return await FinalTestReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/final-tests/{artifact_id}")
async def read_final_tests(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> FinalTestReport:
    """Return each original case status and the executed immutable source hash."""
    return await FinalTestReader.bundle(
        session, principal, system_id, artifact_id, storage
    )


@router.get("/{system_id}/builds/{artifact_id}/handover-preview", response_model=None)
async def preview_handover(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    path: Annotated[str | None, Query(max_length=300)] = None,
    download: bool = False,
) -> dict | Response:
    """Preview archive contents under the download approval boundary."""
    started = perf_counter()
    if path is None:
        try:
            manifest = await handover_manifest(
                session, principal, system_id, artifact_id, storage
            )
        except BusinessUATPreparationRequired:
            return {"preparation_required": True}
        return {
            "files": [
                {"path": name, "bytes": entry["bytes"]}
                for name, entry in manifest.entries.items()
            ]
        }
    raw = await handover_entry(
        session, principal, system_id, artifact_id, storage, path, download=download
    )
    if download:
        filename = quote(PurePosixPath(path).name)
        return Response(
            raw,
            media_type=mimetypes.guess_type(path)[0] or "application/octet-stream",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                "X-Content-Type-Options": "nosniff",
            },
        )
    sheets = await run_in_threadpool(spreadsheet_preview, path, raw)
    logging.getLogger(__name__).info(
        "Handover entry preview bytes=%d elapsed_ms=%d",
        len(raw),
        (perf_counter() - started) * 1000,
    )
    if sheets is not None:
        return {"path": path, "encoding": "table", "sheets": sheets}
    try:
        return {"path": path, "encoding": "utf-8", "content": raw.decode("utf-8")}
    except UnicodeDecodeError:
        return {
            "path": path,
            "encoding": "base64",
            "media_type": mimetypes.guess_type(path)[0] or "application/octet-stream",
            "content": base64.b64encode(raw).decode("ascii"),
        }


@router.post("/{system_id}/builds/{artifact_id}/handover/prepare-uat", status_code=204)
async def prepare_business_uat(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> Response:
    """Prepare a reviewed UAT projection for a legacy baseline."""
    await prepare_handover_uat(session, principal, system_id, artifact_id, storage)
    return Response(status_code=204)


@router.get("/{system_id}/builds/{artifact_id}/handover.zip")
async def download_handover(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> Response:
    """Download tested source, QA evidence and a draft business UAT sheet."""
    return FileResponse(
        await handover_package(session, principal, system_id, artifact_id, storage),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="handover-{artifact_id}.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
