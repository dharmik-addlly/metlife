"""Browser-facing GitHub connection contracts without credential-bearing fields.

Authorization starts and finishes under the existing AIAE principal. Provider
callbacks exchange credentials only inside the backend and return opaque flow IDs.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
