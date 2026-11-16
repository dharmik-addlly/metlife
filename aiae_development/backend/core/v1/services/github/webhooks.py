"""Verify signed webhooks and atomically record deduplicated, sanitized receipts.

Access changes invalidate cached connection metadata. Events cannot grant new
repositories or trigger merges, and arrival order cannot reactivate a connection.
"""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import FoundationConfig
from config.v1.github_config import GitHubConfig
from model.database.v1 import Workspace
from model.database.v1.github import (
    GitHubAuthFlow,
    GitHubConnection,
    GitHubWebhookDelivery,
)
from utils.v1.errors import AuthorizationError, BadRequestError, ConflictError


def positive_id(value: object) -> int | None:
    """Keep provider identifiers typed, positive and representable by PostgreSQL."""
    return value if type(value) is int and 0 < value < 2**63 else None


async def receive(
    session: AsyncSession,
    settings: GitHubConfig,
    foundation: FoundationConfig,
    raw: bytes,
    signature: str,
    delivery_id: UUID,
    event_type: str,
) -> dict:
    """Accept only signed bytes and commit the receipt with its invalidation."""
    if not settings.GITHUB_ENABLED:
        raise ConflictError("GitHub integration is not enabled.")
    expected = (
        "sha256="
        + hmac.new(
            settings.GITHUB_WEBHOOK_SECRET.get_secret_value().encode(),
            raw,
            hashlib.sha256,
        ).hexdigest()
    )
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise AuthorizationError("Invalid GitHub webhook signature.")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise BadRequestError("Invalid GitHub webhook payload.") from exc
    if not isinstance(payload, dict):
        raise BadRequestError("GitHub webhook payload must be an object.")
    installation = payload.get("installation") or {}
    repository = payload.get("repository") or {}
    if not isinstance(installation, dict) or not isinstance(repository, dict):
        raise BadRequestError("Invalid GitHub webhook resource metadata.")
    installation_id, repository_id = (
        positive_id(installation.get("id")),
        positive_id(repository.get("id")),
    )
    action = payload.get("action")
    summary = {"action": action[:60] if isinstance(action, str) else None}
    # Keep only bounded machine status, never titles, comments, actors or raw bodies.
    for key in ("check_run", "check_suite", "pull_request"):
        value = payload.get(key)
        if isinstance(value, dict):
            summary[key] = {
                name: value[name][:80]
                for name in ("head_sha", "status", "conclusion")
                if isinstance(value.get(name), str)
            }
    payload_hash = hashlib.sha256(raw).hexdigest()
    statement = (
        insert(GitHubWebhookDelivery)
        .values(
            id=uuid4(),
            delivery_id=delivery_id,
            app_id=settings.GITHUB_APP_ID,
            event_type=event_type,
            payload_sha256=payload_hash,
            installation_id=installation_id,
            repository_id=repository_id,
            summary=summary,
            received_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(constraint="uq_github_webhook_delivery")
        .returning(GitHubWebhookDelivery.id)
    )
    receipt = await session.scalar(statement)
    if receipt is None:
        existing = await session.scalar(
            select(GitHubWebhookDelivery).where(
                GitHubWebhookDelivery.app_id == settings.GITHUB_APP_ID,
                GitHubWebhookDelivery.delivery_id == delivery_id,
            )
        )
        if existing.payload_sha256 != payload_hash or existing.event_type != event_type:
            raise ConflictError(
                "GitHub delivery ID has already been used for another payload."
            )
        return {"accepted": True, "duplicate": True}
    sender = payload.get("sender")
    revoked_user = (
        positive_id(sender.get("id"))
        if isinstance(sender, dict)
        and event_type == "github_app_authorization"
        and action == "revoked"
        else None
    )
    if (
        revoked_user
        or installation_id
        and event_type
        in {
            "installation",
            "installation_repositories",
            "repository",
            "github_app_authorization",
        }
    ):
        workspace = await session.scalar(
            select(Workspace).where(
                Workspace.workspace_key == foundation.AIAE_WORKSPACE_KEY,
                Workspace.environment == foundation.AIAE_WORKSPACE_ENVIRONMENT,
            )
        )
        if workspace is not None:
            # Invalidate pending confirmations before locking connection rows, matching
            # completion's flow -> connection lock order and preventing revoked replays.
            if revoked_user:
                await session.execute(
                    delete(GitHubAuthFlow).where(
                        GitHubAuthFlow.workspace_id == workspace.id,
                        GitHubAuthFlow.app_id == settings.GITHUB_APP_ID,
                        GitHubAuthFlow.verified_metadata["github_user_id"].as_integer()
                        == revoked_user,
                    )
                )
            elif event_type == "installation" and action in {"deleted", "suspend"}:
                await session.execute(
                    delete(GitHubAuthFlow).where(
                        GitHubAuthFlow.workspace_id == workspace.id,
                        GitHubAuthFlow.app_id == settings.GITHUB_APP_ID,
                        GitHubAuthFlow.installation_id == installation_id,
                    )
                )
            conditions = [
                GitHubConnection.workspace_id == workspace.id,
                GitHubConnection.app_id == settings.GITHUB_APP_ID,
                GitHubConnection.status != "disconnected",
            ]
            conditions.append(
                GitHubConnection.github_user_id == revoked_user
                if revoked_user
                else GitHubConnection.installation_id == installation_id
            )
            changes = dict(
                status="verification_required",
                updated_at=datetime.now(UTC),
                access_revision=GitHubConnection.access_revision + 1,
            )
            if revoked_user:
                changes.update(
                    status="disconnected",
                    authorized_repository_ids=[],
                    repository_id=None,
                    repository_full_name=None,
                    base_branch=None,
                    base_sha=None,
                )
            await session.execute(
                update(GitHubConnection).where(*conditions).values(**changes)
            )
    await session.commit()
    return {"accepted": True, "duplicate": False}
