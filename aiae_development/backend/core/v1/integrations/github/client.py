"""Bounded GitHub.com requests with safe errors and no credential persistence.

The App signs assertions locally and mints installation tokens when needed. HTTP
redirects and caller-provided origins are never followed with credentials attached.
"""

from collections.abc import AsyncIterator
from typing import Annotated, Any

import httpx
from fastapi import Depends

from config.v1.github_config import GitHubConfig, get_github_config
from core.v1.integrations.github.auth import app_jwt
from utils.v1.errors import (
    AuthorizationError,
    ConflictError,
    DomainError,
    NotFoundError,
)


class GitHubUnavailableError(DomainError):
    """Report upstream failures without returning provider bodies or credentials."""

    status_code = 503

    def __init__(
        self, *, reason: str = "unavailable", http_status: int | None = None
    ) -> None:
        """Expose a fixed, credential-free integration error."""
        self.retryable_delivery = reason in {
            "timeout",
            "connection",
        } or http_status in {500, 502, 503, 504}
        messages = {
            "timeout": "The GitHub request timed out. Retry the operation.",
            "connection": "Could not connect to GitHub. Check connectivity and retry.",
            "rate_limit": "GitHub's request limit was reached. Wait before retrying.",
        }
        message = messages.get(reason)
        if message is None:
            message = (
                f"GitHub rejected the request (HTTP {http_status}). "
                "Retry or check repository settings."
                if http_status is not None and 400 <= http_status < 500
                else "GitHub is temporarily unavailable. Retry the operation."
            )
        super().__init__(message)


class GitHubClient:
    """Use one request-scoped HTTP client for App and user authorization."""

    def __init__(self, settings: GitHubConfig, http: httpx.AsyncClient) -> None:
        """Receive validated server settings and an injectable HTTP transport."""
        self.settings, self.http = settings, http

    async def request(self, method: str, path: str, token: str, **kwargs: Any) -> Any:
        """Call a fixed origin and enforce the declared JSON response type."""
        if not path.startswith("/") or path.startswith("//") or "://" in path:
            raise ValueError("GitHub API path must be relative.")
        return await self._json(
            method,
            "https://api.github.com" + path,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": self.settings.GITHUB_API_VERSION,
            },
            **kwargs,
        )

    async def _json(
        self, method: str, url: str, *, expected_type: type = dict, **kwargs: Any
    ) -> Any:
        """Translate errors without logging response text, URLs or token values."""
        try:
            response = await self.http.request(
                method, url, follow_redirects=False, **kwargs
            )
            if response.status_code in {401, 403}:
                if (
                    response.status_code == 403
                    and response.headers.get("x-ratelimit-remaining") == "0"
                ):
                    raise GitHubUnavailableError(reason="rate_limit")
                raise AuthorizationError("GitHub has not authorized this access.")
            if response.status_code == 404:
                raise NotFoundError("GitHub resource is not accessible.")
            if response.status_code == 429:
                raise GitHubUnavailableError(reason="rate_limit")
            if response.status_code >= 400 or response.is_redirect:
                raise GitHubUnavailableError(http_status=response.status_code)
            value = response.json()
            if not isinstance(value, expected_type) or (
                isinstance(value, list)
                and any(not isinstance(item, dict) for item in value)
            ):
                raise GitHubUnavailableError()
            return value
        except httpx.TimeoutException as exc:
            raise GitHubUnavailableError(reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise GitHubUnavailableError(reason="connection") from exc
        except ValueError as exc:
            raise GitHubUnavailableError() from exc

    async def user_token(self, code: str, verifier: str) -> str:
        """Exchange a one-time user code with PKCE; retain no token afterward."""
        value = await self._json(
            "POST",
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": self.settings.GITHUB_CLIENT_ID,
                "client_secret": self.settings.GITHUB_CLIENT_SECRET.get_secret_value(),
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self.settings.GITHUB_CALLBACK_URL,
            },
        )
        if (
            value.get("error")
            or not isinstance(value.get("access_token"), str)
            or not value["access_token"]
        ):
            raise AuthorizationError(
                "GitHub authorization failed. Start a new connection."
            )
        return value["access_token"]

    async def installation(self, installation_id: int) -> dict:
        """Verify an installation belongs to this App and remains active."""
        value = await self.request(
            "GET", f"/app/installations/{installation_id}", app_jwt(self.settings)
        )
        if (
            value.get("id") != installation_id
            or value.get("app_id") != self.settings.GITHUB_APP_ID
            or value.get("suspended_at")
        ):
            raise AuthorizationError(
                "This GitHub installation is unavailable for AIAE."
            )
        return value

    async def installation_token(
        self,
        installation_id: int,
        repository_id: int | None = None,
        *,
        write: bool = False,
    ) -> str:
        """Mint discovery access or explicit single-repository delivery access."""
        body = {"permissions": {"metadata": "read", "contents": "read"}}
        if write:
            if repository_id is None:
                raise ValueError("Write tokens require one bound repository.")
            body["permissions"].update(contents="write", pull_requests="write")
        if repository_id is not None:
            body["repository_ids"] = [repository_id]
        result = await self.request(
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            app_jwt(self.settings),
            json=body,
        )
        if not isinstance(result.get("token"), str) or not result["token"]:
            raise GitHubUnavailableError()
        return result["token"]

    async def collection(self, path: str, key: str, token: str) -> list[dict]:
        """Page on the fixed API origin instead of following untrusted Link URLs."""
        items = []
        for page in range(1, self.settings.GITHUB_MAX_REPOSITORY_PAGES + 1):
            value = await self.request(
                "GET", path, token, params={"per_page": 100, "page": page}
            )
            batch = value.get(key)
            if not isinstance(batch, list) or any(
                not isinstance(item, dict) for item in batch
            ):
                raise GitHubUnavailableError()
            items.extend(batch)
            if len(batch) < 100:
                return items
        raise ConflictError("GitHub listing exceeds the configured pagination limit.")


async def get_github_client(
    settings: Annotated[GitHubConfig, Depends(get_github_config)],
) -> AsyncIterator[GitHubClient]:
    """Close the per-request transport and keep credentials out of API contracts."""
    if not (settings.GITHUB_ENABLED or settings.GITHUB_PAT_ENABLED):
        raise ConflictError("GitHub integration is not enabled.")
    async with httpx.AsyncClient(timeout=settings.GITHUB_HTTP_TIMEOUT_SECONDS) as http:
        yield GitHubClient(settings, http)
