"""Generate an immutable Context Package and its Data Owner approval.

The service validates the accepted clarification and Understanding inputs, asks the
provider for structured content and renders the review artifact. Generation, artifact
staging and failure cleanup are committed as one controlled operation.
"""

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.context.execution_service import ExecutionHandle, ExecutionService
from core.v1.services.context.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.context.input_fingerprint import (
    FingerprintMessage,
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
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.conversation.scope_service import ConversationScopeService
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
    Artifact,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.constant import EVENT_CONTEXT_PACKAGE_CREATED
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactClassification,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError

_RUN_TYPE = "context_package"
_AGENT_KEY = "discovery_agent"
_STEP_KEY = "context.package"
_INVALID_RESPONSE_ATTEMPTS = 5
_FOCUSED_COVERAGE_REVIEW = (
    "Review source facts outside numbered requirements and named journeys. "
    "Check account access and lifecycle, contact-permission authority, personal-data "
    "access, permitted use and retention, no-recipient handling, human review, "
    "journey end states, and unresolved verification gaps when the sources mention "
    "them. For each material fact or decision, locate its candidate statement or "
    "report the omission. Preserve every clause of numbered capability inventories, "
    "including administration, editable/persisted runtime configuration, configured "
    "integration execution and errors, automatic work and restart recovery. A label "
    "or configuration screen does not cover those operations. Quote actual candidate "
    "behavior; split partly covered compound requirements to expose missing clauses. "
    "Do not require features absent from the sources."
)
_REQUIRED_SECTIONS = (
    "Goal",
    "Scope",
    "Journeys",
    "Sources and fields",
    "Channels",
    "Rules",
    "Handoff",
    "Measures",
    "Assumptions",
    "Open items",
)
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class UnderstandingState:
    """Pair the latest Understanding message with its successful execution."""

    message: Message
    execution: Execution
    artifact: Artifact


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
        progress: ProgressReporter | None = None,
    ) -> ContextPackageResponse:
        """Generate, store, and submit a fresh Context Package for approval."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, conversation_id=conversation_id
        )
        conversation = scope.conversation
        assert conversation is not None
        ContextPackageService._require_context(scope.system, conversation)
        understanding = await ContextPackageService.load_latest_understanding(
            session, conversation
        )
        from core.v1.services.requirements.evidence_queries import approved_input

        await approved_input(
            session, system_id, conversation.system_version_id, "understanding"
        )

        await ContextPackageService._require_no_pending(session, conversation)
        await session.commit()

        report_progress(
            progress,
            stage="context_package",
            step="preparing_sources",
            message="Preparing the approved information",
        )
        builder = SourceContextBuilder()
        understanding_selection = ExecutionService.decode_source_selection(
            understanding.execution.source_selection_text
        )
        understanding_sources = await builder.build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            understanding_selection,
            large_corpus=True,
            defer_content=True,
            progress=progress,
            progress_stage="context_package",
        )
        grounding = await UnderstandingService.load_grounding(session, conversation_id)
        await session.commit()
        ContextPackageService._require_understanding_fresh(
            understanding, understanding_sources, grounding.records
        )
        package_sources = (
            understanding_sources
            if request.artifact_ids == understanding_selection
            else await builder.build(
                session,
                principal,
                system_id,
                conversation.system_version_id,
                storage,
                request.artifact_ids,
                large_corpus=True,
                defer_content=True,
                progress=progress,
                progress_stage="context_package",
            )
        )
        await session.commit()
        input_hash = InputFingerprint.build(
            package_sources, (*grounding.records, understanding.message)
        )
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            run_type=_RUN_TYPE,
            agent_key=_AGENT_KEY,
            step_key=_STEP_KEY,
            input_hash=input_hash,
            source_selection_text=ExecutionService.encode_source_selection(
                request.artifact_ids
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
                understanding,
                grounding.answers,
                progress,
            )
        except BaseException as exc:
            await ContextPackageService._fail_provider(session, handle, exc)

        staged: StagedGeneratedArtifact | None = None
        try:
            report_progress(
                progress,
                stage="context_package",
                step="checking",
                message="Checking the context for accuracy",
            )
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
            ContextPackageService._require_context(system, locked_conversation)
            await ContextPackageService._require_no_pending(
                session, locked_conversation
            )
            latest = await ContextPackageService.load_latest_understanding(
                session, locked_conversation
            )
            if latest.message.id != understanding.message.id:
                raise ConflictError("A newer Understanding is available.")
            current_grounding = await UnderstandingService.load_grounding(
                session, conversation_id
            )
            current_understanding_sources = await builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                understanding_selection,
            )
            understanding_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_understanding_sources.state_hash,
                current_understanding_sources.selected_artifact_ids,
                current_grounding.records,
            )
            if understanding_hash != understanding.execution.input_hash:
                raise ConflictError("The Understanding is stale. Generate it again.")
            current_package_sources = await builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_package_sources.state_hash,
                current_package_sources.selected_artifact_ids,
                (*current_grounding.records, latest.message),
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Context Package inputs changed during generation. "
                    "Please try again."
                )
            classification = ContextPackageService._most_restrictive(
                package_sources.classification,
                ArtifactClassification(understanding.artifact.classification),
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
                    classification=classification,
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
            )
            session.add_all([message, approval])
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
    async def load_latest_understanding(
        session: AsyncSession, conversation: Conversation
    ) -> UnderstandingState:
        """Load the latest immutable Understanding and its successful execution."""
        row = (
            await session.execute(
                select(Message, Execution, Artifact)
                .join(Execution, Execution.id == Message.generated_by_execution_id)
                .join(Artifact, Artifact.id == Execution.output_artifact_id)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.message_kind == MessageKind.UNDERSTANDING,
                    Execution.system_id == conversation.system_id,
                    Execution.system_version_id == conversation.system_version_id,
                    Execution.thread_id == str(conversation.id),
                    Execution.run_type == "context_understanding",
                    Execution.status == "succeeded",
                    Artifact.system_id == conversation.system_id,
                    Artifact.introduced_in_version_id == conversation.system_version_id,
                    Artifact.kind == "understanding",
                )
                .order_by(Message.sequence_no.desc(), Message.id.desc())
                .limit(1)
            )
        ).one_or_none()
        if row is None:
            raise ConflictError("Create and review the current Understanding first.")
        state = UnderstandingState(*row)
        if state.execution.checkpoint_id != str(state.message.id):
            raise ConflictError("The current Understanding evidence is incomplete.")
        return state

    @staticmethod
    async def _require_no_pending(
        session: AsyncSession, conversation: Conversation
    ) -> None:
        """Reject generation while a Context Package approval is pending."""
        pending = await session.scalar(
            select(Approval.id).where(
                Approval.system_id == conversation.system_id,
                Approval.system_version_id == conversation.system_version_id,
                Approval.gate_key == "context",
                Approval.subject_type == "context_package",
                Approval.status == ApprovalStatus.PENDING,
            )
        )
        if pending is not None:
            raise ConflictError("A Context Package is already awaiting review.")

    @staticmethod
    def _require_understanding_fresh(
        understanding: UnderstandingState,
        sources: SourceContext,
        grounding: Iterable[FingerprintMessage],
    ) -> None:
        """Reject an Understanding whose evidence no longer matches its execution."""
        current_hash = InputFingerprint.build(sources, grounding)
        if current_hash != understanding.execution.input_hash:
            raise ConflictError("The Understanding is stale. Generate it again.")

    @staticmethod
    def _provider_request(
        sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
    ) -> AIRequest:
        """Build a bounded provider request from sources and the Understanding."""
        formal_answers = tuple(
            AIMessage(
                role="user",
                text=(
                    f"FORMAL ANSWER [Conversation answer | {answer.id}]\n{answer.body}"
                ),
            )
            for answer in answers
        )
        messages = [
            *formal_answers,
            AIMessage(
                role="user",
                text=(
                    f"REVIEWED UNDERSTANDING "
                    f"[Understanding | {understanding.artifact.id}]\n"
                    f"{understanding.message.body}"
                ),
            ),
        ]
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        return AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE),
            messages=tuple(messages),
            sources=sources.sources,
            response_schema=ContextPackageOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            max_output_tokens=None,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    async def _generate_markdown(
        provider: AIProvider,
        prepared_sources: SourceContext,
        authoritative_sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
        progress: ProgressReporter | None = None,
    ) -> tuple[AIResult, str]:
        """Retry malformed provider output, then render a valid Context Package."""
        report_progress(
            progress,
            stage="context_package",
            step="drafting",
            message="Organizing the approved business context",
        )
        request = ContextPackageService._provider_request(
            prepared_sources, understanding, answers
        )
        review_result, _ = await ContextPackageService._request_markdown(
            provider,
            request,
            authoritative_sources,
            understanding,
            answers,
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
                    focus=_FOCUSED_COVERAGE_REVIEW,
                    require_candidate_quotes=True,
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
                repair_findings.append(exc.detail)
                audit_request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text="Verify every prior material finding against the "
                            "CURRENT candidate. Earlier findings are checks, not new "
                            "scope or proof of a current failure. Require actual "
                            "candidate text for resolution; do not drop unfixed "
                            "clauses from coverage:\n" + "\n".join(repair_findings),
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
                    exc.detail,
                    lambda result: ContextPackageService._render_markdown(
                        result, authoritative_sources, understanding, answers
                    ),
                )
        # The reviewed replacement may correct or retract an earlier claim.
        # Unioning both drafts would reintroduce the claim the reviewer removed.
        return review_result, ContextPackageService._render_markdown(
            review_result, authoritative_sources, understanding, answers
        )

    @staticmethod
    async def _request_markdown(
        provider: AIProvider,
        request: AIRequest,
        authoritative_sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
    ) -> tuple[AIResult, str]:
        """Request and validate one structured Context Package response."""
        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            try:
                result = await provider.generate(request)
                return result, ContextPackageService._render_markdown(
                    result,
                    authoritative_sources,
                    understanding,
                    answers,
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
                                "Return all ten separate headings exactly: "
                                + "; ".join(_REQUIRED_SECTIONS)
                                + ". First eight sections use supported; Assumptions"
                                " uses assumption; "
                                "Open items uses open_item. Every statement needs a "
                                "valid supplied "
                                "source, Understanding or formal-answer reference. "
                                "Do not merge sections."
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
    def _render_markdown(
        result: AIResult,
        sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
    ) -> str:
        """Render structured Context Package sections as Markdown."""
        output = ContextPackageService._context_output(result)
        sections: dict[str, tuple[str, list[ContextPackageStatementOutput]]] = {}
        canonical_headings = {
            heading.casefold(): heading for heading in _REQUIRED_SECTIONS
        }
        for section in output.sections:
            normalized = section.heading.strip().casefold()
            heading = canonical_headings.get(normalized)
            if heading is None or normalized in sections:
                raise ProviderUnavailableError("provider_invalid_response")
            sections[normalized] = (heading, section.statements)
        if set(sections) != set(canonical_headings):
            raise ProviderUnavailableError("provider_invalid_response")

        lines = ["# Context Package"]
        for required_heading in _REQUIRED_SECTIONS:
            _, statements = sections[required_heading.casefold()]
            expected_classification = (
                "assumption"
                if required_heading == "Assumptions"
                else "open_item"
                if required_heading == "Open items"
                else "supported"
            )
            if any(
                statement.classification != expected_classification
                for statement in statements
            ):
                raise ProviderUnavailableError("provider_invalid_response")
            rendered_statements = [
                ContextPackageService._render_statement(
                    statement,
                    sources,
                    understanding,
                    answers,
                )
                for statement in statements
            ]
            lines.extend(("", f"## {required_heading}", "", *rendered_statements))
        register = [
            "",
            "## Source register",
            "",
            (
                f"- Reviewed Understanding: "
                f"[Understanding | {understanding.artifact.id}]"
            ),
        ]
        register.extend(
            "- Source: "
            + markdown_reference(f"{source.display_name} | {source.artifact_id}")
            for source in sources.sources
        )
        register.extend(
            f"- Formal answer: [Conversation answer | {answer.id}]"
            for answer in answers
        )
        rendered = "\n".join((*lines, *register)).strip()
        return rendered

    @staticmethod
    def _render_statement(
        statement: ContextPackageStatementOutput,
        sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
    ) -> str:
        """Render one package statement with canonical source references."""
        citations = ContextPackageService._canonical_references(
            statement.source_references,
            sources,
            understanding,
            answers,
        )
        if not citations:
            raise ProviderUnavailableError("provider_invalid_response")
        label = statement.classification.replace("_", " ").capitalize()
        suffix = f" {' '.join(citations)}" if citations else ""
        return f"- **{label}:** {statement.text.strip()}{suffix}"

    @staticmethod
    def _canonical_references(
        references: list[str],
        sources: SourceContext,
        understanding: UnderstandingState,
        answers: tuple[Message, ...],
    ) -> list[str]:
        """Normalize and deduplicate references to selected source artifacts."""
        candidates: dict[str, str] = {}
        filenames: dict[str, list[str]] = {}
        for source in sources.sources:
            canonical = f"{source.display_name} | {source.artifact_id}"
            for accepted in (str(source.artifact_id), canonical):
                candidates[accepted.casefold()] = canonical
            filenames.setdefault(source.display_name.casefold(), []).append(canonical)
        understanding_reference = f"Understanding | {understanding.artifact.id}"
        for accepted in (
            str(understanding.artifact.id),
            understanding_reference,
        ):
            candidates[accepted.casefold()] = understanding_reference
        for answer in answers:
            canonical = f"Conversation answer | {answer.id}"
            for accepted in (str(answer.id), canonical):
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
            if match is None or match in seen:
                raise ProviderUnavailableError("provider_invalid_response")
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
    def _most_restrictive(
        first: ArtifactClassification, second: ArtifactClassification
    ) -> ArtifactClassification:
        """Return the more restrictive of two artifact classifications."""
        order = {
            ArtifactClassification.INTERNAL: 0,
            ArtifactClassification.CONFIDENTIAL: 1,
            ArtifactClassification.RESTRICTED: 2,
        }
        return first if order[first] >= order[second] else second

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
