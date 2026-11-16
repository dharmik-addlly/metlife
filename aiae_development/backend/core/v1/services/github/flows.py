"""Create and advance browser-bound GitHub App installation handshakes.

Database state contains hashes only. Setup parameters are untrusted until a separate
GitHub user authorization verifies the installation and explicit repository grants.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.auth import encoded, pkce_verifier
from core.v1.services.github.access import access, audit
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import GitHubConnectResponse, GitHubFlowResponse
from model.database.v1.github import GitHubAuthFlow
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


def digest(value: str) -> str:
    """Hash opaque state or browser secrets before persistence."""
    return hashlib.sha256(value.encode()).hexdigest()


def cookie_name(flow_id: UUID) -> str:
    """Keep simultaneous project connection flows in separate HttpOnly cookies."""
    return "aiae_github_" + flow_id.hex


def state_for(flow: GitHubAuthFlow) -> str:
    """Route callbacks to a workspace while keeping an unguessable nonce."""
    state = f"{flow.workspace_id.hex}.{flow.id.hex}.{secrets.token_urlsafe(32)}"
    flow.state_hash = digest(state)
    return state


async def begin(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    settings: GitHubConfig,
    correlation_id: UUID,
) -> tuple[GitHubConnectResponse, str]:
    """Start an installation flow under a project operator's existing identity."""
    await access(session, principal, system_id)
    if not settings.GITHUB_ENABLED:
        raise ConflictError("GitHub integration is not enabled.")
    now = datetime.now(UTC)
    await session.execute(
        delete(GitHubAuthFlow).where(
            GitHubAuthFlow.user_id == principal.user_id, GitHubAuthFlow.expires_at < now
        )
    )
    browser_secret = secrets.token_urlsafe(32)
    flow = GitHubAuthFlow(
        id=uuid4(),
        workspace_id=principal.workspace_id,
        system_id=system_id,
        user_id=principal.user_id,
        app_id=settings.GITHUB_APP_ID,
        cookie_hash=digest(browser_secret),
        stage="install",
        created_at=now,
        expires_at=now + timedelta(seconds=settings.GITHUB_FLOW_TTL_SECONDS),
    )
    state = state_for(flow)
    session.add(flow)
    audit(
        session,
        principal,
        system_id,
        flow.id,
        "github_connection_started",
        correlation_id,
    )
    await session.commit()
    url = (
        f"https://github.com/apps/{settings.GITHUB_APP_SLUG}/installations/new?"
        + urlencode({"state": state})
    )
    return GitHubConnectResponse(
        flow_id=flow.id, authorization_url=url, expires_at=flow.expires_at
    ), browser_secret


async def callback_flow(
    session: AsyncSession,
    settings: GitHubConfig,
    state: str,
    cookies: dict[str, str],
    stage: str,
) -> tuple[GitHubAuthFlow, str]:
    """Validate cookie and one-time state before trusting callback installation IDs."""
    try:
        workspace, identifier, _nonce = state.split(".")
        workspace_id, flow_id = UUID(workspace), UUID(identifier)
    except (ValueError, AttributeError) as exc:
        raise AuthorizationError("Invalid GitHub connection state.") from exc
    browser_secret = cookies.get(cookie_name(flow_id), "")
    flow = await session.scalar(
        select(GitHubAuthFlow)
        .where(
            GitHubAuthFlow.id == flow_id, GitHubAuthFlow.workspace_id == workspace_id
        )
        .with_for_update()
    )
    if (
        flow is None
        or flow.stage != stage
        or flow.expires_at <= datetime.now(UTC)
        or flow.app_id != settings.GITHUB_APP_ID
        or not browser_secret
        or not hmac.compare_digest(flow.state_hash, digest(state))
        or not hmac.compare_digest(flow.cookie_hash, digest(browser_secret))
    ):
        raise AuthorizationError(
            "GitHub connection state is invalid, expired or already used."
        )
    return flow, browser_secret


async def setup(
    session: AsyncSession,
    settings: GitHubConfig,
    state: str,
    installation_id: int,
    cookies: dict[str, str],
) -> str:
    """Save the unverified installation ID and require user authorization with PKCE."""
    flow, browser_secret = await callback_flow(
        session, settings, state, cookies, "install"
    )
    flow.installation_id, flow.stage = installation_id, "authorize"
    next_state = state_for(flow)
    verifier = pkce_verifier(browser_secret, flow.id)
    url = "https://github.com/login/oauth/authorize?" + urlencode(
        {
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": settings.GITHUB_CALLBACK_URL,
            "state": next_state,
            "code_challenge": encoded(hashlib.sha256(verifier.encode()).digest()),
            "code_challenge_method": "S256",
        }
    )
    await session.commit()
    return url


async def flow_status(
    session: AsyncSession, principal: CurrentPrincipal, system_id: UUID, flow_id: UUID
) -> GitHubFlowResponse:
    """Show only the initiating operator their browser flow's progress."""
    await access(session, principal, system_id)
    flow = await session.scalar(
        select(GitHubAuthFlow).where(
            GitHubAuthFlow.id == flow_id,
            GitHubAuthFlow.system_id == system_id,
            GitHubAuthFlow.user_id == principal.user_id,
        )
    )
    if flow is None:
        raise NotFoundError("GitHub connection flow not found.")
    return GitHubFlowResponse(
        flow_id=flow.id,
        stage="expired" if flow.expires_at <= datetime.now(UTC) else flow.stage,
        expires_at=flow.expires_at,
    )
