"""Save a manual review revision with the usual exact-input and stage checks.

Validate the base artifact and approved inputs, then persist the edited deliverable
with fresh review state.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_records import latest_artifact
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    deliverable_inputs,
    deliverable_stage,
    required_roles,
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
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import (
    AgentRun,
    Approval,
    Artifact,
    Conversation,
    Execution,
    System,
)
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import ApprovalStatus, ConversationStatus, LifecycleStage
from utils.v1.errors import BadRequestError, ConflictError
from utils.v1.section_access import require_section_editor

_REVISIONS = {
    "html_prototype": (
        "prototype",
        "html-prototype.json",
        "manual_prototype_edit",
    ),
    "test_case_baseline": (
        "test_cases",
        "test-case-baseline.md",
        "manual_test_case_edit",
    ),
    "implementation_plan": (
        "implementation_planning",
        "implementation-plan.json",
        "manual_plan_edit",
    ),
}
_STAGES = [
    LifecycleStage.TEST_CASES,
    LifecycleStage.INTERACTIVE_PROTOTYPE,
    LifecycleStage.SYNTHETIC_DATA,
    LifecycleStage.PLANNING,
    LifecycleStage.BUILD,
    LifecycleStage.TEST,
]
_DOWNSTREAM = (
    "html_prototype",
    "synthetic_dataset",
    "implementation_plan",
    "build_candidate",
    "final_test_report",
)


async def save_manual_revision(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    correlation_id: UUID,
    *,
    kind: str,
    action: str,
    render: Callable[[Artifact, ApprovedEvidence], Awaitable[RenderedDeliverable]],
) -> RequirementsArtifactResponse:
    """Persist a new revision and reopen its review when downstream work exists."""
    gate, filename, agent = _REVISIONS[kind]
    roles = required_roles(kind)
    review_stage = deliverable_stage(kind)
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    require_section_editor(scope, principal, kind)
    stage = scope.system.current_stage
    if kind == "html_prototype" and stage != review_stage:
        raise ConflictError("Only a prototype in active review can be edited.")
    if stage not in _STAGES[_STAGES.index(review_stage) :]:
        raise ConflictError("This deliverable cannot be reopened in the current stage.")
    version_id = scope.system.working_version_id
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    artifact = await latest_artifact(session, system_id, version_id, kind)
    if artifact.id != artifact_id:
        raise ConflictError("Open the latest version before making changes.")
    reopened = stage != review_stage
    if kind == "test_case_baseline":
        approved_case = await session.scalar(
            select(Approval.id)
            .where(
                Approval.subject_id == artifact_id,
                Approval.status == ApprovalStatus.APPROVED,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
            )
            .limit(1)
        )
        if reopened or approved_case is not None:
            raise ConflictError(
                "Approved test cases are locked. "
                "Request changes to create a new version."
            )
    if reopened:
        await approved_input(session, system_id, version_id, kind)
    thread_id = await session.scalar(
        select(Execution.thread_id)
        .where(
            Execution.system_id == system_id,
            Execution.output_artifact_id == artifact_id,
        )
        .order_by(Execution.started_at.desc())
        .limit(1)
    )
    if not thread_id:
        raise ConflictError("This version has no review conversation.")
    conversation_id = UUID(thread_id)
    evidence = await ArtifactEvidenceService.load(
        session,
        principal,
        system_id,
        conversation_id,
        storage,
        artifact_kind="requirement_baseline",
        output_kind=kind,
        supplemental_kinds=deliverable_inputs(kind),
        allow_closed_review=reopened,
    )
    if evidence.prior is None or evidence.prior.artifact_id != artifact_id:
        raise ConflictError("Open the latest version before making changes.")
    rendered = await render(artifact, evidence)
    if len(rendered.markdown.encode()) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
        raise BadRequestError("This revision is too large to save.")
    handle = await ExecutionService.start(
        session,
        system_id=system_id,
        system_version_id=version_id,
        run_type=kind,
        agent_key=agent,
        step_key=action,
        input_hash=evidence.fingerprint,
        source_selection_text=str(artifact_id),
        thread_id=thread_id,
        model_name="manual",
        prompt_version="manual",
        correlation_id=correlation_id,
    )
    json_output = filename.endswith(".json")
    stage_artifact = (
        GeneratedArtifactService.stage_json
        if json_output
        else GeneratedArtifactService.stage_markdown
    )
    try:
        staged = await stage_artifact(
            storage, rendered.markdown, session=session, handle=handle
        )
    except BaseException:
        await fail_staging(session, handle)
        raise

    async def prepare_review(system: System, conversation: Conversation) -> None:
        """Recheck the latest revision and reopen the proper stage before saving."""
        await session.refresh(system, with_for_update=True)
        await session.refresh(conversation, with_for_update=True)
        current = await ConversationScopeService.load_visible(
            session, principal, system_id
        )
        require_section_editor(current, principal, kind)
        if system.current_stage != stage:
            raise ConflictError("The review changed. Reopen the current version.")
        active = await session.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.system_id == system_id,
                AgentRun.system_version_id == version_id,
                AgentRun.action != "chat",
                AgentRun.status.in_(("queued", "running")),
            )
            .limit(1)
        )
        if active:
            raise ConflictError(
                "Wait for the active project run before saving this revision."
            )
        if reopened:
            await approved_input(session, system_id, version_id, kind)
            system.current_stage = review_stage
            conversation.stage_key = review_stage
            conversation.status = ConversationStatus.OPEN
            conversation.resolved_at = None
            conversation.resolution_summary = None
            affected = select(Artifact.id).where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind.in_(
                    item
                    for item in _DOWNSTREAM
                    if _STAGES.index(deliverable_stage(item))
                    > _STAGES.index(review_stage)
                ),
            )
            await session.execute(
                update(Approval)
                .where(
                    Approval.system_id == system_id,
                    Approval.system_version_id == version_id,
                    Approval.subject_id.in_(affected),
                    Approval.invalidated_at.is_(None),
                )
                .values(invalidated_at=datetime.now(UTC))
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
        artifact_kind=kind,
        filename=filename,
        gate_key=gate,
        approval_roles=roles,
        event_type=f"{gate}.manually_revised",
        correlation_id=correlation_id,
        manually_edited=True,
        prepare_review=prepare_review,
        media_type="application/json" if json_output else "text/markdown",
        file_extension=".json" if json_output else ".md",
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
