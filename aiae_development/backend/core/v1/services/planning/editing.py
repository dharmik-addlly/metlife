"""Create a reviewable Implementation Plan revision from a manual task edit.

Allow title and description edits without changing approved input links, dependencies,
or verification checks.
"""

from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.lifecycle.manual_revision import save_manual_revision
from core.v1.services.planning.rendering import render_tasks
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Artifact
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError


class PlanTaskEdit(StrictRequest):
    """Update task wording while preserving the approved links and checks."""

    title: str = Field(min_length=1, max_length=240, pattern=r"^[^\r\n]+$")
    description: str = Field(min_length=1, max_length=10000)


async def edit_plan_task(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    task_id: str,
    edit: PlanTaskEdit,
    storage: ArtifactStorage,
    correlation_id: UUID,
) -> RequirementsArtifactResponse:
    """Save a task wording edit as a new Implementation Plan review revision."""

    async def render(
        _artifact: Artifact, evidence: ApprovedEvidence
    ) -> RenderedDeliverable:
        """Validate the approved inputs and apply the task edit to the saved plan."""
        assert evidence.prior is not None
        bundle = PlanningBundle.model_validate_json(evidence.prior.source.content)
        approved = {
            (row.artifact_id, row.object_id, row.source.category, row.checksum_sha256)
            for row in (evidence, *evidence.additional)
        }
        if approved != {
            (item.artifact_id, item.object_id, item.kind, item.checksum_sha256)
            for item in bundle.inputs
        }:
            raise ConflictError(
                "The approved inputs changed. Regenerate the plan before editing."
            )
        task = next(
            (item for item in bundle.plan.tasks if item.task_id == task_id), None
        )
        if task is None:
            raise NotFoundError("Implementation task not found.")
        if (task.title, task.description) == (edit.title, edit.description):
            raise BadRequestError("Change the title or description before saving.")
        task.title = edit.title
        task.description = edit.description
        return render_tasks(bundle)

    return await save_manual_revision(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        correlation_id,
        kind="implementation_plan",
        action="edit",
        render=render,
    )
