"""Read real final regression outcomes and preview approved handover artifacts."""

import base64
import mimetypes
from io import BytesIO
from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import quote
from uuid import UUID
from zipfile import ZipFile

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.build import FinalTestReader, FinalTestReport, handover_zip
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db
from utils.v1.errors import ConflictError, NotFoundError

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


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
    """Preview archive contents as inert text under the download approval boundary."""
    archive_bytes = await handover_zip(
        session, principal, system_id, artifact_id, storage
    )
    with ZipFile(BytesIO(archive_bytes)) as archive:
        if path is None:
            return {
                "files": [
                    {"path": item.filename, "bytes": item.file_size}
                    for item in archive.infolist()
                ]
            }
        if path not in archive.namelist():
            raise NotFoundError("Handover entry not found.")
        entry = archive.getinfo(path)
        if download:
            filename = quote(PurePosixPath(path).name)
            return Response(
                archive.read(entry),
                media_type=mimetypes.guess_type(path)[0] or "application/octet-stream",
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        if entry.file_size > 2_000_000:
            raise ConflictError(
                "Download the archive to inspect files larger than 2 MB."
            )
        raw = archive.read(entry)
        try:
            return {"path": path, "encoding": "utf-8", "content": raw.decode("utf-8")}
        except UnicodeDecodeError:
            return {
                "path": path,
                "encoding": "base64",
                "media_type": mimetypes.guess_type(path)[0]
                or "application/octet-stream",
                "content": base64.b64encode(raw).decode("ascii"),
            }


@router.get("/{system_id}/builds/{artifact_id}/handover.zip")
async def download_handover(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> Response:
    """Download tested source, QA evidence and a draft business UAT sheet."""
    return Response(
        await handover_zip(session, principal, system_id, artifact_id, storage),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="handover-{artifact_id}.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
