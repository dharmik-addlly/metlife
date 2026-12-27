"""Commit only the reviewed patch to its isolated feature branch.

Bind recorded delivery metadata to the actual source revision.
"""

import asyncio
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.container_process import _disk_io
from core.v1.services.code_change.context_sync import context_manifest
from core.v1.services.code_change.edit_transaction import apply_prepared, prepare_edits
from core.v1.services.code_change.patch_journal import recover_journal, save_journal
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_utils import git
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_edit import CodeEditProposal
from model.database.v1 import CodeFileChange, CodeRun
from utils.v1.errors import ConflictError


async def commit_patch(
    service: type,
    session: AsyncSession,
    principal: CurrentPrincipal,
    run: CodeRun,
    repository: LocalRepository,
    proposal: CodeEditProposal,
    evidence: dict,
    attempt: int,
    metadata: dict,
    correlation_id: UUID,
) -> None:
    """Undo uncommitted writes and retain patches with durable commit evidence."""
    worktree = repository.worktree(run.id, run.worktree_path)
    operations = run.plan.get("operations", []) if attempt == 1 else []
    prepared = await asyncio.to_thread(
        prepare_edits, worktree, proposal.edits, run.plan["files"], operations
    )
    sizes = {f["path"]: len(f["content"].encode()) for f in evidence["files"]}
    sizes.update({e.path: len(e.after or b"") for e in prepared})
    if sum(sizes.values()) > 200_000:
        raise ConflictError("Candidate exceeds the review evidence budget.")
    try:
        patch_id = await _disk_io(save_journal, repository, run, prepared)
        applied = await _disk_io(apply_prepared, worktree, prepared, patch_id)
        created = [e.path for e in prepared if e.before is None]
        if created:
            await git("add", "--intent-to-add", "--", *created, cwd=worktree)
        changed, diff = await LocalRepository.diff(worktree, run.plan["files"])
        if not changed or len(diff) > 45000:
            raise ConflictError("Candidate is empty or exceeds review limits.")
        change_ids = []
        for item in applied:
            change_id = uuid4()
            change_ids.append(str(change_id))
            session.add(
                CodeFileChange(
                    id=change_id,
                    run_id=run.id,
                    path=item["path"],
                    change_no=attempt,
                    expected_hash=item["before_sha256"],
                    before_hash=item["before_sha256"],
                    after_hash=item["after_sha256"],
                    status="applied",
                )
            )
        service._set_state(run, "edits_ready")
        service._event(
            session,
            run,
            "PatchApplied",
            {
                "patch_id": patch_id,
                "operations": operations,
                "file_change_ids": change_ids,
                "changed_paths": changed,
                "rationale": proposal.rationale,
                "repository_context": context_manifest(evidence),
                **metadata,
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
    except BaseException:
        await session.rollback()
        await session.refresh(run, with_for_update=True)
        await recover_journal(session, run, repository)
        raise
    await recover_journal(session, run, repository)
    await session.refresh(run)
