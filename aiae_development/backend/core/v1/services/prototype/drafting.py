"""Generate an evidence-derived inventory and one coherent HTML application.

The model owns layout, screen content and shared in-memory behavior. Both inventory
and application use the existing bounded review/cache pipeline before persistence.
"""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import replace

from pydantic import BaseModel, ValidationError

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
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBundle,
    PrototypeInput,
    PrototypePlan,
)
from core.v1.services.prototype.validation import (
    bind_criterion_tasks,
    criterion_catalog,
    invalid,
    validate_application,
    validate_plan,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES


async def draft_prototype(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
) -> AIResult:
    """Return a reviewed prototype bound to the exact approved input identities."""
    sources = (evidence.source, *(item.source for item in evidence.additional))
    task_source = next(
        (s for s in sources if s.category == "implementation_plan"), None
    )
    tasks = (
        PlanningBundle.model_validate_json(task_source.content).plan
        if task_source
        else None
    )
    requirements = sources[0].content
    if not isinstance(requirements, str):
        invalid("The requirement baseline must be UTF-8 text.")
    requirement_ids = set(re.findall(r"\bREQ-[0-9]{3,}\b", requirements))
    if not requirement_ids:
        invalid("The requirement baseline has no stable requirement IDs.")
    request = AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.PROTOTYPE),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "interactive_prototype/drafting_messages",
                    "identify_the_user_s_goals_and_journeys",
                ),
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "interactive_prototype/drafting_messages",
                            "approved_criterion_catalog_return_each_criterion_id",
                            tasks_items=json.dumps(
                                [
                                    {
                                        "criterion_id": key,
                                        "requirement_id": value[0],
                                        "source_quote": value[1],
                                        "acceptance_criterion": value[2],
                                    }
                                    for key, value in criterion_catalog(tasks).items()
                                ]
                            ),
                        ),
                    ),
                )
                if tasks
                else ()
            ),
            *evidence.review_messages,
        ),
        sources=(*sources, *((evidence.prior.source,) if evidence.prior else ())),
        response_schema=PrototypePlan,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
        max_output_tokens=gemini_config.GEMINI_PROTOTYPE_MAX_OUTPUT_TOKENS,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )
    usage: list[AIResult] = []
    identities = [
        (
            evidence.artifact_id,
            evidence.object_id,
            evidence.source.category,
            evidence.checksum_sha256,
        ),
        *(
            (
                item.artifact_id,
                item.object_id,
                item.source.category,
                item.checksum_sha256,
            )
            for item in evidence.additional
        ),
    ]
    prior_application = None
    if evidence.prior:
        try:
            prior_bundle = PrototypeBundle.model_validate_json(
                evidence.prior.source.content
            )
            prior_inputs = {
                (item.artifact_id, item.object_id, item.kind, item.checksum_sha256)
                for item in prior_bundle.inputs
            }
            current_inputs = set(identities)
            # A QA-only correction does not change the UI/business source scope.
            # Prior HTML is still an unapproved candidate: validate and review it
            # against the new inventory and record the current input identities.
            qa_only_change = (
                any(item[2] == "test_case_baseline" for item in prior_inputs)
                and any(item[2] == "test_case_baseline" for item in current_inputs)
                and {item for item in prior_inputs if item[2] != "test_case_baseline"}
                == {item for item in current_inputs if item[2] != "test_case_baseline"}
            )
            if prior_inputs == current_inputs or qa_only_change:
                prior_application = prior_bundle.application
        except ValidationError:
            pass

    async def generate(
        current: AIRequest,
        check: Callable,
        focus: str,
        *,
        max_attempts: int = 3,
        initial_candidate: BaseModel | None = None,
    ) -> BaseModel:
        """Reuse one reviewed draft or generate and validate its replacement."""
        return await reviewed_draft(
            provider,
            current,
            check,
            focus + " Product states must be task-appropriate. The trusted host "
            "adds inspection probes; require real task behavior in generated HTML, "
            "not simulated probe banners or invented features.",
            usage,
            progress,
            storage,
            max_attempts=max_attempts,
            initial_candidate=initial_candidate,
        )

    report_progress(
        progress,
        stage="prototype",
        step="inventory",
        message="Designing every screen and user journey",
    )

    def check_inventory(value: PrototypePlan) -> None:
        """Derive task links, then verify model-owned inventory and coverage."""
        bind_criterion_tasks(value, tasks)
        validate_plan(value, requirement_ids, tasks)

    plan = await generate(
        request,
        check_inventory,
        "Review the complete UI inventory against every approved requirement. "
        "Reject missing user journeys, invented policy or UI requirements "
        "incorrectly marked no_ui. For planned screens, require design guidance "
        "that describes the primary journey's hierarchy, responsive composition "
        "and shared component states. Generic visual adjectives are insufficient. "
        "Check each journey's actor, entry conditions, steps, visible outcome and "
        "recovery against the product evidence. Flag invented navigation steps or "
        "outcomes that confuse a pending action with a completed result. "
        "Check every acceptance criterion and named data attribute, not only IDs. "
        "Reject omitted required fields and invented schema references when "
        "approved mappings are unavailable. "
        "Open decisions must remain blocked or conditional.",
    )
    assert isinstance(plan, PrototypePlan)
    report_progress(
        progress,
        stage="prototype",
        step="application",
        message=f"Building one connected application with {len(plan.screens)} screens",
    )
    application = None
    if plan.screens:
        application = await generate(
            replace(
                request,
                system_instruction=request.system_instruction
                + "\n\n"
                + load_agent_prompt(AgentPromptName.PROTOTYPE_APPLICATION),
                response_schema=PrototypeApplication,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "interactive_prototype/drafting_messages",
                            "implement_this_agreed_inventory_as_one_connected",
                            plan_model_dump_json=plan.model_dump_json(),
                        ),
                    ),
                ),
            ),
            lambda value: validate_application(value, plan),
            "Review the HTML against what can run in the preview sandbox. "
            "Scope reload persistence, live backend/API behavior, and developer "
            "tests to the later build even if the attached acceptance tests "
            "require them. Their absence from HTML is not a missing coverage "
            "item or a defect. Check session and draft continuity during "
            "in-preview interactions and reject actual browser storage or "
            "claims of operational persistence. Check every planned field, "
            "actual action and applicable acceptance criterion. "
            "Trace each approved journey from entry to its visible result, "
            "including applicable recovery. "
            "Trace handlers for undefined variables and state loss. Check required "
            "action gates, cancellation, dialog hiding/focus, injection-safe user "
            "text and mobile fit. Compare the actual structure and CSS with the "
            "approved design guidance. Identify unreadable hierarchy, unstyled "
            "primary controls, inconsistent state styling or material responsive "
            "omissions with source evidence. Reject fake business results, "
            "invented scope and metadata clutter. Reject controls that only trigger a "
            "simulated failure, and claims that the in-memory preview really uses "
            "backend hashing, tokens, APIs or storage. Inspection banners do not "
            "prove functionality.",
            max_attempts=5,
            initial_candidate=prior_application,
        )
        assert isinstance(application, PrototypeApplication)
    bundle = PrototypeBundle(
        prompt_version=request.prompt_version,
        inputs=[
            PrototypeInput(artifact_id=a, object_id=o, kind=k, checksum_sha256=h)
            for a, o, k, h in identities
        ],
        plan=plan,
        application=application,
    )
    if len(bundle.model_dump_json().encode()) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
        invalid("The prototype bundle exceeds the artifact storage limit.")
    return AIResult(
        output=bundle,
        provider=usage[0].provider if usage else "reviewed-cache",
        model=request.model,
        input_token_count=sum(item.input_token_count or 0 for item in usage),
        output_token_count=sum(item.output_token_count or 0 for item in usage),
        cached_input_token_count=sum(
            item.cached_input_token_count or 0 for item in usage
        ),
        latency_ms=sum(item.latency_ms for item in usage),
        response_hash=hashlib.sha256(bundle.model_dump_json().encode()).hexdigest(),
    )
