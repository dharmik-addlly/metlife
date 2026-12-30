"""Track generated drafts that still need review.

Findings and interrupted reviews determine which actions a user can take when
they reopen a saved Requirements or Data Flow draft.
"""

import json
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.lifecycle.case_plan_hold import case_approval_blocked
from core.v1.services.lifecycle.deliverable import PENDING_TEST_DECISIONS
from model.database.v1 import Approval
from utils.v1.errors import ConflictError

REQUIREMENTS_REVIEW_PENDING = (
    "Business Requirements draft saved. Complete the review before approval."
)
RECHECK_REQUIREMENTS = (
    "Resolve the outstanding Business Requirements review findings "
    "and recheck the affected stories."
)

MODEL_QUESTIONS_PENDING = "Answer ER questions before independent review."
ER_ANSWERS_REQUIRED = "Submit the ER answers for independent review before approval."

FLOW_REVIEW_PENDING = "Data Flow draft saved. Complete the review before approval."
RECHECK_FLOW = (
    "Resolve the outstanding Data Flow review findings and recheck the affected paths."
)


async def has_pending_review_questions(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact_id: UUID,
    scope_text: str,
) -> bool:
    """Check for an active, question-blocked approval of this exact artifact."""
    pending = bool(
        await session.scalar(
            select(Approval.id)
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == version_id,
                Approval.subject_id == artifact_id,
                Approval.scope_text == scope_text,
                Approval.status == "pending",
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
            )
            .limit(1)
        )
    )

    if pending and scope_text == PENDING_TEST_DECISIONS:
        return await case_approval_blocked(session, system_id, artifact_id)
    return pending


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewDraft(AIResult):
    """A renderable candidate that has not passed independent review."""

    findings: list[dict]
    incomplete: bool
    rejection_checkpoint: dict | None = field(default=None, repr=False, compare=False)

    @classmethod
    def from_result(cls, result: AIResult, findings: list[dict]) -> ReviewDraft:
        """Keep provider accounting on the exact candidate the reviewer saw."""
        return cls(
            **{name: getattr(result, name) for name in AIResult.__dataclass_fields__},
            findings=findings,
            incomplete=not findings,
        )

    def summary(self) -> str:
        """Attach findings to this exact execution without changing its evidence."""
        return json.dumps(
            {
                "review_status": "needs_revision",
                "review_incomplete": self.incomplete,
                "review_findings": self.findings,
            },
            ensure_ascii=False,
        )


def review_metadata(summary: str | None) -> dict:
    """Read only the public fields of a pending draft, including historical ones."""
    if not summary or not summary.startswith("{"):
        return {}
    try:
        data = json.loads(summary)
    except ValueError:
        return {}
    if data.get("review_status") != "needs_revision":
        return {}
    return {
        "review_findings": data["review_findings"],
        "review_incomplete": data["review_incomplete"],
    }


async def require_editable_requirements(
    session: AsyncSession, artifact_id: UUID
) -> None:
    """Single-story edits cannot clear the review of an entire baseline."""
    if await session.scalar(
        select(Approval.id)
        .where(
            Approval.subject_id == artifact_id,
            Approval.scope_text == REQUIREMENTS_REVIEW_PENDING,
        )
        .limit(1)
    ):
        raise ConflictError(REQUIREMENTS_REVIEW_PENDING)
