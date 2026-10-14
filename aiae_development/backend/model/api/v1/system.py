"""Pydantic contracts for governed systems, members, and versions."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    RoleKey,
    SystemStatus,
    SystemVersionStatus,
)


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SystemOwnerInput(StrictRequest):
    user_id: UUID
    role_key: RoleKey
    is_primary: bool = False


class SystemCreateRequest(StrictRequest):
    system_key: str = Field(
        min_length=2,
        max_length=80,
        pattern=r"^[a-z0-9][a-z0-9-]*$",
    )
    market_code: str = Field(min_length=2, max_length=16)
    lifecycle_template_key: str = Field(min_length=1, max_length=60)
    owners: list[SystemOwnerInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def reject_duplicate_owner_roles(self) -> SystemCreateRequest:
        identities = {(owner.user_id, owner.role_key) for owner in self.owners}
        if len(identities) != len(self.owners):
            raise ValueError("An owner role can be assigned only once per user.")
        return self


class SystemUpdateRequest(StrictRequest):
    status: SystemStatus | None = None
    current_stage: LifecycleStage | None = None

    @model_validator(mode="after")
    def require_change(self) -> SystemUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("At least one system field must be supplied.")
        return self


class SystemSummaryResponse(BaseModel):
    id: UUID
    system_key: str
    market_code: str
    status: SystemStatus
    current_stage: LifecycleStage
    lifecycle_template_key: str
    working_version_id: UUID
    working_version_no: int
    current_user_roles: list[RoleKey]


class SystemMemberCreateRequest(StrictRequest):
    user_id: UUID
    role_key: RoleKey
    is_primary: bool = False


class SystemMemberResponse(BaseModel):
    assignment_id: UUID
    user_id: UUID
    email: str
    role_key: RoleKey
    is_primary: bool
    status: AssignmentStatus
    assigned_at: datetime


class SystemDetailResponse(SystemSummaryResponse):
    owners: list[SystemMemberResponse]


class SystemVersionCreateRequest(StrictRequest):
    based_on_id: UUID | None = None


class SystemVersionResponse(BaseModel):
    id: UUID
    system_id: UUID
    version_no: int
    based_on_id: UUID | None
    status: SystemVersionStatus
    created_by_id: UUID
    created_at: datetime
    is_working_version: bool
