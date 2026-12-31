"""Read branch heads and verified comparisons from one authorized project repository.

Fetches immutable commit snapshots and bounded source blobs without mutating
repository state.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import quote
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.github.client import GitHubClient, GitHubUnavailableError
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.github.access import access, connection
from core.v1.services.github.source_snapshot import (
    _bound_token,
    commit_entries,
    read_blobs,
    sensitive_text,
    source_path,
)
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import (
    GitHubBranch,
    GitHubBranches,
    GitHubBranchSource,
    GitHubCommitHistory,
    GitHubComparison,
    GitHubComparisonCommit,
    GitHubComparisonFile,
    GitHubSourceFile,
)
from utils.v1.errors import AuthorizationError, ConflictError

SHA_PATTERN = r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$"
_UNAVAILABLE = "This change cannot be displayed as safe, bounded UTF-8 source."


def _sha(value: object) -> str:
    """Reject abbreviated, malformed or untrusted provider commit identifiers."""
    if not isinstance(value, str) or not re.fullmatch(SHA_PATTERN, value):
        raise GitHubUnavailableError()
    return value


def _objects(value: object) -> list[dict]:
    """Require a complete list of API objects before reading their metadata."""
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise GitHubUnavailableError()
    return value


def _commit(item: dict, token: str) -> GitHubComparisonCommit:
    """Keep private email and credentials out of commit history."""
    commit = item.get("commit")
    if not isinstance(commit, dict):
        raise GitHubUnavailableError()
    author = commit.get("author") or commit.get("committer")
    if not isinstance(author, dict):
        raise GitHubUnavailableError()
    message = commit.get("message")
    name = author.get("name") or "Unknown author"
    if not isinstance(message, str) or not isinstance(name, str):
        raise GitHubUnavailableError()
    try:
        return GitHubComparisonCommit(
            sha=_sha(item.get("sha")),
            message="[Redacted]" if sensitive_text(message, token) else message[:4096],
            author="[Redacted]" if sensitive_text(name, token) else name[:255],
            date=author.get("date"),
        )
    except ValidationError as error:
        raise GitHubUnavailableError() from error


def _change(item: dict, token: str) -> GitHubComparisonFile:
    """Keep only recognized change metadata and safe repository-relative names."""
    try:
        change = GitHubComparisonFile(
            path=item.get("filename"),
            previous_path=item.get("previous_filename"),
            status=item.get("status"),
            additions=item.get("additions"),
            deletions=item.get("deletions"),
        )
    except ValidationError as error:
        raise GitHubUnavailableError() from error
    if change.status not in {
        "added",
        "removed",
        "modified",
        "renamed",
        "copied",
        "changed",
    }:
        raise GitHubUnavailableError()
    if change.status == "renamed" and not change.previous_path:
        raise GitHubUnavailableError()
    for path in (change.path, change.previous_path):
        if path is not None and (
            len(path) > 1024
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or any(ord(char) < 32 for char in path)
            or sensitive_text(path, token)
        ):
            raise GitHubUnavailableError()
    return change


@dataclass(frozen=True)
class ReviewRepository:
    """Request-local access to one live, verified project repository."""

    client: GitHubClient
    name: str
    token: str = field(repr=False)
    default_branch: str | None
    development_branch: str | None

    @property
    def path(self) -> str:
        """Construct the API path from the bound repository only."""
        return "/repos/" + self.name

    async def branches(self) -> GitHubBranches:
        """Page through live branch heads without following external pagination URLs."""
        branches = {}
        for page in range(
            1, min(self.client.settings.GITHUB_MAX_REPOSITORY_PAGES, 10) + 1
        ):
            batch = await self.client.request(
                "GET",
                self.path + "/branches",
                self.token,
                expected_type=list,
                params={"page": page, "per_page": 100},
            )
            for item in _objects(batch):
                name = item.get("name")
                commit = item.get("commit")
                if (
                    not isinstance(name, str)
                    or len(name) > 255
                    or name in branches
                    or any(part in {"", ".", ".."} for part in name.split("/"))
                    or any(ord(char) < 32 for char in name)
                    or sensitive_text(name, self.token)
                    or not isinstance(commit, dict)
                ):
                    raise GitHubUnavailableError()
                branches[name] = GitHubBranch(
                    name=name,
                    sha=_sha(commit.get("sha")),
                    html_url=f"https://github.com/{self.name}/tree/"
                    + quote(name, safe="/"),
                )
            if len(batch) < 100:
                return GitHubBranches(
                    branches=list(branches.values()),
                    default_branch=self.default_branch
                    if self.default_branch in branches
                    else None,
                    development_branch=self.development_branch
                    if self.development_branch in branches
                    else None,
                )
        raise ConflictError("The repository exceeds the branch listing limit.")

    async def _heads(self, *commits: str) -> dict[str, str]:
        """Accept only current branch heads even for a full SHA."""
        heads = {branch.sha: branch.name for branch in (await self.branches()).branches}
        if not set(commits) <= heads.keys():
            raise ConflictError("The selected branch changed. Refresh the branch list.")
        return heads

    async def source(self, sha: str) -> GitHubBranchSource:
        """Browse safe text files at a pinned branch head."""
        await self._heads(sha)
        entries = await commit_entries(self.client, self.path, self.token, sha)
        selected = []
        size = 0
        for entry in entries.values():
            if sensitive_text(entry["path"], self.token):
                continue
            try:
                source_path(entry)
            except ConflictError:
                continue
            if len(selected) >= 1000 or size + entry["size"] > 1_500_000:
                continue
            selected.append(entry)
            size += entry["size"]
        sources = await read_blobs(
            self.client, self.path, self.token, selected, allow_unavailable=True
        )
        files = [
            GitHubSourceFile(path=file.path, content=file.content)
            for file in sources
            if file is not None
        ]
        return GitHubBranchSource(
            sha=sha, files=files, skipped_count=len(entries) - len(files)
        )

    async def history(self, sha: str) -> GitHubCommitHistory:
        """Load up to 20 recent commits independently of branch source availability."""
        await self._heads(sha)
        batch = await self.client.request(
            "GET",
            self.path + "/commits",
            self.token,
            expected_type=list,
            params={"sha": sha, "per_page": 20},
        )
        commits = [_commit(item, self.token) for item in _objects(batch)]
        if not commits or commits[0].sha != sha or len(commits) > 20:
            raise GitHubUnavailableError()
        return GitHubCommitHistory(commits=commits)

    async def compare(self, base: str, head: str) -> GitHubComparison:
        """Use GitHub's three-dot merge base and never accept arbitrary history refs."""
        await self._heads(base, head)
        refs = f"{base}...{head}"
        url = f"https://github.com/{self.name}/compare/{refs}"
        if base == head:
            return GitHubComparison(
                ahead_by=0,
                behind_by=0,
                commits=[],
                files=[],
                merge_base_sha=base,
                html_url=url,
            )
        data = await self.client.request(
            "GET",
            self.path + "/compare/" + refs,
            self.token,
            params={"per_page": 100},
        )
        merge = data.get("merge_base_commit")
        origin = data.get("base_commit")
        if (
            not isinstance(origin, dict)
            or origin.get("sha") != base
            or not isinstance(merge, dict)
        ):
            raise GitHubUnavailableError()
        merge_sha = _sha(merge.get("sha"))
        items = _objects(data.get("files"))
        commits = _objects(data.get("commits"))
        if (
            data.get("truncated")
            or len(items) >= 300
            or len(commits) > 100
            or data.get("total_commits") != len(commits)
            or data.get("ahead_by") != len(commits)
            or (commits and commits[-1].get("sha") != head)
        ):
            raise ConflictError(
                "This comparison is incomplete or exceeds the review limit."
            )
        files = [_change(item, self.token) for item in items]
        if len({file.path for file in files}) != len(files):
            raise GitHubUnavailableError()
        try:
            result = GitHubComparison(
                ahead_by=data.get("ahead_by"),
                behind_by=data.get("behind_by"),
                commits=[_commit(item, self.token) for item in commits],
                files=files,
                merge_base_sha=merge_sha,
                html_url=url,
            )
        except ValidationError as error:
            raise GitHubUnavailableError() from error
        if files:
            await self._read_changes(result, head, items)
        return result

    async def _read_changes(
        self, comparison: GitHubComparison, head: str, items: list[dict]
    ) -> None:
        """Read only changed blobs from the verified merge-base and head trees."""
        before, after = await gather_ordered(
            commit_entries(self.client, self.path, self.token, sha)
            for sha in (comparison.merge_base_sha, head)
        )
        entries = {}
        pairs = []
        size = 0
        for change, item in zip(comparison.files, items, strict=True):
            old = before.get(change.previous_path or change.path)
            new = after.get(change.path)
            if (
                (old is None) != (change.status == "added")
                or (new is None) != (change.status == "removed")
                or (new is not None and new["sha"] != item.get("sha"))
            ):
                raise ConflictError(
                    "The comparison does not match the selected commits."
                )
            pair = [entry for entry in (old, new) if entry is not None]
            try:
                for entry in pair:
                    source_path(entry)
            except ConflictError:
                change.unavailable_reason = _UNAVAILABLE
                continue
            unique = {
                entry["sha"]: entry for entry in pair if entry["sha"] not in entries
            }
            extra = sum(entry["size"] for entry in unique.values())
            if size + extra > 1_500_000:
                change.unavailable_reason = (
                    "This change exceeds the comparison text budget."
                )
                continue
            size += extra
            entries.update(unique)
            pairs.append((change, old, new))
        sources = await read_blobs(
            self.client,
            self.path,
            self.token,
            list(entries.values()),
            allow_unavailable=True,
        )
        by_sha = dict(zip(entries, sources, strict=True))
        for change, old, new in pairs:
            left = by_sha[old["sha"]] if old else None
            right = by_sha[new["sha"]] if new else None
            if (old and left is None) or (new and right is None):
                change.unavailable_reason = _UNAVAILABLE
                continue
            change.before = left.content if left else None
            change.after = right.content if right else None


async def review_repository(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    client: GitHubClient,
) -> ReviewRepository:
    """Recheck project operator access, stored grant and live repository identity."""
    await access(session, principal, system_id)
    bound = await connection(session, system_id)
    name = bound.repository_full_name
    if (
        bound.workspace_id != principal.workspace_id
        or bound.status != "connected"
        or not isinstance(name, str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name)
        or any(part in {".", ".."} for part in name.split("/"))
        or type(bound.repository_id) is not int
        or bound.repository_id <= 0
        or bound.repository_id not in bound.authorized_repository_ids
    ):
        raise ConflictError("Connect an authorized project repository for Code Review.")
    if bound.auth_type == "app":
        if (
            not client.settings.GITHUB_ENABLED
            or bound.app_id != client.settings.GITHUB_APP_ID
        ):
            raise ConflictError("Reconnect the project to the configured GitHub App.")
    elif bound.auth_type != "pat" or not client.settings.GITHUB_PAT_ENABLED:
        raise ConflictError("Reconnect the project to an enabled GitHub integration.")
    token = await _bound_token(client, bound)
    repository = await client.request("GET", "/repos/" + name, token)
    if (
        repository.get("id") != bound.repository_id
        or str(repository.get("full_name")).casefold() != name.casefold()
        or repository.get("disabled")
        or repository.get("archived")
    ):
        raise AuthorizationError("The connected repository is no longer available.")
    if bound.auth_type == "pat":
        permissions = repository.get("permissions")
        if not isinstance(permissions, dict) or permissions.get("push") is not True:
            raise AuthorizationError(
                "The GitHub account no longer has repository access."
            )
    return ReviewRepository(
        client, name, token, repository.get("default_branch"), bound.base_branch
    )
