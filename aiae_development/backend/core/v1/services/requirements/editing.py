"""Save a human-authored revision of the current Requirements draft.

Apply explicit story and scenario changes while retaining evidence and protecting
against concurrent review changes.
"""

import re
from dataclasses import replace
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import latest_artifact
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_queries import requirement_titles
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import fail_staging
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.review_draft import require_editable_requirements
from core.v1.services.requirements.generation_specs import REQUIREMENTS_SPEC
from core.v1.services.requirements.title_edits import rename_requirement
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
    RequirementTitlesResponse,
)
from model.database.v1 import AgentRun, Approval, Execution, WorkItem
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.section_access import require_section_editor


class ScenarioEdit(StrictRequest):
    """Edit the facts of an existing acceptance scenario."""

    scenario_id: str = Field(pattern=r"^REQ-[0-9]{3,}-SC-[0-9]{2,}$")
    given: str = Field(min_length=1, max_length=2000, pattern=r"^[^\r\n]+$")
    when: str = Field(min_length=1, max_length=2000, pattern=r"^[^\r\n]+$")
    then: str = Field(min_length=1, max_length=2000, pattern=r"^[^\r\n]+$")


class RequirementEdit(StrictRequest):
    """Revise one requirement and retain its identity and evidence."""

    title: str = Field(min_length=1, max_length=240, pattern=r"^[^\r\n]+$")
    original_title: str | None = Field(default=None, max_length=240)
    priority: Literal["must", "should", "could", "wont", "decision_required"]
    description: str = Field(min_length=1, max_length=2000, pattern=r"^[^\r\n]+$")
    scenarios: list[ScenarioEdit] = Field(default_factory=list, max_length=100)

    @field_validator("scenarios")
    @classmethod
    def unique_scenarios(cls, scenarios: list[ScenarioEdit]) -> list[ScenarioEdit]:
        """Reject requests that try to edit the same scenario ID twice."""
        if len({scenario.scenario_id for scenario in scenarios}) != len(scenarios):
            raise ValueError("Each acceptance scenario may be edited once.")
        return scenarios


def _edit_scenarios(criteria: str, edits: list[ScenarioEdit]) -> str:
    """Apply each scenario edit to its existing heading and formatted text."""
    for edit in edits:
        pattern = (
            rf"(?m)^### {re.escape(edit.scenario_id)} · [^\n]*\n[\s\S]*?(?=^### |\Z)"
        )

        def apply(match: re.Match[str], edit: ScenarioEdit = edit) -> str:
            """Replace matching scenario fields without moving section boundaries."""
            block = match.group()
            for label in ("Given", "When", "Then"):
                line = f"- **{label}:** {getattr(edit, label.lower())}"
                block, count = re.subn(
                    rf"(?m)^- \*\*{label}:\*\* [^\n]+",
                    lambda _, value=line: value,
                    block,
                )
                if count != 1:
                    raise ConflictError("This acceptance scenario could not be edited.")
            return block

        criteria, count = re.subn(pattern, apply, criteria)
        if count != 1:
            raise BadRequestError(f"Unknown acceptance scenario: {edit.scenario_id}.")
    return criteria


def _edited_item(target: WorkItemDraft, edit: RequirementEdit) -> WorkItemDraft:
    """Compare the complete edited item, including any scenario replacements."""
    if edit.original_title is not None and edit.original_title != target.title:
        raise ConflictError("This requirement was renamed. Reopen it before editing.")
    before, separator, after = target.description.partition(
        "\nImplementation details:\n"
    )
    if not separator or not before.startswith("Type: ") or before.count("\n") < 2:
        raise ConflictError("This requirement uses an unsupported draft format.")
    kind = before.split("\n", 1)[0]
    criteria = _edit_scenarios(target.acceptance_criteria, edit.scenarios)
    updated = replace(
        target,
        title=edit.title,
        description=(
            f"{kind}\nPriority: {edit.priority}\n{edit.description}{separator}{after}"
        ),
        acceptance_criteria=criteria,
    )
    if updated == target:
        raise BadRequestError("Change at least one field before saving.")
    return updated


def _render_edit(
    markdown: str,
    drafts: tuple[WorkItemDraft, ...],
    target: WorkItemDraft,
    edit: RequirementEdit,
) -> RenderedDeliverable:
    """Replace the selected story and regenerate its structured review item."""
    updated = _edited_item(target, edit)
    criteria = updated.acceptance_criteria

    def update_section(match: re.Match[str]) -> str:
        """Render the selected requirement with the edited story and scenarios."""
        section = match.group()
        description = re.compile(
            r"(?m)^- \*\*Description:\*\* [\s\S]*?(?=^- \*\*Evidence:\*\*)"
        )
        section, count = description.subn(
            lambda _: f"- **Description:** {edit.description}\n", section
        )
        if count != 1 or target.acceptance_criteria not in section:
            raise ConflictError("The saved requirement and acceptance criteria differ.")
        section = section.replace(target.acceptance_criteria, criteria, 1)
        if target.description.splitlines()[1] != f"Priority: {edit.priority}":
            section = re.sub(r"(?m)^- \*\*AIAE recommendation:\*\* .*\n", "", section)
        section = re.sub(
            r"(?m)^- \*\*Priority:\*\* [^\n]+",
            lambda _: f"- **Priority:** {edit.priority}",
            section,
            count=1,
        )
        return f"## {target.item_key} · {edit.title}\n" + section.partition("\n")[2]

    markdown, count = re.subn(
        rf"(?m)^## {re.escape(target.item_key)} · [^\n]+\n[\s\S]*?(?=^## |\Z)",
        update_section,
        markdown,
    )
    if count != 1:
        raise ConflictError("The saved requirement could not be found in this version.")
    if len(markdown.encode()) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
        raise BadRequestError("The edited baseline is too large to save.")
    return RenderedDeliverable(
        markdown=markdown,
        message_body=(
            f"Updated {target.item_key} · {edit.title}. "
            "The new baseline is ready for review."
        ),
        work_items=tuple(
            updated if item.item_key == target.item_key else item for item in drafts
        ),
    )


async def edit_requirement(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    requirement_id: str,
    edit: RequirementEdit,
    storage: ArtifactStorage,
    correlation_id: UUID,
) -> RequirementsArtifactResponse | RequirementTitlesResponse:
    """Save a title edit or create a reviewable version for substantive changes."""
    spec = REQUIREMENTS_SPEC
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    require_section_editor(scope, principal, spec.kind)
    version_id = scope.system.working_version_id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    artifact = await latest_artifact(session, system_id, version_id, spec.kind)
    if artifact.id != artifact_id:
        raise ConflictError(
            "Requirements have a newer version. Open it before editing."
        )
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
    revision = artifact.artifact_revision
    rows = await session.scalars(
        select(WorkItem)
        .where(
            WorkItem.system_version_id == version_id,
            WorkItem.item_type == "requirement",
            WorkItem.item_revision == revision,
        )
        .order_by(WorkItem.item_key)
    )
    drafts = tuple(
        WorkItemDraft(
            item_type=row.item_type,
            item_key=row.item_key,
            title=row.title,
            description=row.description,
            acceptance_criteria=row.acceptance_criteria,
            references=(),
        )
        for row in rows
    )
    target = next((item for item in drafts if item.item_key == requirement_id), None)
    if target is None:
        raise NotFoundError("Requirement not found in this version.")
    if _edited_item(target, edit) == replace(target, title=edit.title):
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        current = await ConversationScopeService.load_visible(
            session, principal, system_id, for_update=True
        )
        require_section_editor(current, principal, spec.kind)
        if current.system.working_version_id != version_id:
            raise ConflictError("The project version changed. Reopen Requirements.")
        if await rename_requirement(
            session,
            principal,
            artifact,
            requirement_id,
            target.title,
            edit.title,
            correlation_id,
        ):
            await session.commit()
            return RequirementTitlesResponse(
                artifact_id=artifact_id, renamed=[requirement_id]
            )

    conversation_id = await session.scalar(
        select(Execution.thread_id)
        .where(Execution.output_artifact_id == artifact_id)
        .order_by(Execution.started_at.desc())
        .limit(1)
    )
    if not conversation_id:
        raise ConflictError("This baseline has no review conversation.")
    conversation_id = UUID(conversation_id)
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
        raise ConflictError(
            "Requirements have a newer version. Open it before editing."
        )
    reference = f"[{evidence.source.display_name} | {evidence.artifact_id}]"
    drafts = tuple(replace(item, references=(reference,)) for item in drafts)
    target = replace(target, references=(reference,))
    rendered = _render_edit(evidence.prior.source.content, drafts, target, edit)
    handle = await ExecutionService.start(
        session,
        system_id=system_id,
        system_version_id=version_id,
        run_type=spec.kind,
        agent_key="manual_requirements_edit",
        step_key="edit",
        input_hash=evidence.fingerprint,
        source_selection_text=str(artifact_id),
        thread_id=str(conversation_id),
        model_name="manual",
        prompt_version="manual",
        correlation_id=correlation_id,
    )
    try:
        staged = await GeneratedArtifactService.stage_markdown(
            storage,
            rendered.markdown,
            session=session,
            handle=handle,
        )
    except BaseException:
        await fail_staging(session, handle)
        raise

    async def check_review_state(_artifact_id: UUID) -> None:
        # Persistence holds the same version lock used by approvals.
        """Recheck the artifact and review state inside the persistence transaction."""
        current = await ConversationScopeService.load_visible(
            session, principal, system_id
        )
        require_section_editor(current, principal, spec.kind)
        titles = await requirement_titles(session, version_id, {revision})
        if titles.get(revision) != {item.item_key: item.title for item in drafts}:
            raise ConflictError("A requirement was renamed. Reopen Requirements.")
        statuses = set(
            await session.scalars(
                select(Approval.status).where(
                    Approval.subject_id == artifact_id,
                    Approval.superseded_by_id.is_(None),
                    Approval.invalidated_at.is_(None),
                )
            )
        )
        running = await session.scalar(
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
        )
        if running or not statuses.intersection(
            {ApprovalStatus.PENDING, ApprovalStatus.CHANGES_REQUESTED}
        ):
            raise ConflictError(
                "Requirements review changed. Reopen the current version to continue."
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
        event_type="requirements.manually_revised",
        correlation_id=correlation_id,
        manually_edited=True,
        before_commit=check_review_state,
        result_summary=f"Requirement {requirement_id} edited by a reviewer.",
        result=AIResult(
            output=None,
            provider="manual",
            model="manual",
            input_token_count=None,
            output_token_count=None,
            latency_ms=0,
            response_hash=staged.stored_object.checksum_sha256,
        ),
    )
