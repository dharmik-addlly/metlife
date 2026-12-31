"""Read-only source browsing and comparison for a connected project repository."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.github.branch_review import (
    SHA_PATTERN,
    ReviewRepository,
    review_repository,
)
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import (
    GitHubBranches,
    GitHubBranchSource,
    GitHubCommitHistory,
    GitHubComparison,
)
from utils.v1.connections import get_db

router = APIRouter()
Session = Annotated[AsyncSession, Depends(get_db)]
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Client = Annotated[GitHubClient, Depends(get_github_client)]
CommitSHA = Annotated[str, Query(pattern=SHA_PATTERN, max_length=64)]


async def review_access(
    system_id: UUID,
    session: Session,
    principal: Principal,
    client: Client,
    response: Response,
) -> ReviewRepository:
    """Keep sensitive branch data private and enforce the repository grant."""
    response.headers["Cache-Control"] = "private, no-store"
    return await review_repository(session, principal, system_id, client)


Repository = Annotated[ReviewRepository, Depends(review_access)]


@router.get("/{system_id}/github/branches", response_model=APIResponse[GitHubBranches])
async def branches(repository: Repository) -> APIResponse[GitHubBranches]:
    """Read the current branch list from the project's connected repository."""
    return APIResponse(success=True, status_code=200, data=await repository.branches())


@router.get(
    "/{system_id}/github/branch-source", response_model=APIResponse[GitHubBranchSource]
)
async def branch_source(
    repository: Repository,
    sha: CommitSHA,
) -> APIResponse[GitHubBranchSource]:
    """Browse bounded source from a verified current branch head."""
    return APIResponse(success=True, status_code=200, data=await repository.source(sha))


@router.get(
    "/{system_id}/github/commits", response_model=APIResponse[GitHubCommitHistory]
)
async def commits(
    repository: Repository,
    sha: CommitSHA,
) -> APIResponse[GitHubCommitHistory]:
    """Return recent commits independently of the branch source snapshot."""
    return APIResponse(
        success=True, status_code=200, data=await repository.history(sha)
    )


@router.get("/{system_id}/github/compare", response_model=APIResponse[GitHubComparison])
async def compare(
    repository: Repository,
    base: CommitSHA,
    head: CommitSHA,
) -> APIResponse[GitHubComparison]:
    """Compare current heads using verified merge-base and head file contents."""
    return APIResponse(
        success=True, status_code=200, data=await repository.compare(base, head)
    )
