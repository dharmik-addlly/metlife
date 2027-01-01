"""Generate an immutable Context Package and its Data Owner approval.

The service validates the accepted clarification and source inputs, asks the
provider for structured content and renders the review artifact. Generation, artifact
staging and failure cleanup are committed as one controlled operation.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from itertools import batched
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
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
    reported_total,
    request_digest,
)
from core.v1.services.agents.runtime.decision_evidence import substantive_answer
from core.v1.services.agents.runtime.evidence_scope import (
    compact_context_text,
    source_context_selection,
)
from core.v1.services.agents.runtime.preparation import ContextPreview, preview_context
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    candidate_pointer,
    check_source_inventory,
    merge_group_reviews,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageStatementOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    validation_summary,
)
from core.v1.services.context.context_evidence import (
    ContextEvidence,
    GroundingRecord,
)
from core.v1.services.context.context_records import (
    ContextRecord,
    OwnerReview,
    matching_record,
    read_context_record,
    replacement_anchors,
    save_context_record,
)
from core.v1.services.context.early_draft import early_drafts
from core.v1.services.context.evidence_repair import (
    apply_corrections,
    partial_corrections,
    repair_request,
)
from core.v1.services.context.input_fingerprint import (
    InputFingerprint,
)
from core.v1.services.context.large_source_evidence import (
    LargeSourceEvidence,
    PreparedDocuments,
)
from core.v1.services.context.package_draft import (
    generate_draft,
    retain_result_rows,
    retain_role_defaults,
)
from core.v1.services.context.package_review import (
    ContextChange,
    PatchReview,
    RepairScope,
    grant_retention_checks,
    unchanged_inventory_proofs,
)
from core.v1.services.context.package_revision import (
    CASE_REPAIR_BATCH_SIZE,
    PackageRevision,
    StatementEdit,
    acceptance_cases,
    answer_revision_request,
    apply_revision,
    present_case_ids,
    repair_draft_fields,
    repair_inventory,
    revise_package,
    saved_package,
    statement_citations,
    validate_case_append,
)
from core.v1.services.context.permission_evidence import (
    GrantRetry,
    PermissionClarificationRequired,
    PermissionEvidence,
    review_permissions,
)
from core.v1.services.context.prompt_budget import (
    compact_messages_to_budget,
    require_message_budget,
)
from core.v1.services.context.provisional_cases import result_tables
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_inventory import (
    InvalidInventoryEvidence,
    PreparedSource,
    inventory_rows,
    owning_paths,
    validate_inventory,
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
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
)
from utils.v1.async_cleanup import finish_before_cancel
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
_RESERVED_HEADINGS = {"context package", "source register", "sources and answers"}
logger = logging.getLogger(__name__)


class _ContextUsage(ProviderMeter):
    """Count responses once, including rejected drafts and parallel reviews."""

    def __init__(self, provider: AIProvider) -> None:
        """Track one package attempt without retaining any intermediate output."""
        self.provider = provider
        self.started = perf_counter()
        self.inputs: int | None = 0
        self.outputs: int | None = 0
        self.cached: int | None = 0
        self.explicit = False
        self.review: ArtifactQualityReview | None = None
        self.owner_review: OwnerReview | None = None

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
        self.inputs = reported_total((self.inputs, response.input_token_count))
        self.outputs = reported_total((self.outputs, response.output_token_count))
        self.cached = reported_total((self.cached, response.cached_input_token_count))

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


class ContextStatementError(ProviderUnavailableError):
    """Keep precise repair instructions separate from public diagnostics."""

    def __init__(
        self,
        issues: dict[tuple[int, int], str],
        package: ContextPackageOutput,
        *,
        rule_mismatch: bool = False,
    ) -> None:
        """Identify failed statements and bind the findings to this candidate."""
        self.issues = issues
        self.rule_mismatch = rule_mismatch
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
            if rule_mismatch:
                reason = "permission rule and source mismatch"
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


def _review_level(
    request: AIRequest, package: ContextPackageOutput, *, has_cases: bool
) -> Literal["low", "medium", "high"]:
    """Use ordinary reasoning for compact first drafts and bounded text reviews.

    Keep the independent review, complete source inventory and citation checks
    at either level. Escalate revisions, structured cases and recorded decisions.
    """
    if (
        not request.recovery
        and not has_cases
        and not package.source_inventory
        and not request.messages
        and len(request.sources) > 1
        and all(isinstance(source.content, str) for source in request.sources)
        and sum(len(source.content) for source in request.sources) <= 32_000
        and all(
            row.classification == "supported"
            for section in package.sections
            for row in section.statements
        )
    ):
        return gemini_config.GEMINI_DESIGN_THINKING_LEVEL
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
    return gemini_config.GEMINI_DESIGN_THINKING_LEVEL


def _bounded_passage_review(request: AIRequest, package: ContextPackageOutput) -> bool:
    """Only a first draft with one primary text and limited uncertainty qualifies."""
    primary = [
        str(s.artifact_id) for s in request.sources if s.category != "data_sample"
    ]
    if (
        request.recovery
        or request.revision_binding
        or request.messages
        or package.source_inventory
        or len(primary) != 1
        or any(
            isinstance(s, PreparedSource) or not isinstance(s.content, str)
            for s in request.sources
        )
        or sum(len(s.content) for s in request.sources) > 32_000
    ):
        return False
    unresolved = [
        row
        for section in package.sections
        for row in section.statements
        if row.classification != "supported"
    ]
    return len(unresolved) <= 1 and all(
        row.classification == "open_item" and row.source_references == primary
        for row in unresolved
    )


def _context_note(record: GroundingRecord, feedback_id: UUID | None) -> AIMessage:
    """Mark only the confirmed owner request as the current change."""
    return AIMessage(
        role="user",
        text=render_prompt(
            "context/context_package_service_messages",
            "requested_change"
            if record.id == feedback_id
            else "project_note_conversation_note",
            id=str(record.id),
            body=record.body,
        ),
    )


def _revision_request(
    request: AIRequest, prior_markdown: str | None
) -> tuple[AIRequest, ContextPackageOutput | None]:
    """Prefer structured revisions, retaining original text for older packages."""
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
    return request, base


def draft_with_cases(request: AIRequest, cases: dict[str, str]) -> AIRequest:
    """Use the same acceptance obligations during clarification and generation."""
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
    return draft_request


def _initial_result_tables(
    request: AIRequest, prior_markdown: str | None, feedback_id: UUID | None
) -> dict[tuple[str, str], ContextPackageOutput] | None:
    """Allow explicit user revisions to supersede the original source rows."""
    if prior_markdown or feedback_id:
        return None
    return result_tables(request.sources)


def _preserve_source_rows(
    result: AIResult,
    request: AIRequest,
    tables: dict[tuple[str, str], ContextPackageOutput] | None,
) -> AIResult:
    """Restore missing source rows before review, including on resume."""
    if tables is None:
        return result
    if not tables and not any(
        row.permission
        for section in result.output.sections
        for row in section.statements
    ):
        return result
    draft = result.output.model_copy(deep=True)
    retain_result_rows(draft, tables)
    retain_role_defaults(draft, request.sources)
    if draft == result.output:
        return result
    return replace(
        result,
        output=draft,
        response_hash=hashlib.sha256(draft.model_dump_json().encode()).hexdigest(),
    )


def _validate_traceability(request: AIRequest, package: ContextPackageOutput) -> None:
    """Bind a labelled grant to its own verified rule and cited document."""
    rules = validate_inventory(request.sources, package.source_inventory)
    issues = {
        (i, j): "Use the governing need ID from the cited document in rule_id, "
        "include its original source_inventory quote or omit the ID if unnumbered."
        for i, section in enumerate(package.sections)
        for j, row in enumerate(section.statements)
        if row.permission
        and row.permission.rule_id
        and rules.get(row.permission.rule_id, set()).isdisjoint(row.source_references)
    }
    if issues:
        raise ContextStatementError(issues, package, rule_mismatch=True)


async def _audit_edits(
    provider: AIProvider,
    patch: PatchReview,
    storage: ArtifactStorage | None,
    *,
    owner_revision: bool = False,
) -> AIResult | None:
    """Accept scoped proof only if each check cites an actual edit."""
    try:
        audit = await review_artifact(
            provider,
            replace(patch.request, recovery=True),
            patch.candidate,
            review_instruction=render_prompt(
                "context/context_package_service_messages",
                "review_visual_revision"
                if owner_revision
                else "review_changed_sections",
                checks=json.dumps(
                    patch.checks, ensure_ascii=False, separators=(",", ":")
                ),
            ),
            required_coverage_ids=set(patch.checks),
            citation_paths=patch.edited_paths,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            include_generation_contract=False,
            thinking_level="low"
            if owner_revision
            else gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            resume_coverage=True,
            storage=storage,
        )
    except InvalidReviewResponseError:
        return None
    return audit if patch.verified(audit.output) else None


async def _append_missing_cases(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    cases: dict[str, str],
    missing: list[str],
    render: Callable[[AIResult], str],
    save_draft: Callable[[AIResult], Awaitable[None]],
) -> AIResult:
    """Expand independent missing cases, then merge and checkpoint in source order."""
    result = None
    # Missing cases are append-only. Give each writer the same heading
    # index and evidence, then merge verified additions in one place.
    headings = ContextPackageOutput(
        sections=[
            section.model_copy(update={"statements": []})
            for section in package.sections
        ]
    )

    limit = asyncio.Semaphore(min(3, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY))

    failure: Exception | None = None

    async def append_cases(
        ids: tuple[str, ...],
        base: ContextPackageOutput = headings,
        slots: asyncio.Semaphore = limit,
        inventory: dict[str, str] = cases,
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
                        rows="\n".join(f"{key}: {inventory[key]}" for key in ids),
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
            result = replace(
                result,
                output=merged,
                response_hash=hashlib.sha256(
                    merged.model_dump_json().encode()
                ).hexdigest(),
            )
            render(result)
            package = merged
            await save_draft(result)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    if failure is not None:
        raise failure
    assert result is not None
    return result


def _exact_permission(
    package: ContextPackageOutput, evidence: PermissionEvidence, request: AIRequest
) -> tuple[str, str] | None:
    """A complete single-declaration policy can share the independent coverage audit."""
    from core.v1.services.context.source_extractors import label_untrusted_text

    if (
        len(package.sections) != 1
        or len(package.sections[0].statements) != 1
        or package.source_inventory
        or evidence.answers
        or evidence.records
        or request.messages
        or evidence.sources.sources_skipped
        or len(request.sources) != 1
        or request.sources != evidence.sources.sources
    ):
        return None
    row = package.sections[0].statements[0]
    source = request.sources[0]
    if (
        row.classification != "supported"
        or isinstance(source, PreparedSource)
        or row.source_references != [str(source.artifact_id)]
    ):
        return None
    grant = row.permission
    if (
        grant is None
        or not re.fullmatch(r"[A-Za-z]+", grant.role)
        or not re.fullmatch(r"[A-Za-z]+", grant.action)
        or not re.fullmatch(r"all [A-Za-z]+", grant.scope, re.IGNORECASE)
    ):
        return None
    # Match a complete source declaration. A trailing exception, further role,
    # authority statement or a partial digest keeps the separate access check.
    exact = {row.text}
    if grant.rule_id is None:
        exact.add(f"{grant.role} may {grant.action} {grant.scope}.")
    if not any(source.content in (line, label_untrusted_text(line)) for line in exact):
        return None
    return "/sections/0/statements/0/text", row.text


def _package_review_instruction(bound_grant: tuple[str, str] | None) -> str:
    """Focus only a one-statement, one-source authority comparison."""
    stage = (
        render_prompt(
            "context/context_package_service_messages", "sole_authority_review"
        )
        if bound_grant
        else load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE_REVIEW)
    )
    return load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT) + "\n\n" + stage


async def _audit_coverage(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: list[str],
    patch: PatchReview | None,
    storage: ArtifactStorage | None,
    *,
    has_cases: bool,
    parallel_grants: bool = False,
    bound_grant: tuple[str, str] | None = None,
    cached_only: bool = False,
    change: ContextChange | None = None,
    retained: dict[str, CoverageCheck] | None = None,
) -> AIResult:
    """A validated local repair may close its own findings. Otherwise recheck all."""
    if patch is not None:
        audit = await _audit_edits(provider, patch, storage)
        if audit is not None:
            return audit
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
    instruction = _package_review_instruction(bound_grant)
    retention = grant_retention_checks(findings, package)
    required = set(retention)
    addenda: list[str] = []
    if bound_grant:
        required.add("DIRECT-GRANT-1")
        addenda.append(
            render_prompt(
                "context/context_package_service_messages",
                "verify_direct_grant",
                declaration=bound_grant[1],
                location=bound_grant[0],
            )
        )
    if retention:
        addenda.append(
            render_prompt(
                "context/context_package_service_messages",
                "verify_previous_grants",
                grants=json.dumps(retention, ensure_ascii=False, separators=(",", ":")),
            )
        )
    coverage_request = request
    if change is not None:
        required.add("CONTEXT-CHANGE")
        if len(change.changed_paths) > 1:
            paths = change.proof_paths()
            required.update(paths)
            addenda.append(
                render_prompt(
                    "context/context_package_service_messages",
                    "verify_change_paths",
                    paths=json.dumps(paths, separators=(",", ":")),
                )
            )
        addenda.append(
            render_prompt(
                "context/context_package_service_messages",
                "verify_requested_change",
                changes=json.dumps(
                    {
                        "changed_paths": change.changed_paths,
                        "removed_or_replaced": change.removed,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
        )
    if retained and change is not None:
        # Keep every source and the complete candidate in view. The reviewer
        # must challenge the prior checks against the new owner instruction.
        addenda.append(
            render_prompt(
                "context/context_package_service_messages",
                "review_retained_inventory",
                identifiers=json.dumps(sorted(retained), separators=(",", ":")),
                changed=json.dumps(change.changed_paths, separators=(",", ":")),
            )
        )
    if addenda:
        check = AIMessage(role="user", text="\n\n".join(addenda))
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
    if has_cases:
        # The separate permission audit keeps its configured review level.
        # Only an initial, settled package can qualify for exact-row review.
        standard = (
            parallel_grants
            and not request.recovery
            and not request.revision_binding
            and change is None
            and all(m.decision_records for m in request.messages)
            and all(
                row.classification == "supported"
                for section in package.sections
                for row in section.statements
            )
        )
    else:
        standard = _bounded_passage_review(coverage_request, package)
    coverage = review_artifact(
        provider,
        coverage_request,
        package,
        review_instruction=instruction,
        thinking_level=_review_level(coverage_request, package, has_cases=has_cases),
        allow_standard_passage_review=(
            standard
            and patch is None
            and (
                request.thinking_level == "low"
                or (
                    request.thinking_level == "medium"
                    and not request.messages
                    and change is None
                    and not findings
                    and not request.recovery
                    and not request.revision_binding
                    and all(
                        row.classification == "supported" and not row.permission
                        for section in package.sections
                        for row in section.statements
                    )
                )
            )
        ),
        required_coverage_ids=required or None,
        retained_inventory=retained,
        **options,
    )
    result = await coverage
    if retained and change is not None:
        checked_paths = {
            row.candidate_location
            for row in result.output.coverage
            if row.status == "covered" and row.candidate_quote
        }
        if not set(change.changed_paths) <= checked_paths:
            # A missing edit proof cannot pass on the strength of a prior verdict.
            raise InvalidReviewResponseError(
                diagnostics={"category": "incomplete_revision_coverage"}
            )
    return result


def _restricted_revision(
    retry: GrantRetry,
    result: AIResult,
    review: ArtifactQualityReview,
    render: Callable[[AIResult], str],
) -> AIResult | None:
    """Require an exact grant edit with valid citations before repeating both checks."""
    draft = retry.restricted_draft(result.output, review)
    if draft is None:
        return None
    proposed = replace(
        result,
        output=draft,
        response_hash=hashlib.sha256(draft.model_dump_json().encode()).hexdigest(),
    )
    try:
        render(proposed)
    except ValueError, ProviderUnavailableError:
        return None
    return proposed


def _offer_preview(
    preview: ContextPreview | None,
    answers: tuple[Message, ...],
    render: Callable[[AIResult], str],
    package: ContextPackageOutput,
    review_result: AIResult,
    cases: dict[str, str],
    *,
    reviewed: bool,
    revising: bool = False,
) -> None:
    """Prepare only the plan until the reviewed version is committed and approved."""
    # Initial answers can trigger another question. An owner revision has a
    # saved baseline and its private plan is discarded if either audit fails.
    defer = bool(cases and answers and not revising)
    if preview is None or defer != reviewed:
        return
    # A changed section cannot contribute a private story. The
    # planner must still check all answers and cross-section rules.
    stories = tuple(
        (section.heading, *draft)
        for section in package.sections
        if (draft := preview.starters.get(section.model_dump_json()))
    )
    preview.offer(
        render(review_result),
        stories=stories,
        hold_writers=True,
    )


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
    permission_evidence: PermissionEvidence | None = None,
    grant_retry: GrantRetry | None = None,
    retained: dict[str, CoverageCheck] | None = None,
    prior_review: ArtifactQualityReview | None = None,
    unchanged_grants: set[str] | None = None,
) -> AIResult:
    """Every grant needs independent proof, even on a local repair or resume."""
    grants = any(
        row.permission for section in package.sections for row in section.statements
    )
    if grants and permission_evidence is None:
        raise InvalidReviewResponseError()
    if grants and patch is None:
        # Avoid buying an independent permission verdict on a draft that
        # already fails a required ID check before coverage can even start.
        check_source_inventory(
            package, "", inventory_rows(request.sources, package.source_inventory)
        )
    bound_grant = None
    if (
        gemini_config.GEMINI_CONSOLIDATE_PROVEN_REVIEWS
        and grants
        and permission_evidence is not None
        and not findings
        and patch is None
        and change is None
        and not request.recovery
        and not request.revision_binding
    ):
        bound_grant = _exact_permission(package, permission_evidence, request)
    parallel = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY >= 2
    coverage = _audit_coverage(
        provider,
        request,
        package,
        findings,
        patch,
        storage,
        has_cases=has_cases,
        parallel_grants=grants and parallel and bound_grant is None,
        bound_grant=bound_grant,
        cached_only=cached_only,
        change=change,
        retained=retained,
    )
    if not grants:
        return await coverage
    if bound_grant:
        result = await coverage
        if any(
            (subject := COVERAGE_ID.match(check.evidence))
            and subject[1] == "DIRECT-GRANT-1"
            and check.status == "covered"
            and (
                candidate_pointer(check.candidate_location, "ContextPackageOutput"),
                check.candidate_quote,
            )
            == bound_grant
            for check in result.output.coverage
        ):
            return result

        # Preserve the completed meaning review while requesting the missing
        # authority proof through the ordinary grant-review route.
        async def completed() -> AIResult:
            """Reuse the independently verified package verdict."""
            return result

        coverage = completed()

    assert permission_evidence is not None

    async def access() -> AIResult:
        """Check permission claims against the evidence used for this revision."""
        return await review_permissions(
            provider,
            request,
            package,
            evidence=permission_evidence,
            retry=grant_retry,
            prior_review=prior_review,
            retained_ids=set(retained) if retained else None,
            unchanged_grants=unchanged_grants,
            storage=storage,
            cached_only=cached_only,
            full_coverage=patch is None
            or (
                patch.candidate.sections == package.sections
                # The complete candidate stays visible on an answer-only
                # append. Grant proofs still use the original full request.
                and (patch.request.sources == request.sources or patch.answer_append)
            ),
        )

    can_resume = parallel and storage is not None and not cached_only

    async def collect(
        review: Awaitable[AIResult],
    ) -> AIResult | QualityReviewError | InvalidReviewResponseError:
        """Collect material findings from both checks and propagate transport errors."""
        try:
            return await review
        except QualityReviewError as exc:
            return exc
        except InvalidReviewResponseError as exc:
            # Let the sibling save its verified result for the next attempt.
            # Cancellation and transport failures still stop both reviewers.
            if not can_resume or not exc.recoverable_response:
                raise
            return exc

    started = perf_counter()
    outcomes = (
        await gather_ordered((collect(coverage), collect(access())))
        if parallel
        else [await collect(coverage), await collect(access())]
    )
    results = []
    for outcome in outcomes:
        if isinstance(outcome, InvalidReviewResponseError):
            raise outcome
        results.append(outcome)
    return merge_group_reviews(results, package, started, include_first_coverage=True)


def _prior_audit_inputs(
    request: AIRequest,
    note: GroundingRecord,
    records: tuple[GroundingRecord, ...],
    binding: OwnerReview | None,
) -> tuple[AIRequest, ContextChange | None] | None:
    """Recover the exact note roles and change checks submitted to the prior audit."""
    messages = list(request.messages)
    current = _context_note(note, note.id)
    if messages.count(current) != 1:
        return None
    messages.remove(current)
    change = None
    if binding is not None:
        previous = next((r for r in records if r.id == binding.feedback_id), None)
        if previous is None:
            return None
        ordinary = _context_note(previous, None)
        if messages.count(ordinary) != 1:
            return None
        messages[messages.index(ordinary)] = _context_note(previous, previous.id)
        change = ContextChange(binding.changed_paths, binding.removed)
    return replace(request, messages=tuple(messages)), change


async def _audit_owner_revision(
    provider: AIProvider,
    request: AIRequest,
    evidence: PermissionEvidence,
    feedback_id: UUID,
    before: ContextPackageOutput,
    after: ContextPackageOutput,
    change: ContextChange,
    record: ContextRecord,
    storage: ArtifactStorage,
) -> AIResult | None:
    """Verify prior evidence before limiting this owner revision's checks."""
    note = next((item for item in evidence.records if item.id == feedback_id), None)
    if not note or not record.review or not record.review.coverage:
        return None
    edits = change.visual_edits(before, after, note.body, str(note.id))
    if not edits and not before.source_inventory:
        return None
    old_evidence = replace(
        evidence, records=tuple(r for r in evidence.records if r.id != feedback_id)
    )
    inputs = _prior_audit_inputs(
        request, note, old_evidence.records, record.owner_review
    )
    if inputs is None:
        return None
    original, previous_change = inputs
    # The reviewed working record is already tied to the exact Markdown,
    # source versions and extraction contract by read_context_record/matching_record.
    # For an initial inventory with no owner history, verify those bindings
    # directly. A later revision or a presentation-only edit needs cache replay.
    if not edits and not original.messages and previous_change is None:
        previous_review = record.review
        _validate_traceability(original, before)
        check_source_inventory(
            before, "", inventory_rows(original.sources, before.source_inventory)
        )
    else:
        try:
            previous = await _audit_package(
                provider,
                original,
                before,
                [],
                None,
                storage,
                has_cases=bool(
                    acceptance_cases(original.sources, before.source_inventory)
                ),
                cached_only=True,
                permission_evidence=old_evidence,
                change=previous_change,
            )
            if previous_change is not None:
                previous_change.require_proof(previous.output)
        except (
            InvalidReviewResponseError,
            QualityReviewError,
            PermissionClarificationRequired,
        ):
            return None
        if previous.output != record.review:
            return None
        previous_review = previous.output
    check_source_inventory(
        after, "", inventory_rows(request.sources, after.source_inventory)
    )
    if not edits:
        retained = unchanged_inventory_proofs(before, after, previous_review, note.body)
        # Unnumbered grants still have exact row identities and source citations.
        # The separate authorization review checks the new note against all of them.
        unchanged_grants = {
            f"/sections/{i}/statements/{j}/text"
            for i, (old, new) in enumerate(
                zip(before.sections, after.sections, strict=False)
            )
            if old.heading == new.heading
            for j, (a, b) in enumerate(
                zip(old.statements, new.statements, strict=False)
            )
            if a.permission and a == b
        }
        if not retained and not unchanged_grants:
            return None
        try:
            return await _audit_package(
                provider,
                request,
                after,
                [],
                None,
                storage,
                has_cases=bool(
                    acceptance_cases(request.sources, after.source_inventory)
                ),
                permission_evidence=evidence,
                change=change,
                retained=retained,
                prior_review=previous_review,
                unchanged_grants=unchanged_grants,
            )
        except InvalidReviewResponseError as exc:
            if exc.diagnostics.get("category") != "incomplete_revision_coverage":
                raise
            return None
    for check in edits.values():
        check["previous_evidence"] = "\n".join(
            row.evidence
            for row in previous_review.coverage
            if row.candidate_location == check["path"]
        )
    edits["CONTEXT-CHANGE"] = {"path": "/sections/", "request": note.body}
    return await _audit_edits(
        provider,
        PatchReview(request, after, edits, []),
        storage,
        owner_revision=True,
    )


async def _resume_patch_review(
    provider: AIProvider,
    request: AIRequest,
    package: ContextPackageOutput,
    findings: list[str],
    previous: object,
    storage: ArtifactStorage,
    *,
    has_cases: bool,
    permission_evidence: PermissionEvidence | None = None,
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
                "source_inventory": package.source_inventory,
                "sections": [
                    old if old is not None else new
                    for old, new in zip(previous, package.sections, strict=True)
                ],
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
            permission_evidence=permission_evidence,
        )
    except InvalidReviewResponseError:
        return None
    except QualityReviewError as error:
        if error.repair_detail == findings[0]:
            scope = RepairScope.local(before, error.review)
            if scope is not None:
                return scope.after_patch(request, before, package)
    return None


def _covered_grants(review: ArtifactQualityReview | None) -> set[str] | None:
    """Pass only positive, source-bound claims through the existing grant validator."""
    if review is None:
        return None
    return {
        row.candidate_location for row in review.coverage if row.status == "covered"
    }


def _draft_checkpoint(
    request: AIRequest,
    provider: AIProvider,
    scope: tuple[UUID | bool | None, ...] | str,
    sources: SourceContext,
    grounding: tuple[GroundingRecord, ...],
    *,
    prior: str | None = None,
    allow_unchanged: bool = False,
) -> str:
    """Bind a working draft to the full source selection and conversation history."""
    digest = request_digest(
        request,
        provider,
        scope=str(scope),
        prior=prior,
        allow_unchanged=allow_unchanged,
        evidence=InputFingerprint.build(sources, grounding),
    )
    return f"context-review/{digest}.json"


async def _has_requirements(session: AsyncSession, preview: ContextPreview) -> bool:
    """Avoid speculative first-baseline work once a baseline already exists."""
    system_id, version_id, _ = preview.key
    return (
        await session.scalar(
            select(Artifact.id)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == "requirement_baseline",
            )
            .limit(1)
        )
        is not None
    )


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
        replaced_source_id: UUID | None = None,
        progress: ProgressReporter | None = None,
        documents: PreparedDocuments | None = None,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
        permission_batch_id: UUID | None = None,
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
                                    (
                                        "context_refresh_base",
                                        "context_refresh_upload",
                                        "context_replaced_source",
                                        "context_removed_source",
                                    )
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
        revising_context = bool(
            revision or feedback_id or replaces_package_id or refresh_base_id
        )
        preview = None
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
                replacements=(
                    {refresh_source_id: replaced_source_id}
                    if refresh_source_id and replaced_source_id
                    else None
                ),
            )
            if not revising_context:
                preview = await preview_context(
                    session,
                    system_id,
                    conversation.system_version_id,
                    conversation_id,
                    correlation_id,
                    package_sources.classification,
                )
            elif feedback_id and prior_object and not refresh_base_id:
                preview = ContextPreview.reserve(
                    (system_id, conversation.system_version_id, conversation_id),
                    correlation_id,
                    package_sources.classification,
                )
                if preview:
                    if await _has_requirements(session, preview):
                        preview = None
                    await session.commit()
            result, markdown = await ContextPackageService._generate_markdown(
                provider,
                prepared_sources,
                replace(package_sources, sources=prepared_sources.sources),
                grounding.answers,
                progress,
                grounding=grounding.records,
                feedback_id=feedback_id,
                prior_markdown=prior_markdown,
                prior_artifact_id=prior_object.artifact_id if prior_object else None,
                replaced_source_id=replaced_source_id if refresh_source_id else None,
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
                permission_batch_id=permission_batch_id,
                preview=preview,
            )
        except PermissionClarificationRequired:
            if preview:
                preview.finish()
            await ExecutionService.fail(
                session,
                handle,
                error_code="execution_blocked",
                result_summary="The permission scope needs clarification.",
                blocked=True,
            )
            raise
        except BaseException as exc:
            if preview:
                preview.finish()
            await ContextPackageService._fail_provider(session, handle, exc)

        if (
            refresh_base_id is not None
            and prior_markdown is not None
            and refresh_source_id is None
            and replaced_source_id is None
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
                await ExecutionService.fail(
                    session,
                    handle,
                    error_code="stale_input",
                    result_summary="The approved Context changed while refreshing.",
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
                await ExecutionService.fail(
                    session,
                    handle,
                    error_code="persistence_failed",
                    result_summary="Context refresh could not be saved.",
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
            if preview:
                preview.finish()
            await ExecutionService.fail(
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
            if revising_context:
                # Recheck under the version lock in case a baseline appeared
                # during review. A rejected preview can never publish a plan.
                if provider.review is None:
                    if preview:
                        preview.finish()
                    preview = None
                else:
                    preview = preview or ContextPreview.reserve(
                        (system_id, conversation.system_version_id, conversation_id),
                        correlation_id,
                        package_sources.classification,
                    )
                    if preview and await _has_requirements(session, preview):
                        preview.finish()
                        preview = None
            artifact = await GeneratedArtifactService.add_models(
                session,
                staged,
                GeneratedArtifactMetadata(
                    system_id=system_id,
                    system_version_id=conversation.system_version_id,
                    created_by_id=principal.user_id,
                    kind="context_package",
                    artifact_id=preview.artifact_id if preview else None,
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
                subject_hash=staged.stored_object.checksum_sha256,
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
            if replaced_source_id is not None:
                old = await session.scalar(
                    select(ArtifactObject)
                    .join(Artifact, Artifact.id == ArtifactObject.artifact_id)
                    .where(
                        Artifact.id == replaced_source_id,
                        Artifact.system_id == system_id,
                        Artifact.introduced_in_version_id
                        == conversation.system_version_id,
                        Artifact.kind == "source_document",
                    )
                    .order_by(
                        ArtifactObject.created_at.desc(), ArtifactObject.id.desc()
                    )
                    .limit(1)
                )
                if old is None:
                    raise ConflictError("The source version to replace is unavailable.")
                evidence_inputs.append(
                    (
                        replaced_source_id,
                        old.id,
                        old.checksum_sha256,
                        "context_replaced_source"
                        if refresh_source_id
                        else "context_removed_source",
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
            if preview and not revising_context:
                preview.finish(markdown)
            report_progress(
                progress,
                stage="context_package",
                step="completed",
                status="completed",
                message="The context package is ready",
            )
        except ConflictError:
            if preview:
                preview.finish()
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
            if preview:
                preview.finish()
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

        # No record I/O while the system lock is held. A missing cache entry
        # cannot roll back the committed artifact or grant early approval.
        await save_context_record(
            storage,
            response.artifact_id,
            markdown,
            prepared_sources,
            grounding.answers,
            grounding.records,
            ContextPackageService._context_output(result).source_inventory,
            provider.review,
            owner_review=provider.owner_review,
        )
        if preview and revising_context:
            if not feedback_id or refresh_base_id or not prior_object:
                preview.offer(markdown, hold_writers=True)
            preview.finish(markdown)
        return response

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
    def provisional_request(sources: SourceContext) -> AIRequest:
        """Use the initial Context contract without unconfirmed replies or notes."""
        return ContextPackageService._provider_request(sources, ())

    @staticmethod
    def provider_request(
        sources: SourceContext,
        answers: tuple[Message, ...],
        grounding: tuple[GroundingRecord, ...] = (),
        feedback_id: UUID | None = None,
    ) -> AIRequest:
        """Build a bounded Context Package request via the public service API."""
        return ContextPackageService._provider_request(
            sources, answers, grounding, feedback_id=feedback_id
        )

    @staticmethod
    def _provider_request(
        sources: SourceContext,
        answers: tuple[Message, ...],
        grounding: tuple[GroundingRecord, ...] = (),
        feedback_id: UUID | None = None,
    ) -> AIRequest:
        """Build a bounded request from sources, formal answers and project notes."""
        answered_questions = {
            record.id: (record.answered_question,)
            for record in grounding
            if record.answered_question is not None
        }
        messages = [
            AIMessage(
                role="user",
                text=render_prompt(
                    "context/context_package_service_messages",
                    "formal_answer_conversation_answer",
                    id=str(answer.id),
                    question=answered_questions.get(answer.id, ("",))[0],
                    body=answer.body,
                    uncertainty=json.dumps(getattr(answer, "answer_not_sure", None)),
                ),
                questions_with_replies=(
                    answered_questions.get(answer.id, ())
                    if not getattr(answer, "answer_not_sure", False)
                    else ()
                ),
                decision_records=(
                    ((str(answer.id), answered_questions[answer.id][0], answer.body),)
                    if answer.id in answered_questions
                    and not getattr(answer, "answer_not_sure", False)
                    else ()
                ),
            )
            for answer in answers
        ]
        messages.extend(
            _context_note(record, feedback_id)
            for record in ContextPackageService._context_notes(grounding, answers)
        )
        messages = list(
            compact_messages_to_budget(
                messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES
            )
        )
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        request = AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE),
            messages=tuple(messages),
            sources=sources.sources,
            response_schema=ContextPackageOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_PACKAGE_PROMPT_VERSION,
            thinking_level=gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        return source_context_selection(request, sources, reason="stage_projection")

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
    async def _apply_answers(
        provider: AIProvider,
        preview: ContextPreview,
        request: AIRequest,
        draft_request: AIRequest,
        prepared: SourceContext,
        authoritative: SourceContext,
        answers: tuple[Message, ...],
        render: Callable[[AIResult], str],
        storage: ArtifactStorage | None,
    ) -> AIResult | None:
        """Edit a matching provisional draft once, before full independent review."""
        pool = early_drafts.get()
        if (
            not pool
            or not answers
            or len(answers) != len(request.messages)
            or any(not m.decision_records for m in request.messages)
        ):
            return None
        questions = {
            a.reply_to_message_id: m.decision_records[0][1]
            for a, m in zip(answers, request.messages, strict=True)
        }
        if None in questions or len(questions) != len(answers):
            return None
        revised: list[AIResult] = []
        early = await pool.take(
            preview.key,
            prepared,
            questions,
            starters=preview.starters,
            expected=draft_request,
            revised=revised,
        )
        if early is None:
            return None
        try:
            early = ContextPackageService._expand_draft_references(
                early, authoritative, (), ()
            )
            provisional = ContextPackageService._context_output(early)
            _validate_traceability(request, provisional)
            ContextPackageService._render_markdown(early, authoritative, ())
            if revised:
                result = revised[0]
                render(result)
            else:
                revision = await answer_revision_request(
                    draft_request, provisional, storage, prepared, questions
                )
                result = await revise_package(
                    provider,
                    revision,
                    provisional,
                    render_prompt(
                        "context/context_package_service_messages",
                        "apply_formal_answers",
                    ),
                    render,
                    single_attempt=True,
                )
            from core.v1.services.telemetry.observations import record_preparation_reuse

            record_preparation_reuse("context")
            return result
        except ProviderUnavailableError as exc:
            # Never swallow a transport error or spend a repair loop on an
            # invalid provisional draft. Fall back to ordinary generation.
            if exc.error_code != "provider_invalid_response":
                raise
            return None

    @staticmethod
    async def _resume_permission(
        provider: AIProvider,
        storage: ArtifactStorage | None,
        scope: tuple[UUID | bool | None, ...] | str | None,
        batch_id: UUID | None,
        prepared: SourceContext,
        authoritative: SourceContext,
        answers: tuple[Message, ...],
        grounding: tuple[GroundingRecord, ...],
        request: AIRequest,
        render: Callable[[AIResult], str],
        progress: ProgressReporter | None,
    ) -> tuple[AIResult | None, ArtifactQualityReview | None]:
        """Reopen the exact interrupted draft, applying only the focused answers."""
        if (
            storage is None
            or scope is None
            or batch_id is None
            or request.revision_binding
        ):
            return None, None
        replies = tuple(a for a in answers if a.question_batch_id == batch_id)
        if not replies or any(
            a.answer_not_sure
            or not a.reply_to_message_id
            or not substantive_answer(a.body)
            for a in replies
        ):
            return None, None
        answer_ids = {str(a.id) for a in replies}
        question_ids = {a.reply_to_message_id for a in replies}
        if len(question_ids) != len(replies):
            return None, None
        current = {row.id: row for row in grounding}
        if any(
            a.id not in current
            or a.reply_to_message_id not in current
            or current[a.id].answered_question != current[a.reply_to_message_id].body
            for a in replies
        ):
            return None, None
        excluded = question_ids | {a.id for a in replies}
        earlier = tuple(row for row in grounding if row.id not in excluded)
        old_answers = tuple(a for a in answers if a.id not in excluded)
        original = ContextPackageService._provider_request(
            prepared, old_answers, earlier
        )
        draft = draft_with_cases(original, acceptance_cases(original.sources))
        key = _draft_checkpoint(draft, provider, scope, authoritative, earlier)
        saved = await read_json(storage, key, 5_000_000)
        if (
            not saved
            or saved.get("pending") is not False
            or saved.get("findings") != []
        ):
            return None, None
        old_notes = ContextPackageService._context_notes(earlier, old_answers)
        old_notes += tuple(r for r in earlier if r.answered_question)
        try:
            package = ContextPackageOutput.model_validate(saved["draft"])
            _validate_traceability(original, package)
            previous = AIResult(package, "saved-draft", request.model, 0, 0, 0, "")
            ContextPackageService._render_markdown(
                previous, authoritative, old_answers, old_notes
            )
            check_source_inventory(
                package, "", inventory_rows(original.sources, package.source_inventory)
            )
        except KeyError, ValueError, ProviderUnavailableError:
            return None, None
        if not any(
            row.permission for section in package.sections for row in section.statements
        ):
            return None, None
        # Revalidate cached authority using the original evidence. An absent cache
        # still allows an edit, with the ordinary complete permission review.
        prior = None
        try:
            await review_permissions(
                provider,
                original,
                package,
                storage=storage,
                cached_only=True,
                full_coverage=True,
                evidence=PermissionEvidence(
                    authoritative, old_answers, old_notes, clarify=True
                ),
            )
        except PermissionClarificationRequired as gap:
            if {q.question for q in gap.questions} != {
                current[a.id].answered_question for a in replies
            }:
                return None, None
            prior = gap.review
        except QualityReviewError:
            return None, None
        except InvalidReviewResponseError:
            pass

        def validate(result: AIResult) -> None:
            """Keep the inventory, all untouched rows and every answer binding."""
            candidate = ContextPackageService._context_output(result)
            if candidate.source_inventory != package.source_inventory:
                raise ValueError("Keep the original source inventory.")
            before = {
                section.heading: section.statements for section in package.sections
            }
            for section in candidate.sections:
                remaining = list(section.statements)
                for row in before.get(section.heading, ()):
                    if row in remaining:
                        remaining.remove(row)
                    elif not row.permission and row.classification == "supported":
                        raise ValueError("Keep existing facts and examples.")
                if any(
                    not answer_ids.intersection(row.source_references)
                    for row in remaining
                ):
                    raise ValueError(
                        "Cite the focused answer on every changed statement."
                    )
            cited = {
                ref
                for section in candidate.sections
                for row in section.statements
                for ref in row.source_references
                if row.permission or row.classification == "open_item"
            }
            if not answer_ids <= cited:
                raise ValueError(
                    "Cite each new answer on its permission or unresolved issue."
                )
            render(result)

        report_progress(
            progress,
            stage="context_package",
            step="resuming_draft",
            message="Applying the permission answers to the saved Context draft",
        )
        visible = package.model_copy(deep=True)
        for section in visible.sections:
            if not any(r.permission for r in section.statements):
                section.statements = [
                    r for r in section.statements if r.classification != "supported"
                ]
        try:
            result = await revise_package(
                provider,
                request,
                package,
                render_prompt(
                    "context/context_package_service_messages",
                    "apply_permission_answers",
                    answers=json.dumps(sorted(answer_ids)),
                ),
                validate,
                visible=visible,
                single_attempt=True,
            )
        except ProviderUnavailableError as exc:
            if exc.error_code != "provider_invalid_response" or exc.retry_stopped:
                raise
            return None, None
        from core.v1.services.telemetry.observations import record_preparation_reuse

        record_preparation_reuse("context_package")
        return result, prior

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
        prior_artifact_id: UUID | None = None,
        replaced_source_id: UUID | None = None,
        allow_unchanged: bool = False,
        storage: ArtifactStorage | None = None,
        checkpoint_scope: tuple[UUID | bool | None, ...] | str | None = None,
        permission_scope: Literal["repair", "clarify", "defer"] = "repair",
        permission_batch_id: UUID | None = None,
        preview: ContextPreview | None = None,
    ) -> tuple[AIResult, str]:
        """Retry malformed provider output, then render a valid Context Package."""
        if not isinstance(provider, _ContextUsage):
            provider = _ContextUsage(provider)
        request = ContextPackageService._provider_request(
            prepared_sources, answers, grounding, feedback_id
        )
        cases = acceptance_cases(request.sources)
        tables = _initial_result_tables(request, prior_markdown, feedback_id)
        request, base = _revision_request(request, prior_markdown)
        record = None
        replacement_view = None
        if base and storage is not None and prior_artifact_id and prior_markdown:
            previous = await read_context_record(
                storage, prior_artifact_id, prior_markdown
            )
            record = matching_record(previous, prepared_sources)
            if record:
                base.source_inventory = record.inventory
            elif (
                previous
                and replaced_source_id is not None
                and not feedback_id
                and not ContextPackageService._context_notes(grounding, answers)
            ):
                replacement_view = replacement_anchors(
                    previous, base, prepared_sources, replaced_source_id, answers
                )
        draft_request = draft_with_cases(request, cases)
        notes = ContextPackageService._context_notes(grounding, answers)
        # Keep the question paired with its answer during evidence validation.
        notes += tuple(record for record in grounding if record.answered_question)

        grant_retry = GrantRetry()
        permission_evidence = PermissionEvidence(
            authoritative_sources, answers, notes, clarify=permission_scope == "clarify"
        )

        def render(result: AIResult) -> str:
            """Check source traceability before rendering the package."""
            _validate_traceability(
                request, ContextPackageService._context_output(result)
            )
            markdown = ContextPackageService._render_markdown(
                result,
                authoritative_sources,
                answers,
                notes,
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
            checkpoint = _draft_checkpoint(
                draft_request,
                provider,
                checkpoint_scope,
                authoritative_sources,
                grounding,
                prior=hashlib.sha256(prior_markdown.encode()).hexdigest()
                if base
                else None,
                allow_unchanged=allow_unchanged,
            )
            if (saved := await read_json(storage, checkpoint, 5_000_000)) is not None:
                try:
                    output = ContextPackageOutput.model_validate(saved["draft"])
                    if base and base.source_inventory:
                        # Older checkpoints contain only the edits' new references.
                        output.source_inventory = list(
                            dict.fromkeys(
                                (*base.source_inventory, *output.source_inventory)
                            )
                        )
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
                                has_cases=bool(
                                    acceptance_cases(
                                        request.sources, output.source_inventory
                                    )
                                ),
                                permission_evidence=permission_evidence,
                            )
                except ContextStatementError as error:
                    if saved.get("pending") is True:
                        pending_error = error
                    else:
                        review_result = None
                except KeyError, ValidationError, ProviderUnavailableError:
                    review_result = None
        resumed = review_result is not None
        # A corrupt or obsolete draft cannot supply fresh review instructions.
        repair_findings = repair_findings if resumed else []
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
            )
        prior_permissions = None
        if review_result is None and permission_scope == "defer":
            (
                review_result,
                prior_permissions,
            ) = await ContextPackageService._resume_permission(
                provider,
                storage,
                checkpoint_scope,
                permission_batch_id,
                prepared_sources,
                authoritative_sources,
                answers,
                grounding,
                request,
                render,
                progress,
            )
        if review_result is None and preview and tables is not None and answers:
            try:
                review_result = await ContextPackageService._apply_answers(
                    provider,
                    preview,
                    request,
                    draft_request,
                    prepared_sources,
                    authoritative_sources,
                    answers,
                    render,
                    storage,
                )
            except StructuredResponseError:
                # The compact schema already failed on the same documents.
                draft_request = replace(draft_request, recovery=True)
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
                visible=replacement_view,
                allow_unchanged=allow_unchanged,
            )
        if (
            review_result is None
            and preview
            and tables is not None
            and not request.messages
            and (pool := early_drafts.get())
        ):
            early = await pool.take(
                preview.key, prepared_sources, {}, expected=draft_request
            )
            if early is not None:
                try:
                    early = ContextPackageService._expand_draft_references(
                        early, authoritative_sources, (), ()
                    )
                    render(early)
                except ValueError, ProviderUnavailableError:
                    # A rejected provisional result has no authority to publish.
                    pass
                else:
                    from core.v1.services.telemetry.observations import (
                        record_preparation_reuse,
                    )

                    record_preparation_reuse("context_package")
                    review_result = early
        validated_draft = None
        if review_result is None:
            (
                review_result,
                draft_markdown,
            ) = await ContextPackageService._request_markdown(
                provider,
                draft_request,
                authoritative_sources,
                answers,
                notes,
                progress,
                save_draft,
            )
            # The draft already passed traceability and citation validation.
            # Snapshot its value because a nested Pydantic row can be mutated.
            validated_draft = review_result.output.model_dump_json()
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

        attempts = agent_run_config.AIAE_CONTEXT_ATTEMPTS
        for attempt in range(attempts):
            review_result = _preserve_source_rows(review_result, request, tables)
            await save_draft(review_result)
            package = ContextPackageService._context_output(review_result)
            cases = acceptance_cases(request.sources, package.source_inventory)
            missing = []
            if cases:
                present = present_case_ids(package, cases)
                missing = [key for key in cases if key not in present]
            if missing and len(cases) <= CASE_REPAIR_BATCH_SIZE:
                # A heading-only append cannot see an existing unlabelled fact.
                # Give a bounded correction the complete candidate and all missing
                # need/case IDs together. Large groups still use parallel writers.
                inventory = inventory_rows(request.sources, package.source_inventory)
                unbound = set(inventory).difference(owning_paths(package, inventory))
                unbound.update(missing)
                if len(unbound) <= CASE_REPAIR_BATCH_SIZE:
                    report_progress(
                        progress,
                        stage="context_package",
                        step="refining",
                        message="Checking requirement and test references together",
                    )
                    patch_review = None
                    review_result = await ContextPackageService._bind_inventory(
                        provider, request, package, inventory, cases, unbound, render
                    )
                    package = ContextPackageService._context_output(review_result)
                    await save_draft(review_result)
                    missing = []
            if missing:
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message="Adding individually traceable acceptance cases",
                )
                patch_review = None
                review_result = await _append_missing_cases(
                    provider, request, package, cases, missing, render, save_draft
                )
                package = ContextPackageService._context_output(review_result)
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
                # A decision-bearing table can still trigger a new question.
                _offer_preview(
                    preview,
                    answers,
                    render,
                    package,
                    review_result,
                    cases,
                    reviewed=False,
                    revising=feedback_id is not None,
                )
                audit = None
                owner_review = None
                clean_owner_change = (
                    base is not None
                    and change is not None
                    and feedback_id is not None
                    and not allow_unchanged
                    and not repair_findings
                    and patch_review is None
                )
                if clean_owner_change and record and storage is not None:
                    audit = await _audit_owner_revision(
                        provider,
                        request,
                        permission_evidence,
                        feedback_id,
                        base,
                        package,
                        change,
                        record,
                        storage,
                    )
                if audit is None:
                    audit = await _audit_package(
                        provider,
                        request,
                        package,
                        repair_findings,
                        patch_review,
                        storage,
                        has_cases=bool(cases),
                        change=change,
                        permission_evidence=permission_evidence,
                        grant_retry=grant_retry,
                        prior_review=prior_permissions,
                        unchanged_grants=_covered_grants(prior_permissions),
                    )
                if clean_owner_change and not any(
                    row.evidence.startswith("EDIT") for row in audit.output.coverage
                ):
                    owner_review = OwnerReview(
                        feedback_id=feedback_id,
                        changed_paths=change.changed_paths,
                        removed=change.removed,
                    )
                if change is not None:
                    change.require_proof(audit.output)
                if isinstance(getattr(audit, "output", None), ArtifactQualityReview):
                    provider.review = audit.output
                    provider.owner_review = owner_review
                _offer_preview(
                    preview,
                    answers,
                    render,
                    package,
                    review_result,
                    cases,
                    reviewed=True,
                    revising=feedback_id is not None,
                )
                break
            except QualityReviewError as exc:
                if preview:
                    preview.finish()
                if attempt == attempts - 1:
                    raise
                prior_permissions = None
                failures = exc.repair_detail
                if failures not in repair_findings:
                    repair_findings.append(failures)
                report_progress(
                    progress,
                    stage="context_package",
                    step="refining",
                    message="Correcting gaps in the business context",
                )
                # Never ask a writer to transcribe an exact, source-bound restriction.
                # Only try this on the first draft. Both checks run again, with the
                # previous grant retained as a mandatory coverage obligation.
                full_review = patch_review is None and prior_markdown is None
                if (
                    attempt == 0
                    and full_review
                    and (
                        proposed := _restricted_revision(
                            grant_retry, review_result, exc.review, render
                        )
                    )
                ):
                    review_result = proposed
                    continue
                # Only a full review can establish which statements are safe to reuse.
                scope = RepairScope.local(package, exc.review) if full_review else None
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
                    scope.evidence(request, package) if scope else request,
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
        # Check every revised or resumed package against the final evidence.
        # Only an identical fresh draft can use the original validated render.
        if (
            validated_draft is not None
            and review_result.output.model_dump_json() == validated_draft
        ):
            return provider.total(review_result), draft_markdown
        markdown = render(review_result)
        return provider.total(review_result), markdown

    @staticmethod
    async def _bind_inventory(
        provider: AIProvider,
        request: AIRequest,
        package: ContextPackageOutput,
        inventory: dict[str, str],
        cases: dict[str, str],
        unbound: set[str],
        render: Callable[[AIResult], str],
    ) -> AIResult:
        """Ask the model to repair traceability without changing the checklist."""

        def validate(candidate: AIResult) -> None:
            """Allow only inventory repairs that preserve unrelated statements."""
            output = ContextPackageService._context_output(candidate)
            if output.source_inventory != package.source_inventory:
                raise ValueError("Keep the existing inventory. Return only edits.")
            owners = owning_paths(output, inventory)
            missing = set(inventory).difference(owners)
            missing.update(set(cases).difference(present_case_ids(output, cases)))
            if missing:
                raise ValueError("Missing statement IDs: " + ", ".join(sorted(missing)))
            allowed = {path for key in unbound for path in owners[key]}
            for i, section in enumerate(output.sections):
                prior = (
                    package.sections[i].statements if i < len(package.sections) else []
                )
                if len(section.statements) < len(prior):
                    raise ValueError("Keep all existing statements.")
                for j, row in enumerate(section.statements):
                    if j < len(prior) and prior[j] == row:
                        continue
                    if f"/sections/{i}/statements/{j}/text" not in allowed:
                        raise ValueError("Change only statements for requested IDs.")
            render(candidate)

        items = [
            dict(id=key, kind="case" if key in cases else "need", source=inventory[key])
            for key in sorted(unbound)
        ]
        return await revise_package(
            provider,
            request,
            package,
            render_prompt(
                "context/package_revision_messages",
                "traceability_edits",
                items=json.dumps(items, ensure_ascii=False),
            ),
            validate,
        )

    @staticmethod
    def expand_draft_references(
        result: AIResult,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
    ) -> AIResult:
        """Expand short draft citations through the public service interface."""
        return ContextPackageService._expand_draft_references(
            result, sources, answers, notes
        )

    @staticmethod
    def _evidence_ids(
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
    ) -> list[str]:
        """Return only the authorized document, answer and project note IDs."""
        ids = [str(source.artifact_id) for source in sources.sources]
        ids.extend(str(answer.id) for answer in answers)
        ids.extend(str(note.id) for note in notes if not note.answered_question)
        return list(dict.fromkeys(ids))

    @staticmethod
    def _expand_draft_references(
        result: AIResult,
        sources: SourceContext,
        answers: tuple[Message, ...],
        notes: tuple[GroundingRecord, ...],
    ) -> AIResult:
        """Expand short IDs before validation, repair, review or persistence."""
        allowed = ContextPackageService._evidence_ids(sources, answers, notes)
        by_key: dict[str, set[str]] = {}
        filenames = {s.display_name.casefold() for s in sources.sources}
        for value in allowed:
            by_key.setdefault("@" + value[:8], set()).add(value)
            # A bare prefix is safe only when it cannot also name a document.
            choices = by_key.setdefault(value[:8], set())
            if value[:8] not in filenames:
                choices.add(value)
            by_key["@" + value] = {value}
        aliases = {
            key: next(iter(ids)) if len(ids) == 1 else "" for key, ids in by_key.items()
        }
        package = ContextPackageService._context_output(result)
        inventory = {
            i: ref
            for i, item in enumerate(package.source_inventory)
            if (ref := aliases.get(item.source_reference.casefold()))
        }
        if not inventory and not any(
            ref.startswith("@") or ref.casefold() in aliases
            for section in package.sections
            for row in section.statements
            for ref in row.source_references
        ):
            return result
        candidate = package.model_copy(deep=True)
        for index, value in inventory.items():
            candidate.source_inventory[index] = package.source_inventory[
                index
            ].model_copy(update={"source_reference": value})
        for section in candidate.sections:
            for row in section.statements:
                for i, ref in enumerate(row.source_references):
                    # An unresolved alias must never fall through to a filename
                    # that happens to look like a short ID.
                    row.source_references[i] = aliases.get(
                        ref.casefold(), "" if ref.startswith("@") else ref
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
    ) -> tuple[AIResult, str]:
        """Request and validate one structured Context Package response."""
        rejected: set[str] = set()
        inventory_repair_used = False
        draft = request

        def render(result: AIResult) -> str:
            """Verify the revised package against its sources before rendering."""
            _validate_traceability(
                request, ContextPackageService._context_output(result)
            )
            return ContextPackageService._render_markdown(
                result,
                authoritative_sources,
                answers,
                notes,
            )

        attempts = agent_run_config.AIAE_CONTEXT_ATTEMPTS
        for attempt in range(attempts):
            result = None
            try:
                try:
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
                try:
                    return result, render(result)
                except InvalidInventoryEvidence as error:
                    if inventory_repair_used:
                        raise
                    inventory_repair_used = True
                    result = await repair_inventory(provider, request, result, error)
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
                    or attempt == attempts - 1
                ):
                    raise
                draft = replace(
                    request,
                    recovery=True,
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
    ) -> tuple[AIResult, str]:
        """Repair citations first. Reconsider only claims that still fail."""
        evidence = ContextPackageService._evidence_ids(sources, answers, notes)
        current = original
        statements = failure.rule_mismatch
        attempts = agent_run_config.AIAE_CORRECTION_ATTEMPTS
        retry_detail = ""
        rejected = set()
        for attempt in range(attempts):
            package = ContextPackageService._context_output(current)
            targets = dict(
                zip(failure.validation_locations, failure.issues, strict=True)
            )
            correction = repair_request(
                request,
                package,
                targets,
                evidence,
                statements=statements,
                findings="\n".join(dict.fromkeys(failure.issues.values()))
                + retry_detail,
            )
            try:
                reply = await provider.generate(correction)
                edits = correction.response_schema.model_validate(
                    reply.output
                ).corrections
            except StructuredResponseError as error:
                if error.retry_stopped:
                    raise
                edits = partial_corrections(error, correction.response_schema)
                reply = current
            except ValidationError:
                edits = []
            candidate = apply_corrections(package, targets, evidence, edits, request)
            if candidate == package:
                reason = "no applicable edits"
            else:
                revised = ContextPackageService._expand_draft_references(
                    replace(
                        reply,
                        output=candidate,
                        response_hash=hashlib.sha256(
                            candidate.model_dump_json().encode()
                        ).hexdigest(),
                    ),
                    sources,
                    answers,
                    notes,
                )
                try:
                    _validate_traceability(request, revised.output)
                    return revised, ContextPackageService._render_markdown(
                        revised, sources, answers, notes
                    )
                except ContextStatementError as remaining:
                    # Fixing rule bindings may expose other citation errors.
                    if failure.issues.keys() - remaining.issues.keys() or (
                        failure.rule_mismatch and not remaining.rule_mismatch
                    ):
                        current = revised
                        failure = remaining
                        if save_draft is not None:
                            await save_draft(current, pending=True)
                        statements = failure.rule_mismatch
                        retry_detail = ""
                        rejected.clear()
                        reason = "partial correction"
                        continue
                    reason = "unverified evidence"
            signature = (
                correction.response_schema,
                tuple(e.model_dump_json() for e in edits),
            )
            if signature in rejected:
                reason = "repeated rejected edits"
                break
            if attempt == attempts - 1:
                break
            rejected.add(signature)
            statements = True
            retry_detail = "\n" + render_prompt(
                "context/package_revision_messages",
                "recheck_statements",
                reason=reason,
            )
        logger.warning(
            "Context evidence repair stopped: %s attempts=%d remaining=%d paths=%s",
            reason,
            attempt + 1,
            len(failure.issues),
            failure.validation_locations[:4],
        )
        raise failure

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
        references = ContextPackageService._reference_index(sources, answers, notes)
        lines = ["# Context Package"]
        headings: set[str] = set()
        issues: dict[tuple[int, int], str] = {}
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
                        issues[i, j] = getattr(
                            error, "detail", "Use a supplied evidence ID."
                        )
        if issues:
            raise ContextStatementError(issues, output)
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
        label = statement.classification.replace("_", " ").capitalize()
        statement_text = statement_citations(
            " ".join(statement.text.splitlines()).strip()
        )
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
        await ExecutionService.fail(
            session,
            handle,
            error_code=code,
            result_summary=validation_summary(exc)
            or "Context Package generation failed.",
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
            await finish_before_cancel(
                GeneratedArtifactService.discard(session, storage, staged)
            )
        except BaseException:
            logger.exception("Context Package staged-object cleanup failed.")
        try:
            await ExecutionService.fail(
                session, handle, error_code=error_code, result_summary=summary
            )
        except BaseException:
            logger.exception("Context Package execution terminalization failed.")
