"""Manage project repository bindings using live, least-privilege discovery.

Repository grants can shrink at GitHub at any time. Every discovery or binding
rechecks the installation, intersects its repositories with the verified user grant,
and never mints a write token or changes a remote branch.
"""

import re
from datetime import UTC, datetime
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from core.v1.services.github.access import access, audit, connection, response
from core.v1.services.github.pat import (
    refresh_binding,
    stored_token,
    verified_repository,
)
from core.v1.services.lifecycle.artifact_decision_service import (
    queue_build_after_repository_connection,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import (
    GitHubBindRequest,
    GitHubConnectionResponse,
    GitHubRepositoryResponse,
)
from model.database.v1.github import GitHubAuthFlow, GitHubConnection
from utils.v1.errors import AuthorizationError, ConflictError


async def status(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    settings: GitHubConfig,
) -> GitHubConnectionResponse:
    """Show connection metadata without requiring configured GitHub credentials."""
    await access(session, principal, system_id, write=False)
    value = await session.scalar(
        select(GitHubConnection).where(GitHubConnection.system_id == system_id)
    )
    enabled = (
        settings.GITHUB_PAT_ENABLED
        if value is not None and value.auth_type == "pat"
        else settings.GITHUB_ENABLED
    )
    data = response(
        value,
        enabled if value else settings.GITHUB_ENABLED or settings.GITHUB_PAT_ENABLED,
    )
    build = BuildConfig()
    return data.model_copy(
        update={
            "pat_enabled": settings.GITHUB_PAT_ENABLED,
            "app_enabled": settings.GITHUB_ENABLED,
            "build_repository_required": (
                build.AIAE_BUILD_ENABLED and build.requires_delivery(system_id)
            ),
        }
    )


async def available(
    client: GitHubClient, value: GitHubConnection
) -> tuple[dict, list[dict]]:
    """Restrict live installation discovery to repositories explicitly authorized."""
    if value.auth_type == "pat":
        item, _ = await verified_repository(
            client,
            value.repository_full_name,
            stored_token(value, client.settings),
            allow_missing_development=True,
        )
        if (
            item["id"] != value.repository_id
            or item["id"] not in value.authorized_repository_ids
        ):
            raise AuthorizationError(
                "Repository identity changed. Reconnect the project."
            )
        return {}, [item]
    if value.app_id != client.settings.GITHUB_APP_ID:
        raise ConflictError("Reconnect the project to the configured GitHub App.")
    installed = await client.installation(value.installation_id)
    token = await client.installation_token(value.installation_id)
    repositories = await client.collection(
        "/installation/repositories", "repositories", token
    )
    granted = set(value.authorized_repository_ids)
    return installed, [item for item in repositories if item.get("id") in granted]


async def repositories(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    client: GitHubClient,
) -> list[GitHubRepositoryResponse]:
    """List the live intersection without silently expanding the stored user grant."""
    await access(session, principal, system_id)
    value = await connection(session, system_id)
    _, items = await available(client, value)
    return [
        GitHubRepositoryResponse(
            id=item["id"],
            full_name=item["full_name"],
            private=item.get("private", True),
            default_branch=item.get("default_branch"),
            archived=item.get("archived", False),
        )
        for item in items
    ]


async def bind(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    payload: GitHubBindRequest,
    client: GitHubClient,
    correlation_id: UUID,
) -> GitHubConnectionResponse:
    """Select an existing development branch; no remote repository mutation occurs."""
    if payload.base_branch != "development":
        raise ConflictError("Only the development base branch is permitted.")
    await access(session, principal, system_id, lock=True)
    value = await connection(session, system_id, lock=True)
    if value.auth_type == "pat":
        return await refresh_binding(
            session, principal, value, payload.repository_id, client, correlation_id
        )
    installed, items = await available(client, value)
    item = next(
        (item for item in items if item.get("id") == payload.repository_id), None
    )
    if item is None:
        raise AuthorizationError(
            "Repository is outside this project's verified GitHub grant."
        )
    if item.get("archived") or item.get("disabled"):
        raise ConflictError("Select an active GitHub repository.")
    permissions = installed.get("permissions") or {}
    if not isinstance(permissions, dict):
        raise GitHubUnavailableError()
    if any(permissions.get(key) != "write" for key in ("contents", "pull_requests")):
        raise ConflictError(
            "The GitHub App requires Contents and Pull requests write permissions."
        )
    full_name = item.get("full_name")
    if not isinstance(full_name, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", full_name
    ):
        raise GitHubUnavailableError()
    token = await client.installation_token(
        value.installation_id, payload.repository_id
    )
    branch = await client.request(
        "GET",
        f"/repos/{full_name}/branches/{quote(payload.base_branch, safe='')}",
        token,
    )
    sha = (branch.get("commit") or {}).get("sha", "")
    if (
        branch.get("name") != "development"
        or not isinstance(sha, str)
        or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha)
    ):
        raise GitHubUnavailableError()
    value.repository_id, value.repository_full_name = payload.repository_id, full_name
    value.base_branch, value.base_sha = "development", sha
    value.status, value.updated_at = "connected", datetime.now(UTC)
    value.access_revision += 1
    audit(
        session,
        principal,
        system_id,
        value.id,
        "github_repository_bound",
        correlation_id,
    )
    await queue_build_after_repository_connection(
        session, principal, system_id, correlation_id
    )
    await session.commit()
    return response(value, True)


async def disconnect(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    settings: GitHubConfig,
    correlation_id: UUID,
) -> GitHubConnectionResponse:
    """Remove this project's grants and pending flows without uninstalling the App."""
    await access(session, principal, system_id, lock=True)
    value = await session.scalar(
        select(GitHubConnection)
        .where(GitHubConnection.system_id == system_id)
        .with_for_update()
    )
    await session.execute(
        delete(GitHubAuthFlow).where(GitHubAuthFlow.system_id == system_id)
    )
    if value is not None and value.status != "disconnected":
        value.status, value.updated_at = "disconnected", datetime.now(UTC)
        value.authorized_repository_ids = []
        value.repository_id = value.repository_full_name = None
        value.base_branch = value.base_sha = None
        value.token_ciphertext = None
        value.access_revision += 1
        audit(
            session,
            principal,
            system_id,
            value.id,
            "github_disconnected",
            correlation_id,
        )
    await session.commit()
    return response(
        value, settings.GITHUB_ENABLED or settings.GITHUB_PAT_ENABLED
    ).model_copy(
        update={
            "pat_enabled": settings.GITHUB_PAT_ENABLED,
            "app_enabled": settings.GITHUB_ENABLED,
        }
    )
