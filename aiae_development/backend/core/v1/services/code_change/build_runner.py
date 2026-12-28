"""AIAE build-stage sequence: code, check, repair, and independent review.

This component runs the bounded build sequence for an authorized code run. It
coordinates generation, local checks, repair attempts and review while preserving run
state.
"""

from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.code_change.service import CodeChangeService
from core.v1.services.code_change.service_core import _response
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeRunResponse,
)
from model.database.v1 import CodeRunEvent
from utils.v1.errors import ConflictError


class _BuildRunner:
    """Define the data and behavior for build runner."""

    @classmethod
    async def run(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        provider: AIProvider,
        correlation_id: UUID,
        on_progress: Callable[[str, str], Awaitable[None]] | None = None,
    ) -> CodeRunResponse:
        """Run build runner and return its result."""

        async def report(step: str, state: str) -> None:
            """Build the validation report for build runner."""
            if on_progress is not None:
                await on_progress(step, state)

        settings = CodeChangeConfig()
        if not settings.AIAE_CODE_CHECKS_ENABLED:
            raise ConflictError("Local code checks are disabled on this server.")
        current = await CodeChangeService.read(session, principal, system_id, run_id)
        if current.state not in {
            "workspace_ready",
            "edits_ready",
            "repair_ready",
            "review_ready",
            "awaiting_review_approval",
        }:
            raise ConflictError("Run is not ready for the build workflow.")
        if current.state == "awaiting_review_approval":
            return current
        if current.state == "repair_ready":
            await cls.assess_build(
                session, principal, system_id, run_id, provider, correlation_id
            )
            await report("build_assessed", current.state)
        for _ in range(settings.AIAE_CODE_MAX_PATCH_ATTEMPTS):
            if current.state in {"workspace_ready", "repair_ready"}:
                current = await CodeChangeService.edit(
                    session, principal, system_id, run_id, provider, correlation_id
                )
                await report("code_edited", current.state)
            if current.state == "edits_ready":
                current = await CodeChangeService.check(
                    session, principal, system_id, run_id, correlation_id
                )
                await report("local_checks_finished", current.state)
            if current.state not in {"repair_ready", "review_ready"}:
                return current
            await cls.assess_build(
                session, principal, system_id, run_id, provider, correlation_id
            )
            await report("build_assessed", current.state)
            if current.state == "review_ready":
                reviewed = await cls.assess_review(
                    session, principal, system_id, run_id, provider, correlation_id
                )
                await report("review_assessed", reviewed.state)
                if reviewed.state != "repair_ready":
                    return reviewed
                current = reviewed
                continue
            patches = (
                await session.scalars(
                    select(CodeRunEvent).where(
                        CodeRunEvent.run_id == run_id,
                        CodeRunEvent.event_type == "PatchApplied",
                    )
                )
            ).all()
            if len(patches) >= settings.AIAE_CODE_MAX_PATCH_ATTEMPTS:
                run = await CodeChangeService._load(
                    session, principal, system_id, run_id, lock=True
                )
                CodeChangeService._set_state(run, "stuck")
                CodeChangeService._event(
                    session,
                    run,
                    "RunStuck",
                    {
                        "reason": "repair_budget_exhausted",
                        "patch_attempts": len(patches),
                    },
                    principal.user_id,
                    correlation_id,
                )
                await session.commit()
                await session.refresh(run)
                await report("repair_budget_exhausted", run.state)
                return _response(run)
        raise ConflictError("Build workflow iteration budget was exhausted.")
