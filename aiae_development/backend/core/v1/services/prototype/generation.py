"""Coordinate approved evidence, model generation and immutable prototype storage.

This domain reuses the existing execution, artifact, exact-input persistence and role
review machinery. It adds no prototype tables or separate provider integration.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial
from hashlib import sha256
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIResult,
    AISource,
    reported_total,
    source_identity,
)
from core.v1.services.agents.runtime.decision_evidence import (
    question_key,
    substantive_answer,
)
from core.v1.services.agents.runtime.model_work import (
    defer_preparation,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
    PriorEvidence,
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
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.schemas import PrototypeBundle, PrototypePlan
from core.v1.services.requirements.case_baseline import (
    case_sections,
    deferred_tests,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import ArtifactClassification, RoleKey

PROTOTYPE_INPUTS = deliverable_inputs("html_prototype")
logger = logging.getLogger(__name__)


def _settled_case_count(evidence: ApprovedEvidence) -> int:
    """Only start independent work from a first pass with settled inputs."""
    if (
        evidence.prior is not None
        or evidence.review_messages
        or agent_run_config.AIAE_AGENT_TOKEN_LIMIT is not None
        or evidence.system_version_id in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 2
    ):
        return 0
    # Approved Markdown is immutable. Answers recorded later live separately.
    _, heading, tail = str(evidence.source.content).partition("## Open questions\n")
    if heading:
        questions = tail.partition("\n## ")[0].strip()
        answered = {
            question_key(question)
            for message in evidence.decision_messages
            for _, question, answer in message.decision_records
            if substantive_answer(answer)
        }
        if questions != "- None recorded" and any(
            question_key(line.removeprefix("- ")) not in answered
            for line in questions.splitlines()
            if line.strip()
        ):
            return 0
    baseline = next(
        (
            str(item.source.content)
            for item in evidence.additional
            if item.source.category == "test_case_baseline"
        ),
        "",
    )
    try:
        return len(case_sections(baseline).keys() - deferred_tests(baseline).keys())
    except ValueError:
        # The owning stage reports baseline errors. Never block the prototype.
        return 0


async def _draft_in_parallel(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None,
    storage: ArtifactStorage,
    documents: tuple[AISource, ...],
    *,
    source_context: SourceContext | None = None,
) -> AIResult:
    """Use only the prototype's available time and already approved evidence."""
    usage: list[AIResult] = []
    tasks: list[asyncio.Task[object | None]] = []
    planning_calls: list[AIResult] = []
    inventory: PrototypePlan | None = None
    deferred: set[str] = set()
    synthetic: asyncio.Task | None = None
    pending = pending_preparations.get()
    capacity = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    live_limit = getattr(provider, "concurrency_limit", None)
    if isinstance(live_limit, int):
        capacity = min(capacity, live_limit)

    async def prepare(
        step: str, label: str, draft: Callable[..., Awaitable[object]]
    ) -> object | None:
        """Track progress and usage for a downstream draft during prototyping."""
        # Each draft owns its result list, including its last repair response.
        calls = planning_calls if step == "prepare_planning_tasks" else []
        started = perf_counter()
        report_progress(
            progress,
            stage="prototype",
            step=step,
            background=True,
            message=f"Preparing {label} in the background",
        )
        status = "deferred"
        message = f"Preparation of {label} will run in the next stage"
        try:
            with preparation_scope.set(step):
                result = await draft(evidence, provider, storage, documents, calls)
        except Exception as error:
            if (
                getattr(error, "error_code", None) == "provider_invalid_response"
                or type(error).__name__ == "ProviderUnavailableError"
            ):
                logger.info(
                    "%s deferred for next stage (%s)", step, type(error).__name__
                )
            else:
                logger.warning("%s deferred: %s", step, type(error).__name__)
            message = f"{label.capitalize()} will finish in the next stage"
        else:
            status = "completed"
            message = f"Prepared {label} for the next stage"
            return result
        finally:
            if step not in deferred:
                usage.extend(calls)
                report_progress(
                    progress,
                    stage="prototype",
                    step=step,
                    status=status,
                    background=True,
                    duration_ms=round((perf_counter() - started) * 1000),
                    message=message,
                )
        return None

    def on_inventory(plan: PrototypePlan) -> None:
        """Use the reviewed inventory while HTML and browser checks run."""
        from core.v1.services.planning.drafting import prepare_planning_tasks

        nonlocal inventory
        inventory = plan

        async def prepare_tasks(
            evidence: ApprovedEvidence,
            provider: AIProvider,
            storage: ArtifactStorage,
            documents: tuple[AISource, ...],
            calls: list[AIResult],
        ) -> None:
            """Prepare tasks once fixtures and verification inputs are available."""
            # The worker owns the input tasks after handoff. A cancelled
            # planning waiter must not cancel either independent preparation.
            await asyncio.wait(inputs)
            fixtures, outcomes = (task.result() for task in inputs)
            if fixtures is None or outcomes is None:
                return
            preview = PrototypeBundle(
                prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
                inputs=[],
                plan=plan,
            )
            additional = list(evidence.additional)
            for kind, name, value in (
                ("html_prototype", "html-prototype.json", preview),
                ("synthetic_dataset", "synthetic_dataset.json", fixtures),
            ):
                content = value.model_dump_json()
                digest = sha256(content.encode()).hexdigest()
                identity = uuid5(NAMESPACE_URL, digest)
                additional.append(
                    PriorEvidence(
                        identity,
                        identity,
                        digest,
                        evidence.classification,
                        AISource(identity, name, kind, "application/json", content),
                    )
                )
            return await prepare_planning_tasks(
                provider,
                replace(evidence, additional=tuple(additional)),
                storage,
                documents,
                calls,
                outcomes,
            )

        tasks.append(
            asyncio.create_task(
                prepare(
                    "prepare_planning_tasks", "implementation tasks", prepare_tasks
                ),
                name="prepare_planning_tasks",
            )
        )

    count = _settled_case_count(evidence) if capacity >= 2 else 0
    try:
        # Both packages import the prototype module. Resolve them at runtime.
        if count and agent_run_config.AIAE_PREPARE_SYNTHETIC_DATA:
            from core.v1.services.delivery_stages.service import draft_dataset

            prepare_dataset = (
                partial(draft_dataset, source_context=source_context)
                if source_context is not None
                else draft_dataset
            )
            if pending and pending.start_synthetic:
                identity = (
                    type(provider),
                    type(getattr(provider, "provider", provider)),
                    getattr(provider, "route_identity", None),
                    gemini_config.GEMINI_MODEL,
                    gemini_config.GEMINI_REVIEW_MODEL,
                    evidence.system_version_id,
                    evidence.fingerprint,
                    tuple(
                        (
                            row.artifact_id,
                            row.object_id,
                            row.checksum_sha256,
                            row.classification,
                            source_identity(row.source),
                            row.source.work_scope(),
                        )
                        for row in (evidence, *evidence.additional)
                    ),
                    evidence.generation_messages,
                    tuple(
                        (source_identity(source), source.work_scope())
                        for source in documents
                    ),
                    source_context.state_hash if source_context else None,
                    source_context.object_identities if source_context else (),
                )

                async def compose(client: AIProvider) -> object:
                    """Use a private journal instead of the claim's progress stream."""
                    return await prepare_dataset(
                        evidence, client, storage, documents, []
                    )

                # A six-screen plan launches a shared review and two groups.
                # A fixture call already in flight cannot yield its slot when
                # those reviews start. Leave room for all three when possible.
                synthetic = await pending.start_synthetic(
                    identity,
                    evidence.system_version_id,
                    compose,
                    capacity=max(1, capacity - 3),
                )
                if synthetic:
                    report_progress(
                        progress,
                        stage="prototype",
                        step="prepare_synthetic_data",
                        message="Preparing test data alongside the prototype",
                    )
            elif not pending or "prepare_synthetic_data" not in pending.tasks:
                tasks.append(
                    asyncio.create_task(
                        prepare("prepare_synthetic_data", "test data", prepare_dataset),
                        name="prepare_synthetic_data",
                    )
                )
        if (
            count
            and agent_run_config.AIAE_PREPARE_PLANNING_OUTCOMES
            and 1 + len(tasks) + int(synthetic is not None) < capacity
        ):
            from core.v1.services.planning.drafting import (
                can_prepare_outcomes,
                draft_planning_outcomes,
            )

            if can_prepare_outcomes(str(evidence.source.content), count):
                tasks.append(
                    asyncio.create_task(
                        prepare(
                            "prepare_planning_outcomes",
                            "planning outcomes",
                            draft_planning_outcomes,
                        ),
                        name="prepare_planning_outcomes",
                    )
                )
        inputs = ((synthetic,) if synthetic else ()) + tuple(tasks)
        result = await draft_prototype(
            provider,
            evidence,
            progress,
            storage=storage,
            source_documents=documents,
            on_inventory=on_inventory if len(inputs) == 2 else None,
        )
        # Fixtures and outcomes depend on approved inputs only. The worker can
        # finish an admitted call and save its checkpoint after preview delivery.
        # Any task draft still needs the exact reviewed screen inventory.
        for task in inputs:
            if task is synthetic:
                report_progress(
                    progress,
                    stage="prototype",
                    step="prepare_synthetic_data",
                    background=True,
                    status=(
                        "running"
                        if not task.done()
                        else "deferred"
                        if task.cancelled() or task.result() is None
                        else "completed"
                    ),
                    message=(
                        "Saving draft test data in the background"
                        if not task.done()
                        else (
                            "Test data will be prepared when you open "
                            "Synthetic test data"
                        )
                        if task.cancelled() or task.result() is None
                        else "Prepared test data for the next stage"
                    ),
                )
                continue
            if defer_preparation(task):
                deferred.add(task.get_name())
                tasks.remove(task)
                report_progress(
                    progress,
                    stage="prototype",
                    step=task.get_name(),
                    background=True,
                    status="completed",
                    message="Saving draft outputs for the next stage",
                )
        if (
            inventory is not None
            and isinstance(result.output, PrototypeBundle)
            and result.output.plan == inventory
            and all(task.done() for task in inputs)
            and not tasks[-1].done()
            and defer_preparation(tasks[-1])
        ):
            deferred.add("prepare_planning_tasks")
            tasks.pop()
            # The execution summary includes work completed up to handoff.
            # The worker records later observations separately.
            usage.extend(planning_calls)
            report_progress(
                progress,
                stage="prototype",
                step="prepare_planning_tasks",
                background=True,
                status="completed",
                message="Continuing implementation task preparation in the background",
            )
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    if not usage:
        return result
    # Account for work on the execution that paid for it. Overlapping calls
    # do not add to elapsed time, and the dataset cache hit is charged zero.
    return replace(
        result,
        input_token_count=reported_total(r.input_token_count for r in (result, *usage)),
        output_token_count=reported_total(
            r.output_token_count for r in (result, *usage)
        ),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in (result, *usage)
        ),
    )


class PrototypeGenerationService:
    """Generate one complete HTML prototype with exact-baseline human review."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
    ) -> RequirementsArtifactResponse:
        """Create a reviewed prototype and persist its exact inputs and review
        gates.
        """
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind="html_prototype",
            supplemental_kinds=PROTOTYPE_INPUTS,
        )
        recovered = await saved_deliverable(
            session, system_id, conversation_id, evidence, gate_key="prototype"
        )
        if recovered is not None:
            return recovered
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type="html_prototype",
            agent_key="prototype_agent",
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(item.artifact_id) for item in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            original = await approved_source_documents(
                session,
                principal,
                system_id,
                evidence,
                provider,
                storage,
                progress,
                stage="prototype",
            )
            if original is not None:
                evidence = replace(
                    evidence,
                    classification=ArtifactClassification.most_restrictive(
                        evidence.classification, original.classification
                    ),
                )
            result = await _draft_in_parallel(
                provider,
                evidence,
                progress,
                storage,
                original.sources if original is not None else (),
                source_context=original,
            )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        content = result.output.model_dump_json()
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        plan = result.output.plan
        return await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=content,
                message_body=f"{plan.title}: {len(plan.screens)} detailed HTML "
                "screens ready for review.",
                work_items=(),
            ),
            staged,
            storage,
            handle,
            artifact_kind="html_prototype",
            filename="html-prototype.json",
            gate_key="prototype",
            approval_roles=(RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER),
            event_type="prototype.created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
        )
