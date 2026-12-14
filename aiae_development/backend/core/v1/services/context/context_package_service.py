"""Generate an immutable Context Package and its Data Owner approval.

The service validates the accepted clarification and source inputs, asks the
provider for structured content and renders the review artifact. Generation, artifact
staging and failure cleanup are committed as one controlled operation.
"""

import asyncio
import logging
from dataclasses import replace
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.decision_evidence import substantive_answer
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.context.context_evidence import (
    ContextEvidence,
    GroundingRecord,
)
from core.v1.services.context.input_fingerprint import (
    InputFingerprint,
)
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.package_revision import revise_package
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    latest_artifact_object,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ContextPackageGenerateRequest,
    ContextPackageResponse,
    SourceUseResponse,
)
from model.api.v1.conversation import MessageResponse
from model.database.v1 import (
    Approval,
    ApprovalInput,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.constant import EVENT_CONTEXT_PACKAGE_CREATED
from utils.v1.enum import (
    ApprovalStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
    SystemStatus,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError

_RUN_TYPE = "context_package"
_AGENT_KEY = "discovery_agent"
DIRECT_CONTEXT_STEP = "context.package.single_review"
_INVALID_RESPONSE_ATTEMPTS = 5
_RESERVED_HEADINGS = {"context package", "source register", "sources and answers"}
logger = logging.getLogger(__name__)


class ContextPackageService:
    """Generate governed Context Packages from approved evidence."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ContextPackageGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        revision: bool = False,
        direct_intake: bool = False,
        replaces_package_id: UUID | None = None,
        refresh_base_id: UUID | None = None,
        refresh_source_id: UUID | None = None,
        progress: ProgressReporter | None = None,
    ) -> ContextPackageResponse:
        """Generate, store, and submit a fresh Context Package for approval."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        prior_object = None
        inherited_inputs = []
        if refresh_base_id is not None:
            base, prior_object = await approved_input(
                session, system_id, conversation.system_version_id, "context_package"
            )
            if (
                base.id != refresh_base_id
                or scope.system.working_version_id != conversation.system_version_id
            ):
                raise ConflictError(
                    "The approved Context changed before the refresh started."
                )
        else:
            ContextPackageService._require_context(scope.system, conversation)
            if revision or replaces_package_id is not None:
                prior = await latest_artifact_object(
                    session,
                    system_id,
                    conversation.system_version_id,
                    "context_package",
                )
                if prior is not None:
                    inherited_inputs = list(
                        await session.scalars(
                            select(ApprovalInput)
                            .join(
                                Approval,
                                ApprovalInput.approval_id == Approval.id,
                            )
                            .where(
                                Approval.subject_id == prior[0].id,
                                ApprovalInput.input_role.in_(
                                    ("context_refresh_base", "context_refresh_upload")
                                ),
                            )
                        )
                    )
        await ContextPackageService.check_pending_review(
            session, conversation, replaces_package_id
        )
        package_selection = request.artifact_ids
        clarification = None
        if not direct_intake:
            require_batch = replaces_package_id is not None or (
                not revision and refresh_base_id is None
            )
            clarification = await ContextEvidence.load_current_clarification(
                session, conversation, required=require_batch
            )
            if (
                clarification is not None
                and not revision
                and (replaces_package_id is None and refresh_base_id is None)
            ):
                await ContextEvidence.require_current_batch(
                    session, conversation, clarification
                )
        if package_selection is None:
            selection_text = (
                clarification.execution.source_selection_text if clarification else None
            )
            if revision or replaces_package_id is not None:
                last_package = await session.scalar(
                    select(Execution)
                    .where(
                        Execution.system_id == system_id,
                        Execution.system_version_id == conversation.system_version_id,
                        Execution.thread_id == str(conversation_id),
                        Execution.run_type == _RUN_TYPE,
                        Execution.status == "succeeded",
                    )
                    .order_by(Execution.completed_at.desc(), Execution.id.desc())
                    .limit(1)
                )
                if last_package is not None:
                    selection_text = last_package.source_selection_text
            package_selection = ExecutionService.decode_source_selection(selection_text)
        await session.commit()

        report_progress(
            progress,
            stage="context_package",
            step="preparing_sources",
            message="Preparing the selected documents and answers",
        )
        builder = SourceContextBuilder()
        package_sources = await builder.build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            package_selection,
            large_corpus=True,
            defer_content=True,
            progress=progress,
            progress_stage="context_package",
        )
        grounding = await ContextEvidence.load_grounding(session, conversation_id)
        await session.commit()
        if refresh_source_id is not None and refresh_source_id not in {
            source.artifact_id for source in package_sources.sources_used
        }:
            raise ConflictError(
                "The uploaded document could not be read. "
                "The approved Context was not changed."
            )
        prior_markdown = (
            None
            if prior_object is None
            else (
                await ArtifactEvidenceService.read_verified(storage, prior_object)
            ).decode("utf-8")
        )
        input_hash = InputFingerprint.build(package_sources, grounding.records)
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            run_type=_RUN_TYPE,
            agent_key=_AGENT_KEY,
            step_key=DIRECT_CONTEXT_STEP,
            input_hash=input_hash,
            source_selection_text=ExecutionService.encode_source_selection(
                package_selection
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            report_progress(
                progress,
                stage="context_package",
                step="organizing_information",
                message="Organizing the important details",
            )
            prepared_sources = await LargeSourceEvidence.prepare(
                package_sources,
                provider,
                storage,
                purpose="context_package",
                progress=progress,
                progress_stage="context_package",
                session=session,
            )
            result, markdown = await ContextPackageService._generate_markdown(
                provider,
                prepared_sources,
                package_sources,
                grounding.answers,
                progress,
                grounding=grounding.records,
                prior_markdown=prior_markdown,
                storage=storage,
            )
        except BaseException as exc:
            await ContextPackageService._fail_provider(session, handle, exc)

        if (
            prior_markdown is not None
            and refresh_source_id is None
            and markdown.split("\n## Source register", 1)[0]
            == prior_markdown.split("\n## Source register", 1)[0]
        ):
            await SystemVersionLockService.lock_exact(
                session, system_id, conversation.system_version_id
            )
            base, _ = await approved_input(
                session, system_id, conversation.system_version_id, "context_package"
            )
            if base.id != refresh_base_id:
                await session.rollback()
                await ContextPackageService._fail_execution(
                    session,
                    handle,
                    "stale_input",
                    "The approved Context changed while refreshing.",
                )
                raise ConflictError("The approved Context changed while refreshing.")
            approved_execution = await session.scalar(
                select(Execution)
                .where(
                    Execution.system_id == system_id,
                    Execution.output_artifact_id == base.id,
                    Execution.run_type == _RUN_TYPE,
                    Execution.status == "succeeded",
                )
                .order_by(Execution.started_at.desc())
                .limit(1)
            )
            assert (
                approved_execution is not None
                and approved_execution.checkpoint_id is not None
            )
            saved_message = await session.get(
                Message, UUID(approved_execution.checkpoint_id)
            )
            assert saved_message is not None
            approval_id = await session.scalar(
                select(Approval.id).where(
                    Approval.subject_id == base.id,
                    Approval.status == ApprovalStatus.APPROVED,
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                )
            )
            assert approval_id is not None
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=saved_message.id,
                result_summary="The approved Context already covers this change.",
            )
            response = ContextPackageResponse(
                message=MessageResponse.model_validate(saved_message),
                artifact_id=base.id,
                approval_id=approval_id,
                sources_used=[],
                sources_skipped=[],
                changed=False,
            )
            await session.commit()
            return response

        staged: StagedGeneratedArtifact | None = None
        try:
            report_progress(
                progress,
                stage="context_package",
                step="saving",
                message="Saving the completed context package",
            )
            staged = await GeneratedArtifactService.stage_markdown(
                storage,
                markdown,
                session=session,
                handle=handle,
            )
        except BaseException:
            await ContextPackageService._fail_execution(
                session,
                handle,
                error_code="persistence_failed",
                result_summary="Context Package artifact could not be staged.",
            )
            raise
        assert staged is not None

        try:
            await SystemVersionLockService.lock_exact(
                session, system_id, conversation.system_version_id
            )
            system = await session.scalar(
                select(System)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            locked_conversation = await session.scalar(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.system_id == system_id,
                    Conversation.system_version_id == conversation.system_version_id,
                )
                .with_for_update()
            )
            if system is None or locked_conversation is None:
                raise ConflictError("The Context conversation is no longer current.")
            if refresh_base_id is not None:
                current, _ = await approved_input(
                    session,
                    system_id,
                    conversation.system_version_id,
                    "context_package",
                )
                if (
                    current.id != refresh_base_id
                    or system.working_version_id != conversation.system_version_id
                    or system.status != SystemStatus.ACTIVE
                ):
                    raise ConflictError(
                        "The project or its approved Context changed during refresh."
                    )
                system.current_stage = LifecycleStage.CONTEXT
                locked_conversation.stage_key = LifecycleStage.CONTEXT
                locked_conversation.status = ConversationStatus.OPEN
                locked_conversation.resolution_summary = None
                locked_conversation.resolved_at = None
            else:
                ContextPackageService._require_context(system, locked_conversation)
            replaced = await ContextPackageService.check_pending_review(
                session, locked_conversation, replaces_package_id
            )
            current_grounding = await ContextEvidence.load_grounding(
                session, conversation_id
            )
            current_package_sources = await builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                package_selection,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_package_sources.state_hash,
                current_package_sources.selected_artifact_ids,
                current_grounding.records,
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Context Package inputs changed during generation. "
                    "Please try again."
                )
            artifact = await GeneratedArtifactService.add_models(
                session,
                staged,
                GeneratedArtifactMetadata(
                    system_id=system_id,
                    system_version_id=conversation.system_version_id,
                    created_by_id=principal.user_id,
                    kind="context_package",
                    filename="context-package.md",
                    classification=package_sources.classification,
                ),
            )
            await session.flush()
            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=(
                    int(
                        await session.scalar(
                            select(func.max(Message.sequence_no)).where(
                                Message.conversation_id == conversation_id
                            )
                        )
                        or 0
                    )
                    + 1
                ),
                body=markdown,
                message_kind=MessageKind.AGENT_RESPONSE,
            )
            approval = Approval(
                id=uuid4(),
                approval_group_id=uuid4(),
                system_id=system_id,
                system_version_id=conversation.system_version_id,
                gate_key="context",
                subject_type="context_package",
                subject_id=artifact.id,
                required_role_key=RoleKey.DATA_OWNER,
                approver_id=None,
                evidence_artifact_id=artifact.id,
                requested_by_id=principal.user_id,
                status=ApprovalStatus.PENDING,
                review_optional=not system.requires_human_review("context"),
                assigned_user_ids=system.assigned_review_users("context"),
            )
            session.add_all([message, approval])
            evidence_inputs = [
                (
                    item.artifact_id,
                    item.artifact_object_id,
                    item.input_hash,
                    item.input_role,
                )
                for item in inherited_inputs
            ]
            if prior_object is not None:
                evidence_inputs.append(
                    (
                        refresh_base_id,
                        prior_object.id,
                        prior_object.checksum_sha256,
                        "context_refresh_base",
                    )
                )
            if refresh_source_id is not None:
                source = next(
                    item
                    for item in package_sources.object_identities
                    if item.artifact_id == refresh_source_id
                )
                evidence_inputs.append(
                    (
                        source.artifact_id,
                        source.object_id,
                        source.checksum_sha256,
                        "context_refresh_upload",
                    )
                )
            session.add_all(
                [
                    ApprovalInput(
                        system_id=system_id,
                        approval_id=approval.id,
                        artifact_id=source_id,
                        artifact_object_id=object_id,
                        input_hash=checksum,
                        input_role=role,
                    )
                    for source_id, object_id, checksum, role in evidence_inputs
                ]
            )
            if replaced is not None:
                await session.flush()
                replaced.superseded_by_id = approval.id
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary="Context Package created for Data Owner review.",
            )
            execution = await session.get(Execution, handle.id)
            assert execution is not None
            execution.output_artifact_id = artifact.id
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_CONTEXT_PACKAGE_CREATED,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=correlation_id,
                )
            )
            await session.flush()
            response = ContextPackageResponse(
                message=MessageResponse.model_validate(message).model_copy(
                    update={"artifact_ids": []}
                ),
                artifact_id=artifact.id,
                approval_id=approval.id,
                sources_used=[
                    SourceUseResponse(
                        artifact_id=item.artifact_id,
                        filename=item.filename,
                        reason=item.reason,
                    )
                    for item in package_sources.sources_used
                ],
                sources_skipped=[
                    SourceUseResponse(
                        artifact_id=item.artifact_id,
                        filename=item.filename,
                        reason=item.reason,
                    )
                    for item in package_sources.sources_skipped
                ],
            )
            await session.commit()
            report_progress(
                progress,
                stage="context_package",
                step="completed",
                status="completed",
                message="The context package is ready",
            )
            return response
        except ConflictError:
            await ContextPackageService._cleanup_failure(
                session,
                storage,
                staged,
                handle,
                "stale_input",
                "Context Package rejected because its inputs changed.",
            )
            raise
        except BaseException:
            await ContextPackageService._cleanup_failure(
                session,
                storage,
                staged,
                handle,
                "persistence_failed",
                "Context Package could not be saved.",
            )
            raise

    @staticmethod
    async def check_pending_review(
        session: AsyncSession,
        conversation: Conversation,
        replaces_package_id: UUID | None,
    ) -> Approval | None:
        """Allow a new review or return the exact pending review it replaces."""
        pending = (
            await session.scalars(
                select(Approval)
                .where(
                    Approval.system_id == conversation.system_id,
                    Approval.system_version_id == conversation.system_version_id,
                    Approval.gate_key == "context",
                    Approval.subject_type == "context_package",
                    Approval.status == ApprovalStatus.PENDING,
                    Approval.superseded_by_id.is_(None),
                    Approval.invalidated_at.is_(None),
                )
                .limit(2)
            )
        ).all()
        if replaces_package_id is not None:
            if len(pending) != 1 or pending[0].subject_id != replaces_package_id:
                raise ConflictError(
                    "Edit answers for the current pending Context Package."
                )
            return pending[0]
        if pending:
            raise ConflictError("A Context Package is already awaiting review.")
        return None

    @staticmethod
    def _provider_request(
        sources: SourceContext,
        answers: tuple[Message, ...],
        grounding: tuple[GroundingRecord, ...] = (),
    ) -> AIRequest:
        """Build a bounded request from sources, formal answers and project notes."""
        answer_context = {record.id: record.body for record in grounding}
        answered_questions = {
            record.id: (record.answered_question,)
            for record in grounding
            if record.answered_question is not None
        }
        messages = [
            AIMessage(
                role="user",
                text=(
                    answer_context.get(answer.id)
                    or render_prompt(
                        "context/context_package_service_messages",
                        "formal_answer_conversation_answer",
                        id=f"{answer.id}",
                        body=f"{answer.body}",
                    )
                ),
                questions_with_replies=(
                    answered_questions.get(answer.id, ())
                    if substantive_answer(answer.body)
                    else ()
                ),
            )
            for answer in answers
        ]
        messages.extend(
            AIMessage(
                role="user",
                text=(
                    render_prompt(
                        "context/context_package_service_messages",
                        "project_note_conversation_note",
                        id=f"{record.id}",
                        body=f"{record.body}",
                    )
                ),
            )
            for record in ContextPackageService._context_notes(grounding, answers)
        )
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        return AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE),
            messages=tuple(messages),
            sources=sources.sources,
            response_schema=ContextPackageOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    def _context_notes(
        grounding: tuple[GroundingRecord, ...], answers: tuple[Message, ...]
    ) -> tuple[GroundingRecord, ...]:
        """Separate user notes from formal answers without including agent text."""
        answer_ids = {answer.id for answer in answers}
        return tuple(
            record
            for record in grounding
            if record.sender_type is MessageSenderType.USER
            and record.id not in answer_ids
        )

    @staticmethod
    async def _generate_markdown(
        provider: AIProvider,
        prepared_sources: SourceContext,
        authoritative_sources: SourceContext,
        answers: tuple[Message, ...],
        progress: ProgressReporter | None = None,
        *,
        grounding: tuple[GroundingRecord, ...] = (),
        prior_markdown: str | None = None,
        storage: ArtifactStorage | None = None,
    ) -> tuple[AIResult, str]:
        """Retry malformed provider output, then render a valid Context Package."""
        report_progress(
            progress,
            stage="context_package",
            step="drafting",
            message="Drafting the Context package",
        )
        request = ContextPackageService._provider_request(
            prepared_sources, answers, grounding
        )
        if prior_markdown is not None:
            request = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "context/context_package_service_messages",
                            "update_approved_context",
                            prior_markdown=prior_markdown,
                        ),
                    ),
                ),
            )
            require_message_budget(
                request.messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES
            )
        notes = ContextPackageService._context_notes(grounding, answers)
        review_result, _ = await ContextPackageService._request_markdown(
            provider,
            request,
            authoritative_sources,
            answers,
            notes,
        )
        report_progress(
            progress,
            stage="context_package",
            step="coverage_review",
            message="Checking that important details were included",
        )
        repair_findings = []
        audit_request = request
        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            try:
                audit = await review_artifact(
                    provider,
                    audit_request,
                    review_result.output,
                    focus=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REVIEW),
                    require_candidate_quotes=True,
                    storage=storage,
                )
                review_result = replace(
                    review_result,
                    input_token_count=(review_result.input_token_count or 0)
                    + (audit.input_token_count or 0),
                    output_token_count=(review_result.output_token_count or 0)
                    + (audit.output_token_count or 0),
                    cached_input_token_count=(
                        review_result.cached_input_token_count or 0
                    )
                    + (audit.cached_input_token_count or 0),
                    latency_ms=review_result.latency_ms + audit.latency_ms,
                )
                break
            except QualityReviewError as exc:
                if attempt == _INVALID_RESPONSE_ATTEMPTS - 1:
                    raise
                review = ArtifactQualityReview.model_validate_json(exc.detail)
                failures = review.model_copy(
                    update={
                        "coverage": [
                            item for item in review.coverage if item.status != "covered"
                        ],
                        "decision_checks": [
                            item
                            for item in review.decision_checks
                            if item.status != "consistent"
                        ],
                    }
                ).model_dump_json()
                if failures not in repair_findings:
                    repair_findings.append(failures)
                audit_request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "context/context_package_service_messages",
                                "verify_every_prior_material_finding_against_the",
                                join_repair_findings="\n".join(repair_findings),
                            ),
                        ),
                    ),
                )
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message="Correcting gaps in the business context",
                )
                review_result = await revise_package(
                    provider,
                    request,
                    ContextPackageService._context_output(review_result),
                    failures,
                    lambda result: ContextPackageService._render_markdown(
                        result, authoritative_sources, answers, notes
                    ),
                )
        # The reviewed replacement may correct or retract an earlier claim.
        # Unioning both drafts would reintroduce the claim the reviewer removed.
        return review_result, ContextPackageService._render_markdown(
            review_result, authoritative_sources, answers, notes
        )

    @staticmethod
    async def _request_markdown(
        provider: AIProvider,
        request: AIRequest,
        authoritative_sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
    ) -> tuple[AIResult, str]:
        """Request and validate one structured Context Package response."""
        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            try:
                result = await provider.generate(request)
                return result, ContextPackageService._render_markdown(
                    result,
                    authoritative_sources,
                    answers,
                    notes,
                )
            except ProviderUnavailableError as exc:
                if (
                    exc.error_code != "provider_invalid_response"
                    or attempt == _INVALID_RESPONSE_ATTEMPTS - 1
                ):
                    raise
                request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=(
                                render_prompt(
                                    "context/context_package_service_messages",
                                    "correct_context_package_format",
                                    detail=exc.detail,
                                )
                            ),
                        ),
                    ),
                )
        raise AssertionError("unreachable")

    @staticmethod
    def _context_output(result: AIResult) -> ContextPackageOutput:
        """Return structured Context Package output or reject the response."""
        if not isinstance(result.output, ContextPackageOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _invalid_statement(detail: str) -> ProviderUnavailableError:
        """Preserve the specific validation finding for the repair request."""
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = detail
        return error

    @staticmethod
    def _render_markdown(
        result: AIResult,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
    ) -> str:
        """Render structured Context Package sections as Markdown."""
        output = ContextPackageService._context_output(result)
        lines = ["# Context Package"]
        headings: set[str] = set()
        for section in output.sections:
            heading = section.heading.strip()
            key = " ".join(heading.split()).casefold()
            if (
                not heading
                or not heading.isprintable()
                or heading.startswith("#")
                or key in _RESERVED_HEADINGS
                or key in headings
            ):
                raise ContextPackageService._invalid_statement(
                    "Use distinct, single-line topic headings. Do not use the package "
                    "title or the source register as a topic heading."
                )
            headings.add(key)
            if section.statements:
                lines.extend(("", f"## {heading}", ""))
                lines.extend(
                    ContextPackageService._render_statement(
                        item, sources, answers, notes
                    )
                    for item in section.statements
                )
        if len(lines) == 1:
            raise ContextPackageService._invalid_statement(
                "Return at least one project statement under a relevant topic."
            )
        register = ["", "## Source register", ""]
        register.extend(
            "- Source: "
            + markdown_reference(f"{source.display_name} | {source.artifact_id}")
            for source in sources.sources
        )
        register.extend(
            f"- Formal answer: [Conversation answer | {answer.id}]"
            for answer in answers
        )
        register.extend(
            f"- Project note: [Conversation note | {note.id}]" for note in notes
        )
        rendered = "\n".join((*lines, *register)).strip()
        return rendered

    @staticmethod
    def _render_statement(
        statement: ContextPackageStatementOutput,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
    ) -> str:
        """Render one package statement with canonical source references."""
        citations = ContextPackageService._canonical_references(
            statement.source_references,
            sources,
            answers,
            notes,
        )
        if not citations and statement.classification != "open_item":
            raise ContextPackageService._invalid_statement(
                "This statement needs a supplied source, answer or note ID."
            )
        label = statement.classification.replace("_", " ").capitalize()
        statement_text = " ".join(statement.text.splitlines()).strip()
        return f"- **{label}:** {statement_text} {' '.join(citations)}"

    @staticmethod
    def _canonical_references(
        references: list[str],
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
    ) -> list[str]:
        """Normalize and deduplicate references to selected source artifacts."""
        candidates: dict[str, str] = {}
        filenames: dict[str, list[str]] = {}
        for source in sources.sources:
            canonical = f"{source.display_name} | {source.artifact_id}"
            for accepted in (str(source.artifact_id), canonical):
                candidates[accepted.casefold()] = canonical
            filenames.setdefault(source.display_name.casefold(), []).append(canonical)
        for answer in answers:
            canonical = f"Conversation answer | {answer.id}"
            for accepted in (str(answer.id), canonical):
                candidates[accepted.casefold()] = canonical
        for note in notes:
            canonical = f"Conversation note | {note.id}"
            for accepted in (str(note.id), canonical):
                candidates[accepted.casefold()] = canonical

        canonicalized: list[str] = []
        seen: set[str] = set()
        for reference in references:
            normalized = ContextPackageService._normalize_reference(reference)
            normalized = normalized.removeprefix("artifact_id: ").strip()
            match = candidates.get(normalized.casefold())
            if match is None:
                filename_matches = filenames.get(normalized.casefold(), [])
                if len(filename_matches) == 1:
                    match = filename_matches[0]
            if match is None:
                raise ContextPackageService._invalid_statement(
                    "Use a supplied evidence ID, not an unknown or ambiguous label."
                )
            if match in seen:
                continue
            canonicalized.append(markdown_reference(match))
            seen.add(match)
        return canonicalized

    @staticmethod
    def _normalize_reference(reference: str) -> str:
        """Match one provider reference to its canonical source label."""
        normalized = reference.strip()
        starts_bracket = normalized.startswith("[")
        ends_bracket = normalized.endswith("]")
        if starts_bracket != ends_bracket:
            raise ProviderUnavailableError("provider_invalid_response")
        if starts_bracket:
            normalized = normalized[1:-1].strip()
        if not normalized or "[" in normalized or "]" in normalized:
            raise ProviderUnavailableError("provider_invalid_response")
        return normalized

    @staticmethod
    def _require_context(system: System, conversation: Conversation) -> None:
        """Require an open conversation on the working version in Context."""
        if system.working_version_id != conversation.system_version_id:
            raise ConflictError("The conversation is not on the working version.")
        if (
            LifecycleStage(system.current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Context Package is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Context Package requires an open conversation.")

    @staticmethod
    async def _fail_provider(
        session: AsyncSession, handle: ExecutionHandle, exc: BaseException
    ) -> None:
        """Record provider failure and expose only the safe public error."""
        code = (
            exc.error_code
            if isinstance(exc, ProviderUnavailableError)
            else "provider_unavailable"
        )
        await ContextPackageService._fail_execution(
            session, handle, code, "Context Package generation failed."
        )
        if isinstance(exc, asyncio.CancelledError):
            raise exc
        if isinstance(exc, ProviderUnavailableError):
            raise exc
        if isinstance(exc, Exception):
            raise ProviderUnavailableError("provider_unavailable") from None
        raise exc

    @staticmethod
    async def _cleanup_failure(
        session: AsyncSession,
        storage: ArtifactStorage,
        staged: StagedGeneratedArtifact,
        handle: ExecutionHandle,
        error_code: str,
        summary: str,
    ) -> None:
        """Discard staged output and persist a terminal execution failure."""
        try:
            await session.rollback()
        except BaseException:
            logger.exception("Context Package rollback failed.")
        try:
            await asyncio.shield(
                GeneratedArtifactService.discard(session, storage, staged)
            )
        except BaseException:
            logger.exception("Context Package staged-object cleanup failed.")
        try:
            await ContextPackageService._fail_execution(
                session, handle, error_code, summary
            )
        except BaseException:
            logger.exception("Context Package execution terminalization failed.")

    @staticmethod
    async def _fail_execution(
        session: AsyncSession,
        handle: ExecutionHandle,
        error_code: str,
        summary: str,
    ) -> None:
        """Persist execution failure even when the request is cancelled."""
        await asyncio.shield(
            ExecutionService.fail(
                session,
                handle,
                error_code=error_code,
                result_summary=summary,
            )
        )
