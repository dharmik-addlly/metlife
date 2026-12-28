"""Generate an immutable Context Package and its Data Owner approval.

The service validates the accepted clarification and source inputs, asks the
provider for structured content and renders the review artifact. Generation, artifact
staging and failure cleanup are committed as one controlled operation.
"""

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from itertools import batched
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    ProviderMeter,
    request_digest,
)
from core.v1.services.agents.runtime.decision_evidence import substantive_answer
from core.v1.services.agents.runtime.evidence_scope import compact_context_text
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    merge_group_reviews,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    ClarificationQuestionOutput,
    ContextPackageOutput,
    ContextPackageStatementOutput,
    ContextPermission,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    validation_summary,
)
from core.v1.services.context.context_evidence import (
    ContextEvidence,
    GroundingRecord,
)
from core.v1.services.context.input_fingerprint import (
    InputFingerprint,
)
from core.v1.services.context.large_source_evidence import (
    LargeSourceEvidence,
    PreparedDocuments,
)
from core.v1.services.context.package_draft import generate_draft
from core.v1.services.context.package_review import (
    ContextChange,
    PatchReview,
    RepairScope,
)
from core.v1.services.context.package_revision import (
    CASE_REPAIR_BATCH_SIZE,
    PackageRevision,
    StatementEdit,
    acceptance_cases,
    apply_revision,
    present_case_ids,
    repair_draft_fields,
    revise_package,
    saved_package,
    validate_case_append,
)
from core.v1.services.context.permission_evidence import (
    align_role_objects,
    flag_visibility_gaps,
    permission_review_sources,
    permission_supported,
)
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
    check_save_failure,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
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
    QuestionAnswerMode,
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


class _ContextUsage(ProviderMeter):
    """Count responses once, including rejected drafts and parallel reviews."""

    def __init__(self, provider: AIProvider) -> None:
        """Track one package attempt without retaining any intermediate output."""
        self.provider = provider
        self.started = perf_counter()
        self.inputs = self.outputs = 0
        self.cached: int | None = None
        self.explicit = False

    async def generate(self, request: AIRequest) -> AIResult:
        """Count usage at the provider boundary before a repair replaces a draft."""
        try:
            result = await self.provider.generate(request)
        except StructuredResponseError as exc:
            self.record(exc)
            raise
        self.record(result)
        self.explicit |= bool(result.explicit_cache_used)
        return result

    def record(self, response: AIResult | StructuredResponseError) -> None:
        """Add reported counts including those on malformed responses."""
        self.inputs += response.input_token_count or 0
        self.outputs += response.output_token_count or 0
        if response.cached_input_token_count is not None:
            self.cached = (self.cached or 0) + response.cached_input_token_count

    async def aclose(self) -> None:
        """Leave the shared provider open for the caller."""

    def total(self, result: AIResult) -> AIResult:
        """Keep the reviewed artifact and measure overlapping work by elapsed time."""
        return replace(
            result,
            input_token_count=self.inputs,
            output_token_count=self.outputs,
            cached_input_token_count=self.cached,
            explicit_cache_used=self.explicit,
            latency_ms=round((perf_counter() - self.started) * 1000),
        )


class ContextCorrectionError(ProviderUnavailableError):
    """A locally rejected revision has already used its repair attempts."""

    def __init__(self) -> None:
        """Expose the failed correction step without publishing the rejected text."""
        super().__init__(
            "provider_invalid_response",
            message="The Context corrections could not be applied to the saved draft.",
        )
        self.validation_locations = ["Context Package corrections"]


class UnsupportedPermissionScope(ProviderUnavailableError):
    """Carry a grounded permission gap into the existing human clarification gate."""

    def __init__(self, permission: ContextPermission, citations: list[str]) -> None:
        super().__init__("provider_invalid_response")
        self.detail = (
            f"{permission.as_text()} needs one cited passage or "
            "question and answer covering this exact role, action and scope. "
            "Keep unsupported scope open."
        )
        self.question = ClarificationQuestionOutput(
            topic="Permission scope",
            question=(
                f"What permission does the '{permission.role}' role have to "
                f"'{permission.action}'?"
            ),
            reason=(
                "Specify which records or resources the action applies to and "
                "any workspace or other limits. If it is not allowed, say so; "
                "if you are unsure, answer 'Not sure'."
            ),
            required=True,
            source_references=citations,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
        )


class PermissionClarificationRequired(Exception):
    def __init__(self, questions: list[ClarificationQuestionOutput]) -> None:
        super().__init__("A permission claim needs clarification.")
        self.questions = questions


class ContextStatementError(ProviderUnavailableError):
    """Keep precise repair instructions separate from public diagnostics."""

    def __init__(
        self, issues: dict[tuple[int, int], str], package: ContextPackageOutput
    ) -> None:
        """Identify failed statements and bind the findings to this candidate."""
        self.issues = issues
        self.validation_locations = [
            f"sections[{i}].statements[{j}]" for i, j in issues
        ]
        self.detail = "\n".join(
            f"{path}: {finding}"
            for path, finding in zip(
                self.validation_locations, issues.values(), strict=True
            )
        )
        self.rejected_candidate_hash = hashlib.sha256(
            package.model_dump_json().encode()
        ).hexdigest()
        locations = ", ".join(self.validation_locations[:4])
        reasons = []
        for detail in issues.values():
            if "needs one cited passage" in detail:
                reason = "unsupported permission scope"
            elif "needs a supplied source" in detail:
                reason = "missing evidence"
            else:
                reason = "invalid evidence reference"
            if reason not in reasons:
                reasons.append(reason)
        super().__init__(
            "provider_invalid_response",
            message=(
                f"Context Package evidence failed for {len(issues)} statement(s) "
                f"at {locations}. Findings include {', '.join(reasons)}."
            ),
        )

    def repair_view(self, package: ContextPackageOutput) -> ContextPackageOutput:
        """Keep only the rejected statements as editable anchors."""
        visible = package.model_copy(deep=True)
        for i, section in enumerate(visible.sections):
            section.statements = [
                item
                for j, item in enumerate(section.statements)
                if (i, j) in self.issues
            ]
        return visible

    def repair_request(
        self, request: AIRequest, package: ContextPackageOutput
    ) -> AIRequest:
        """A literal answer repair needs the decisions, not every uploaded document.

        Leave the full evidence available for citation problems, mixed sources,
        and the independent review of the assembled result.
        """
        decisions = {
            key
            for message in request.messages
            for key, _, _ in message.decision_records
        }
        if not decisions or not self.issues:
            return request
        for (i, j), issue in self.issues.items():
            row = package.sections[i].statements[j]
            if (
                not row.permission
                or "needs one cited passage" not in issue
                or not row.source_references
                or not decisions.issuperset(row.source_references)
            ):
                return request
        return replace(request, sources=())


def _review_level(
    request: AIRequest, package: ContextPackageOutput, *, has_cases: bool
) -> Literal["low", "medium", "high"]:
    """Use ordinary reasoning for small, resolved first drafts only.

    Keep the independent review, complete source inventory and citation checks
    at either level. Escalate revisions, structured cases and uncertain evidence.
    """
    if (
        request.recovery
        or has_cases
        or len(request.sources) != 1
        or not isinstance(request.sources[0].content, str)
        or not 0 < len(request.sources[0].content) <= 12_000
        or len(request.messages) > 2
        or any(
            not m.questions_with_replies or len(m.text) > 1200 for m in request.messages
        )
        or sum(len(section.statements) for section in package.sections) > 64
        or any(
            row.classification == "open_item"
            for section in package.sections
            for row in section.statements
        )
    ):
        return gemini_config.GEMINI_REVIEW_THINKING_LEVEL
    return gemini_config.GEMINI_THINKING_LEVEL


async def _audit_package(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: list[str],
    patch: PatchReview | None,
    storage: ArtifactStorage | None,
    *,
    has_cases: bool,
    cached_only: bool = False,
    change: ContextChange | None = None,
) -> AIResult:
    """A validated local repair may close its own findings. Otherwise recheck all."""
    if patch is not None:
        try:
            audit = await review_artifact(
                provider,
                replace(patch.request, recovery=True),
                patch.candidate,
                review_instruction=render_prompt(
                    "context/context_package_service_messages",
                    "review_changed_sections",
                    checks=json.dumps(patch.checks, ensure_ascii=False),
                ),
                required_coverage_ids=set(patch.checks),
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
                thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
                resume_coverage=True,
                storage=storage,
            )
            if patch.verified(audit.output):
                return audit
        except InvalidReviewResponseError:
            # A missing or ambiguous proof cannot close the previous findings.
            pass
    if findings:
        request = replace(
            request,
            recovery=True,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "context/context_package_service_messages",
                        "verify_every_prior_material_finding_against_the",
                        join_repair_findings="\n".join(findings),
                    ),
                ),
            ),
        )
    instruction = load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW)
    focus = load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REVIEW)
    coverage_request = request
    if change is not None:
        check = AIMessage(
            role="user",
            text=render_prompt(
                "context/context_package_service_messages",
                "verify_requested_change",
                changes=json.dumps(
                    {
                        "changed_paths": change.changed_paths,
                        "removed_or_replaced": change.removed,
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        coverage_request = replace(request, messages=(*request.messages, check))
        require_message_budget(
            coverage_request.messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES
        )
    options = dict(
        include_generation_contract=False,
        resume_coverage=True,
        require_candidate_quotes=True,
        storage=storage,
        cached_only=cached_only,
    )
    coverage = review_artifact(
        provider,
        coverage_request,
        package,
        review_instruction=instruction,
        thinking_level=_review_level(coverage_request, package, has_cases=has_cases),
        focus=focus,
        required_coverage_ids={"CONTEXT-CHANGE"} if change is not None else None,
        **options,
    )
    if findings or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 2:
        return await coverage
    subjects = {}
    grants = []
    for i, section in enumerate(package.sections):
        for j, row in enumerate(section.statements):
            if row.permission:
                subjects[f"GRANT{len(subjects) + 1}"] = (
                    f"/sections/{i}/statements/{j}/text",
                    row.text,
                )
                grants.append(row)
    if len(subjects) < 2:
        return await coverage

    # The source comparison retains the full evidence. The independent
    # consistency check needs the grants, their authorities and the other
    # statements that might contradict them, including ordinary prose.
    authorities = permission_review_sources(request.sources, grants)
    if not authorities and not request.messages:
        return await coverage
    access = review_artifact(
        provider,
        replace(request, sources=authorities),
        package,
        review_instruction=instruction,
        focus=render_prompt(
            "context/context_package_service_messages", "access_review"
        ),
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        coverage_subjects=subjects,
        enforce_source_inventory=False,
        **options,
    )

    async def collect(review: Awaitable[AIResult]) -> AIResult | QualityReviewError:
        """Collect material findings from both checks and propagate transport errors."""
        try:
            return await review
        except QualityReviewError as exc:
            return exc

    started = perf_counter()
    results = await gather_ordered((collect(coverage), collect(access)))
    return merge_group_reviews(results, package, started, include_first_coverage=True)


async def _resume_patch_review(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: list[str],
    previous: object,
    storage: ArtifactStorage,
    *,
    has_cases: bool,
) -> PatchReview | None:
    """Rebuild scope from the original full audit. Never trust saved check lists."""
    if (
        len(findings) != 1
        or not isinstance(previous, list)
        or len(previous) != len(package.sections)
    ):
        return None
    try:
        before = ContextPackageOutput.model_validate(
            {
                "sections": [
                    old if old is not None else new
                    for old, new in zip(previous, package.sections, strict=True)
                ]
            }
        )
    except ValidationError:
        return None
    try:
        await _audit_package(
            provider,
            request,
            before,
            [],
            None,
            storage,
            has_cases=has_cases,
            cached_only=True,
        )
    except InvalidReviewResponseError:
        return None
    except QualityReviewError as error:
        if error.repair_detail == findings[0]:
            scope = RepairScope.local(before, error.review)
            if scope is not None:
                return scope.after_patch(request, before, package)
    return None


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
        feedback_id: UUID | None = None,
        direct_intake: bool = False,
        replaces_package_id: UUID | None = None,
        refresh_base_id: UUID | None = None,
        refresh_source_id: UUID | None = None,
        progress: ProgressReporter | None = None,
        documents: PreparedDocuments | None = None,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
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
                if revision and prior is None:
                    raise ConflictError("The Context version to revise is unavailable.")
                if prior is not None:
                    prior_object = prior[1]
                    if revision:
                        feedback_id = await ContextEvidence.revision_note(
                            session, conversation, prior[0].id
                        )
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
            progress=progress if documents is None else None,
            progress_stage="context_package",
        )
        grounding = await ContextEvidence.load_grounding(session, conversation_id)
        await session.commit()
        if feedback_id is not None and not any(
            note.id == feedback_id
            for note in ContextPackageService._context_notes(
                grounding.records, grounding.answers
            )
        ):
            raise ConflictError(
                "The requested change is no longer in the current Context evidence."
            )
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
            provider = _ContextUsage(provider)
            prepared_sources = await LargeSourceEvidence.prepare(
                package_sources,
                provider,
                storage,
                purpose="context_package",
                progress=progress,
                progress_stage="context_package",
                session=session,
                documents=documents,
            )
            result, markdown = await ContextPackageService._generate_markdown(
                provider,
                prepared_sources,
                replace(package_sources, sources=prepared_sources.sources),
                grounding.answers,
                progress,
                grounding=grounding.records,
                feedback_id=feedback_id,
                prior_markdown=prior_markdown,
                allow_unchanged=refresh_base_id is not None,
                storage=storage,
                checkpoint_scope=(
                    principal.workspace_id,
                    principal.user_id,
                    system_id,
                    conversation.system_version_id,
                    conversation_id,
                    revision,
                    direct_intake,
                    replaces_package_id,
                    refresh_base_id,
                    refresh_source_id,
                ),
                permission_scope=permission_scope,
            )
        except PermissionClarificationRequired:
            await ExecutionService.fail(
                session,
                handle,
                error_code="execution_blocked",
                result_summary="The permission scope needs clarification.",
                blocked=True,
            )
            raise
        except BaseException as exc:
            await ContextPackageService._fail_provider(session, handle, exc)

        if (
            refresh_base_id is not None
            and prior_markdown is not None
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
            try:
                await ExecutionService.commit_result(session, handle, saved_message.id)
            except BaseException as error:
                await ContextPackageService._fail_execution(
                    session,
                    handle,
                    "persistence_failed",
                    "Context refresh could not be saved.",
                )
                check_save_failure(error, committing=True)
                raise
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

        committing = False
        try:
            (
                system,
                locked_conversation,
            ) = await SystemVersionLockService.lock_artifact_scope(
                session,
                workspace_id=principal.workspace_id,
                system_id=system_id,
                version_id=conversation.system_version_id,
                conversation_id=conversation_id,
            )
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
            if refresh_base_id is not None and prior_object is not None:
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
            committing = True
            await ExecutionService.commit_result(
                session, handle, message.id, artifact.id
            )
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
        except BaseException as exc:
            await ContextPackageService._cleanup_failure(
                session,
                storage,
                staged,
                handle,
                "persistence_failed",
                "Context Package could not be saved.",
            )
            check_save_failure(exc, committing=committing)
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
        feedback_id: UUID | None = None,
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
                decision_records=(
                    ((str(answer.id), answered_questions[answer.id][0], answer.body),)
                    if answer.id in answered_questions
                    and substantive_answer(answer.body)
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
                        "requested_change"
                        if record.id == feedback_id
                        else "project_note_conversation_note",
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
        feedback_id: UUID | None = None,
        prior_markdown: str | None = None,
        allow_unchanged: bool = False,
        storage: ArtifactStorage | None = None,
        checkpoint_scope: tuple[UUID | bool | None, ...] | str | None = None,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
    ) -> tuple[AIResult, str]:
        """Retry malformed provider output, then render a valid Context Package."""
        if not isinstance(provider, _ContextUsage):
            provider = _ContextUsage(provider)
        request = ContextPackageService._provider_request(
            prepared_sources, answers, grounding, feedback_id
        )
        cases = acceptance_cases(request.sources)
        base = saved_package(prior_markdown) if prior_markdown else None
        if prior_markdown is not None and base is None:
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
        draft_request = request
        if cases:
            draft_request = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "context/package_revision_messages",
                            "acceptance_case_inventory",
                            identifiers=", ".join(cases),
                        ),
                    ),
                ),
            )
        require_message_budget(
            draft_request.messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES
        )
        fast_draft = (
            prior_markdown is None
            and len(request.sources) == 1
            and isinstance(request.sources[0].content, str)
            and 0 < len(request.sources[0].content) <= 12_000
            and sum(len(message.text) for message in draft_request.messages) <= 4_000
            and request.thinking_level == "medium"
        )
        notes = ContextPackageService._context_notes(grounding, answers)
        # Keep the question paired with its answer during evidence validation.
        notes += tuple(record for record in grounding if record.answered_question)

        def render(result: AIResult) -> str:
            markdown = ContextPackageService._render_markdown(
                result,
                authoritative_sources,
                answers,
                notes,
                permission_scope=permission_scope,
            )
            if feedback_id is not None and base is not None:
                delta = ContextChange.between(base, result.output)
                if not delta.changed_paths and not delta.removed:
                    if allow_unchanged:
                        return prior_markdown
                    error = ContextCorrectionError()
                    error.detail = (
                        "Only references or formatting changed. Apply the CURRENT "
                        "CONTEXT CHANGE to the statements. Keep unrelated content."
                    )
                    raise error
            return markdown

        review_result = None
        repair_findings = []
        patch_review: PatchReview | None = None
        checkpoint = None
        saved = None

        async def save_draft(result: AIResult, *, pending: bool = False) -> None:
            """Checkpoint a working copy under the source and answer fingerprint."""
            nonlocal saved
            if checkpoint is not None and storage is not None:
                payload = {
                    "draft": result.output.model_dump(mode="json"),
                    "findings": list(repair_findings),
                    "pending": pending,
                }
                if patch_review and not pending:
                    payload["previous_sections"] = patch_review.previous_sections
                if payload != saved:
                    await save_json(storage, checkpoint, payload)
                    saved = payload

        pending_error = None
        if storage is not None and checkpoint_scope is not None:
            digest = request_digest(
                draft_request,
                provider,
                scope=str(checkpoint_scope),
                prior=hashlib.sha256(prior_markdown.encode()).hexdigest()
                if base
                else None,
                allow_unchanged=allow_unchanged,
                evidence=InputFingerprint.build(authoritative_sources, grounding),
            )
            checkpoint = f"context-review/{digest}.json"
            if (saved := await read_json(storage, checkpoint, 5_000_000)) is not None:
                try:
                    output = ContextPackageOutput.model_validate(saved["draft"])
                    findings = saved["findings"]
                    if isinstance(findings, list) and all(
                        isinstance(note, str) for note in findings
                    ):
                        review_result = AIResult(
                            output,
                            "saved-draft",
                            request.model,
                            0,
                            0,
                            0,
                            hashlib.sha256(
                                output.model_dump_json().encode()
                            ).hexdigest(),
                        )
                        repair_findings = list(findings)
                        render(review_result)
                        if prior_markdown is None and "previous_sections" in saved:
                            patch_review = await _resume_patch_review(
                                provider,
                                request,
                                output,
                                findings,
                                saved["previous_sections"],
                                storage,
                                has_cases=bool(cases),
                            )
                except ContextStatementError as error:
                    if saved.get("pending") is True:
                        pending_error = error
                    else:
                        review_result = None
                except KeyError, ValidationError, ProviderUnavailableError:
                    review_result = None
        resumed = review_result is not None
        if not resumed:
            # A corrupt or obsolete draft cannot supply fresh review instructions.
            repair_findings = []
        report_progress(
            progress,
            stage="context_package",
            step="resuming_draft" if resumed else "drafting",
            message=(
                "Resuming the saved Context draft"
                if resumed
                else "Drafting the Context package"
            ),
        )
        if pending_error is not None:
            review_result, _ = await ContextPackageService._repair_statements(
                provider,
                draft_request,
                review_result,
                pending_error,
                authoritative_sources,
                answers,
                notes,
                save_draft,
                permission_scope=permission_scope,
            )
        if review_result is None and base is not None:
            review_result = await revise_package(
                provider,
                draft_request,
                base,
                render_prompt(
                    "context/package_revision_messages",
                    "revise_saved_package",
                    unchanged="Return an empty edits list if nothing changes."
                    if allow_unchanged
                    else "",
                ),
                render,
                allow_unchanged=allow_unchanged,
            )
        if review_result is None:
            review_result, _ = await ContextPackageService._request_markdown(
                provider,
                draft_request,
                authoritative_sources,
                answers,
                notes,
                progress,
                save_draft,
                fast_draft=fast_draft,
                permission_scope=permission_scope,
            )
        report_progress(
            progress,
            stage="context_package",
            step="coverage_review",
            message=(
                "Checking corrected statements and related rules"
                if patch_review
                else "Checking that important details were included"
            ),
        )

        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            await save_draft(review_result)
            package = ContextPackageService._context_output(review_result)
            missing = []
            if cases:
                present = present_case_ids(package)
                missing = [key for key in cases if key not in present]
            if missing:
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message="Adding individually traceable acceptance cases",
                )
                patch_review = None
                # Missing cases are append-only. Give each writer the same heading
                # index and evidence, then merge verified additions in one place.
                headings = ContextPackageOutput(
                    sections=[
                        section.model_copy(update={"statements": []})
                        for section in package.sections
                    ]
                )

                limit = asyncio.Semaphore(
                    min(3, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)
                )

                failure: Exception | None = None

                async def append_cases(
                    ids: tuple[str, ...],
                    base: ContextPackageOutput = headings,
                    slots: asyncio.Semaphore = limit,
                ) -> AIResult | None:
                    """Draft the missing acceptance cases assigned to this batch."""
                    nonlocal failure

                    def validate_cases(candidate: AIResult) -> None:
                        """Verify the additions preserve the rest of the package."""
                        validate_case_append(
                            base, ContextPackageService._context_output(candidate), ids
                        )
                        render(candidate)

                    async with slots:
                        if failure is not None:
                            return None
                        try:
                            return await revise_package(
                                provider,
                                request,
                                base,
                                render_prompt(
                                    "context/package_revision_messages",
                                    "missing_acceptance_cases",
                                    rows="\n".join(
                                        f"{key}: {cases[key]}" for key in ids
                                    ),
                                ),
                                validate_cases,
                            )
                        except Exception as error:
                            failure = failure or error
                            return None

                groups = list(batched(missing, CASE_REPAIR_BATCH_SIZE, strict=False))
                # Start the next independent batch when any slot opens. Only the
                # ordered consumer mutates the package and saves checkpoints.
                tasks = [asyncio.create_task(append_cases(ids)) for ids in groups]
                try:
                    for ids, task in zip(groups, tasks, strict=True):
                        result = await task
                        if result is None:
                            continue
                        additions = PackageRevision(
                            edits=[
                                StatementEdit(
                                    heading=section.heading,
                                    old_text=None,
                                    statement=item,
                                )
                                for section in result.output.sections
                                for item in section.statements
                            ]
                        )
                        merged = apply_revision(package, additions)
                        validate_case_append(package, merged, ids)
                        review_result = replace(
                            result,
                            output=merged,
                            response_hash=hashlib.sha256(
                                merged.model_dump_json().encode()
                            ).hexdigest(),
                        )
                        render(review_result)
                        package = merged
                        await save_draft(review_result)
                finally:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                if failure is not None:
                    raise failure
                report_progress(
                    progress,
                    stage="context_package",
                    step="coverage_review",
                    message="Reviewing the complete Context Package",
                )
            if checkpoint is not None and attempt == 0:
                # The checkpoint already contains the validated, assembled draft.
                # Only its private reference belongs in the durable event log.
                report_progress(
                    progress,
                    stage="context_package",
                    step="draft_ready",
                    message="Draft ready for review",
                    draft_checkpoint=checkpoint,
                )
            try:
                change = ContextChange.between(base, package) if feedback_id else None
                audit = await _audit_package(
                    provider,
                    request,
                    package,
                    repair_findings,
                    patch_review,
                    storage,
                    has_cases=bool(cases),
                    change=change,
                )
                if change is not None:
                    change.require_proof(audit.output)
                break
            except QualityReviewError as exc:
                if attempt == _INVALID_RESPONSE_ATTEMPTS - 1:
                    raise
                failures = exc.repair_detail
                if failures not in repair_findings:
                    repair_findings.append(failures)
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message="Correcting gaps in the business context",
                )
                # Only a full review can establish which statements are safe to reuse.
                scope = (
                    RepairScope.local(package, exc.review)
                    if patch_review is None and prior_markdown is None
                    else None
                )
                view = scope.repair_view(package) if scope else package

                async def save_review_patch(
                    result: AIResult, error: ProviderUnavailableError
                ) -> tuple[ContextPackageOutput, str]:
                    """Save partial edits and return just the rejected statements."""
                    if not isinstance(error, ContextStatementError):
                        raise error
                    await save_draft(result, pending=True)
                    candidate = ContextPackageService._context_output(result)
                    return error.repair_view(candidate), error.detail

                review_result = await revise_package(
                    provider,
                    scope.evidence(request, view) if scope else request,
                    package,
                    failures,
                    render,
                    visible=view,
                    on_partial=save_review_patch,
                )
                patch_review = (
                    scope.after_patch(
                        request,
                        package,
                        ContextPackageService._context_output(review_result),
                    )
                    if scope
                    else None
                )
        # The reviewed replacement may correct or retract an earlier claim.
        # Unioning both drafts would reintroduce the claim the reviewer removed.
        markdown = render(review_result)
        return provider.total(review_result), markdown

    @staticmethod
    def _expand_draft_references(
        result: AIResult,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
    ) -> AIResult:
        """Expand short IDs before validation, repair, review or persistence."""
        allowed = {
            *(str(source.artifact_id) for source in sources.sources),
            *(str(answer.id) for answer in answers),
            *(str(note.id) for note in notes if not note.answered_question),
        }
        by_key: dict[str, set[str]] = {}
        for value in allowed:
            by_key.setdefault("@" + value[:8], set()).add(value)
        package = ContextPackageService._context_output(result)
        if not any(
            ref.startswith("@")
            for section in package.sections
            for row in section.statements
            for ref in row.source_references
        ):
            return result
        candidate = package.model_copy(deep=True)
        for section in candidate.sections:
            for row in section.statements:
                for i, ref in enumerate(row.source_references):
                    if not ref.startswith("@"):
                        continue
                    choices = by_key.get(ref.casefold())
                    # An unresolved alias must never fall through to a filename
                    # that happens to look like a short ID.
                    row.source_references[i] = (
                        next(iter(choices)) if choices and len(choices) == 1 else ""
                    )
        return replace(
            result,
            output=candidate,
            response_hash=hashlib.sha256(
                candidate.model_dump_json().encode()
            ).hexdigest(),
        )

    @staticmethod
    async def _request_markdown(
        provider: AIProvider,
        request: AIRequest,
        authoritative_sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
        progress: ProgressReporter | None = None,
        save_draft: Callable[..., Awaitable[None]] | None = None,
        *,
        fast_draft: bool = False,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
    ) -> tuple[AIResult, str]:
        """Request and validate one structured Context Package response."""
        rejected: set[str] = set()

        def render(result: AIResult) -> str:
            return ContextPackageService._render_markdown(
                result,
                authoritative_sources,
                answers,
                notes,
                permission_scope=permission_scope,
            )

        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            result = None
            try:
                try:
                    draft = replace(request, recovery=attempt > 0)
                    if fast_draft and attempt == 0:
                        draft = replace(
                            draft,
                            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
                        )
                    result = await generate_draft(
                        provider,
                        draft,
                        tuple(str(a.id) for a in answers)
                        + tuple(str(n.id) for n in notes if not n.answered_question),
                    )
                except StructuredResponseError as error:
                    result = await repair_draft_fields(provider, request, error)
                result = ContextPackageService._expand_draft_references(
                    result, authoritative_sources, answers, notes
                )
                return result, render(result)
            except ContextStatementError as exc:
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message=(
                        f"Checking evidence for {len(exc.issues)} statements "
                        "and preserving the rest of the draft"
                    ),
                )
                return await ContextPackageService._repair_statements(
                    provider,
                    request,
                    result,
                    exc,
                    authoritative_sources,
                    answers,
                    notes,
                    save_draft,
                    permission_scope=permission_scope,
                )
            except ProviderUnavailableError as exc:
                if result is not None and exc.error_code == "provider_invalid_response":
                    exc.rejected_candidate_hash = hashlib.sha256(
                        result.output.model_dump_json().encode()
                    ).hexdigest()
                    if exc.rejected_candidate_hash in rejected:
                        raise
                    rejected.add(exc.rejected_candidate_hash)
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
                                    detail=getattr(exc, "detail", exc.message),
                                )
                            ),
                        ),
                    ),
                )
        raise AssertionError("unreachable")

    @staticmethod
    async def _repair_statements(
        provider: AIProvider,
        request: AIRequest,
        original: AIResult,
        failure: ContextStatementError,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
        save_draft: Callable[..., Awaitable[None]] | None = None,
        *,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
    ) -> tuple[AIResult, str]:
        """Repair all rejected rows together, preserving every accepted statement."""
        package = ContextPackageService._context_output(original)
        targets = set(failure.issues)

        async def on_partial(
            result: AIResult, error: ProviderUnavailableError
        ) -> tuple[ContextPackageOutput, str]:
            """Retain verified replacements when all remaining errors are in scope."""
            nonlocal package, targets
            if not isinstance(error, ContextStatementError):
                raise error
            if set(error.issues) <= targets:
                package = ContextPackageService._context_output(result)
                targets = set(error.issues)
                if save_draft is not None:
                    await save_draft(result, pending=True)
            return error.repair_view(package), error.detail

        latest = original
        unresolved = failure
        validated_markdown = None

        def validate(result: AIResult) -> None:
            """Verify the repair preserves every accepted row and all citations."""
            nonlocal latest, unresolved, validated_markdown
            candidate = ContextPackageService._context_output(result)
            if len(candidate.sections) != len(package.sections):
                raise ValueError("Keep the original topics.")
            for i, (before, after) in enumerate(
                zip(package.sections, candidate.sections, strict=True)
            ):
                if before.heading != after.heading or len(before.statements) != len(
                    after.statements
                ):
                    raise ValueError("Replace only the listed statements in place.")
                for j, (old, new) in enumerate(
                    zip(before.statements, after.statements, strict=True)
                ):
                    if (i, j) not in targets and old != new:
                        raise ValueError("Preserve all accepted statements.")
            try:
                validated_markdown = ContextPackageService._render_markdown(
                    result,
                    sources,
                    answers,
                    notes,
                    permission_scope=permission_scope,
                )
            except ContextStatementError as error:
                # Preserve successful edits even when another row remains blocked.
                latest, unresolved = result, error
                raise

        if save_draft is not None and all(
            package.sections[i].statements[j].permission is not None
            and "needs one cited passage" in issue
            for (i, j), issue in failure.issues.items()
        ):
            await save_draft(original, pending=True)
        try:
            repaired = await revise_package(
                provider,
                failure.repair_request(request, package),
                package,
                failure.detail,
                validate,
                visible=failure.repair_view(package),
                on_partial=on_partial,
            )
        except (ContextStatementError, ValueError) as remaining:
            # Only a cited but unsupported grant may become an open question.
            # Missing or malformed citations must still be corrected.
            candidate = ContextPackageService._context_output(latest).model_copy(
                deep=True
            )
            references = ContextPackageService._reference_index(sources, answers, notes)
            for i, j in unresolved.issues:
                row = original.output.sections[i].statements[j]
                if row.permission is None or not row.source_references:
                    raise unresolved from remaining
                citations = ContextPackageService._canonical_references(
                    row.source_references, references
                )
                if permission_supported(
                    row.permission, citations, sources, answers, notes
                ):
                    raise unresolved from remaining
                permission = row.permission
                candidate.sections[i].statements[j] = ContextPackageStatementOutput(
                    text=(
                        f"Can {permission.role} {permission.action} {permission.scope}?"
                    ),
                    classification="open_item",
                    source_references=row.source_references,
                )
            repaired = replace(
                latest,
                output=candidate,
                response_hash=hashlib.sha256(
                    candidate.model_dump_json().encode()
                ).hexdigest(),
            )
            validate(repaired)
        # revise_package validates the exact replacement before returning it.
        assert validated_markdown is not None
        return repaired, validated_markdown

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
        *,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
    ) -> str:
        """Render structured Context Package sections as Markdown."""
        output = ContextPackageService._context_output(result)
        align_role_objects(output, sources, answers)
        flag_visibility_gaps(output)
        references = ContextPackageService._reference_index(sources, answers, notes)
        lines = ["# Context Package"]
        headings: set[str] = set()
        issues: dict[tuple[int, int], str] = {}
        permission_questions = []
        for i, section in enumerate(output.sections):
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
                for j, item in enumerate(section.statements):
                    try:
                        lines.append(
                            ContextPackageService._render_statement(
                                item, sources, answers, notes, references
                            )
                        )
                    except ProviderUnavailableError as error:
                        if error.error_code != "provider_invalid_response":
                            raise
                        if isinstance(error, UnsupportedPermissionScope):
                            if permission_scope == "clarify":
                                permission_questions.append(error.question)
                                continue
                            if permission_scope == "defer":
                                permission = item.permission
                                if permission is None:
                                    raise error
                                item = ContextPackageStatementOutput(
                                    text=(
                                        f"The scope for the '{permission.role}' role "
                                        f"to '{permission.action}' is not confirmed."
                                    ),
                                    classification="open_item",
                                    source_references=item.source_references,
                                )
                                section.statements[j] = item
                                lines.append(
                                    ContextPackageService._render_statement(
                                        item, sources, answers, notes, references
                                    )
                                )
                                continue
                        issues[i, j] = getattr(
                            error, "detail", "Use a supplied evidence ID."
                        )
        if issues:
            raise ContextStatementError(issues, output)
        if permission_questions:
            raise PermissionClarificationRequired(permission_questions)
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
            f"- Project note: [Conversation note | {note.id}]"
            for note in notes
            if not note.answered_question
        )
        rendered = "\n".join((*lines, *register)).strip()
        return compact_context_text(rendered)

    @staticmethod
    def _render_statement(
        statement: ContextPackageStatementOutput,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...] = (),
        references: dict[str, str] | None = None,
    ) -> str:
        """Render one package statement with canonical source references."""
        if references is None:
            references = ContextPackageService._reference_index(sources, answers, notes)
        citations = ContextPackageService._canonical_references(
            statement.source_references, references
        )
        if not citations and statement.classification != "open_item":
            raise ContextPackageService._invalid_statement(
                "This statement needs a supplied source, answer or note ID."
            )
        if statement.permission and not permission_supported(
            statement.permission, citations, sources, answers, notes
        ):
            raise UnsupportedPermissionScope(statement.permission, citations)
        label = statement.classification.replace("_", " ").capitalize()
        statement_text = " ".join(statement.text.splitlines()).strip()
        return f"- **{label}:** {statement_text} {' '.join(citations)}"

    @staticmethod
    def _reference_index(
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
    ) -> dict[str, str]:
        """Index authorized IDs and unambiguous filenames once per render."""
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
            if note.answered_question:
                continue
            canonical = f"Conversation note | {note.id}"
            for accepted in (str(note.id), canonical):
                candidates[accepted.casefold()] = canonical

        for filename, matches in filenames.items():
            if len(matches) == 1:
                candidates.setdefault(filename, matches[0])
        return candidates

    @staticmethod
    def _canonical_references(
        references: list[str], candidates: dict[str, str]
    ) -> list[str]:
        """Normalize and deduplicate references to selected source artifacts."""
        canonicalized: list[str] = []
        seen: set[str] = set()
        for reference in references:
            normalized = ContextPackageService._normalize_reference(reference)
            normalized = normalized.removeprefix("artifact_id: ").strip()
            match = candidates.get(normalized.casefold())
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
        if isinstance(exc, ValueError):
            # A rejected edit or stale anchor has exhausted its local retries.
            # Replaying the same checkpoint cannot fix it as a transport outage.
            exc = ContextCorrectionError()
        if isinstance(exc, ProviderUnavailableError):
            exc.validation_input_hash = handle.input_hash
        code = (
            exc.error_code
            if isinstance(exc, ProviderUnavailableError)
            else "provider_unavailable"
        )
        await ContextPackageService._fail_execution(
            session,
            handle,
            code,
            validation_summary(exc) or "Context Package generation failed.",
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
