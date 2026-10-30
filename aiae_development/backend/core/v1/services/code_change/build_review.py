"""AIAE build-stage sequence: code, check, repair, and independent review.

This component asks the review agent to assess the generated changes and evidence
independently. It records the review result for the later human decision gate.
"""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.build_assessment import _latest_event
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.service import CodeChangeService
from core.v1.services.code_change.service_core import _response
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeReviewAssessment,
    CodeRunResponse,
)
from model.database.v1 import Approval, CodeRunEvent
from utils.v1.enum import ApprovalStatus, RoleKey
from utils.v1.errors import ConflictError


class _BuildReview:
    """Define the data and behavior for build review."""

    @classmethod
    async def assess_review(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        provider: AIProvider,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Assess review and return the decision evidence."""
        run = await CodeChangeService._load(
            session, principal, system_id, run_id, lock=True
        )
        if run.state != "review_ready":
            raise ConflictError("Passing local checks are required before review.")
        await CodeChangeService._require_operator(session, principal, run)
        await CodeChangeService._approved_package(
            session, system_id, run.system_version_id, run.context_package_id
        )
        ready = await _latest_event(session, run.id, "ReviewPackageReady")
        if ready is None:
            raise ConflictError("Review package is missing.")
        repo = await CodeChangeService._repository(system_id, run.repo_path)
        paths, diff = await LocalRepository.diff(
            repo.worktree(run.id, run.worktree_path), run.allowed_paths
        )
        diff_sha256 = hashlib.sha256(diff.encode()).hexdigest()
        if not paths or ready.payload.get("diff_sha256") != diff_sha256:
            raise ConflictError("Candidate diff changed after local checks.")
        if len(diff) > 45_000:
            raise ConflictError("Candidate diff exceeds the review context limit.")
        last_patch = await _latest_event(session, run.id, "PatchApplied")
        checks = (
            await session.scalars(
                select(CodeRunEvent)
                .where(
                    CodeRunEvent.run_id == run.id,
                    CodeRunEvent.event_type == "CheckFinished",
                    CodeRunEvent.sequence > (last_patch.sequence if last_patch else 0),
                )
                .order_by(CodeRunEvent.sequence)
            )
        ).all()
        if not checks or any(row.payload.get("status") != "passed" for row in checks):
            raise ConflictError("Every local check must pass before review.")
        facts = {
            "intent": run.intent,
            "plan": run.plan,
            "base_sha": run.base_sha,
            "changed_paths": paths,
            "diff": diff,
            "checks": [{"sequence": row.sequence, **row.payload} for row in checks],
        }
        instruction = load_agent_prompt(AgentPromptName.CODE_REVIEW)
        result = await provider.generate(
            AIRequest(
                system_instruction=instruction,
                messages=(AIMessage(role="user", text=json.dumps(facts)),),
                sources=(),
                response_schema=CodeReviewAssessment,
                model=gemini_config.GEMINI_MODEL,
                prompt_version="code-review-v1",
                max_output_tokens=2500,
                thinking_level="low",
            )
        )
        assessment = CodeReviewAssessment.model_validate(result.output)
        if any(finding.path not in paths for finding in assessment.findings):
            raise ConflictError("Reviewer finding names an unchanged file.")
        if assessment.verdict == "ready" and any(
            finding.severity == "high" for finding in assessment.findings
        ):
            assessment.verdict = "needs_attention"
            assessment.limitations.append(
                "High-severity findings prevent a ready verdict."
            )
        approval = Approval(
            approval_group_id=run.id,
            system_id=system_id,
            system_version_id=run.system_version_id,
            gate_key="code_review",
            subject_type="code_run",
            subject_id=run.id,
            required_role_key=RoleKey.TECHNICAL_OWNER,
            requested_by_id=principal.user_id,
            status=ApprovalStatus.PENDING,
        )
        session.add(approval)
        CodeChangeService._set_state(run, "awaiting_review_approval")
        CodeChangeService._event(
            session,
            run,
            "CodeReviewAssessed",
            {
                "assessment": assessment.model_dump(mode="json"),
                "diff_sha256": diff_sha256,
                "changed_paths": paths,
                "check_sequences": [row.sequence for row in checks],
                "model": result.model,
                "prompt_version": "code-review-v1",
                "prompt_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)
