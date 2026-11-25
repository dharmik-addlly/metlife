"""Return approved prototypes for evidenced QA correction through shared governance.

The shared operation preserves historical approvals and enforces current-version,
role, stage and active-execution checks before creating a new review conversation.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.requirements.reopening import reopen_artifact_for_qa
from model.api.v1.auth import CurrentPrincipal


async def reopen_prototype(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    comment: str,
    correlation_id: UUID,
) -> dict:
    """Reopen only the exact approved prototype immediately before Build delivery."""
    return await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        artifact_id,
        comment,
        correlation_id,
        artifact_kind="html_prototype",
    )
