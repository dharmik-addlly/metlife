"""Pydantic contracts for the fixed workspace and its members.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from utils.v1.enum import AssignmentStatus, RoleKey, WorkspaceStatus


class StrictRequest(BaseModel):
    """Validate the API input used for strict request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BuildAlert(BaseModel):
    """An unresolved build incident visible to project engineering."""

    system_id: UUID
    project: str
    run_id: UUID


class WorkspaceResponse(BaseModel):
    """Describe the API response returned for workspace response."""

    id: UUID
    workspace_key: str
    region_code: str
    environment: str
    status: WorkspaceStatus
    current_user_role: RoleKey


class WorkspaceMemberCreateRequest(StrictRequest):
    """Validate the API input for workspace member create."""

    tenant_id: str = Field(min_length=1, max_length=64)
    object_id: str = Field(min_length=1, max_length=64)
    email: EmailStr
    role_key: RoleKey
    is_primary: bool = False


class WorkspaceMemberUpdateRequest(StrictRequest):
    """Validate the API input for workspace member update."""

    role_key: RoleKey | None = None
    is_primary: bool | None = None
    status: AssignmentStatus | None = None

    @model_validator(mode="after")
    def require_change(self) -> WorkspaceMemberUpdateRequest:
        """Validate require change before accepting the model."""
        if not self.model_fields_set:
            raise ValueError("At least one member field must be supplied.")
        return self


class WorkspaceMemberResponse(BaseModel):
    """Describe the API response returned for workspace member response."""

    assignment_id: UUID
    user_id: UUID
    tenant_id: str
    object_id: str
    email: EmailStr
    role_key: RoleKey
    is_primary: bool
    status: AssignmentStatus
    assigned_at: datetime
