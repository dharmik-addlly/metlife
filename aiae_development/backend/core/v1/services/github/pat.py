"""Connect one repository using an encrypted, project-bound PAT.

Live GitHub reads verify identity and repository/branch access. They cannot prove
the token grants write permissions; future write operations must enforce those at
their actual boundary. No remote branch or repository is mutated during connection.
"""

import json
import re
from datetime import UTC, datetime
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from core.v1.services.github.access import access, audit, response
from core.v1.services.lifecycle.artifact_decision_service import (
    queue_build_after_repository_connection,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import GitHubConnectionResponse, GitHubPATRequest
from model.database.v1.github import GitHubAuthFlow, GitHubConnection
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


def cipher(settings: GitHubConfig) -> Fernet:
    """Require an operator-provided encryption key and explicit PAT enablement."""
    if not settings.GITHUB_PAT_ENABLED or not settings.GITHUB_TOKEN_ENCRYPTION_KEY:
        raise ConflictError("GitHub PAT connections are not enabled.")
    return Fernet(settings.GITHUB_TOKEN_ENCRYPTION_KEY.get_secret_value().encode())


def stored_token(value: GitHubConnection, settings: GitHubConfig) -> str:
    """Decrypt only the credential bound to this workspace, project and account."""
    try:
        data = json.loads(
            cipher(settings).decrypt((value.token_ciphertext or "").encode())
        )
        if data["workspace_id"] != str(value.workspace_id) or data["system_id"] != str(
            value.system_id
        ):
            raise ValueError
        return data["token"]
    except (InvalidToken, ValueError, KeyError, TypeError) as error:
        raise ConflictError(
            "Stored GitHub credential is unavailable. Reconnect the project."
        ) from error


async def verified_repository(
    client: GitHubClient,
    name: str,
    token: str,
    *,
    allow_missing_development: bool = False,
) -> tuple[dict, str | None]:
    """Read one active writable-account repository and its existing development SHA."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
        raise GitHubUnavailableError()
    item = await client.request("GET", "/repos/" + name, token)
    permissions = item.get("permissions") or {}
    if not isinstance(permissions, dict) or permissions.get("push") is not True:
        raise AuthorizationError(
            "Your GitHub account needs write access to this repository."
        )
    if item.get("archived") or item.get("disabled"):
        raise ConflictError("Select an active GitHub repository.")
    if (
        type(item.get("id")) is not int
        or not 0 < item["id"] < 2**63
        or str(item.get("full_name", "")).lower() != name.lower()
    ):
        raise GitHubUnavailableError()
    try:
        branch = await client.request(
            "GET", "/repos/" + name + "/branches/development", token
        )
    except NotFoundError:
        if allow_missing_development:
            return item, None
        raise
    sha = (branch.get("commit") or {}).get("sha")
    if (
        branch.get("name") != "development"
        or not isinstance(sha, str)
        or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha)
    ):
        raise GitHubUnavailableError()
    return item, sha


async def connect_pat(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    payload: GitHubPATRequest,
    client: GitHubClient,
    correlation_id: UUID,
) -> GitHubConnectionResponse:
    """Save ciphertext after checking project authority and live repository access."""
    encryption = cipher(client.settings)
    await access(session, principal, system_id)
    previous = (
        await session.execute(
            select(GitHubConnection.id, GitHubConnection.access_revision).where(
                GitHubConnection.system_id == system_id
            )
        )
    ).one_or_none()
    token = payload.token.get_secret_value()
    user = await client.request("GET", "/user", token)
    if type(user.get("id")) is not int or not 0 < user["id"] < 2**63:
        raise GitHubUnavailableError()
    item, sha = await verified_repository(
        client, payload.repository_full_name, token, allow_missing_development=True
    )
    await access(session, principal, system_id, lock=True)
    value = await session.scalar(
        select(GitHubConnection)
        .where(GitHubConnection.system_id == system_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    current = (value.id, value.access_revision) if value is not None else None
    if previous != current:
        raise ConflictError("The GitHub connection changed. Retry the connection.")
    if value is None:
        value = GitHubConnection(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            system_id=system_id,
            access_revision=0,
        )
        session.add(value)
    value.auth_type, value.app_id, value.installation_id = "pat", None, None
    value.connected_by_id, value.github_user_id = principal.user_id, user["id"]
    value.account_login = item["full_name"].split("/", 1)[0]
    value.authorized_repository_ids = [item["id"]]
    value.repository_id, value.repository_full_name = item["id"], item["full_name"]
    value.base_branch, value.base_sha = "development", sha
    value.token_ciphertext = encryption.encrypt(
        json.dumps(
            {
                "workspace_id": str(principal.workspace_id),
                "system_id": str(system_id),
                "token": token,
            }
        ).encode()
    ).decode()
    value.status, value.updated_at = "connected", datetime.now(UTC)
    value.access_revision += 1
    await session.execute(
        delete(GitHubAuthFlow).where(GitHubAuthFlow.system_id == system_id)
    )
    audit(
        session, principal, system_id, value.id, "github_pat_connected", correlation_id
    )
    await queue_build_after_repository_connection(
        session, principal, system_id, correlation_id
    )
    await session.commit()
    return response(value, True).model_copy(
        update={"pat_enabled": True, "app_enabled": client.settings.GITHUB_ENABLED}
    )


async def refresh_binding(
    session: AsyncSession,
    principal: CurrentPrincipal,
    value: GitHubConnection,
    repository_id: int,
    client: GitHubClient,
    correlation_id: UUID,
) -> GitHubConnectionResponse:
    """Revalidate the exact PAT binding without expanding repository access."""
    if repository_id != value.repository_id:
        raise AuthorizationError("Reconnect with a token for the selected repository.")
    item, sha = await verified_repository(
        client,
        value.repository_full_name,
        stored_token(value, client.settings),
        allow_missing_development=True,
    )
    if item["id"] != value.repository_id:
        raise AuthorizationError("Repository identity changed. Reconnect the project.")
    value.base_sha, value.updated_at = sha, datetime.now(UTC)
    value.access_revision += 1
    audit(
        session,
        principal,
        value.system_id,
        value.id,
        "github_repository_bound",
        correlation_id,
    )
    await queue_build_after_repository_connection(
        session, principal, value.system_id, correlation_id
    )
    await session.commit()
    return response(value, True)
