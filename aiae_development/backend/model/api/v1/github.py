"""Browser-facing GitHub connection contracts without credential-bearing fields.

Authorization starts and finishes under the existing AIAE principal. Provider
callbacks exchange credentials only inside the backend and return opaque flow IDs.
"""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class GitHubConnectResponse(BaseModel):
    """Direct the initiating browser to a short-lived provider connection flow."""

    flow_id: UUID
    authorization_url: str
    expires_at: datetime


class GitHubCompleteRequest(BaseModel):
    """Finish one verified flow while authenticated as its initiating user."""

    model_config = ConfigDict(extra="forbid")
    flow_id: UUID


class GitHubFlowResponse(BaseModel):
    """Show connection progress without returning state secrets or provider tokens."""

    flow_id: UUID
    stage: str
    expires_at: datetime


class GitHubRepositoryResponse(BaseModel):
    """Describe a repository within both the user grant and live installation access."""

    id: int
    full_name: str
    private: bool
    default_branch: str | None
    archived: bool


class GitHubBindRequest(BaseModel):
    """Select one verified repository and the agreed development-only base branch."""

    model_config = ConfigDict(extra="forbid")
    repository_id: int = Field(gt=0, lt=2**63)
    base_branch: Literal["development"] = "development"


class GitHubConnectionResponse(BaseModel):
    """Expose project connection state independently of GitHub credential material."""

    enabled: bool
    connected: bool = False
    connection_id: UUID | None = None
    installation_id: int | None = None
    account_login: str | None = None
    repository_id: int | None = None
    repository_full_name: str | None = None
    base_branch: str | None = None
    base_sha: str | None = None
    status: str = "not_connected"
    access_revision: int | None = None
    auth_type: Literal["app", "pat"] | None = None
    pat_enabled: bool = False
    app_enabled: bool = False
    build_repository_required: bool = False


class GitHubPATRequest(BaseModel):
    """Receive a GitHub personal access token for one explicit project repository."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    token: SecretStr = Field(min_length=20, max_length=512)
    repository_full_name: str = Field(
        pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=255
    )
    base_branch: Literal["development"] = "development"

    @field_validator("token")
    @classmethod
    def personal_access_token(cls, value: SecretStr) -> SecretStr:
        """Accept PAT formats while rejecting other credentials without echoing them."""
        if not re.fullmatch(
            r"github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]{36}",
            value.get_secret_value(),
        ):
            raise ValueError("Use a valid GitHub personal access token.")
        return value
