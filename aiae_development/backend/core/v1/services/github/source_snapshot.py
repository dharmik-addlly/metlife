"""Load pinned repository source for the sandboxed Build coding loop.

Validate complete Git blob identities and refuse unsupported or sensitive inputs
before exposing repository text to generation or isolated command execution.
"""

import asyncio
import base64
import hashlib
import re

from core.v1.integrations.github.client import GitHubClient
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.validation import validate_files
from model.database.v1.github import GitHubConnection
from utils.v1.errors import ConflictError, DomainError

_EMPTY_TREE_SHA = hashlib.sha1(b"tree 0\0").hexdigest()


async def bound_source(
    client: GitHubClient, bound: GitHubConnection, *, require_current: bool = False
) -> list[ProjectFile]:
    """Use only the credential and repository already granted to this project."""
    if bound.base_sha is None:
        return []
    if require_current and bound.base_branch != "development":
        raise ConflictError("The Build must be pinned to the development branch.")
    token = await _bound_token(client, bound)
    # source_snapshot already checks the same branch before and after loading bytes.
    return await source_snapshot(
        client, bound.repository_full_name, token, bound.base_sha
    )


async def _bound_token(client: GitHubClient, bound: GitHubConnection) -> str:
    """Resolve the saved GitHub token for the snapshot repository."""
    from core.v1.services.github.pat import stored_token

    if bound.auth_type == "pat":
        return stored_token(bound, client.settings)
    installed = await client.installation(bound.installation_id)
    if installed.get("app_id") != bound.app_id:
        raise ConflictError("GitHub installation changed; reconnect.")
    return await client.installation_token(bound.installation_id, bound.repository_id)


async def require_development_head(
    client: GitHubClient, bound: GitHubConnection, expected_sha: str
) -> None:
    """Recheck the verified commit without reading its immutable blobs again."""
    if (
        bound.status != "connected"
        or bound.base_branch != "development"
        or bound.base_sha != expected_sha
        or not re.fullmatch(
            r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", bound.repository_full_name or ""
        )
    ):
        raise ConflictError("Development changed during final regression.")
    current = await client.request(
        "GET",
        "/repos/" + bound.repository_full_name + "/branches/development",
        await _bound_token(client, bound),
    )
    if (current.get("commit") or {}).get("sha") != expected_sha:
        raise ConflictError("Development changed during final regression.")


async def source_snapshot(
    client: GitHubClient, repository: str, token: str, base_sha: str | None
) -> list[ProjectFile]:
    """Read complete regular UTF-8 source; refuse unsupported or incomplete trees."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ConflictError("Invalid bound repository.")
    if base_sha is None:
        return []
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", base_sha):
        raise ConflictError("Repository source requires a full pinned commit.")
    path = "/repos/" + repository

    async def require_base() -> None:
        """Reject a moving development branch before exposing source to coding."""
        branch = await client.request("GET", path + "/branches/development", token)
        if (branch.get("commit") or {}).get("sha") != base_sha:
            raise ConflictError(
                "Development changed; reconnect and replan before coding."
            )

    await require_base()
    commit = await client.request("GET", path + "/git/commits/" + base_sha, token)
    tree_sha = (commit.get("tree") or {}).get("sha", "")
    if commit.get("sha") != base_sha or not re.fullmatch(r"[0-9a-f]{40}", tree_sha):
        raise ConflictError("Repository commit identity is invalid.")
    if tree_sha == _EMPTY_TREE_SHA:
        # GitHub can omit the canonical empty tree from the tree API.
        await require_base()
        return []
    tree = await client.request(
        "GET", path + "/git/trees/" + tree_sha, token, params={"recursive": "1"}
    )
    if tree.get("truncated") or tree.get("sha") != tree_sha:
        raise ConflictError("Repository source tree is incomplete.")
    entries = [item for item in tree.get("tree", []) if item.get("type") != "tree"]
    if sum(item.get("size", 0) for item in entries) > 1_500_000:
        raise ConflictError("Repository exceeds the bounded Build source budget.")
    paths = []
    for item in entries:
        if item.get("type") != "blob" or item.get("mode") not in {"100644", "100755"}:
            raise ConflictError(
                "Repository symlinks and submodules require explicit support."
            )
        try:
            paths.append(ProjectFile(path=item["path"], content=""))
        except (ValueError, KeyError) as error:
            raise ConflictError(
                "Repository contains an unsupported source path."
            ) from error
        if not re.fullmatch(r"[0-9a-f]{40}", item.get("sha", "")):
            raise ConflictError("Repository blob identity is invalid.")
    try:
        validate_files(paths)
    except ValueError as error:
        raise ConflictError("Repository contains conflicting source paths.") from error
    limit = asyncio.Semaphore(6)

    async def read(item: dict) -> ProjectFile:
        """Verify blob bytes before decoding and inspecting regular source text."""
        async with limit:
            blob = await client.request(
                "GET", path + "/git/blobs/" + item["sha"], token
            )
        try:
            if blob.get("encoding") != "base64" or blob.get("sha") != item["sha"]:
                raise ValueError("Invalid encoding or identity")
            raw = base64.b64decode("".join(blob["content"].split()), validate=True)
            digest = hashlib.sha1(
                b"blob " + str(len(raw)).encode() + b"\0" + raw
            ).hexdigest()
            if digest != item["sha"] or len(raw) != item["size"] or b"\0" in raw:
                raise ValueError("Invalid blob bytes")
            text = raw.decode("utf-8")
            if token in text or re.search(
                r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|"
                r"(?:ghp_|github_pat_|sk-proj-)[A-Za-z0-9_]{16,}",
                text,
            ):
                raise ValueError("Credential-like content")
            return ProjectFile(
                path=item["path"], content=text, executable=item["mode"] == "100755"
            )
        except (ValueError, KeyError, UnicodeError) as error:
            raise ConflictError(
                "Repository source is not safe bounded UTF-8 text."
            ) from error

    try:
        async with asyncio.TaskGroup() as tasks:
            pending = [tasks.create_task(read(item)) for item in entries]
    except ExceptionGroup as error:
        safe = next((e for e in error.exceptions if isinstance(e, DomainError)), None)
        if safe is not None:
            raise safe from error
        raise ConflictError(
            "Repository source could not be read completely."
        ) from error
    files = [task.result() for task in pending]
    validate_files(files)
    await require_base()
    return files
