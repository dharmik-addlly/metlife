"""Enforce section assignments at the shared HTTP mutation boundary."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact
from utils.v1.connections import get_db
from utils.v1.errors import NotFoundError
from utils.v1.section_access import require_section_editor


async def enforce_section_write(
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    system_id = request.path_params.get("system_id")
    if not system_id:
        return
    try:
        system_id = UUID(str(system_id))
        artifact_id = request.path_params.get("artifact_id")
        artifact_id = UUID(str(artifact_id)) if artifact_id else None
    except ValueError:
        raise NotFoundError("Project or artifact not found.") from None
    path = request.url.path
    kind = None
    if "/handover/" in path:
        kind = "final_test_report"
    elif artifact_id:
        artifact = await session.get(Artifact, artifact_id)
        if artifact is None or str(artifact.system_id) != str(system_id):
            raise NotFoundError("Artifact not found.")
        kind = artifact.kind
    elif path.endswith("/artifacts"):
        kind = "context_package"
    elif "/build/decisions" in path or "/code-runs" in path:
        kind = "build_candidate"
    elif path.endswith("/synthetic-data/import"):
        kind = "synthetic_dataset"
    if kind:
        scope = await ConversationScopeService.load_visible(
            session, principal, UUID(str(system_id))
        )
        require_section_editor(scope, principal, kind)
