"""Fixed workspace and membership endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.lifecycle import load_approval_inbox
from core.v1.services.workspace import AccessService, WorkspaceService
from model.api.v1 import APIResponse, Page
from model.api.v1.approval_inbox import ApprovalInbox
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.workspace import (
    BuildAlert,
    RoleScreensUpdate,
    WorkflowAlert,
    WorkspaceMemberCreateRequest,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdateRequest,
    WorkspaceResponse,
)
from utils.v1.connections import get_db
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from utils.v1.enum import RoleKey
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.get("/approvals", response_model=ApprovalInbox)
async def workspace_approvals(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalInbox:
    """List pending reviews and recorded human decisions for visible projects."""
    return await load_approval_inbox(session, principal)


@router.get("", response_model=APIResponse[WorkspaceResponse])
async def get_workspace(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[WorkspaceResponse]:
    """Return the fixed regional workspace."""
    return APIResponse(
        success=True,
        message="Workspace loaded.",
        data=await WorkspaceService.get_current(session, principal),
        status_code=200,
    )


@router.put("/role-access/{role}", response_model=APIResponse[RoleKey])
async def update_role_screens(
    role: RoleKey,
    payload: RoleScreensUpdate,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[RoleKey]:
    """Update lifecycle screen visibility for a role in the current workspace."""
    await WorkspaceService.update_role_screens(
        session, principal, role, payload, get_request_correlation_id(request)
    )
    return APIResponse(success=True, data=role, status_code=200)


@router.get("/members", response_model=APIResponse[Page[WorkspaceMemberResponse]])
async def list_workspace_members(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[WorkspaceMemberResponse]]:
    """Return the people who can access the workspace."""
    members = await AccessService.list_workspace_members(
        session,
        principal,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        success=True,
        message="Workspace members loaded.",
        data=members,
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/members",
    response_model=APIResponse[WorkspaceMemberResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_workspace_member(
    payload: WorkspaceMemberCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[WorkspaceMemberResponse]:
    """Give a person access to the workspace."""
    member = await AccessService.add_workspace_member(
        session,
        principal,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Workspace member added.",
        data=member,
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/members/{assignment_id}",
    response_model=APIResponse[WorkspaceMemberResponse],
)
async def update_workspace_member(
    assignment_id: UUID,
    payload: WorkspaceMemberUpdateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[WorkspaceMemberResponse]:
    """Change a workspace member's role or access."""
    member = await AccessService.update_workspace_member(
        session,
        principal,
        assignment_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Workspace member updated.",
        data=member,
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/members/{assignment_id}/revoke",
    response_model=APIResponse[WorkspaceMemberResponse],
)
async def revoke_workspace_member(
    assignment_id: UUID,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[WorkspaceMemberResponse]:
    """Remove a person's workspace access."""
    member = await AccessService.revoke_workspace_member(
        session,
        principal,
        assignment_id,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Workspace member revoked.",
        data=member,
        status_code=status.HTTP_200_OK,
    )


@router.get("/build-alerts", response_model=APIResponse[list[BuildAlert]])
async def build_alerts(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[BuildAlert]]:
    """List active build incidents assigned to project engineering."""
    return APIResponse(
        success=True,
        message="Build alerts loaded.",
        data=await WorkspaceService.build_alerts(session, principal),
        status_code=200,
    )


@router.get("/workflow-alerts", response_model=APIResponse[list[WorkflowAlert]])
async def workflow_alerts(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[WorkflowAlert]]:
    """List current machine failures with their authorized project destinations."""
    return APIResponse(
        success=True,
        message="Workflow alerts loaded.",
        data=await WorkspaceService.workflow_alerts(session, principal),
        status_code=200,
    )
