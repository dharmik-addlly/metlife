"""Validate targeted HTML corrections before creating a new prototype review.

Applies scoped plan or markup revisions and verifies rendered navigation before
saving artifacts.
"""

from itertools import pairwise
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.lifecycle.manual_revision import save_manual_revision
from core.v1.services.planning.validation import requirement_sections
from core.v1.services.prototype.application_revision import (
    PrototypeApplicationRevision,
    PrototypePlanRevision,
    apply_plan_revision,
    apply_revision,
)
from core.v1.services.prototype.browser_review import verify_rendered_navigation
from core.v1.services.prototype.drafting import _planned_entry
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.prototype.validation import validate_navigation, validate_plan
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Artifact
from utils.v1.errors import BadRequestError, ConflictError


async def edit_prototype(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    correlation_id: UUID,
    *,
    revision: PrototypeApplicationRevision,
    checks: PrototypePlanRevision | None = None,
) -> RequirementsArtifactResponse:
    """Apply an anchored edit and rerun the full browser suite on the new bytes."""

    async def render(
        _artifact: Artifact, evidence: ApprovedEvidence
    ) -> RenderedDeliverable:
        """Validate approved inputs, apply edits, and rerender the prototype."""
        assert evidence.prior is not None
        bundle = PrototypeBundle.model_validate_json(evidence.prior.source.content)
        approved = {
            (row.artifact_id, row.object_id, row.source.category, row.checksum_sha256)
            for row in (evidence, *evidence.additional)
        }
        if approved != {
            (item.artifact_id, item.object_id, item.kind, item.checksum_sha256)
            for item in bundle.inputs
        }:
            raise ConflictError(
                "The approved inputs changed. Regenerate the prototype."
            )
        if bundle.application is None or not revision.edits:
            raise BadRequestError("Select a connected prototype and supply HTML edits.")
        application = apply_revision(bundle.application, revision)
        if application == bundle.application:
            raise BadRequestError("Change the prototype before saving.")
        plan = bundle.plan
        if checks:
            if checks.model_dump(
                exclude_defaults=True, exclude={"plan_sha256", "update_checks"}
            ):
                raise BadRequestError("Only existing browser checks can be updated.")
            revised = apply_plan_revision(plan, checks)
            for old, new in zip(
                plan.browser_checks, revised.browser_checks, strict=True
            ):
                if new.model_copy(update={"steps": old.steps}) != old:
                    raise BadRequestError(
                        "Keep each check's original test and screen links."
                    )
            plan = revised
        validate_plan(plan, set(requirement_sections(evidence.source.content)))
        transitions, login = validate_navigation(
            application, plan, defer_rendered_navigation=True
        )
        journeys = [(j.actor, j.screen_ids) for j in plan.journeys]
        entry = list(pairwise(journeys[0][1][:3])) if login else _planned_entry(plan)
        await verify_rendered_navigation(
            application.html,
            transitions,
            entry_transitions=entry,
            journeys=journeys,
            checks=[check.model_dump(mode="json") for check in plan.browser_checks],
            shared_transitions=[
                (screen.screen_id, action.target_screen_id)
                for screen in plan.screens
                for action in screen.interactions
                if action.shared_navigation and action.target_screen_id
            ],
            screen_roles={s.screen_id: s.roles for s in plan.screens}
            if entry and transitions
            else None,
        )
        bundle.application = application
        bundle.plan = plan
        return RenderedDeliverable(
            markdown=bundle.model_dump_json(),
            message_body=(
                f"{plan.title} updated. Navigation and browser checks passed. "
                "Ready for review."
            ),
            work_items=(),
        )

    return await save_manual_revision(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        correlation_id,
        kind="html_prototype",
        action="edit",
        render=render,
    )
