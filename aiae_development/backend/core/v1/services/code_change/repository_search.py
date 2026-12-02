"""Search repository text using installed Git tooling.

Bound results and retain file paths without adding a separate search dependency.
"""

import re
from pathlib import Path

from core.v1.services.code_change.repository_utils import (
    checked_relative_path,
    git_bytes,
)
from model.api.v1.code_context import RepositorySelection
from utils.v1.errors import BadRequestError, ConflictError


def checked_commit(value: str) -> str:
    """Accept only full object IDs, never revisions supplied as Git options."""
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", value):
        raise BadRequestError("Repository context requires a full pinned commit ID.")
    return value


def context_path(value: str) -> str:
    """Reject sensitive file names in addition to repository traversal paths."""
    value = checked_relative_path(value)
    parts = Path(value.lower()).parts
    if any(
        part.startswith(".env")
        or part in {".ssh", ".aws", ".azure", ".npmrc", ".pypirc", ".netrc"}
        or part.endswith((".pem", ".key", ".p12", ".pfx"))
        for part in parts
    ):
        raise BadRequestError("Sensitive files cannot be repository context.")
    return value


async def repository_inventory(repo: Path, base_sha: str) -> list[dict[str, str | int]]:
    """List regular committed files, excluding symlinks and submodules."""
    output = await git_bytes(
        "ls-tree", "-r", "-l", "-z", checked_commit(base_sha), cwd=repo
    )
    inventory = []
    for record in output.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode, kind, _oid, size = metadata.split()
        if kind != b"blob" or mode not in {b"100644", b"100755"} or int(size) > 100_000:
            continue
        try:
            path = context_path(raw_path.decode("utf-8"))
        except BadRequestError, UnicodeDecodeError:
            continue
        inventory.append({"path": path, "bytes": int(size)})
    if sum(len(str(item)) for item in inventory) > 200_000:
        raise ConflictError(
            "Repository inventory exceeds the context budget; narrow the scope."
        )
    return inventory


async def search_repository(
    repo: Path,
    base_sha: str,
    paths: list[str],
    queries: list[str],
    *,
    working: bool = False,
) -> dict:
    """Return literal matches with file and line provenance; no match is normal."""
    checked_commit(base_sha)
    queries = RepositorySelection(queries=queries).queries
    paths = list(dict.fromkeys(context_path(path) for path in paths))
    if not paths or not queries:
        return {"matches": [], "truncated": False}
    args = ["grep", "--no-textconv", "--no-color", "-I", "-n", "-z", "-F", "-m", "5"]
    for query in queries:
        args.extend(("-e", query))
    if not working:
        args.append(base_sha)
    output = await git_bytes(*args, "--", *paths, cwd=repo, success_codes=(0, 1))
    matches = []
    for record in output.split(b"\n"):
        if not record:
            continue
        raw_path, raw_line, raw_text = record.split(b"\0", 2)
        path = raw_path.decode("utf-8")
        if not working:
            path = path.removeprefix(base_sha + ":")
        if path not in paths or not raw_line.isdigit():
            raise ConflictError("Git search returned unexpected repository evidence.")
        matches.append(
            {
                "path": path,
                "line": int(raw_line),
                "text": raw_text.decode("utf-8", errors="replace")[:1000],
                "text_truncated": len(raw_text.decode("utf-8", errors="replace"))
                > 1000,
            }
        )
    # Search caps never establish complete dependency discovery.
    return {
        "matches": matches[:60],
        "truncated": len(matches) > 60,
        "per_file_limit": 5,
        "base_sha": base_sha,
        "source": "worktree" if working else "commit",
    }
