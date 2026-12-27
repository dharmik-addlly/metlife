"""Search repository text using installed Git tooling.

Bound results and retain file paths without adding a separate search dependency.
"""

import asyncio
import re
from contextlib import suppress
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path

from core.v1.services.agents.runtime.concurrency import run_independent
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


@dataclass(slots=True)
class InventoryIndex:
    """Hold one immutable commit snapshot of paths and sizes without access grants."""

    snapshot: tuple[str, tuple[tuple[str, int], ...]] | None = None


@lru_cache(maxsize=8)
def inventory_index(root: Path) -> InventoryIndex:
    """Share bounded metadata per resolved repository in this worker."""
    return InventoryIndex()


async def _incremental(
    root: Path, previous: str, sha: str, rows: tuple[tuple[str, int], ...]
) -> list[dict] | None:
    """Apply a small Git tree delta or rebuild if history was pruned or replaced."""
    if previous == sha:
        return [{"path": p, "bytes": n} for p, n in rows]
    changed = await git_bytes(
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        previous,
        sha,
        cwd=root,
        output_limit=64000,
    )
    paths = [p.decode() for p in changed.split(b"\0") if p]
    if len(paths) > 128:
        return None
    updated = dict(rows)
    selected = []
    for path in paths:
        updated.pop(path, None)
        with suppress(BadRequestError):
            if context_path(path) == path:
                selected.append(path)
    if selected:
        for row in await repository_inventory(root, sha, paths=selected):
            updated[row["path"]] = row["bytes"]
    return [{"path": p, "bytes": n} for p, n in sorted(updated.items())]


async def repository_inventory(
    repo: Path, base_sha: str, *, paths: list[str] | None = None
) -> list[dict[str, str | int]]:
    """List regular committed files, excluding symlinks and submodules."""
    sha = checked_commit(base_sha)
    if paths is None:
        root = repo.resolve()
        cache = inventory_index(root)
        previous = cache.snapshot
        result = None
        if previous:
            with suppress(ConflictError, UnicodeDecodeError):
                result = await _incremental(root, previous[0], sha, previous[1])
        if result is None:
            raw = await git_bytes(
                "ls-tree", "-l", "-z", "-r", sha, cwd=repo, output_limit=16_000_000
            )
            result = await asyncio.to_thread(_regular_files, raw)
        if len(result) <= 50000:
            cache.snapshot = (sha, tuple((r["path"], r["bytes"]) for r in result))
        return result
    if paths == []:
        return []
    # Exact late reads need only the named tree entries, even in a monorepo.
    args = [sha, "--", *(context_path(path) for path in paths)]
    output = await git_bytes(
        "ls-tree",
        "-l",
        "-z",
        *args,
        cwd=repo,
        output_limit=16_000_000,
    )
    return await asyncio.to_thread(_regular_files, output)


def _regular_files(output: bytes) -> list[dict]:
    """Keep the full allowlist local and rank a smaller projection for the model."""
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
    return inventory


def inventory_view(inventory: list[dict], intent: str, pinned: list[str]) -> list[dict]:
    """Rank relevant filenames without turning a partial index into a read grant."""
    if len(inventory) <= 128:
        return inventory
    words = set(re.findall(r"[a-z0-9]{3,}", intent.lower()))
    parents = {Path(path).parent for path in pinned}
    selected = set(pinned)

    def relevance(row: dict) -> tuple:
        """Prefer named targets, applicable instructions and likely dependencies."""
        path = Path(row["path"])
        instructions = path.name == "AGENTS.md" and (
            not path.parent.parts
            or any(parent.is_relative_to(path.parent) for parent in parents)
        )
        hits = len(words.intersection(re.findall(r"[a-z0-9]{3,}", str(path).lower())))
        return (
            str(path) not in selected,
            not instructions,
            -hits,
            path.parent not in parents,
            len(path.parts),
            str(path),
        )

    ranked = sorted(inventory, key=relevance)
    visible = []
    cost = 0
    for row in ranked:
        cost += len(str(row).encode())
        if cost > 40_000 and row["path"] not in selected:
            break
        visible.append(row)
    return visible


def _batches(paths: list[str]) -> list[list[str]]:
    """Keep each literal Git invocation below the host argument limit."""
    batches = [[]]
    size = 0
    for path in paths:
        width = len(path.encode()) + 1
        if size + width > 48000:
            batches.append([])
            size = 0
        batches[-1].append(path)
        size += width
    return batches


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
    if not paths or not queries:
        return {"matches": [], "truncated": False}
    paths = list(dict.fromkeys(context_path(path) for path in paths))
    args = ["grep", "--no-textconv", "--no-color", "-I", "-n", "-z", "-F", "-m", "5"]
    for query in queries:
        args.extend(("-e", query))
    if not working:
        args.append(base_sha)
    batches = _batches(paths)
    matches = []
    # Check the first batch before scheduling extra work for broad queries.
    cursor = 0
    while cursor < len(batches) and len(matches) <= 60:
        group = batches[cursor : cursor + (3 if cursor else 1)]
        cursor += len(group)
        outputs = await run_independent(
            (
                partial(git_bytes, *args, "--", *batch, cwd=repo, success_codes=(0, 1))
                for batch in group
            ),
            limit=3,
        )
        for batch, output in zip(group, outputs, strict=True):
            matches.extend(_matches(output, set(batch), base_sha, working))
            if len(matches) > 60:
                break
    # Search caps never establish complete dependency discovery.
    return {
        "matches": matches[:60],
        "truncated": len(matches) > 60,
        "per_file_limit": 5,
        "base_sha": base_sha,
        "source": "worktree" if working else "commit",
    }


def _matches(
    output: bytes, paths: set[str], base_sha: str, working: bool
) -> list[dict]:
    """Parse NUL-delimited literal hits and enforce the exact requested file set."""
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
    return matches
