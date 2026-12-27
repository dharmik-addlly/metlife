"""Refresh repository context before changing code.

Reject stale snapshots and preserve evidence for the actual selected revision.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.code_change.context_discovery import discover_context
from core.v1.services.code_change.layout import ABSENT
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_context import (
    read_context_files,
    verify_context,
)
from core.v1.services.code_change.repository_search import search_repository
from core.v1.services.code_change.repository_syntax import rank_syntax_matches
from core.v1.services.code_change.service_core import _hash_json
from model.database.v1 import CodeFileChange, CodeRun, CodeRunEvent
from utils.v1.errors import ConflictError


def context_manifest(evidence: dict) -> dict:
    """Persist read scope and fingerprints without duplicating source contents."""
    return {
        "paths": [file["path"] for file in evidence["files"]],
        "file_hashes": {file["path"]: file["sha256"] for file in evidence["files"]},
        "queries": evidence["queries"],
        "evidence_sha256": _hash_json(evidence),
        "gaps": evidence["gaps"],
    }


async def prepare_context(
    repository: LocalRepository,
    base_sha: str,
    intent: str,
    allowed_paths: list[str],
    approved_context: str,
    provider: AIProvider,
    targets: list[str] | None = None,
) -> tuple[dict, dict]:
    """Discover instructions, dependencies and tests from the project's own files."""
    evidence, audit = await discover_context(
        repository, base_sha, intent, allowed_paths, approved_context, provider, targets
    )
    return evidence, context_manifest(evidence) | audit


async def refresh_context(
    session: AsyncSession,
    run: CodeRun,
    repository: LocalRepository,
) -> dict:
    """Refresh approved evidence and reject unrecorded changes before coding."""
    event = await session.scalar(
        select(CodeRunEvent)
        .where(
            CodeRunEvent.run_id == run.id,
            CodeRunEvent.event_type == "PlanProposed",
        )
        .order_by(CodeRunEvent.sequence.desc())
        .limit(1)
    )
    manifest = event.payload.get("repository_context") if event else None
    if not manifest:
        raise ConflictError(
            "This code plan has no repository context snapshot; create a new plan."
        )
    worktree = repository.worktree(run.id, run.worktree_path)
    expected = dict(manifest["file_hashes"])
    # Carry read-only dependencies discovered by the editor into checks,
    # independent review, and resumed repairs. Never replace the plan hashes.
    previous = await session.scalar(
        select(CodeRunEvent)
        .where(CodeRunEvent.run_id == run.id, CodeRunEvent.event_type == "PatchApplied")
        .order_by(CodeRunEvent.sequence.desc())
        .limit(1)
    )
    if previous:
        for path, digest in (
            previous.payload.get("repository_context", {})
            .get("file_hashes", {})
            .items()
        ):
            if path not in run.plan["files"]:
                expected.setdefault(path, digest)
    changes = (
        await session.scalars(
            select(CodeFileChange)
            .where(
                CodeFileChange.run_id == run.id,
            )
            .order_by(CodeFileChange.change_no)
        )
    ).all()
    for change in changes:
        if change.path not in run.plan["files"] or change.path not in expected:
            raise ConflictError("Recorded change is outside the approved context.")
        expected[change.path] = change.after_hash
    await verify_context(repository.repo, worktree, run.base_sha, expected)
    files = await read_context_files(
        worktree,
        run.base_sha,
        [p for p, h in expected.items() if h != ABSENT],
        working=True,
    )
    files.extend(
        dict(path=p, sha256=ABSENT, content="", absent=True)
        for p, h in expected.items()
        if h == ABSENT
    )
    if {file["path"]: file["sha256"] for file in files} != expected:
        raise ConflictError("Repository context changed while being refreshed.")
    search = await search_repository(
        worktree, run.base_sha, manifest["paths"], manifest["queries"], working=True
    )
    if search["truncated"]:
        raise ConflictError("Refreshed search exceeds its evidence budget; replan.")
    await verify_context(repository.repo, worktree, run.base_sha, expected)
    return {
        "base_sha": run.base_sha,
        "queries": manifest["queries"],
        "files": files,
        "search": rank_syntax_matches(search, files, manifest["queries"]),
        "gaps": manifest["gaps"],
    }
