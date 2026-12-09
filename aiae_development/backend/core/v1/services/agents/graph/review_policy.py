"""Resolve optional human gates without trusting a client-supplied decision.

Read the policy captured when the artifact was created and leave the exact review
and evidence checks in their existing domain services.
"""

from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from model.database.v1 import Approval
from utils.v1.enum import ApprovalStatus


async def optional_review(
    context: AgentRuntimeContext, state: ContextAgentState, artifact_id: str
) -> bool:
    """Use the policy recorded for this exact version when it was generated."""
    return bool(
        await context.session.scalar(
            select(Approval.id)
            .where(
                Approval.system_id == UUID(state["system_id"]),
                Approval.system_version_id == UUID(state["system_version_id"]),
                Approval.subject_id == UUID(artifact_id),
                Approval.status == ApprovalStatus.PENDING,
                Approval.superseded_by_id.is_(None),
                Approval.invalidated_at.is_(None),
                Approval.review_optional.is_(True),
            )
            .limit(1)
        )
    )
