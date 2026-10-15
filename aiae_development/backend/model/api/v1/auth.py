"""Identity response contracts shared by every protected API."""

from uuid import UUID

from pydantic import BaseModel, EmailStr

from utils.v1.enum import RoleKey


class CurrentPrincipal(BaseModel):
    user_id: UUID
    tenant_id: str
    object_id: str
    email: EmailStr
    workspace_id: UUID
    workspace_role: RoleKey
    is_workspace_admin: bool


class CurrentUserResponse(BaseModel):
    principal: CurrentPrincipal
    accessible_system_count: int
