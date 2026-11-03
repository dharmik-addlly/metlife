"""AIAE build-stage sequence: code, check, repair, and independent review.

This component reads build events and determines whether checks passed, repair is
allowed or review can begin. It keeps build outcome evaluation separate from command
execution.
"""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeBuildAssessment,
)
from model.database.v1 import CodeRunEvent
from utils.v1.errors import ConflictError


async def _latest_event(
    session: AsyncSession, run_id: UUID, event_type: str
) -> CodeRunEvent | None:
    """Load and return the latest event."""
    return await session.scalar(
        select(CodeRunEvent)
        .where(CodeRunEvent.run_id == run_id, CodeRunEvent.event_type == event_type)
        .order_by(CodeRunEvent.sequence.desc())
        .limit(1)
    )


class _BuildAssessment:
    """Define the data and behavior for build assessment."""

    @classmethod
    async def assess_build(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        provider: AIProvider,
        correlation_id: UUID,
    ) -> CodeBuildAssessment:
        """Assess build and return the decision evidence."""
        run = await CodeChangeService._load(
            session, principal, system_id, run_id, lock=True
        )
        if run.state not in {"repair_ready", "review_ready"}:
            raise ConflictError("Build assessment requires completed local checks.")
        await CodeChangeService._require_operator(session, principal, run)
        last_check = await _latest_event(session, run.id, "CheckFinished")
        if last_check is None:
            raise ConflictError("No local check evidence exists.")
        previous = await _latest_event(session, run.id, "BuildAssessed")
        if previous and previous.payload["last_check_sequence"] == last_check.sequence:
            return CodeBuildAssessment.model_validate(previous.payload["assessment"])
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
        facts = {"plan": run.plan, "checks": [row.payload for row in checks]}
        instruction = load_agent_prompt(AgentPromptName.CODE_BUILD)
        result = await provider.generate(
            AIRequest(
                system_instruction=instruction,
                messages=(AIMessage(role="user", text=json.dumps(facts)),),
                sources=(),
                response_schema=CodeBuildAssessment,
                model=gemini_config.GEMINI_MODEL,
                prompt_version="code-build-v2",
                max_output_tokens=1800,
                thinking_level="low",
            )
        )
        assessment = CodeBuildAssessment.model_validate(result.output)
        CodeChangeService._event(
            session,
            run,
            "BuildAssessed",
            {
                "assessment": assessment.model_dump(mode="json"),
                "last_check_sequence": last_check.sequence,
                "model": result.model,
                "prompt_version": "code-build-v2",
                "prompt_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        return assessment
