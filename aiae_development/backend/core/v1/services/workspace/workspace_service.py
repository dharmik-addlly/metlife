"""Read operations for the fixed regional workspace."""

from sqlalchemy.ext.asyncio import AsyncSession

from model.api.v1.auth import CurrentPrincipal
from model.api.v1.workspace import WorkspaceResponse
from model.database.v1 import Workspace
from utils.v1.errors import NotFoundError


class WorkspaceService:
    @staticmethod
    async def get_current(
        session: AsyncSession,
        principal: CurrentPrincipal,
    ) -> WorkspaceResponse:
        workspace = await session.get(Workspace, principal.workspace_id)
        if workspace is None:
            raise NotFoundError("The configured workspace was not found.")
        return WorkspaceResponse(
            id=workspace.id,
            workspace_key=workspace.workspace_key,
            region_code=workspace.region_code,
            environment=workspace.environment,
            status=workspace.status,
            current_user_role=principal.workspace_role,
        )
