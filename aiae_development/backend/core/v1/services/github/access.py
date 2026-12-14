"""Shared project authorization, tenant context and GitHub audit records.

Repository management is limited to workspace administrators, project owners and
Technical Owners with project membership. Regional isolation remains unchanged.
"""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import (
    ConversationScope,
    ConversationScopeService,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import GitHubConnectionResponse
from model.database.v1 import AuditEvent
from model.database.v1.github import GitHubConnection
from utils.v1.enum import RoleKey
from utils.v1.errors import AuthorizationError, ConflictError


async def access(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    *,
    write: bool = True,
    lock: bool = False,
) -> ConversationScope:
    """Require existing project visibility and operator authority for mutations."""
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, for_update=lock
    )
    may_manage = (
        principal.is_workspace_admin
        or bool({RoleKey.TECHNICAL_OWNER, RoleKey.PROJECT_OWNER} & scope.system_roles)
        or (
            principal.workspace_role == RoleKey.TECHNICAL_OWNER
            and bool(scope.system_roles)
        )
    )
    if write and not may_manage:
        raise AuthorizationError(
            "A project owner, Technical Owner or workspace administrator "
            "must manage GitHub connections."
        )
    return scope


async def connection(
    session: AsyncSession, system_id: UUID, *, lock: bool = False
) -> GitHubConnection:
    """Load the connection under the caller's already established tenant boundary."""
    statement = select(GitHubConnection).where(GitHubConnection.system_id == system_id)
    if lock:
        statement = statement.with_for_update()
    value = await session.scalar(statement)
    if value is None or value.status == "disconnected":
        raise ConflictError("Connect a GitHub installation first.")
    return value


def audit(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    subject_id: UUID,
    event: str,
    correlation_id: UUID,
) -> None:
    """Use existing append-only audit history without recording credential values."""
    session.add(
        AuditEvent(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type=event,
            subject_type="github_connection",
            subject_id=subject_id,
            correlation_id=correlation_id,
        )
    )


def response(value: GitHubConnection | None, enabled: bool) -> GitHubConnectionResponse:
    """Project only non-secret connection fields into the public API."""
    if value is None:
        return GitHubConnectionResponse(enabled=enabled)
    return GitHubConnectionResponse(
        enabled=enabled,
        connected=enabled and value.status == "connected",
        connection_id=value.id,
        installation_id=value.installation_id,
        account_login=value.account_login,
        repository_id=value.repository_id,
        repository_full_name=value.repository_full_name,
        base_branch=value.base_branch,
        base_sha=value.base_sha,
        status=value.status,
        access_revision=value.access_revision,
        auth_type=value.auth_type,
    )
