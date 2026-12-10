"""Add or revise one requirement from a saved stakeholder request.

The change creates a new baseline while retaining the previous version for review.
"""

import re
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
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
)
from core.v1.services.conversation.conversation_service import ConversationService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import add_feedback, latest_artifact
from core.v1.services.lifecycle.deliverable import RenderedDeliverable, WorkItemDraft
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import fail_provider, fail_staging
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.requirements.generation_service import (
    RequirementsGenerationService,
)
from core.v1.services.requirements.generation_specs import REQUIREMENTS_SPEC
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_generation import generate_chunk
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
    WorkItem,
)
from utils.v1.constant import REQUIREMENT_CHANGE_VIEW_PREFIX
from utils.v1.enum import ApprovalStatus, LifecycleStage
from utils.v1.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ProviderUnavailableError,
)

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
_PROMPT_VERSION = "requirement-change-proposal-v2"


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


async def generate_requirement_replacement(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    requirement_id: str,
    story: str,
    requested_change: str,
    *,
    addition_id: UUID | None = None,
) -> tuple[str, WorkItemDraft, AIResult]:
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
    scenario_ids = re.findall(
        rf"(?m)^### ({re.escape(requirement_id)}-SC-[0-9]+) ·", story
    )

    def validate(item: BaseModel) -> None:
        """Verify story format, requirement identity and acceptance scenario IDs."""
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
            messages=(AIMessage(role="user", text=brief),),
            sources=(
                (evidence.source, evidence.prior.source)
                if addition_id and evidence.prior
                else (evidence.source,)
            ),
            response_schema=RequirementOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=_PROMPT_VERSION,
            max_output_tokens=gemini_config.GEMINI_CHUNK_MAX_OUTPUT_TOKENS,
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        ),
        validate=validate,
    )
    item = result.output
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
    if not addition_id:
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
    if not set(REQUIREMENTS_SPEC.roles).intersection(scope.system_roles):
        raise AuthorizationError(
            "A Business Owner or Technical Owner must start the draft."
        )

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
) -> RequirementsArtifactResponse:
    """Add or replace one story while preserving the rest of the baseline."""
    scope = await ConversationScopeService.load_visible(
        session,
        principal,
        system_id,
        conversation_id=conversation_id,
    )
    if not set(REQUIREMENTS_SPEC.roles).intersection(scope.system_roles):
        raise AuthorizationError(
            "A Business Owner or Technical Owner must draft the change."
        )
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
        section, proposed, result = await generate_requirement_replacement(
            provider,
            evidence,
            requirement_id,
            story.group() if story else "",
            requested_change,
            addition_id=follow_up.id if addition else None,
        )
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
            rendered = RenderedDeliverable(
                markdown=existing[: story.start()] + section + existing[story.end() :],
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
