"""Pydantic contracts for the fixed workspace and its members.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from utils.v1.enum import AssignmentStatus, RoleKey, WorkspaceStatus


class StrictRequest(BaseModel):
    """Validate the API input used for strict request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BuildAlert(BaseModel):
    """An unresolved build incident visible to project engineering."""

    system_id: UUID
    project: str
    run_id: UUID


class WorkflowAlert(BuildAlert):
    """A current engineering incident and its internal project section route."""

    section: str
    path: str


class LifecycleScreen(StrEnum):
    """Stable screen routes shared with the lifecycle navigation."""

    INPUTS = "context/inputs"
    CLARIFICATION = "context/clarification"
    CONTEXT = "context/package"
    REQUIREMENTS = "requirements/review"
    SOURCES = "data/sources"
    MAPPING = "data/mapping"
    FLOW = "data/flow"
    MODEL = "data/model"
    ARCHITECTURE = "design/architecture"
    CASES = "cases/cases"
    PROTOTYPE = "interactive-prototype/prototype"
    SYNTHETIC = "synthetic-data/data"
    PLAN = "plan/plan"
    BUILD = "build/tasks"
    TESTING = "test/final"
    HANDOVER = "test/handover"


class RoleScreensUpdate(StrictRequest):
    """Replace a role's visible screens if the prior selection matches."""

    workspace_id: UUID
    expected: set[LifecycleScreen] = Field(max_length=len(LifecycleScreen))
    screens: set[LifecycleScreen] = Field(max_length=len(LifecycleScreen))


class WorkspaceResponse(BaseModel):
    """Describe the API response returned for workspace response."""

    id: UUID
    workspace_key: str
    region_code: str
    environment: str
    status: WorkspaceStatus
    current_user_role: RoleKey
    role_screens: dict[RoleKey, list[LifecycleScreen]] = Field(default_factory=dict)


class WorkspaceMemberCreateRequest(StrictRequest):
    """Validate the API input for workspace member create."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    tenant_id: str | None = Field(default=None, min_length=1, max_length=64)
    object_id: str | None = Field(default=None, min_length=1, max_length=64)
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=8, max_length=128)
    role_key: RoleKey
    is_primary: bool = False

    @field_validator("password")
    @classmethod
    def reject_blank_password(cls, value: SecretStr) -> SecretStr:
        """Reject passwords consisting entirely of whitespace."""
        if not value.get_secret_value().strip():
            raise ValueError("Password cannot contain only spaces.")
        return value

    @field_validator("tenant_id", "object_id", mode="before")
    @classmethod
    def trim_identity(cls, value: object) -> object:
        """Normalize identity fields while preserving the exact password."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        """Use the same email normalization as password sign-in."""
        return value.strip().lower() if isinstance(value, str) else value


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
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Choose a valid value for each updated member field.")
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
