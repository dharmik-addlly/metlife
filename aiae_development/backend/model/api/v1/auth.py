"""Identity response contracts shared by every protected API.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from utils.v1.enum import RoleKey

Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    ),
]


class CurrentPrincipal(BaseModel):
    """Define the data and behavior for current principal."""

    user_id: UUID
    tenant_id: str
    object_id: str
    email: EmailStr
    workspace_id: UUID
    workspace_role: RoleKey
    is_workspace_admin: bool
    username: str | None = None


class CurrentUserResponse(BaseModel):
    """Describe the API response returned for current user response."""

    principal: CurrentPrincipal
    accessible_system_count: int


class LoginRequest(BaseModel):
    """Accept username or email plus password, without an external identity exchange."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: EmailStr | None = Field(default=None, max_length=254)
    username: Username | None = None
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        """Normalize email without changing the supplied password."""
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def valid_unicode(cls, value: SecretStr) -> SecretStr:
        """Reject unpaired surrogates before invoking the password hashing library."""
        value.get_secret_value().encode("utf-8")
        return value

    @model_validator(mode="after")
    def one_identifier(self) -> LoginRequest:
        """Require exactly one account identifier rather than ambiguous credentials."""
        if (self.email is None) == (self.username is None):
            raise ValueError("Provide either username or email.")
        return self


class LoginResponse(BaseModel):
    """Return a short-lived JWT and the current authorized workspace identity."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    principal: CurrentPrincipal
