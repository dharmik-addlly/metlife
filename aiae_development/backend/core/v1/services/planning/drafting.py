"""Generate reviewed implementation tasks from the exact approved project evidence.

The existing bounded model review and cache handle revisions. Python validates source
links and dependency integrity while the Markdown prompt owns task decomposition.
"""

import hashlib
import re
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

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
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import (
    PlanningBundle,
    PlanningInput,
    PlanningObligations,
    TaskPlan,
)
from core.v1.services.planning.test_dependencies import (
    TEST_PLACEMENT_FEEDBACK,
    audit_test_dependencies,
    repair_test_placement,
    validate_test_placement,
)
from core.v1.services.planning.validation import (
    validate_obligations,
    validate_task_plan,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.storage.artifact_storage import ArtifactStorage


async def draft_implementation_plan(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
) -> AIResult:
    """Return a reviewed many-to-many task plan bound to approved input identities."""
    sources = (evidence.source, *(item.source for item in evidence.additional))
    requirement_ids = set(
        re.findall(r"\bREQ-[0-9]{3,}\b", str(evidence.source.content))
    )
    tests = next(s for s in sources if s.category == "test_case_baseline")
    test_ids = set(re.findall(r"\bTC-[0-9]{3,}\b", str(tests.content)))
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
            *evidence.review_messages,
        ),
        sources=sources,
        response_schema=PlanningObligations,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION
        + "-obligations",
        max_output_tokens=None,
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
    )
    ledger = obligations.model_dump_json()
    request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "derive_the_complete_implementation_task_breakdown_from",
                ),
            ),
            *evidence.review_messages,
        ),
        sources=(
            *sources,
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
    test_dependencies = []

    async def validate_plan(value: TaskPlan) -> None:
        """Check executable prerequisites before accepting candidate test links."""
        nonlocal test_dependencies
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
        audited = await audit_test_dependencies(
            provider, request, value, usage, storage
        )
        repaired = repair_test_placement(value, audited.cases)
        validate_test_placement(value, audited.cases)
        if repaired:
            report_progress(
                progress,
                stage="planning",
                step="test_placement",
                message="Moved tests after their required tasks",
                status="completed",
            )
        test_dependencies = audited.cases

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
        recheck_rejected=lambda detail: detail.endswith(TEST_PLACEMENT_FEEDBACK),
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
