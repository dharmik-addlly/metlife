"""Commit only the reviewed patch to its isolated feature branch.

Bind recorded delivery metadata to the actual source revision.
"""

from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.context_sync import context_manifest
from core.v1.services.code_change.edit_transaction import apply_prepared, prepare_edits
from core.v1.services.code_change.patch_journal import recover_journal, save_journal
from core.v1.services.code_change.repository import LocalRepository
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_edit import CodeEditProposal
from model.database.v1 import CodeFileChange, CodeRun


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
    prepared = prepare_edits(worktree, proposal.edits, run.plan["files"])
    patch_id = save_journal(repository, run, prepared)
    try:
        applied = apply_prepared(worktree, prepared, patch_id)
        changed, _ = await LocalRepository.diff(worktree, run.allowed_paths)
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
