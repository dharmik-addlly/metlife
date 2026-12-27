"""Governed local planning, editing, checking, and review for AIAE code runs.

This component sends the accepted plan and repository evidence to the coding agent and
applies validated file changes. All writes remain inside the authorized task workspace.
"""

from uuid import UUID

from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest
from core.v1.services.code_change.context_sync import context_manifest, refresh_context
from core.v1.services.code_change.edit_authority import require_edit_authority
from core.v1.services.code_change.edit_evidence import repair_evidence
from core.v1.services.code_change.editor_loop import propose
from core.v1.services.code_change.observations import observe
from core.v1.services.code_change.patch_commit import commit_patch
from core.v1.services.code_change.patch_journal import journal_path, recover_journal
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_context import verify_context
from core.v1.services.code_change.service_core import _response
from core.v1.services.code_change.verification import approved_profiles
from core.v1.services.code_change.working_memory import repair_memory
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeEditProposal,
    CodeRunResponse,
)
from model.database.v1 import CodeRunEvent
from utils.v1.errors import (
    BadRequestError,
    ConflictError,
)


async def reserve_editor(session: AsyncSession, run_id: UUID) -> None:
    """Reject duplicate inference across workers without blocking run controls."""
    key = int.from_bytes(run_id.bytes[-8:], "big", signed=True)
    acquired = await session.scalar(
        select(func.pg_try_advisory_xact_lock(cast(key, BigInteger)))
    )
    if not acquired:
        raise ConflictError("Another worker is editing this code run.")


class _CodeChangeEdit:
    """Define the data and behavior for code change edit."""

    @classmethod
    async def edit(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        provider: AIProvider,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Apply the approved edit for code change edit."""
        run = await cls._load(session, principal, system_id, run_id)
        if run.state not in {"workspace_ready", "repair_ready"}:
            raise ConflictError("Run is not ready for a code edit.")
        await cls._require_operator(session, principal, run)
        await reserve_editor(session, run_id)
        attempts = (
            await session.scalars(
                select(CodeRunEvent).where(
                    CodeRunEvent.run_id == run.id,
                    CodeRunEvent.event_type == "PatchApplied",
                )
            )
        ).all()
        if len(attempts) >= CodeChangeConfig().AIAE_CODE_MAX_PATCH_ATTEMPTS:
            raise ConflictError("Automatic edit and repair budget is exhausted.")
        repo = await cls._repository(system_id, run.repo_path)

        # A concurrent pause, cancellation or completed edit invalidates this turn.
        # Hold a row lock only for journal recovery and the final write.
        def revision() -> tuple:
            """Bind each decision to one approved worktree revision."""
            return (
                run.state,
                run.state_version,
                run.event_sequence,
                run.plan_hash,
                run.base_sha,
                run.worktree_path,
            )

        initial = revision()

        async def current(*, lock: bool = False) -> None:
            """Reload run state even when the session has a cached entity."""
            nonlocal run
            run = await cls._load(session, principal, system_id, run_id, lock=lock)
            if revision() != initial:
                raise ConflictError(
                    "Code run changed during editing. Discarding stale proposal."
                )

        recovering = journal_path(repo, run).exists()
        await current(lock=recovering)
        if recovering:
            await recover_journal(session, run, repo)
        await require_edit_authority(cls, session, principal, run)
        worktree = repo.worktree(run.id, run.worktree_path)
        await LocalRepository.diff(worktree, run.allowed_paths)
        repository_context = await refresh_context(session, run, repo)
        files = [
            file
            for file in repository_context["files"]
            if file["path"] in run.plan["files"]
        ]
        if {file["path"] for file in files} != set(run.plan["files"]):
            raise ConflictError(
                "Approved plan files are missing from repository context."
            )
        prompt = {
            "intent": run.intent,
            "plan": run.plan,
            "editable_paths": run.plan["files"],
            "base_sha": run.base_sha,
            "files": files,
            "repository_context": dict(repository_context),
            "repair_evidence": await repair_evidence(session, run),
            "previous_candidates": repair_memory(attempts),
            "available_tools": ["git/diff"]
            + ["check/" + k for k in run.plan.get("verification_profile_ids", [])]
            + ["mcp/" + k for k in run.plan.get("mcp_tools", {})],
        }
        is_repair = run.state == "repair_ready"
        role = AgentPromptName.CODE_REPAIR if is_repair else AgentPromptName.CODE_CODING
        request = AIRequest(
            system_instruction=load_agent_prompt(role),
            messages=(),
            sources=(),
            response_schema=CodeEditProposal,
            model=gemini_config.GEMINI_MODEL,
            prompt_version="code-repair-v5" if is_repair else "code-coding-v5",
            thinking_level="low",
        )

        async def recheck() -> None:
            """Recheck authority and the source snapshot before each turn."""
            await current()
            await require_edit_authority(cls, session, principal, run)
            await gather_ordered(
                (
                    verify_context(
                        repo.repo,
                        worktree,
                        run.base_sha,
                        {
                            file["path"]: file["sha256"]
                            for file in repository_context["files"]
                        },
                    ),
                    LocalRepository.diff(worktree, run.allowed_paths),
                )
            )

        async def diagnostics(names: list[str]) -> list[dict]:
            """Bind diagnostic tools to the current approved command snapshot."""
            profiles = await approved_profiles(session, run)
            return await observe(names, worktree, run.plan, profiles)

        proposal, metadata = await propose(
            provider,
            request,
            prompt,
            repository_context,
            repo.repo,
            worktree,
            recheck,
            diagnostics,
            {
                row.payload.get("candidate_hash")
                for row in attempts
                if row.payload.get("candidate_hash")
            },
        )
        await current(lock=True)
        if proposal.decision not in {"edit", "apply_layout"}:
            await require_edit_authority(cls, session, principal, run, lock=True)
            cls._set_state(run, proposal.decision)
            cls._event(
                session,
                run,
                "EditDeferred",
                proposal.model_dump(mode="json") | metadata,
                principal.user_id,
                correlation_id,
            )
            await session.commit()
            await session.refresh(run)
            return _response(run)
        if any(edit.path not in run.plan["files"] for edit in proposal.edits):
            raise BadRequestError("Editor proposed a file outside the approved plan.")
        synced = context_manifest(repository_context)
        await require_edit_authority(cls, session, principal, run, lock=True)
        await verify_context(repo.repo, worktree, run.base_sha, synced["file_hashes"])
        await LocalRepository.diff(worktree, run.allowed_paths)
        await commit_patch(
            cls,
            session,
            principal,
            run,
            repo,
            proposal,
            repository_context,
            len(attempts) + 1,
            metadata | {"agent_role": "repair" if is_repair else "coding"},
            correlation_id,
        )
        return _response(run)
