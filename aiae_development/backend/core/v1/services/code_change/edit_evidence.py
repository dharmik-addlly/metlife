"""Collect exact evidence for proposed source changes.

Retain original bytes and hashes so review refers to the actual patch.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.check_evidence import check_payload, load_checks
from model.database.v1 import Approval, CodeRun, CodeRunEvent
from utils.v1.enum import ApprovalStatus


async def repair_evidence(session: AsyncSession, run: CodeRun) -> dict:
    """Include every current check, diagnosis and review decision."""
    patch = await session.scalar(
        select(CodeRunEvent)
        .where(
            CodeRunEvent.run_id == run.id,
            CodeRunEvent.event_type == "PatchApplied",
        )
        .order_by(CodeRunEvent.sequence.desc())
        .limit(1)
    )
    after = patch.sequence if patch else 0
    checks = await load_checks(session, run.id, after=after)
    events = (
        await session.scalars(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id,
                CodeRunEvent.sequence > after,
                CodeRunEvent.event_type.in_(
                    ["BuildAssessed", "CodeReviewAssessed", "ReviewDecisionRecorded"]
                ),
            )
            .order_by(CodeRunEvent.sequence)
        )
    ).all()
    latest = {event.event_type: event.payload for event in events}
    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.subject_type == "code_run",
            Approval.subject_id == run.id,
            Approval.gate_key == "code_review",
            Approval.status == ApprovalStatus.CHANGES_REQUESTED,
        )
        .order_by(Approval.decided_at.desc())
        .limit(1)
    )
    return {
        "checks": [check_payload(check) for check in checks],
        "assessments": latest,
        "human_feedback": approval.comment if approval else None,
    }
