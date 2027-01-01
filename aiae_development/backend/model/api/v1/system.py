"""Pydantic contracts for governed systems, members, and versions.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    ReviewGate,
    RoleKey,
    SystemStatus,
    SystemVersionStatus,
)

ReviewerSelection = Annotated[
    list[UUID],
    Field(min_length=1, max_length=1),
    BeforeValidator(
        lambda value: [value] if isinstance(value, (str, UUID)) else value,
        json_schema_input_type=UUID | list[UUID],
    ),
]


class StrictRequest(BaseModel):
    """Validate the API input used for strict request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("display_name", check_fields=False)
    @classmethod
    def validate_project_name_start(cls, value: str | None) -> str | None:
        """Reject project names starting with a numeric character."""
        if value and value[0].isnumeric():
            raise ValueError("Project name cannot start with a number.")
        return value


class SystemOwnerInput(StrictRequest):
    """Define the data and behavior for system owner input."""

    user_id: UUID
    role_key: RoleKey
    is_primary: bool = False


class SystemCreateRequest(StrictRequest):
    """Validate the API input for system create."""

    system_key: str = Field(
        min_length=2,
        max_length=80,
        pattern=r"^[a-z0-9][a-z0-9-]*$",
    )
    market_code: str = Field(min_length=2, max_length=16)
    display_name: str | None = Field(default=None, min_length=3, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    lifecycle_template_key: str = Field(min_length=1, max_length=60)
    owners: list[SystemOwnerInput] = Field(default_factory=list, max_length=20)
    single_approver_id: UUID | None = Field(
        default=None,
        description="Assign one member to all four project review roles.",
    )

    review_gates: dict[ReviewGate, bool] = Field(default_factory=dict)
    review_gate_approvers: dict[ReviewGate, ReviewerSelection] | None = None

    @model_validator(mode="after")
    def reject_duplicate_owner_roles(self) -> SystemCreateRequest:
        """Validate reject duplicate owner roles before accepting the model."""
        fallback_name = " ".join(part for part in self.system_key.split("-") if part)
        if self.display_name is None:
            if len(fallback_name) < 3:
                raise ValueError("Project name must be at least 3 characters.")
            self.validate_project_name_start(fallback_name)
        identities = {(owner.user_id, owner.role_key) for owner in self.owners}
        if len(identities) != len(self.owners):
            raise ValueError("An owner role can be assigned only once per user.")
        return self


class SystemUpdateRequest(StrictRequest):
    """Validate the API input for system update."""

    status: SystemStatus | None = None
    display_name: str | None = Field(default=None, min_length=3, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    current_stage: LifecycleStage | None = None
    require_human_reviews: bool | None = None
    review_gates: dict[ReviewGate, bool] | None = Field(default=None, min_length=1)
    review_gate_approvers: dict[ReviewGate, ReviewerSelection | None] | None = Field(
        default=None, min_length=1
    )

    @model_validator(mode="after")
    def require_change(self) -> SystemUpdateRequest:
        """Validate require change before accepting the model."""
        if not self.model_fields_set:
            raise ValueError("At least one system field must be supplied.")
        if "display_name" in self.model_fields_set and self.display_name is None:
            raise ValueError("Enter a project name.")
        if self.status is SystemStatus.DELETED:
            raise ValueError("Use the project deletion endpoint to delete a system.")
        if (
            "require_human_reviews" in self.model_fields_set
            and self.require_human_reviews is None
        ):
            raise ValueError("Select whether human reviews are required.")
        if "review_gates" in self.model_fields_set and self.review_gates is None:
            raise ValueError("Choose at least one stage review setting.")
        if (
            "review_gate_approvers" in self.model_fields_set
            and self.review_gate_approvers is None
        ):
            raise ValueError("Choose at least one stage reviewer setting.")
        return self


class SystemSummaryResponse(BaseModel):
    """Describe the API response returned for system summary response."""

    id: UUID
    system_key: str
    display_name: str | None = None
    description: str | None = None
    market_code: str
    status: SystemStatus
    current_stage: LifecycleStage
    lifecycle_template_key: str
    working_version_id: UUID
    working_version_no: int
    current_user_roles: list[RoleKey]
    can_open: bool = True
    project_status: Literal["active", "complete", "inactive"] = "active"
    require_human_reviews: bool = True
    review_gates: dict[ReviewGate, bool] = Field(default_factory=dict)
    updated_at: datetime | None = None


class SystemMemberCreateRequest(StrictRequest):
    """Validate the API input for system member create."""

    user_id: UUID
    role_key: RoleKey
    is_primary: bool = False


class SystemMemberResponse(BaseModel):
    """Describe the API response returned for system member response."""

    assignment_id: UUID
    user_id: UUID
    email: str
    role_key: RoleKey
    is_primary: bool
    status: AssignmentStatus
    assigned_at: datetime


class SystemDetailResponse(SystemSummaryResponse):
    """Return system detail data through the API."""

    owners: list[SystemMemberResponse]
    review_gate_approvers: dict[ReviewGate, list[UUID]] = Field(default_factory=dict)
    review_gate_roles: dict[ReviewGate, tuple[RoleKey, ...]] = Field(
        default_factory=dict
    )


class SystemVersionCreateRequest(StrictRequest):
    """Validate the API input for system version create."""

    based_on_id: UUID | None = None


class SystemVersionResponse(BaseModel):
    """Describe the API response returned for system version response."""

    id: UUID
    system_id: UUID
    version_no: int
    based_on_id: UUID | None
    status: SystemVersionStatus
    created_by_id: UUID
    created_at: datetime
    is_working_version: bool
