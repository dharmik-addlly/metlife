"""Governed local planning, editing, checking, and review for AIAE code runs.

This component builds the review package and returns review evidence for the current
code candidate. It keeps reviewed commit and check results linked to the correct run.
"""

import hashlib
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.repository import LocalRepository
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeBuildAssessment,
    CodeReviewAssessment,
    CodeReviewResponse,
)
from model.database.v1 import (
    CodeRunEvent,
)


class _CodeChangeReview:
    """Define the data and behavior for code change review."""

    @classmethod
    async def review(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> CodeReviewResponse:
        """Review code change review and return its evidence."""
        run = await cls._load(session, principal, system_id, run_id)
        if not run.worktree_path:
            return CodeReviewResponse(
                run_id=run.id,
                state=run.state,
                base_sha=run.base_sha,
                changed_paths=[],
                diff="",
                checks=[],
                limits=["No code candidate exists yet."],
            )
        repo = await cls._repository(system_id, run.repo_path)
        paths, diff = await LocalRepository.diff(
            repo.worktree(run.id, run.worktree_path), run.allowed_paths
        )
        checks = (
            await session.scalars(
                select(CodeRunEvent)
                .where(
                    CodeRunEvent.run_id == run.id,
                    CodeRunEvent.event_type == "CheckFinished",
                )
                .order_by(CodeRunEvent.sequence)
            )
        ).all()
        build_assessed = await session.scalar(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id,
                CodeRunEvent.event_type == "BuildAssessed",
            )
            .order_by(CodeRunEvent.sequence.desc())
            .limit(1)
        )
        code_reviewed = await session.scalar(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id,
                CodeRunEvent.event_type == "CodeReviewAssessed",
            )
            .order_by(CodeRunEvent.sequence.desc())
            .limit(1)
        )
        review_decision = await session.scalar(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id,
                CodeRunEvent.event_type == "ReviewDecisionRecorded",
            )
            .order_by(CodeRunEvent.sequence.desc())
            .limit(1)
        )
        limits = ["Local checks do not replace PR, CI, SIT, UAT, or release approval."]
        prepared = await session.scalar(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id,
                CodeRunEvent.event_type == "ReviewPackageReady",
            )
            .order_by(CodeRunEvent.sequence.desc())
            .limit(1)
        )
        if (
            prepared
            and prepared.payload.get("diff_sha256")
            != hashlib.sha256(diff.encode()).hexdigest()
        ):
            limits.append("Candidate diff changed after the recorded local checks.")
        if not checks:
            limits.append("No local checks have run.")
        current_diff_sha256 = hashlib.sha256(diff.encode()).hexdigest()
        if (
            code_reviewed
            and code_reviewed.payload.get("diff_sha256") != current_diff_sha256
        ):
            limits.append("Previous AI review refers to an older candidate diff.")
            code_reviewed = None
        if (
            build_assessed
            and checks
            and build_assessed.payload.get("last_check_sequence") != checks[-1].sequence
        ):
            build_assessed = None
        return CodeReviewResponse(
            run_id=run.id,
            state=run.state,
            base_sha=run.base_sha,
            changed_paths=paths,
            diff=diff,
            checks=[row.payload for row in checks],
            build_assessment=(
                CodeBuildAssessment.model_validate(build_assessed.payload["assessment"])
                if build_assessed
                else None
            ),
            review_assessment=(
                CodeReviewAssessment.model_validate(code_reviewed.payload["assessment"])
                if code_reviewed
                else None
            ),
            diff_sha256=current_diff_sha256,
            review_decision=(
                review_decision.payload["decision"]
                if review_decision
                and code_reviewed
                and review_decision.sequence > code_reviewed.sequence
                else None
            ),
            limits=limits,
        )
