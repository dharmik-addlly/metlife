"""Verify GitHub user/installation access and finish under the original AIAE user.

GitHub user tokens live only during the callback. The stored grant is the explicit
intersection of writable user repositories and the installed App's repositories.
"""

import hmac
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.github.auth import pkce_verifier
from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from core.v1.services.github.access import access, audit, response
from core.v1.services.github.flows import callback_flow, cookie_name, digest
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import GitHubConnectionResponse
from model.database.v1.github import GitHubAuthFlow, GitHubConnection
from utils.v1.errors import AuthorizationError


async def authorize(
    session: AsyncSession,
    client: GitHubClient,
    state: str,
    code: str,
    cookies: dict[str, str],
) -> UUID:
    """Verify installation association rather than trusting setup query parameters."""
    flow, browser_secret = await callback_flow(
        session, client.settings, state, cookies, "authorize"
    )
    token = await client.user_token(code, pkce_verifier(browser_secret, flow.id))
    user = await client.request("GET", "/user", token)
    installations = await client.collection(
        "/user/installations", "installations", token
    )
    if not any(item.get("id") == flow.installation_id for item in installations):
        raise AuthorizationError("This GitHub user cannot authorize that installation.")
    installed = await client.installation(flow.installation_id)
    repositories = await client.collection(
        f"/user/installations/{flow.installation_id}/repositories",
        "repositories",
        token,
    )
    granted = sorted(
        {
            item["id"]
            for item in repositories
            if type(item.get("id")) is int
            and item["id"] > 0
            and isinstance(item.get("permissions"), dict)
            and item["permissions"].get("push") is True
        }
    )
    if not granted:
        raise AuthorizationError(
            "The installation has no repositories you can write to."
        )
    account = installed.get("account", {})
    if (
        type(user.get("id")) is not int
        or user["id"] <= 0
        or not isinstance(account, dict)
        or not isinstance(account.get("login"), str)
        or not 1 <= len(account["login"]) <= 100
    ):
        raise GitHubUnavailableError()
    flow.verified_metadata = {
        "github_user_id": user["id"],
        "account_login": account["login"],
        "repository_ids": granted,
    }
    flow.state_hash, flow.stage = digest(str(uuid4())), "verified"
    await session.commit()
    return flow.id


async def complete(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    flow_id: UUID,
    cookies: dict[str, str],
    client: GitHubClient,
    correlation_id: UUID,
) -> GitHubConnectionResponse:
    """Persist a verified connection only after current AIAE operator authorization."""
    await access(session, principal, system_id, lock=True)
    flow = await session.scalar(
        select(GitHubAuthFlow)
        .where(
            GitHubAuthFlow.id == flow_id,
            GitHubAuthFlow.system_id == system_id,
            GitHubAuthFlow.user_id == principal.user_id,
        )
        .with_for_update()
    )
    if (
        flow is None
        or flow.stage != "verified"
        or not flow.verified_metadata
        or flow.expires_at <= datetime.now(UTC)
        or flow.app_id != client.settings.GITHUB_APP_ID
        or not hmac.compare_digest(
            flow.cookie_hash, digest(cookies.get(cookie_name(flow_id), ""))
        )
    ):
        raise AuthorizationError("A verified GitHub connection flow is required.")
    await client.installation(flow.installation_id)
    value = await session.scalar(
        select(GitHubConnection)
        .where(GitHubConnection.system_id == system_id)
        .with_for_update()
    )
    if value is None:
        value = GitHubConnection(
            id=uuid4(),
            system_id=system_id,
            workspace_id=principal.workspace_id,
            access_revision=0,
        )
        session.add(value)
    metadata = flow.verified_metadata
    value.auth_type, value.token_ciphertext = "app", None
    value.app_id, value.installation_id = flow.app_id, flow.installation_id
    value.connected_by_id = principal.user_id
    value.github_user_id = metadata["github_user_id"]
    value.account_login = metadata["account_login"]
    value.authorized_repository_ids = metadata["repository_ids"]
    value.repository_id = value.repository_full_name = None
    value.base_branch = value.base_sha = None
    value.status, value.updated_at = "connected", datetime.now(UTC)
    value.access_revision += 1
    flow.stage, flow.verified_metadata = "complete", None
    audit(session, principal, system_id, value.id, "github_connected", correlation_id)
    await session.commit()
    return response(value, True)
