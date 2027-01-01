"""Stage individual requirement edits and publish them together for review.

Store changes separately from the approved artifact and publish one reviewed revision
against the exact Context version.
"""

import re
from dataclasses import asdict, replace
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider, AIResult
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import (
    ConversationScope,
    ConversationScopeService,
)
from core.v1.services.lifecycle.decision_records import latest_artifact
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    latest_artifact_object,
    requirement_titles,
)
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import fail_staging
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.review_draft import require_editable_requirements
from core.v1.services.requirements.approved_revision import (
    REQUIREMENT_DRAFT_STAGES,
    _requested_item,
    _story_pattern,
    generate_requirement_replacement,
)
from core.v1.services.requirements.editing import RequirementEdit, _render_edit
from core.v1.services.requirements.generation_specs import REQUIREMENTS_SPEC
from core.v1.services.requirements.title_edits import (
    overlay_requirement_titles,
    rename_requirement,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import ConversationCreateRequest
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
    RequirementTitlesResponse,
    StartRequirementsAction,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
    RequirementDraftItem,
    WorkItem,
)
from utils.v1.constant import (
    DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
    REQUIREMENT_DRAFT_VIEW_PREFIX,
)
from utils.v1.enum import ApprovalStatus, LifecycleStage
from utils.v1.errors import ConflictError, NotFoundError
from utils.v1.section_access import require_section_editor


async def _base(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    *,
    write: bool = False,
    lock: bool = False,
) -> tuple[ConversationScope, Artifact]:
    """Load the current Requirements baseline and enforce write scope when requested."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    version_id = scope.system.working_version_id
    if lock:
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, for_update=True
        )
        if scope.system.working_version_id != version_id:
            raise ConflictError(
                "The project version changed. Reopen Requirements and try again."
            )
    artifact = await latest_artifact(
        session, system_id, version_id, REQUIREMENTS_SPEC.kind
    )
    if artifact.id != artifact_id:
        raise ConflictError("A newer version is available. Open it to continue.")
    if write:
        require_section_editor(scope, principal, "requirement_baseline")
        approved = await session.scalar(
            select(Approval.id)
            .where(
                Approval.subject_id == artifact_id,
                Approval.status == ApprovalStatus.APPROVED,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
            )
            .limit(1)
        )
        if approved is not None:
            raise ConflictError(
                "Approved Business requirements are locked. "
                "Request changes to create a new version."
            )
        await require_editable_requirements(session, artifact_id)
        if scope.system.current_stage not in REQUIREMENT_DRAFT_STAGES:
            raise ConflictError("This project stage cannot reopen Requirements.")
    return scope, artifact


async def _changes(
    session: AsyncSession, artifact_id: UUID
) -> list[RequirementDraftItem]:
    """Load the latest staged records for the specified baseline in story order."""
    return list(
        await session.scalars(
            select(RequirementDraftItem)
            .where(RequirementDraftItem.artifact_id == artifact_id)
            .order_by(RequirementDraftItem.requirement_id)
            .execution_options(populate_existing=True)
        )
    )


def _merge_sections(markdown: str, changes: list[RequirementDraftItem]) -> str:
    """Replace each targeted story once and enforce the final artifact size limit."""
    for change in changes:
        markdown, count = re.subn(
            _story_pattern(change.requirement_id),
            lambda _, section=change.section: section,
            markdown,
        )
        if count != 1:
            raise ConflictError(
                "The working draft no longer matches its base requirements."
            )
    if len(markdown.encode()) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
        raise ConflictError("The working draft is too large to submit.")
    return markdown


def _summary(change: RequirementDraftItem) -> dict:
    """Project a staged change into the summary returned to the editor."""
    return {
        "requirement_id": change.requirement_id,
        "change_id": change.change_id,
        "title": change.item["title"],
        "summary": change.summary,
        "feedback_id": change.feedback_id,
        "title_only": change.item.get("title_only", False),
    }


def _staged_item(change: RequirementDraftItem) -> WorkItemDraft:
    """Restore the saved structured story for review and persistence."""
    fields = {
        key: tuple(value) if isinstance(value, list) else value
        for key, value in change.item.items()
        if key not in {"original_title", "title_only"}
    }
    return WorkItemDraft(**fields)


class WorkingRequirementEdit(RequirementEdit):
    """An edit and the staged item revision the reviewer saw."""

    draft_change_id: UUID | None = None


async def read_working_draft(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> dict:
    """Return staged changes and a preview of the merged Requirements document."""
    _, artifact = await _base(session, principal, system_id, artifact_id)
    changes = await _changes(session, artifact_id)
    content = None
    if changes:
        row = await latest_artifact_object(
            session, system_id, artifact.introduced_in_version_id, artifact.kind
        )
        if row is None or row[0].id != artifact.id:
            raise ConflictError("A newer version is available. Open it to continue.")
        await session.commit()
        markdown = (
            await ArtifactEvidenceService.read_verified(storage, row[1])
        ).decode("utf-8")
        content = _merge_sections(
            await overlay_requirement_titles(session, artifact, markdown), changes
        )
    return {"changes": [_summary(change) for change in changes], "content": content}


async def _baseline_items(
    session: AsyncSession, artifact: Artifact, evidence: ApprovedEvidence
) -> dict[str, WorkItemDraft]:
    """Load structured requirement items for the exact base artifact revision."""
    rows = await session.scalars(
        select(WorkItem)
        .where(
            WorkItem.system_version_id == artifact.introduced_in_version_id,
            WorkItem.item_revision == artifact.artifact_revision,
            WorkItem.item_type == "requirement",
        )
        .order_by(WorkItem.item_key)
    )
    reference = f"[{evidence.source.display_name} | {evidence.artifact_id}]"
    return {
        row.item_key: WorkItemDraft(
            item_type=row.item_type,
            item_key=row.item_key,
            title=row.title,
            description=row.description,
            acceptance_criteria=row.acceptance_criteria,
            references=(reference,),
        )
        for row in rows
    }


async def stage_requirement(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    *,
    requirement_id: str | None = None,
    edit: RequirementEdit | None = None,
    draft_change_id: UUID | None = None,
    request_id: UUID | None = None,
    provider: AIProvider | None = None,
) -> dict:
    """Compose against the most recent staged item and update just that row."""
    _, artifact = await _base(
        session, principal, system_id, artifact_id, write=True, lock=True
    )
    note = "Edited requirement"
    if request_id is not None:
        feedback = await session.get(ArtifactChangeRequest, request_id)
        if feedback is None or feedback.artifact_id != artifact_id:
            raise NotFoundError("Change request not found for this version.")
        requirement_id, note = _requested_item(feedback.comment)
    assert requirement_id is not None
    key = (artifact_id, requirement_id)
    current = await session.get(RequirementDraftItem, key)
    if (
        request_id is not None
        and current is not None
        and current.feedback_id == request_id
    ):
        return _summary(current)
    expected_change = current.change_id if current else None
    if edit is not None and draft_change_id != expected_change:
        raise ConflictError(
            "Someone updated this requirement. Reopen the working draft and try again."
        )
    evidence = await ArtifactEvidenceService.load(
        session,
        principal,
        system_id,
        None,
        storage,
        artifact_kind=REQUIREMENTS_SPEC.input_kind,
        output_kind=REQUIREMENTS_SPEC.kind,
    )
    if evidence.prior is None or evidence.prior.artifact_id != artifact_id:
        raise ConflictError("A newer version is available. Open it to continue.")
    baseline = (await _baseline_items(session, artifact, evidence)).get(requirement_id)
    if baseline is None:
        raise NotFoundError("Requirement not found in this version.")
    found = re.search(_story_pattern(requirement_id), evidence.prior.source.content)
    if found is None:
        raise NotFoundError("Requirement not found in this version.")
    original = found.group()
    if current is not None:
        if current.context_object_id != evidence.object_id:
            raise ConflictError(
                "The approved Context changed. Reopen Requirements before editing."
            )
        if current.item.get("original_title", baseline.title) != baseline.title:
            raise ConflictError(
                "This requirement was renamed. Reopen it before editing."
            )
        story = current.section
        target = _staged_item(current)
    else:
        story, target = original, baseline
    await session.commit()
    if edit is not None:
        rendered = _render_edit(story, (target,), target, edit)
        section, proposed = rendered.markdown, rendered.work_items[0]
    else:
        assert provider is not None
        section, proposed, _ = await generate_requirement_replacement(
            provider, evidence, requirement_id, story, note
        )
        if proposed == target:
            raise ConflictError("This feedback did not change the requirement.")
    await _base(session, principal, system_id, artifact_id, write=True, lock=True)
    await _require_idle(
        session, system_id, evidence.system_version_id, requirements_only=True
    )
    titles = await requirement_titles(
        session, evidence.system_version_id, {artifact.artifact_revision}
    )
    if titles.get(artifact.artifact_revision, {}).get(requirement_id) != baseline.title:
        raise ConflictError("This requirement was renamed. Reopen it before editing.")
    current = await session.get(RequirementDraftItem, key, populate_existing=True)
    if (current.change_id if current else None) != expected_change:
        if (
            request_id is not None
            and current is not None
            and current.feedback_id == request_id
        ):
            return _summary(current)
        raise ConflictError(
            "Someone updated this requirement. Reopen the working draft and try again."
        )
    _, context_object = await approved_input(
        session, system_id, evidence.system_version_id, REQUIREMENTS_SPEC.input_kind
    )
    if context_object.id != evidence.object_id:
        raise ConflictError("The approved Context changed while you were editing.")
    row = current or RequirementDraftItem(
        artifact_id=artifact_id, requirement_id=requirement_id
    )
    row.change_id = uuid4()
    row.context_object_id = context_object.id
    row.feedback_id = request_id
    row.edited_by_id = principal.user_id
    row.summary = note
    row.section = section.rstrip() + "\n\n"
    row.item = {
        **asdict(proposed),
        "original_title": baseline.title,
        "title_only": (
            edit is not None
            and proposed.title != baseline.title
            and proposed == replace(baseline, title=proposed.title)
            and section.partition("\n")[2].rstrip()
            == original.partition("\n")[2].rstrip()
        ),
    }
    session.add(row)
    if edit is not None:
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type="requirements.working_draft_edited",
                subject_type="artifact",
                subject_id=artifact_id,
                correlation_id=row.change_id,
            )
        )
    await session.commit()
    return _summary(row)


async def _require_idle(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    *,
    requirements_only: bool = False,
) -> None:
    """Block edits while a conflicting workflow run is queued or running."""
    query = select(AgentRun.id).where(
        AgentRun.system_id == system_id,
        AgentRun.system_version_id == version_id,
        AgentRun.status.in_(("queued", "running")),
        AgentRun.action != "chat",
    )
    if requirements_only:
        query = query.where(
            AgentRun.action.in_(("start_requirements", "revise_requirements"))
        )
    if await session.scalar(query.limit(1)):
        raise ConflictError(
            "Wait for the current project action to finish and try again."
        )


async def queue_working_draft_review(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    correlation_id: UUID,
    *,
    expected_changes: set[UUID] | None = None,
) -> AgentRunSubmissionResponse | RequirementTitlesResponse:
    """Queue one reviewable version for all staged edits on the specified base."""
    from core.v1.services.agents.jobs.service import AgentRunService

    scope, artifact = await _base(
        session, principal, system_id, artifact_id, write=True, lock=True
    )
    version_id = artifact.introduced_in_version_id
    changes = await _changes(session, artifact_id)
    if expected_changes is not None and expected_changes != {
        change.change_id for change in changes
    }:
        raise ConflictError(
            "The working draft changed. Review the current changes before submitting."
        )
    view_key = f"{REQUIREMENT_DRAFT_VIEW_PREFIX}{artifact_id}"
    thread = await session.scalar(
        select(Conversation).where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Conversation.view_key == view_key,
        )
    )
    if thread:
        previous_run = await session.scalar(
            select(AgentRun)
            .where(
                AgentRun.conversation_id == thread.id,
                AgentRun.action == "start_requirements",
                AgentRun.status.in_(("queued", "running")),
            )
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        if previous_run is not None:
            return AgentRunSubmissionResponse.model_validate(
                {
                    **(
                        await AgentRunService.read(
                            session, principal, system_id, previous_run.id
                        )
                    ).model_dump(),
                    "reused": True,
                }
            )
    if not changes:
        raise ConflictError("Apply a change to the working draft first.")
    if scope.system.current_stage != LifecycleStage.REQUIREMENTS:
        await approved_input(session, system_id, version_id, REQUIREMENTS_SPEC.kind)
    _, context_object = await approved_input(
        session, system_id, version_id, REQUIREMENTS_SPEC.input_kind
    )
    if any(change.context_object_id != context_object.id for change in changes):
        raise ConflictError(
            "The approved Context changed. Review the working draft before submitting."
        )
    if all(change.item.get("title_only") for change in changes):
        async with session.begin_nested() as batch:
            for change in changes:
                if not await rename_requirement(
                    session,
                    principal,
                    artifact,
                    change.requirement_id,
                    change.item["original_title"],
                    change.item["title"],
                    correlation_id,
                    from_draft=True,
                ):
                    await batch.rollback()
                    break
            else:
                for change in changes:
                    await session.delete(change)
            saved = batch.is_active
        if saved:
            await session.commit()
            return RequirementTitlesResponse(
                artifact_id=artifact_id,
                renamed=[change.requirement_id for change in changes],
            )
    await _require_idle(session, system_id, version_id)
    scope.system.current_stage = LifecycleStage.REQUIREMENTS
    await session.flush()
    if thread is None:
        thread = await ConversationService.create(
            session,
            principal,
            system_id,
            version_id,
            ConversationCreateRequest(
                stage_key=LifecycleStage.REQUIREMENTS, view_key=view_key
            ),
            correlation_id,
            commit=False,
        )
    response = await AgentRunService.submit(
        session,
        principal,
        system_id,
        StartRequirementsAction(action="start_requirements", conversation_id=thread.id),
        correlation_id,
        commit=False,
    )
    await session.commit()
    return response


async def publish_working_draft(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    correlation_id: UUID,
) -> RequirementsArtifactResponse:
    """Persist the batch through the normal review gate with fresh approvals."""
    _, artifact = await _base(
        session, principal, system_id, artifact_id, write=True, lock=True
    )
    spec = REQUIREMENTS_SPEC
    evidence = await ArtifactEvidenceService.load(
        session,
        principal,
        system_id,
        conversation_id,
        storage,
        artifact_kind=spec.input_kind,
        output_kind=spec.kind,
    )
    if evidence.prior is None or evidence.prior.artifact_id != artifact_id:
        raise ConflictError("The working draft is based on an earlier version.")
    changes = await _changes(session, artifact_id)
    if not changes or any(
        change.context_object_id != evidence.object_id for change in changes
    ):
        raise ConflictError("The working draft is unavailable or its Context changed.")
    items = await _baseline_items(session, artifact, evidence)
    items.update({change.requirement_id: _staged_item(change) for change in changes})
    rendered = RenderedDeliverable(
        markdown=_merge_sections(evidence.prior.source.content, changes),
        message_body=f"Submitted {len(changes)} requirement changes for review.",
        work_items=tuple(items.values()),
    )
    handle = await ExecutionService.start(
        session,
        system_id=system_id,
        system_version_id=evidence.system_version_id,
        run_type=spec.kind,
        agent_key="requirements_working_draft",
        step_key="submit",
        input_hash=evidence.fingerprint,
        source_selection_text=str(artifact_id),
        thread_id=str(conversation_id),
        model_name="working-draft",
        prompt_version="working-draft-v1",
        correlation_id=correlation_id,
    )
    try:
        staged = await GeneratedArtifactService.stage_markdown(
            storage, rendered.markdown, session=session, handle=handle
        )
    except BaseException:
        await fail_staging(session, handle)
        raise
    submitted_ids = {change.requirement_id: change.change_id for change in changes}

    async def check_snapshot(_artifact_id: UUID) -> None:
        """Reject publishing if staged changes differ from the rendered snapshot."""
        current = await _changes(session, artifact_id)
        if {
            change.requirement_id: change.change_id for change in current
        } != submitted_ids:
            raise ConflictError(
                "The working draft changed during submission. Try again."
            )

    return await ArtifactPersistence.persist(
        session,
        principal,
        system_id,
        conversation_id,
        evidence,
        rendered,
        staged,
        storage,
        handle,
        artifact_kind=spec.kind,
        filename=spec.filename,
        gate_key=spec.gate_key,
        approval_roles=spec.roles,
        event_type="requirements.working_draft_submitted",
        correlation_id=correlation_id,
        before_commit=check_snapshot,
        result=AIResult(
            output=None,
            provider="working-draft",
            model="working-draft",
            input_token_count=None,
            output_token_count=None,
            latency_ms=0,
            response_hash=staged.stored_object.checksum_sha256,
        ),
    )
