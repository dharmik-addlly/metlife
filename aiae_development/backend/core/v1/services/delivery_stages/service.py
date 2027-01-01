"""Generate new stages through existing evidence, quality review and atomic
storage.

Generation uses approved inputs, independent quality review and atomic artifact
persistence. Uploads follow the same validation and human review boundary
without model rewriting.
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from threading import Lock
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from config.v1.agent_run_config import agent_run_config
from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    reported_total,
    single_revision_target,
)
from core.v1.services.agents.runtime.decision_evidence import question_key
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.data_design.prompt_scope import design_writer_context
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.architecture_profile import (
    architecture_environment,
    planned_profile,
    profile_instructions,
    record_architecture_profile,
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.architecture_review import (
    ArchitectureClaimHistory,
    align_proposed_protocols,
    architecture_draft_request,
)
from core.v1.services.delivery_stages.fixture_auth import (
    prepare_fixture_auth,
    seed_account_message,
)
from core.v1.services.delivery_stages.fixture_links import fixture_link_warnings
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureSeedDraft,
    fixture_errors,
    include_isolated_fixture_parents,
    normalize_fixture_blanks,
    predictable_fixture,
    reconcile_isolated_fixture_counts,
    restore_explicit_fixture_inputs,
    selected_fixture,
    validate_owner_fixture,
)
from core.v1.services.delivery_stages.fixture_review import (
    REVIEW_BATCH_SIZE,
    EarlyFixtureReviews,
)
from core.v1.services.delivery_stages.fixture_sources import (
    approved_csv_snapshots,
    restore_csv_snapshots,
)
from core.v1.services.delivery_stages.importing import check_uploaded_cases
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    CaseFixture,
    FixtureCount,
    SyntheticDataset,
    expand_requirement_reference,
)
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.delivery_stages.storage_summary import (
    has_storage_constraints,
    storage_summary,
)
from core.v1.services.delivery_stages.validation import (
    approved_fixture_totals,
    validate_architecture,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.deliverable import (
    PENDING_ARCHITECTURE_DECISIONS,
    RenderedDeliverable,
)
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.case_baseline import (
    case_sections,
    deferred_tests,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError

PROMPT_VERSIONS = {
    "architecture": "architecture-v27",
    "synthetic_data": "synthetic-data-v17",
}


class DeliveryStageService:
    """Reuse the governed generation pipeline for architecture and synthetic data."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider | None,
        storage: ArtifactStorage,
        correlation_id: UUID,
        stage: str,
        *,
        progress: ProgressReporter | None = None,
        after_build_approval: bool = False,
        uploaded: SyntheticDataset | None = None,
        before_commit: Callable[[UUID], Awaitable[None]] | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate or import a new immutable exact-input revision, never auto-
        approve.
        """
        started = perf_counter()
        if uploaded is not None and stage != "synthetic_data":
            raise ValueError("Only the synthetic data stage accepts dataset uploads.")
        if stage == "final_tests":
            from core.v1.services.build.final_testing import FinalTestingService

            return await FinalTestingService.generate(
                session,
                principal,
                system_id,
                conversation_id,
                storage,
                correlation_id,
                progress=progress,
                after_build_approval=after_build_approval,
            )
        spec = SPECS[stage]
        is_architecture = stage == "architecture"
        emit_stage_io = stage in {"architecture", "synthetic_data"}
        stage_label = (
            "solution design" if stage == "architecture" else "synthetic test data"
        )
        if emit_stage_io:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                message=(
                    "Loading approved requirements and data design"
                    if stage == "architecture"
                    else "Loading approved requirements, ER diagram, and test cases"
                ),
            )
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind=spec.kind,
            supplemental_kinds=deliverable_inputs(spec.kind),
        )
        if emit_stage_io:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                status="completed",
                message=(
                    "Approved requirements and data design loaded"
                    if stage == "architecture"
                    else "Approved test data inputs loaded"
                ),
            )
        if uploaded is None:
            recovered = await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key=stage
            )
            if recovered is not None:
                return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(i.artifact_id) for i in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name="uploaded-data"
            if uploaded is not None
            else gemini_config.GEMINI_MODEL,
            prompt_version=PROMPT_VERSIONS[stage]
            if uploaded is None
            else "upload-case-coverage-v1",
            correlation_id=correlation_id,
        )
        usage: list[AIResult] = []
        try:
            if uploaded is not None:
                design = next(
                    item.source
                    for item in evidence.additional
                    if item.source.category == "entity_relationship_design"
                )
                data_model = EntityRelationshipDesign.model_validate_json(
                    design.content
                )
                report = await run_in_threadpool(validate_dataset, uploaded, data_model)
                cases = next(
                    item.source
                    for item in evidence.additional
                    if item.source.category == "test_case_baseline"
                )
                report = await run_in_threadpool(
                    check_uploaded_cases,
                    uploaded,
                    data_model,
                    str(cases.content),
                    report,
                )
                if not report["ok"]:
                    raise ConflictError(report["errors"][0]["message"])
                output = uploaded
            else:
                if provider is None:
                    raise ProviderUnavailableError("provider_not_configured")
                original = await approved_source_documents(
                    session,
                    principal,
                    system_id,
                    evidence,
                    provider,
                    storage,
                    progress,
                    stage=stage,
                )
                if original is not None:
                    evidence = replace(
                        evidence,
                        classification=ArtifactClassification.most_restrictive(
                            evidence.classification, original.classification
                        ),
                    )
                documents = original.sources if original is not None else ()
                if is_architecture:
                    output = await _draft_architecture(
                        evidence, provider, storage, documents, usage, progress
                    )
                else:
                    output = await draft_dataset(
                        evidence,
                        provider,
                        storage,
                        documents,
                        usage,
                        progress,
                        source_context=original,
                    )
            content = output.model_dump_json()
            result = AIResult(
                output=output,
                provider="uploaded" if uploaded else "reviewed-stage",
                model="uploaded-data"
                if uploaded is not None
                else gemini_config.GEMINI_MODEL,
                input_token_count=reported_total(r.input_token_count for r in usage),
                output_token_count=reported_total(r.output_token_count for r in usage),
                cached_input_token_count=reported_total(
                    r.cached_input_token_count for r in usage
                ),
                # Concurrent checks share elapsed time but each consumes tokens.
                latency_ms=int((perf_counter() - started) * 1000),
                response_hash=hashlib.sha256(content.encode()).hexdigest(),
            )
        except BaseException as error:
            await fail_provider(session, handle, error)
        if emit_stage_io:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message=f"Saving the {stage_label} for review",
            )
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        response = await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=content,
                work_items=(),
                message_body=stage.replace("_", " ").title() + " ready for review.",
                approval_blocker=PENDING_ARCHITECTURE_DECISIONS
                if isinstance(output, ArchitectureDesign) and output.unresolved_inputs
                else None,
            ),
            staged,
            storage,
            handle,
            artifact_kind=spec.kind,
            filename=spec.kind + ".json",
            gate_key=stage,
            approval_roles=spec.roles,
            event_type=stage + ".created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
            before_commit=before_commit,
        )
        if emit_stage_io:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                status="completed",
                severity="success",
                message=f"{stage_label.capitalize()} saved and ready for review",
            )
        return response


def architecture_review_subjects(output: BaseModel) -> dict[str, tuple[str, str]]:
    """Bind one independent semantic-review row to each node and connection."""
    architecture = ArchitectureDesign.model_validate(output)
    subjects = {}
    for view in architecture.views:
        if view.not_applicable is not None:
            subjects["ARCH-AI-NOT-APPLICABLE"] = (
                "ai.not_applicable.reason",
                view.not_applicable.reason,
            )
        for index, node in enumerate(view.nodes, 1):
            key = f"ARCH-{view.kind.upper()}-NODE-{index:03d}"
            subjects[key] = (
                f"{view.kind}.nodes[{index - 1}].responsibility",
                node.responsibility,
            )
        for index, edge in enumerate(view.edges, 1):
            key = f"ARCH-{view.kind.upper()}-EDGE-{index:03d}"
            subjects[key] = (f"{view.kind}.edges[{index - 1}].label", edge.label)
    return subjects


def _draft_request(
    evidence: ApprovedEvidence,
    stage: str,
    sources: tuple[AISource, ...],
    documents: tuple[AISource, ...],
    instruction: str,
) -> AIRequest:
    """Keep the model inputs identical during preparation and publication."""
    spec = SPECS[stage]
    is_architecture = stage == "architecture"
    request = AIRequest(
        system_instruction=instruction,
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "shared/service_messages",
                    "create_the_complete_deliverable_from_approved_evidence",
                ),
            ),
            *evidence.generation_messages,
        ),
        sources=(
            *sources,
            *((evidence.prior.source,) if evidence.prior else ()),
            *documents,
        ),
        response_schema=spec.schema,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=PROMPT_VERSIONS[stage],
        thinking_level=(
            gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
            if is_architecture
            else gemini_config.GEMINI_THINKING_LEVEL
        ),
    )
    # Synthetic data consumes the approved ER, tests and requirements. Prototype
    # approval releases the work, but the prototype is not a fixture input.
    return bind_evidence_selection(
        request,
        request.sources,
        decisions=getattr(evidence, "decision_messages", ()),
        version=getattr(evidence, "system_version_id", None),
    )


def _approved_fixture_seed(
    documents: tuple[AISource, ...],
    model: EntityRelationshipDesign,
    cases: dict[str, str],
    totals: dict[str, list[FixtureCount]],
) -> SyntheticDataset | None:
    """Reuse a typed sample only when the approved schema and cases agree."""
    samples = [
        source
        for source in documents
        if source.category == "data_sample"
        and source.display_name.lower().endswith(".json")
        and isinstance(source.content, str)
    ]
    if (
        not documents
        and (literal := predictable_fixture(model, cases, totals)) is not None
        and validate_dataset(literal, model)["ok"]
    ):
        try:
            validate_fixture_coverage(literal, cases, approved_totals=totals)
        except ProviderUnavailableError:
            return None
        return literal
    if len(samples) != 1 or not cases:
        return None
    text = str(samples[0].content)
    _, marker, body = text.partition("BEGIN SOURCE DATA\n")
    body = body.removesuffix("\nEND SOURCE DATA")
    if not marker or label_untrusted_text(body) != text:
        return None
    try:
        # Only the existing bounded, literal series format is expandable.
        seed = FixtureSeedDraft.model_validate_json(body, strict=True).materialize()
        if seed.origin != "generated" or seed.source_sha256 is not None:
            return None
        if not validate_dataset(seed, model)["ok"]:
            return None
        if seed.scenario_coverage:
            validate_fixture_coverage(seed, cases, approved_totals=totals)
        elif len(cases) <= REVIEW_BATCH_SIZE:
            # A small suite needs a combined writer for rows and assignments.
            return None
        return seed
    except ValueError, OverflowError, ProviderUnavailableError:
        return None


async def draft_dataset(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage,
    documents: tuple[AISource, ...],
    usage: list[AIResult],
    progress: ProgressReporter | None = None,
    *,
    source_context: SourceContext | None = None,
) -> SyntheticDataset:
    """Prepare a reviewed draft without any session, artifact or approval writes."""
    generation_inputs = tuple(
        item.source
        for item in (evidence, *evidence.additional)
        if item.source.category
        in {"requirement_baseline", "entity_relationship_design", "test_case_baseline"}
    )
    request = _draft_request(
        evidence,
        "synthetic_data",
        generation_inputs,
        documents,
        load_agent_prompt(SPECS["synthetic_data"].prompt),
    )
    design = next(
        source
        for source in generation_inputs
        if source.category == "entity_relationship_design"
    )
    data_model = EntityRelationshipDesign.model_validate_json(design.content)
    snapshots = await approved_csv_snapshots(source_context, data_model, storage)
    baseline = next(
        source
        for source in generation_inputs
        if source.category == "test_case_baseline"
    )
    dataset_review = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.SYNTHETIC_DATA_REVIEWER),
        messages=evidence.generation_messages,
        sources=(baseline, *documents),
        prompt_version="synthetic-data-review-v12",
    )
    baseline_text = str(baseline.content)
    try:
        expected_cases = case_sections(baseline_text)
    except ValueError as error:
        invalid(str(error))
    deferred_cases = deferred_tests(baseline_text)
    owner_base = None
    target = single_revision_target(evidence.review_messages)
    if target and evidence.prior and not evidence.revalidate_prior:
        try:
            prior = SyntheticDataset.model_validate_json(evidence.prior.source.content)
        except ValidationError:
            pass
        else:
            if (
                prior.origin == "generated"
                and all(isinstance(c, CaseFixture) for c in prior.scenario_coverage)
                and {c.test_id for c in prior.scenario_coverage} == set(expected_cases)
                and selected_fixture(prior, target) is not None
            ):
                owner_base = prior
                if deferred_cases:
                    # The host adds deferred rows after review. Never send them
                    # to a writer that is validating only runnable scenarios.
                    owner_base = prior.model_copy(
                        update={
                            "scenario_coverage": [
                                c
                                for c in prior.scenario_coverage
                                if c.test_id not in deferred_cases
                            ]
                        }
                    )
                    request = replace(
                        request,
                        sources=tuple(
                            replace(s, content=owner_base.model_dump_json())
                            if s is evidence.prior.source
                            else s
                            for s in request.sources
                        ),
                    )
                request = replace(request, owner_patch_target=target)
    if deferred_cases:
        expected_cases = {
            test_id: section
            for test_id, section in expected_cases.items()
            if test_id not in deferred_cases
        }
        fixture_baseline = replace(baseline, content="".join(expected_cases.values()))
        request = replace(
            request,
            sources=tuple(
                fixture_baseline if source is baseline else source
                for source in request.sources
            ),
        )
        dataset_review = replace(
            dataset_review,
            sources=(fixture_baseline, *dataset_review.sources[1:]),
        )
    has_credentials = any(
        field.name in {"password_hash", "password_verifier"}
        for entity in data_model.entities
        for field in entity.fields
    )
    if has_credentials:
        request = replace(
            request,
            messages=(*request.messages, seed_account_message(expected_cases)),
        )
    fixture_schema = replace(
        design,
        display_name="approved-fixture-columns.json",
        category="fixture_storage_schema",
        content=json.dumps(
            {
                "scope": (
                    "These are the approved storage columns for fixture "
                    "tables. Application-generated identities outside "
                    "these columns belong in executable setup."
                ),
                "entity_purposes": {
                    e.entity_id: e.purpose for e in data_model.entities
                },
                "recovery_records": [
                    r.model_dump() for r in data_model.recovery_records
                ],
                "columns": {
                    entity.entity_id: [field.name for field in entity.fields]
                    for entity in data_model.entities
                },
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    )
    database_totals = approved_fixture_totals(
        expected_cases,
        {entity.entity_id: entity.name for entity in data_model.entities},
    )
    if database_totals:
        counts = [
            {
                "test_id": test_id,
                "entity_id": check.entity_id,
                "expected": check.expected,
                "evidence_quote": check.evidence_quote,
            }
            for test_id, checks in database_totals.items()
            for check in checks
        ]
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "synthetic_test_data/fixture_messages",
                        "database_totals",
                        totals=json.dumps(counts, ensure_ascii=False),
                    ),
                ),
            ),
        )

    fixture_review_sources: tuple[AISource, ...] = ()
    # Preview and final checks may run in different worker threads. Share just
    # the generated verifier for an identical source row within this draft.
    auth_lock = Lock()
    verifiers: dict[tuple[str, int, str], str] = {}

    def validate(
        output: SyntheticDataset, cases: dict[str, str], *, preview: bool = False
    ) -> tuple[AISource, ...]:
        """Validate all rows and cross-case links even on a reviewed cache hit."""
        restore_csv_snapshots(output, snapshots)
        normalize_fixture_blanks(output, data_model)
        restore_explicit_fixture_inputs(output, cases)
        reconcile_isolated_fixture_counts(output, cases, database_totals)
        include_isolated_fixture_parents(output, data_model)
        failures: list[str] = []
        try:
            if has_credentials:
                with auth_lock:
                    prepare_fixture_auth(
                        output, cases, preview=preview, verifiers=verifiers
                    )
            else:
                prepare_fixture_auth(output, cases)
        except ProviderUnavailableError as exc:
            if exc.error_code != "provider_invalid_response":
                raise
            failures.append(exc.detail)
        report = validate_dataset(output, data_model)
        if not report["ok"]:
            failures.append(fixture_errors(report["errors"]))
        try:
            validate_fixture_coverage(output, cases, approved_totals=database_totals)
        except ProviderUnavailableError as exc:
            if exc.error_code != "provider_invalid_response" or any(
                marker in exc.detail
                for marker in ("origin", "source_sha256", "checksum")
            ):
                raise
            failures.append(exc.detail)
        if owner_base is not None and target:
            try:
                validate_owner_fixture(owner_base, output, target)
            except ProviderUnavailableError as exc:
                if exc.error_code != "provider_invalid_response":
                    raise
                failures.append(exc.detail)
        elif (
            not preview
            and evidence.prior is not None
            and evidence.review_messages
        ):
            try:
                prior_dataset = SyntheticDataset.model_validate_json(
                    evidence.prior.source.content
                )
            except ValidationError:
                prior_dataset = None
            if (
                prior_dataset is not None
                and output.tables == prior_dataset.tables
                and output.scenario_coverage == prior_dataset.scenario_coverage
            ):
                entity_names = ", ".join(sorted(e.name for e in data_model.entities))
                failures.append(
                    "The revised synthetic dataset matches the previous version with "
                    "no new or changed records. Add or revise the requested records "
                    f"for entities in the approved ER model ({entity_names}). If the "
                    "requested table is missing from the ER model, update the ER "
                    "diagram first."
                )
        if failures:
            invalid("\n".join(failures))
        sources = (fixture_schema,)
        warnings = fixture_link_warnings(output, data_model)
        if warnings:
            report = json.dumps({"count": len(warnings), "warnings": warnings})
            sources += (
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, report),
                    display_name="fixture-link-evidence.json",
                    category="fixture_link_evidence",
                    media_type="application/json",
                    content=report,
                ),
            )

        return sources

    async def validate_fixtures(candidate: SyntheticDataset) -> None:
        """Run password hashing and row checks off the event loop."""
        nonlocal fixture_review_sources
        fixture_review_sources = await run_in_threadpool(
            validate, candidate, expected_cases
        )

    async def validate_preview(candidate: SyntheticDataset) -> tuple[AISource, ...]:
        """Run the same checks on an isolated copy, without publishing its evidence."""
        cases = {
            c.test_id: expected_cases[c.test_id] for c in candidate.scenario_coverage
        }
        return await run_in_threadpool(validate, candidate, cases, preview=True)

    initial = None
    if not evidence.prior and not evidence.review_messages and not deferred_cases:
        initial = await run_in_threadpool(
            _approved_fixture_seed,
            documents,
            data_model,
            expected_cases,
            database_totals,
        )
    early = None
    if (
        len(expected_cases) > REVIEW_BATCH_SIZE
        and not evidence.prior
        and not evidence.review_messages
        and not snapshots
        and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
        and evidence.system_version_id
        not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
    ):
        early = EarlyFixtureReviews(
            provider, dataset_review, storage, usage, validate_preview
        )
    try:
        output = await reviewed_draft(
            provider,
            request,
            validate_fixtures,
            "",
            usage,
            progress,
            storage,
            stage="synthetic_data",
            initial_candidate=initial,
            review_messages=evidence.review_messages,
            review_request=dataset_review,
            original_documents=documents,
            review_sources=lambda: fixture_review_sources,
            required_coverage_ids=set(expected_cases),
            recheck_rejected=lambda detail: (
                "needs a stored row or a concrete execution input." in detail
                or "Missing fixture dispositions for " in detail
            ),
            reserve_review_repair=True,
            fixture_model=data_model,
            early_fixtures=early,
        )
    finally:
        if early:
            await early.aclose()
    if not isinstance(output, SyntheticDataset):
        invalid("The reviewed artifact must be a synthetic dataset.")
    if deferred_cases:
        blocked = [
            CaseFixture(test_id=test_id, rows=[], disposition="blocked", reason=reason)
            for test_id, reason in sorted(deferred_cases.items())
        ]
        output = output.model_copy(
            update={"scenario_coverage": [*output.scenario_coverage, *blocked]}
        )
    return output


def _architecture_questions(
    evidence: ApprovedEvidence,
) -> tuple[set[str], tuple[AIMessage, ...]]:
    """Give the writer and reviewer the predecessor's questions and saved answer IDs."""
    prior = evidence.prior
    if prior is None or not evidence.architecture_answer_ids:
        return set(), ()
    try:
        previous = json.loads(prior.source.content)
    except ValueError:
        return set(), ()
    # Older diagrams can still have valid saved questions even when another
    # part of their design no longer satisfies today's writer schema.
    pending = previous.get("unresolved_inputs") if isinstance(previous, dict) else None
    if (
        not isinstance(pending, list)
        or not pending
        or not all(isinstance(q, str) for q in pending)
    ):
        return set(), ()
    answers = {
        question_key(question): key
        for message in evidence.decision_messages
        for key, question, _ in message.decision_records
        if key in evidence.architecture_answer_ids
    }
    if not answers:
        return set(), ()
    questions = {
        f"ARCH-QUESTION-{i:03d}": {
            "question": question,
            "exact_answer_id": answers.get(question_key(question)),
        }
        for i, question in enumerate(pending, 1)
    }
    note = render_prompt(
        "shared/service_messages",
        "architecture_question_dispositions",
        prior_id=str(prior.artifact_id),
        answers=json.dumps(sorted(answers.values())),
        questions=json.dumps(questions, ensure_ascii=False),
    )
    return set(questions), (AIMessage(role="user", text=note),)


async def _draft_architecture(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage,
    documents: tuple[AISource, ...],
    usage: list[AIResult],
    progress: ProgressReporter | None,
) -> ArchitectureDesign:
    """Review architecture against approved inputs and original documents."""
    profiles = BuildConfig().AIAE_BUILD_PROFILES
    profile = planned_profile(profiles)
    approved_inputs = (
        evidence.source,
        *(item.source for item in evidence.additional),
    )
    instruction = load_agent_prompt(SPECS["architecture"].prompt)
    acceptance_context = architecture_environment(profile)
    if acceptance_context and not has_storage_constraints(approved_inputs):
        acceptance_context = ""
    instruction = "\n\n".join(
        filter(None, (instruction, profile_instructions(profile), acceptance_context))
    )
    architecture_sources = (*approved_inputs, *documents)
    requirement_ids = set(
        re.findall(
            r"(?m)^#{1,6}[ \t]+(REQ-[0-9]{3,})(?=[ \t:·]|$)",
            str(evidence.source.content),
        )
    )
    request = _draft_request(
        evidence, "architecture", approved_inputs, documents, instruction
    )
    question_ids, question_messages = _architecture_questions(evidence)
    if question_messages:
        request = replace(request, messages=(*request.messages, *question_messages))
    request = architecture_draft_request(request, requirement_ids)

    def validate(output: ArchitectureDesign) -> None:
        """Bind the host profile and check all architecture references."""
        # This identifier is owned by the host, including on resumed drafts.
        output.build_profile_id = profile.id if profile else None
        if evidence.prior is None:
            # Existing nodes can contain legacy text. Only normalize a fresh
            # draft, before review and persistence, to the structured shape.
            for view in output.views:
                for node in view.nodes:
                    node.evidence = [
                        expand_requirement_reference(ref) for ref in node.evidence
                    ]
        align_proposed_protocols(output)
        validate_architecture(
            output,
            requirement_ids,
            {
                str(item.artifact_id): item.content
                for item in architecture_sources
                if isinstance(item.content, str)
            },
            require_deployment=True,
        )

    # Validation already enforces the architecture schema. Give
    # the reviewer the actual design and checks, without another
    # copy of the generator's JSON schema or drafting instructions.
    review_request = replace(
        request,
        system_instruction=artifact_review_prompt(ArchitectureDesign.__name__),
        messages=(*evidence.generation_messages, *question_messages),
        prompt_version="architecture-review-v25",
    )
    if evidence.prior is None:
        draft_sources = design_writer_context(
            approved_inputs, request.sources, stage="architecture"
        )
        request = replace(
            request, sources=storage_summary(approved_inputs, draft_sources)
        )
    claims = ArchitectureClaimHistory(evidence, question_messages=question_messages)
    output = await reviewed_draft(
        provider,
        request,
        validate,
        "\n\n".join(
            (
                load_agent_prompt(AgentPromptName.ARCHITECTURE_REVIEWER),
                workspace_architecture_policy(),
                acceptance_context,
            )
        ),
        usage,
        progress,
        storage,
        stage="architecture",
        coverage_subjects=architecture_review_subjects,
        review_messages=evidence.review_messages,
        review_request=review_request,
        original_documents=documents,
        required_coverage_ids=requirement_ids | question_ids,
        architecture_history=claims,
    )
    published = record_architecture_profile(
        output,
        profile,
        approved_model_sources=(
            source.content
            for source in approved_inputs
            if isinstance(source.content, str)
        ),
    )
    await claims.save(storage, output, published)
    return published
