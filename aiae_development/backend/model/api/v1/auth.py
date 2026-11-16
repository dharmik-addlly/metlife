"""Identity response contracts shared by every protected API.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from uuid import UUID

from pydantic import BaseModel, EmailStr

from utils.v1.enum import RoleKey


class CurrentPrincipal(BaseModel):
    """Define the data and behavior for current principal."""

    user_id: UUID
    tenant_id: str
    object_id: str
    email: EmailStr
    workspace_id: UUID
    workspace_role: RoleKey
    is_workspace_admin: bool


class CurrentUserResponse(BaseModel):
    """Describe the API response returned for current user response."""

    principal: CurrentPrincipal
    accessible_system_count: int
