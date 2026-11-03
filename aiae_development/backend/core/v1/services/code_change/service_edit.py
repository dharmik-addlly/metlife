"""Governed local planning, editing, checking, and review for AIAE code runs.

This component sends the accepted plan and repository evidence to the coding agent and
applies validated file changes. All writes remain inside the authorized task workspace.
"""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.service_core import _response
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeEditProposal,
    CodeRunResponse,
)
from model.database.v1 import CodeFileChange, CodeRunEvent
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
        if len(attempts) >= 3:
            raise ConflictError("Automatic edit and repair budget is exhausted.")
        await cls._approved_package(
            session, system_id, run.system_version_id, run.context_package_id
        )
        repo = await cls._repository(system_id, run.repo_path)
        worktree = repo.worktree(run.id, run.worktree_path)
        await LocalRepository.diff(worktree, run.allowed_paths)
        files = []
        for path in run.plan["files"]:
            target = worktree / path
            if target.is_symlink() or not target.is_file():
                raise ConflictError("Planned source file is unavailable.")
            content = target.read_bytes()
            if len(content) > 100_000:
                raise ConflictError("Planned source file exceeds 100 KB.")
            files.append(
                {
                    "path": path,
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "content": content.decode("utf-8")[:12_000],
                }
            )
        previous = (
            await session.scalars(
                select(CodeRunEvent)
                .where(
                    CodeRunEvent.run_id == run.id,
                    CodeRunEvent.event_type == "CheckFinished",
                )
                .order_by(CodeRunEvent.sequence.desc())
                .limit(3)
            )
        ).all()
        prompt = {
            "intent": run.intent,
            "plan": run.plan,
            "base_sha": run.base_sha,
            "files": files,
            "recent_checks": [event.payload for event in previous],
        }
        is_repair = run.state == "repair_ready"
        prompt_name = (
            AgentPromptName.CODE_REPAIR if is_repair else AgentPromptName.CODE_CODING
        )
        prompt_version = "code-repair-v2" if is_repair else "code-coding-v2"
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
        if any(edit.path not in run.plan["files"] for edit in proposal.edits):
            raise BadRequestError("Editor proposed a file outside the approved plan.")
        applied = LocalRepository.apply_edits(
            worktree, proposal.edits, run.allowed_paths
        )
        changed, _ = await LocalRepository.diff(worktree, run.allowed_paths)
        change_no = len(attempts) + 1
        expected_hashes = {edit.path: edit.expected_sha256 for edit in proposal.edits}
        for item in applied:
            session.add(
                CodeFileChange(
                    run_id=run.id,
                    path=item["path"],
                    change_no=change_no,
                    expected_hash=expected_hashes[item["path"]],
                    before_hash=item["before_sha256"],
                    after_hash=item["after_sha256"],
                    status="applied",
                )
            )
        cls._set_state(run, "edits_ready")
        cls._event(
            session,
            run,
            "PatchApplied",
            {
                "files": applied,
                "changed_paths": changed,
                "rationale": proposal.rationale,
                "model": result.model,
                "prompt_version": prompt_version,
                "prompt_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
                "agent_role": "repair" if is_repair else "coding",
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)
