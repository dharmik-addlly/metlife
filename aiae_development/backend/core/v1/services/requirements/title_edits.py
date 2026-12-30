"""Apply authorized requirement renames to the current display and audit history.

The signed artifact stays readable with its original titles and stable story IDs.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.decision_records import latest_artifact
from core.v1.services.lifecycle.evidence_queries import (
    display_titles,
    requirement_titles,
)
from core.v1.services.lifecycle.review_draft import require_editable_requirements
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    AuditEvent,
    RequirementDraftItem,
    WorkItem,
)
from utils.v1.constant import MAX_WORK_ITEM_TITLE_LENGTH
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import ConflictError


async def overlay_requirement_titles(
    session: AsyncSession, artifact: Artifact, markdown: str
) -> str:
    """Overlay accepted display-only edits on the exact saved baseline."""
    revision = artifact.artifact_revision
    labels = await requirement_titles(
        session, artifact.introduced_in_version_id, {revision}
    )
    return display_titles(markdown, labels.get(revision, {}))


async def rename_requirement(
    session: AsyncSession,
    principal: CurrentPrincipal,
    artifact: Artifact,
    requirement_id: str,
    old_title: str,
    new_title: str,
    correlation_id: UUID,
    *,
    from_draft: bool = False,
) -> bool:
    """Apply an authorized, verified title edit under the caller's version lock."""
    system_id = artifact.system_id
    version_id = artifact.introduced_in_version_id
    current = await latest_artifact(
        session, system_id, version_id, "requirement_baseline"
    )
    if current.id != artifact.id:
        raise ConflictError("Open the latest Business requirements before renaming.")
    await require_editable_requirements(session, artifact.id)
    statuses = set(
        await session.scalars(
            select(Approval.status).where(
                Approval.subject_id == artifact.id,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
            )
        )
    )
    if not statuses or not statuses <= {
        ApprovalStatus.APPROVED,
        ApprovalStatus.PENDING,
    }:
        return False
    if (
        not new_title.strip()
        or len(new_title) > MAX_WORK_ITEM_TITLE_LENGTH
        or any(char in new_title for char in "\r\n\0")
    ):
        raise ConflictError(
            "Enter a single-line requirement title of up to 240 characters."
        )
    if await session.scalar(
        select(AgentRun.id)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == version_id,
            AgentRun.action.in_(
                ("start_requirements", "revise_requirements", "decide_requirements")
            ),
            AgentRun.status.in_(("queued", "running")),
        )
        .limit(1)
    ):
        raise ConflictError("Wait for the current requirements review to finish.")
    if not from_draft and await session.get(
        RequirementDraftItem, (artifact.id, requirement_id)
    ):
        raise ConflictError(
            "Finish the working draft for this requirement before renaming it."
        )
    item = await session.scalar(
        select(WorkItem)
        .where(
            WorkItem.system_version_id == version_id,
            WorkItem.item_revision == artifact.artifact_revision,
            WorkItem.item_type == "requirement",
            WorkItem.item_key == requirement_id,
        )
        .execution_options(populate_existing=True)
    )
    if item is None or item.title != old_title:
        raise ConflictError("The requirement changed. Reopen it before renaming.")
    if old_title == new_title:
        return True
    item.title = new_title
    session.add(
        AuditEvent(
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type="requirements.title_changed",
            subject_type="artifact",
            subject_id=artifact.id,
            correlation_id=correlation_id,
            details={
                "requirement_id": requirement_id,
                "old_title": old_title,
                "new_title": new_title,
            },
        )
    )
    await session.flush()
    return True
