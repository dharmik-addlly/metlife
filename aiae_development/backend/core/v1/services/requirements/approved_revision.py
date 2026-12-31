"""Add or revise one requirement from a saved stakeholder request.

The change creates a new baseline while retaining the previous version for review.
"""

import re
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
    StructuredOutput,
)
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import (
    add_feedback,
    latest_artifact,
    require_current,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    require_current_draft,
)
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import fail_provider, fail_staging
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.review_draft import require_editable_requirements
from core.v1.services.requirements.answer_batch import revise_answers, submitted_answers
from core.v1.services.requirements.baseline_contract import (
    context_has_no_open_items,
    require_no_new_owner_decisions,
    scenario_heading_ids,
)
from core.v1.services.requirements.generation_service import (
    RequirementsGenerationService,
)
from core.v1.services.requirements.generation_specs import REQUIREMENTS_SPEC
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.revision_questions import (
    linked_answer,
)
from core.v1.services.requirements.story_generation import generate_chunk
from core.v1.services.requirements.story_revision import _story
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.agent_run import AgentRunSubmissionResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import ConversationCreateRequest
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
    StartRequirementsAction,
)
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    ArtifactChangeRequest,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    WorkItem,
)
from utils.v1.constant import REQUIREMENT_CHANGE_VIEW_PREFIX
from utils.v1.enum import ApprovalStatus, LifecycleStage, MessageKind, MessageSenderType
from utils.v1.errors import (
    ConflictError,
    NotFoundError,
    ProviderUnavailableError,
)
from utils.v1.section_access import require_section_editor

REQUIREMENT_DRAFT_STAGES = {
    LifecycleStage.REQUIREMENTS,
    LifecycleStage.DATA_DESIGN,
    LifecycleStage.SOLUTION_DESIGN,
    LifecycleStage.TEST_CASES,
    LifecycleStage.INTERACTIVE_PROTOTYPE,
    LifecycleStage.SYNTHETIC_DATA,
    LifecycleStage.PLANNING,
    LifecycleStage.BUILD,
    LifecycleStage.TEST,
}
_PROMPT_VERSION = "requirement-change-proposal-v3"


class ExistingOutcome(StructuredOutput):
    """Cite an outcome already specified in the current baseline."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    evidence: str = Field(min_length=1)


class RequirementAddition(StructuredOutput):
    """Either a distinct new story or evidence that the baseline covers the request."""

    requirement: RequirementOutput | None
    covered_by: list[ExistingOutcome]


@dataclass(frozen=True)
class CoveredAddition:
    """Carry a verified no-op back to the change worker without a placeholder story."""

    result: AIResult[RequirementAddition]


def _requested_item(comment: str) -> tuple[str | None, str]:
    """Extract the target requirement ID and actionable note from saved feedback."""
    match = re.fullmatch(
        r"(REQ-[0-9]{3,}|New requirement) · (.+)", comment, flags=re.DOTALL
    )
    if match is None:
        raise ConflictError("Select an individual requirement before creating a draft.")
    return (None if match[1] == "New requirement" else match[1]), match[2]


def _story_pattern(requirement_id: str) -> str:
    """Match one requirement section up to the next requirement heading."""
    return rf"(?m)^## {re.escape(requirement_id)} · [^\n]+\n[\s\S]*?(?=^## |\Z)"


def _check_addition(output: RequirementAddition, baseline: str) -> None:
    """Accept only complete, exact evidence from the named story's specified rules."""
    seen = set()
    if output.requirement is None and output.covered_by:
        for proof in output.covered_by:
            sections = re.findall(_story_pattern(proof.requirement_id), baseline)
            if len(sections) != 1 or proof.requirement_id in seen:
                break
            block = (
                sections[0].removeprefix("## ").partition("\n- **Proposed change:**")[0]
            )
            try:
                story = _story(block, proof.requirement_id)
            except ValueError, KeyError, IndexError:
                break
            outcomes = {
                d.detail
                for d in story.implementation_details
                if d.status == "specified"
            }
            outcomes.update(
                s.then
                for s in story.acceptance_scenarios
                if s.coverage_status == "specified"
            )
            if proof.evidence not in outcomes:
                break
            seen.add(proof.requirement_id)
        else:
            return
    elif output.requirement is not None and not output.covered_by:
        return
    error = ProviderUnavailableError("provider_invalid_response")
    error.detail = (
        "Return either one new requirement or distinct existing IDs with an exact "
        "specified implementation detail or Then outcome for each."
    )
    raise error


async def generate_requirement_replacement(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    requirement_id: str,
    story: str,
    requested_change: str,
    *,
    addition_id: UUID | None = None,
    answer_revision: bool = False,
) -> tuple[str, WorkItemDraft, AIResult] | CoveredAddition:
    """Render one new or revised story and verify the assigned identifier."""
    instruction = (
        render_prompt(
            "requirements/approved_revision_messages", "draft_added_requirement"
        )
        if addition_id
        else render_prompt(
            "requirements/approved_revision_messages",
            "draft_one_requirement_for_human_review_the",
        )
    )
    scenario_ids = scenario_heading_ids(story, requirement_id)
    closed_context = context_has_no_open_items((evidence.source,))

    def validate(item: BaseModel) -> None:
        """Verify story format, requirement identity and acceptance scenario IDs."""
        if addition_id:
            assert evidence.prior and isinstance(evidence.prior.source.content, str)
            addition = RequirementAddition.model_validate(item)
            _check_addition(addition, evidence.prior.source.content)
            if addition.requirement is None:
                return
            item = addition.requirement
        if (
            not isinstance(item, RequirementOutput)
            or item.requirement_id != requirement_id
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = f"Return one requirement with ID {requirement_id}."
            raise error
        RequirementsRenderer._require_story_format(item.description)
        identifiers = [case.scenario_id for case in item.acceptance_scenarios]
        RequirementsRenderer._require_unique(identifiers)
        if not addition_id and set(identifiers) != set(scenario_ids):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = "Return these scenario IDs exactly once: " + ", ".join(
                scenario_ids
            )
            raise error
        if any(not key.startswith(f"{requirement_id}-SC-") for key in identifiers):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = f"Use {requirement_id}-SC- as the scenario ID prefix."
            raise error
        if closed_context:
            require_no_new_owner_decisions(stories=(item,))

    brief = (
        render_prompt(
            "requirements/approved_revision_messages",
            "new_requirement_brief",
            requirement_id=requirement_id,
            requested_change=requested_change,
        )
        if addition_id
        else render_prompt(
            "requirements/approved_revision_messages",
            "target_requirement",
            story=f"Assigned scenario IDs: {', '.join(scenario_ids)}\n\n{story}",
            requested_change=requested_change,
        )
    )
    result = await generate_chunk(
        provider,
        AIRequest(
            system_instruction=instruction,
            messages=(
                *(evidence.decision_messages if answer_revision else ()),
                AIMessage(role="user", text=brief),
            ),
            sources=(
                (evidence.source, evidence.prior.source)
                if addition_id and evidence.prior
                else (evidence.source,)
            ),
            response_schema=RequirementAddition if addition_id else RequirementOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=_PROMPT_VERSION,
            thinking_level=(
                gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
                if not closed_context or len(scenario_ids) > 24
                else gemini_config.GEMINI_DESIGN_THINKING_LEVEL
            ),
        ),
        validate=validate,
    )
    item = result.output.requirement if addition_id else result.output
    if item is None:
        return CoveredAddition(result)
    original_source = re.search(
        r"(?m)^- \*\*Evidence:\*\* \[Conversation change request \| ([0-9a-f-]+)\]$",
        story,
    )
    updated = RequirementsRenderer.requirements(
        RequirementsBaselineOutput(
            requirements=[item], assumptions=[], open_questions=[]
        ),
        evidence,
        change_request_id=str(addition_id)
        if addition_id
        else original_source[1]
        if original_source
        else None,
    )
    replacement = re.search(_story_pattern(requirement_id), updated.markdown)
    assert replacement is not None
    revised_story = replacement.group().rstrip()
    if not addition_id and not answer_revision:
        note = " ".join(requested_change.split())
        revised_story += f"\n\n- **Proposed change:** {note}"
    return (
        f"{revised_story}\n\n",
        updated.work_items[0],
        result,
    )


async def queue_requirement_change(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    request_id: UUID,
    correlation_id: UUID,
    *,
    commit: bool = True,
) -> AgentRunSubmissionResponse:
    """Send one saved follow-up for a separate draft review."""
    from core.v1.services.agents.jobs.service import AgentRunService

    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    version_id = scope.system.working_version_id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, for_update=True
    )
    if scope.system.working_version_id != version_id:
        raise ConflictError(
            "The working version changed. Reopen Requirements and try again."
        )
    require_section_editor(scope, principal, "requirement_baseline")

    follow_up = await session.get(ArtifactChangeRequest, request_id)
    if follow_up is None or follow_up.artifact_id != artifact_id:
        raise NotFoundError("Requirement change request not found.")
    requirement_id, _ = _requested_item(follow_up.comment)
    view_key = f"{REQUIREMENT_CHANGE_VIEW_PREFIX}{request_id}"
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.system_id == system_id,
            Conversation.system_version_id == version_id,
            Conversation.view_key == view_key,
        )
    )
    last_run = None
    if conversation is not None:
        last_run = await session.scalar(
            select(AgentRun)
            .where(
                AgentRun.conversation_id == conversation.id,
                AgentRun.action == "start_requirements",
            )
            .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
            .limit(1)
        )
        if last_run and last_run.status not in {"failed", "cancelled"}:
            return AgentRunSubmissionResponse.model_validate(
                {
                    **(
                        await AgentRunService.read(
                            session, principal, system_id, last_run.id
                        )
                    ).model_dump(),
                    "reused": True,
                }
            )

    artifact = await latest_artifact(
        session, system_id, version_id, REQUIREMENTS_SPEC.kind
    )
    if artifact.id != artifact_id:
        raise ConflictError("Open the latest requirements before drafting a change.")
    await require_editable_requirements(session, artifact_id)
    if scope.system.current_stage != LifecycleStage.REQUIREMENTS:
        await approved_input(session, system_id, version_id, REQUIREMENTS_SPEC.kind)
    if requirement_id is not None and not await session.scalar(
        select(WorkItem.id).where(
            WorkItem.system_version_id == version_id,
            WorkItem.item_type == "requirement",
            WorkItem.item_revision == artifact.artifact_revision,
            WorkItem.item_key == requirement_id,
        )
    ):
        raise NotFoundError("Requirement not found in the linked version.")
    running = await session.scalar(
        select(AgentRun.id)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == version_id,
            AgentRun.action != "chat",
            AgentRun.status.in_(("queued", "running")),
        )
        .limit(1)
    )
    if running is not None:
        raise ConflictError(
            "Wait for the active project run to finish before revising."
        )
    if conversation is None:
        if scope.system.current_stage not in REQUIREMENT_DRAFT_STAGES:
            raise ConflictError("This project stage cannot reopen Requirements.")
        previous_stage = scope.system.current_stage
        scope.system.current_stage = LifecycleStage.REQUIREMENTS
        await session.flush()
        thread = await ConversationService.create(
            session,
            principal,
            system_id,
            version_id,
            ConversationCreateRequest(
                stage_key=LifecycleStage.REQUIREMENTS,
                view_key=view_key,
            ),
            correlation_id,
            commit=False,
        )
        conversation_id = thread.id
        await add_feedback(
            session, thread.id, follow_up.requested_by_id, follow_up.comment
        )
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type="requirements.follow_up_draft_started",
                subject_type="artifact",
                subject_id=artifact_id,
                details={
                    "conversation_id": str(thread.id),
                    "previous_stage": previous_stage,
                },
                correlation_id=correlation_id,
            )
        )
    else:
        if scope.system.current_stage != LifecycleStage.REQUIREMENTS:
            raise ConflictError("Requirements are no longer open for this change.")
        conversation_id = conversation.id

    result = await AgentRunService.submit(
        session,
        principal,
        system_id,
        StartRequirementsAction(
            action="start_requirements", conversation_id=conversation_id
        ),
        correlation_id,
        commit=False,
    )
    if commit:
        await session.commit()
    return result


async def _save_covered_addition(
    session: AsyncSession,
    principal: CurrentPrincipal,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
    handle: ExecutionHandle,
    result: AIResult[RequirementAddition],
) -> str:
    """Record the answer without changing any artifact, approval or downstream work."""
    assert evidence.prior
    system, thread = await SystemVersionLockService.lock_artifact_scope(
        session,
        workspace_id=principal.workspace_id,
        system_id=handle.system_id,
        version_id=evidence.system_version_id,
        conversation_id=conversation_id,
    )
    require_current(system, thread)
    await require_current_draft(
        session,
        system.id,
        evidence.system_version_id,
        REQUIREMENTS_SPEC.kind,
        evidence.prior.artifact_id,
    )
    current = await ArtifactEvidenceService.current_fingerprint(
        session,
        system.id,
        evidence.system_version_id,
        conversation_id,
        evidence.source.category,
    )
    if current != evidence.fingerprint:
        raise ConflictError("Requirements inputs changed during the comparison.")

    # Only restore the stage saved for this thread and this exact starting artifact.
    previous = await session.scalar(
        select(AuditEvent.details["previous_stage"].as_string()).where(
            AuditEvent.system_id == system.id,
            AuditEvent.event_type == "requirements.follow_up_draft_started",
            AuditEvent.subject_id == evidence.prior.artifact_id,
            AuditEvent.details["conversation_id"].as_string() == str(conversation_id),
        )
    )
    if previous and previous != LifecycleStage.REQUIREMENTS:
        approved, _ = await approved_input(
            session, system.id, evidence.system_version_id, REQUIREMENTS_SPEC.kind
        )
        if approved.id != evidence.prior.artifact_id:
            raise ConflictError("Requirements approval changed during the comparison.")
        system.current_stage = LifecycleStage(previous)
    ids = ", ".join(p.requirement_id for p in result.output.covered_by)
    body = f"Already covered by {ids}. No new requirement was added."
    sequence = await session.scalar(
        select(func.max(Message.sequence_no)).where(
            Message.conversation_id == conversation_id
        )
    )
    message = Message(
        conversation_id=conversation_id,
        generated_by_execution_id=handle.id,
        sender_type=MessageSenderType.AGENT,
        sequence_no=(sequence or 0) + 1,
        body=body,
        message_kind=MessageKind.AGENT_RESPONSE,
    )
    session.add(message)
    await session.flush()
    await ExecutionService.complete(
        session, handle, result, checkpoint_id=message.id, result_summary=body
    )
    await ExecutionService.commit_result(session, handle, message.id)
    return body


async def generate_requirement_change(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    request_id: UUID,
    provider: AIProvider,
    storage: ArtifactStorage,
    correlation_id: UUID,
    *,
    progress: ProgressReporter | None = None,
) -> RequirementsArtifactResponse | None:
    """Add or replace one story while preserving the rest of the baseline."""
    scope = await ConversationScopeService.load_visible(
        session,
        principal,
        system_id,
        conversation_id=conversation_id,
    )
    require_section_editor(scope, principal, "requirement_baseline")
    follow_up = await session.get(ArtifactChangeRequest, request_id)
    if follow_up is None:
        raise NotFoundError("Requirement change request not found.")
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
    if evidence.prior is None:
        raise ConflictError("The requirements changed. Open the latest version.")
    artifact = await session.get(Artifact, evidence.prior.artifact_id)
    assert artifact is not None
    await require_editable_requirements(session, artifact.id)
    comment = follow_up.comment
    if artifact.id != follow_up.artifact_id:
        feedback = await session.scalar(
            select(Approval.comment)
            .join(Execution, Execution.output_artifact_id == Approval.subject_id)
            .where(
                Approval.subject_id == artifact.id,
                Approval.gate_key == spec.gate_key,
                Approval.status == ApprovalStatus.CHANGES_REQUESTED,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
                Execution.thread_id == str(conversation_id),
            )
        )
        if feedback is None:
            raise ConflictError(
                "Request changes on the latest draft before revising it."
            )
        if not re.match(r"(REQ-[0-9]{3,}|New requirement) · ", feedback):
            return await RequirementsGenerationService.generate_requirements(
                session,
                principal,
                system_id,
                conversation_id,
                provider,
                storage,
                correlation_id,
                progress=progress,
            )
        comment = feedback
    requirement_id, requested_change = _requested_item(comment)
    existing = evidence.prior.source.content
    assert isinstance(existing, str)
    addition = requirement_id is None
    if requirement_id is None:
        # Keep identifiers stable across every saved revision, not just the latest.
        keys = await session.scalars(
            select(WorkItem.item_key)
            .where(
                WorkItem.system_version_id == evidence.system_version_id,
                WorkItem.item_type == "requirement",
            )
            .distinct()
        )
        highest = max(
            (int(key[4:]) for key in keys if re.fullmatch(r"REQ-[0-9]{3,}", key)),
            default=0,
        )
        requirement_id = f"REQ-{highest + 1:03d}"
    story = None if addition else re.search(_story_pattern(requirement_id), existing)
    if not addition and story is None:
        raise NotFoundError("The requested requirement could not be found.")
    rows = await session.scalars(
        select(WorkItem)
        .where(
            WorkItem.system_version_id == evidence.system_version_id,
            WorkItem.item_revision == artifact.artifact_revision,
            WorkItem.item_type == "requirement",
        )
        .order_by(WorkItem.item_key)
    )
    reference = f"[{evidence.source.display_name} | {evidence.artifact_id}]"
    drafts = tuple(
        WorkItemDraft(
            item_type="requirement",
            item_key=row.item_key,
            title=row.title,
            description=row.description,
            acceptance_criteria=row.acceptance_criteria,
            references=(reference,),
        )
        for row in rows
    )
    handle = await ExecutionService.start(
        session,
        system_id=system_id,
        system_version_id=evidence.system_version_id,
        run_type=spec.kind,
        agent_key="requirement_change_proposal",
        step_key="generate",
        input_hash=evidence.fingerprint,
        source_selection_text=str(artifact.id),
        thread_id=str(conversation_id),
        model_name=gemini_config.GEMINI_MODEL,
        prompt_version=_PROMPT_VERSION,
        correlation_id=correlation_id,
    )
    report_progress(
        progress,
        stage="requirements",
        step="revising",
        message="Drafting the new requirement."
        if addition
        else f"Updating {requirement_id}.",
    )
    try:
        saved = None
        if not addition and "## Open questions\n\n- " in existing:
            saved = await linked_answer(session, artifact, follow_up)
        if saved:
            answers = submitted_answers(
                saved, artifact.artifact_revision, artifact.id, existing
            )

            async def write(
                key: str, original: str, change: str
            ) -> tuple[str, WorkItemDraft, AIResult]:
                """Revise one story using the saved answers assigned to it."""
                return await generate_requirement_replacement(
                    provider, evidence, key, original, change, answer_revision=True
                )

            rendered, result = await revise_answers(
                provider, evidence, existing, drafts, answers, write
            )
        else:
            generated = await generate_requirement_replacement(
                provider,
                evidence,
                requirement_id,
                story.group() if story else "",
                requested_change,
                addition_id=follow_up.id if addition else None,
            )
            if isinstance(generated, CoveredAddition):
                body = await _save_covered_addition(
                    session,
                    principal,
                    conversation_id,
                    evidence,
                    handle,
                    generated.result,
                )
                report_progress(
                    progress,
                    stage="requirements",
                    step="already_covered",
                    message=body,
                    status="completed",
                )
                return None
            section, proposed, result = generated
            if addition:
                after_stories = re.search(r"(?m)^## (?!REQ-[0-9]{3,} · )", existing)
                insert_at = after_stories.start() if after_stories else len(existing)
                separator = "" if existing[:insert_at].endswith("\n\n") else "\n\n"
                rendered = RenderedDeliverable(
                    markdown=existing[:insert_at]
                    + separator
                    + section
                    + existing[insert_at:],
                    message_body=f"Added {requirement_id} · {proposed.title}.",
                    work_items=(*drafts, proposed),
                )
            else:
                original = next(
                    (row for row in drafts if row.item_key == requirement_id), None
                )
                if original is None or proposed == original:
                    raise ConflictError(
                        "AIAE did not produce a change to the requested requirement."
                    )
                assert story is not None
                markdown = existing[: story.start()] + section + existing[story.end() :]
                rendered = RenderedDeliverable(
                    markdown=markdown,
                    message_body=f"Updated {requirement_id}.",
                    work_items=tuple(
                        proposed if row.item_key == requirement_id else row
                        for row in drafts
                    ),
                )
    except BaseException as exc:
        await fail_provider(session, handle, exc)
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
        event_type="requirements.follow_up_draft_created",
        correlation_id=correlation_id,
        result=result,
    )
