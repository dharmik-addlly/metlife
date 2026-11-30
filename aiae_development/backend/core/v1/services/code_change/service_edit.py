"""Governed local planning, editing, checking, and review for AIAE code runs.

This component sends the accepted plan and repository evidence to the coding agent and
applies validated file changes. All writes remain inside the authorized task workspace.
"""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.context_sync import context_manifest, refresh_context
from core.v1.services.code_change.edit_authority import require_edit_authority
from core.v1.services.code_change.edit_evidence import repair_evidence
from core.v1.services.code_change.patch_commit import commit_patch
from core.v1.services.code_change.patch_journal import recover_journal
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_context import verify_context
from core.v1.services.code_change.service_core import _response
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
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state not in {"workspace_ready", "repair_ready"}:
            raise ConflictError("Run is not ready for a code edit.")
        await cls._require_operator(session, principal, run)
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
        repair = await repair_evidence(session, run)
        prompt = {
            "intent": run.intent,
            "plan": run.plan,
            "base_sha": run.base_sha,
            "files": files,
            "repository_context": repository_context
            | {
                "files": [
                    file
                    for file in repository_context["files"]
                    if file["path"] not in run.plan["files"]
                ]
            },
            "repair_evidence": repair,
        }
        is_repair = run.state == "repair_ready"
        prompt_name = (
            AgentPromptName.CODE_REPAIR if is_repair else AgentPromptName.CODE_CODING
        )
        prompt_version = "code-repair-v4" if is_repair else "code-coding-v4"
        instruction = load_agent_prompt(prompt_name)
        result = await provider.generate(
            AIRequest(
                system_instruction=instruction,
                messages=(AIMessage(role="user", text=json.dumps(prompt)),),
                sources=(),
                response_schema=CodeEditProposal,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=prompt_version,
                max_output_tokens=6000,
                thinking_level="low",
            )
        )
        proposal = CodeEditProposal.model_validate(result.output)
        if proposal.decision != "edit":
            await require_edit_authority(cls, session, principal, run, lock=True)
            cls._set_state(run, proposal.decision)
            cls._event(
                session,
                run,
                "EditDeferred",
                proposal.model_dump(mode="json"),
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
            {
                "model": result.model,
                "prompt_version": prompt_version,
                "prompt_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
                "agent_role": "repair" if is_repair else "coding",
            },
            correlation_id,
        )
        return _response(run)
