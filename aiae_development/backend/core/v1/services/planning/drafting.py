"""Generate reviewed implementation tasks from the exact approved project evidence.

The existing bounded model review and cache handle revisions. Python validates source
links and dependency integrity while the Markdown prompt owns task decomposition.
"""

import hashlib
import json
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from config.v1.build_config import BuildConfig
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
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.delivery_stages.architecture_profile import (
    acceptance_environment,
    architecture_profile_id,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.delivery_stages.validation import validate_fixture_coverage
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import (
    PlanningBundle,
    PlanningInput,
    PlanningObligations,
    TaskPlan,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.planning.test_dependencies import (
    TEST_PLACEMENT_FEEDBACK,
    audit_test_dependencies,
    case_sections,
    connect_test_prerequisites,
    repair_test_placement,
    require_testable_delivery_units,
    validate_test_placement,
)
from core.v1.services.planning.validation import (
    requirement_sections,
    validate_obligations,
    validate_task_plan,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.requirements.case_baseline import (
    optional_case_holds,
    post_deployment_cases,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError


def _ledger_review_subjects(value: PlanningObligations) -> dict[str, tuple[str, str]]:
    """Group recorded decisions and their scope for the plan review."""
    grouped: dict[str, list[str]] = {}
    for criterion in value.criteria:
        grouped.setdefault(criterion.requirement_id, []).extend(
            criterion.acceptance_criteria
        )
    return {
        key: (f"planning_obligations[{key}]", "\n".join(outcomes))
        for key, outcomes in grouped.items()
    }


def _recheck_plan_rejection(detail: str) -> bool:
    """Identify rejections confined to test placement or evidence citations."""
    if detail.endswith(TEST_PLACEMENT_FEEDBACK):
        return True
    try:
        review = ArtifactQualityReview.model_validate_json(detail)
    except ValidationError:
        return False
    locations = {finding.location or "" for finding in review.findings}
    return bool(locations) and all(
        location.endswith((".source_quote", ".test_ids"))
        or location.startswith("test_dependencies[")
        for location in locations
    )


def _fixture_readiness_evidence(
    sources: tuple[AISource, ...], test_text: str
) -> tuple[AISource, ...]:
    """Reuse generated-fixture validation when a saved dataset has case coverage."""
    source = next((s for s in sources if s.category == "synthetic_dataset"), None)
    if source is None or not isinstance(source.content, str):
        return ()
    try:
        dataset = SyntheticDataset.model_validate_json(source.content)
    except ValidationError:
        return ()
    if dataset.origin != "generated" or any(
        not isinstance(item, CaseFixture) for item in dataset.scenario_coverage
    ):
        return ()
    try:
        validate_fixture_coverage(dataset, case_sections(test_text))
    except ProviderUnavailableError as error:
        content = error.detail
        return (
            AISource(
                uuid5(NAMESPACE_URL, content),
                "approved-fixture-checks.txt",
                "planning_fixture_checks",
                "text/plain",
                content,
            ),
        )
    return ()


async def draft_implementation_plan(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    source_documents: tuple[AISource, ...] = (),
) -> AIResult:
    """Return a reviewed many-to-many task plan bound to approved input identities."""
    sources = (evidence.source, *(item.source for item in evidence.additional))
    requirement_ids = set(requirement_sections(str(evidence.source.content)))
    tests = next(s for s in sources if s.category == "test_case_baseline")
    test_text = str(tests.content)
    test_ids = set(case_sections(test_text))
    holds = optional_case_holds(test_text) | post_deployment_cases(test_text)
    fixture_checks = _fixture_readiness_evidence(sources, test_text)
    if not requirement_ids:
        from core.v1.services.prototype.validation import invalid

        invalid("The approved baseline contains no requirement IDs.")
    request = AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.PLANNING_OBLIGATIONS),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "extract_the_required_observable_outcomes_from_the",
                ),
            ),
            *evidence.generation_messages,
        ),
        sources=(evidence.source, *source_documents),
        response_schema=PlanningObligations,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION
        + "-obligations",
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    usage: list[AIResult] = []
    report_progress(
        progress,
        stage="planning",
        step="obligations",
        message="Extracting requirement outcomes before task decomposition",
    )
    obligations = await reviewed_draft(
        provider,
        request,
        lambda value: validate_obligations(
            value.criteria, requirement_ids, str(evidence.source.content)
        ),
        load_agent_prompt(AgentPromptName.PLANNING_OBLIGATIONS_REVIEW),
        usage,
        progress,
        storage,
        stage="planning",
        max_attempts=5,
        coverage_subjects=_ledger_review_subjects,
    )
    ledger = obligations.model_dump_json()
    architecture = next(
        (str(s.content) for s in sources if s.category == "architecture_design"), ""
    )
    acceptance_context = acceptance_environment(
        BuildConfig().AIAE_BUILD_PROFILES,
        pinned_id=architecture_profile_id(architecture),
    )
    request = replace(
        request,
        system_instruction=(
            load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN)
            + "\n\n"
            + render_prompt(
                "implementation_plan/drafting_messages",
                "configured_acceptance_environment",
                acceptance_context=acceptance_context,
            )
        ),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "derive_the_complete_implementation_task_breakdown_from",
                ),
            ),
            *evidence.generation_messages,
        ),
        sources=(
            *sources,
            *source_documents,
            *fixture_checks,
            *((evidence.prior.source,) if evidence.prior else ()),
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, ledger),
                display_name="source-first-planning-obligations.json",
                category="planning_obligations",
                media_type="application/json",
                content=ledger,
            ),
        ),
        response_schema=TaskPlan,
        prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )
    report_progress(
        progress,
        stage="planning",
        step="tasks",
        message="Deriving requirement-linked implementation tasks",
    )
    test_dependencies: list[TestPrerequisite] = []
    placed_tests: dict[str, list[str]] = {}
    repaired_audit: TestPrerequisites | None = None

    async def validate_plan(value: TaskPlan) -> None:
        """Check executable prerequisites before accepting candidate test links."""
        nonlocal test_dependencies, placed_tests, repaired_audit
        # Placement is owned by the prerequisite audit, not the task writer.
        for task in value.tasks:
            task.test_ids = []
        validate_task_plan(
            value,
            requirement_ids,
            test_ids,
            requirement_text=str(evidence.source.content),
            obligations=obligations.criteria,
        )
        report_progress(
            progress,
            stage="planning",
            step="test_prerequisites",
            message="Checking which tasks each test needs",
        )
        audited = repaired_audit or await audit_test_dependencies(
            provider, request, value, usage, storage, review_with_plan=True
        )
        repaired_audit = None
        connected = connect_test_prerequisites(value, audited.cases, set(holds))
        repaired = repair_test_placement(value, audited.cases, optional_holds=holds)
        validate_test_placement(value, audited.cases, allow_unmapped=True)
        require_testable_delivery_units(value, audited.cases, set(holds))
        if connected or repaired:
            report_progress(
                progress,
                stage="planning",
                step="test_placement",
                message="Updated acceptance test assignments",
                status="completed",
            )
        test_dependencies = audited.cases
        placed_tests = {task.task_id: task.test_ids for task in value.tasks}

    def plan_review_subjects(value: TaskPlan) -> dict[str, tuple[str, str]]:
        """Map planned work and prerequisites to the subjects that must be reviewed."""
        owners: dict[tuple[str, str, str], list[str]] = {}
        for task in value.tasks:
            for criterion in task.source_criteria:
                for outcome in criterion.acceptance_criteria:
                    key = (criterion.requirement_id, criterion.source_quote, outcome)
                    owners.setdefault(key, []).append(task.task_id)
        expected = dict.fromkeys(
            (criterion.requirement_id, criterion.source_quote, outcome)
            for criterion in obligations.criteria
            for outcome in criterion.acceptance_criteria
        )
        return {
            **{
                f"OBL-{index:03}": (
                    ", ".join(owners[(req, quote, outcome)]),
                    f'{req} · Source: "{quote}" · Task criterion: {outcome}',
                )
                for index, (req, quote, outcome) in enumerate(expected, start=1)
            },
            **{
                case.test_id: (
                    f"test_dependencies[{case.test_id}]",
                    case.model_dump_json(),
                )
                for case in test_dependencies
            },
        }

    async def repair_prerequisites(value: TaskPlan, error: QualityReviewError) -> bool:
        """Repair prerequisite tasks without replacing unrelated implementation work."""
        nonlocal repaired_audit
        review = ArtifactQualityReview.model_validate_json(error.detail)
        locations = {f"test_dependencies[{test_id}]" for test_id in test_ids}
        if not review.findings or any(
            f.location not in locations for f in review.findings
        ):
            return False
        report_progress(
            progress,
            stage="planning",
            step="test_prerequisites",
            message="Correcting test prerequisites without redrafting tasks",
        )
        repaired_audit = await audit_test_dependencies(
            provider,
            request,
            value,
            usage,
            storage,
            review_with_plan=True,
            refresh_feedback=json.dumps(
                {
                    "previous_mapping": [
                        case.model_dump() for case in test_dependencies
                    ],
                    "findings": [finding.model_dump() for finding in review.findings],
                }
            ),
        )
        return True

    def prerequisite_source() -> tuple[AISource, ...]:
        """Provide the precise evidence needed to check implementation prerequisites."""
        content = json.dumps([case.model_dump() for case in test_dependencies])
        checked = (
            "Host validation checked each source_quote against its requirement section "
            "after collapsing whitespace. A contiguous span may cross Markdown "
            "line breaks. Read the current candidate when checking the meaning of each "
            "clause and task outcome.\n"
            "This mapping lists the test assignments after dependency validation. "
            "The separate prerequisite audit lists the capabilities each case needs. "
            "Check whether those capabilities are correct against the original case.\n"
            + json.dumps(placed_tests)
        )
        return (
            AISource(
                uuid5(NAMESPACE_URL, content),
                "test-prerequisites.json",
                "planning_test_prerequisites",
                "application/json",
                content,
            ),
            AISource(
                uuid5(NAMESPACE_URL, checked),
                "checked-plan-links.txt",
                "planning_checked_links",
                "text/plain",
                checked,
            ),
        )

    plan = await reviewed_draft(
        provider,
        request,
        validate_plan,
        load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN_REVIEW),
        usage,
        progress,
        storage,
        stage="planning",
        max_attempts=5,
        recheck_rejected=_recheck_plan_rejection,
        review_sources=prerequisite_source,
        coverage_subjects=plan_review_subjects,
        repair_review_evidence=repair_prerequisites,
    )
    bundle = PlanningBundle(
        prompt_version=request.prompt_version,
        inputs=[
            PlanningInput(
                artifact_id=evidence.artifact_id,
                object_id=evidence.object_id,
                kind=evidence.source.category,
                checksum_sha256=evidence.checksum_sha256,
            ),
            *(
                PlanningInput(
                    artifact_id=i.artifact_id,
                    object_id=i.object_id,
                    kind=i.source.category,
                    checksum_sha256=i.checksum_sha256,
                )
                for i in evidence.additional
            ),
        ],
        plan=plan,
        obligations=obligations.criteria,
        test_dependencies=test_dependencies,
    )
    return AIResult(
        output=bundle,
        provider=usage[0].provider if usage else "reviewed-cache",
        model=request.model,
        input_token_count=sum(i.input_token_count or 0 for i in usage),
        output_token_count=sum(i.output_token_count or 0 for i in usage),
        cached_input_token_count=sum(i.cached_input_token_count or 0 for i in usage),
        latency_ms=sum(i.latency_ms for i in usage),
        response_hash=hashlib.sha256(bundle.model_dump_json().encode()).hexdigest(),
    )
