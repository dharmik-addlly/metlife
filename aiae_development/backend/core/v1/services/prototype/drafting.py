"""Generate an evidence-derived inventory and one coherent HTML application.

The model owns layout, screen content and shared in-memory behavior. Both inventory
and application use the existing bounded review/cache pipeline before persistence.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from uuid import NAMESPACE_URL, uuid5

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
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.planning.validation import requirement_sections
from core.v1.services.prototype.browser_review import (
    prepare_prototype_browser,
    verify_rendered_navigation,
    verify_shared_revision,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.revision_scope import (
    affected_screens,
    validate_markup_scope,
    validate_plan_scope,
)
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBundle,
    PrototypeInput,
    PrototypePlan,
)
from core.v1.services.prototype.validation import (
    bind_criterion_tasks,
    bind_screen_coverage,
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
    source_documents: tuple[AISource, ...] = (),
) -> AIResult:
    """Return a reviewed prototype bound to the exact approved input identities."""
    sources = (
        evidence.source,
        *(item.source for item in evidence.additional),
        *source_documents,
    )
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
    requirement_ids = set(requirement_sections(requirements))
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
            *evidence.generation_messages,
        ),
        sources=sources,
        response_schema=PrototypePlan,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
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
    previous_plan = None
    affected = None
    if evidence.prior:
        try:
            prior_bundle = PrototypeBundle.model_validate_json(
                evidence.prior.source.content
            )
            request = replace(
                request,
                sources=(
                    *sources,
                    replace(
                        evidence.prior.source,
                        display_name="previous-screen-plan.json",
                        content=prior_bundle.plan.model_dump_json(),
                    ),
                ),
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
            if (
                prior_inputs == current_inputs
                or qa_only_change
                or evidence.revalidate_prior
            ):
                prior_application = prior_bundle.application
                previous_plan = prior_bundle.plan
                affected = affected_screens(evidence.review_messages, previous_plan)
        except ValidationError:
            pass

    async def generate(
        current: AIRequest,
        check: Callable,
        focus: str,
        *,
        max_attempts: int = 3,
        initial_candidate: BaseModel | None = None,
        recheck_rejected: Callable[[str], bool] | None = None,
        review_sources: Callable[[], tuple[AISource, ...]] | None = None,
        covered_requirements: set[str] | None = None,
    ) -> BaseModel:
        """Reuse one reviewed draft or generate and validate its replacement."""
        return await reviewed_draft(
            provider,
            current,
            check,
            focus,
            usage,
            progress,
            storage,
            max_attempts=max_attempts,
            initial_candidate=initial_candidate,
            recheck_rejected=recheck_rejected,
            review_messages=evidence.generation_messages,
            review_sources=review_sources,
            required_coverage_ids=covered_requirements,
        )

    report_progress(
        progress,
        stage="prototype",
        step="inventory",
        message="Designing every screen and user journey",
    )

    def check_inventory(value: PrototypePlan) -> None:
        """Derive task links, then verify model-owned inventory and coverage."""
        bind_screen_coverage(value)
        bind_criterion_tasks(value, tasks)
        validate_plan(value, requirement_ids, tasks)
        if previous_plan is not None and affected is not None:
            validate_plan_scope(previous_plan, value, affected)

    plan = await generate(
        request,
        check_inventory,
        render_prompt("interactive_prototype/drafting_messages", "inventory_review"),
        initial_candidate=previous_plan if evidence.revalidate_prior else None,
        covered_requirements=requirement_ids,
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
        plan_json = plan.model_dump_json()
        journeys = [(journey.actor, journey.screen_ids) for journey in plan.journeys]
        checks = [item.model_dump(mode="json") for item in plan.browser_checks]
        verified_navigation = set()
        browser_evidence: tuple[AISource, ...] = ()
        entry_transitions = []
        if plan.journeys:
            journey = plan.journeys[0].screen_ids
            entry = next(s for s in plan.screens if s.screen_id == journey[0])
            if any(field.name.casefold() == "password" for field in entry.fields):
                # Check the real sign-in and the immediate onward action as a
                # sequence, with sign-in state carried into the next screen.
                entry_transitions = list(pairwise(journey[:3]))
        browser_image = (
            await prepare_prototype_browser() if entry_transitions or checks else None
        )

        async def check_application(value: PrototypeApplication) -> None:
            """Validate generated markup against the approved prototype plan."""
            nonlocal browser_evidence
            browser_evidence = ()
            transitions = validate_application(
                value, plan, defer_rendered_navigation=True
            )
            if transitions or entry_transitions or checks:
                key = hashlib.sha256(value.html.encode()).digest()
                if key not in verified_navigation:
                    if entry_transitions or checks:
                        await verify_rendered_navigation(
                            value.html,
                            transitions,
                            entry_transitions=entry_transitions,
                            journeys=journeys,
                            browser_image=browser_image,
                            **({"checks": checks} if checks else {}),
                        )
                    else:
                        await verify_rendered_navigation(value.html, transitions)
                    verified_navigation.add(key)
                report = json.dumps(
                    {
                        "html_sha256": key.hex(),
                        "result": "passed",
                        "check": "Offline Chromium exercised the listed navigation "
                        "and business checks on this preview.",
                        "sign_in_journey": entry_transitions,
                        "additional_transitions": transitions,
                        **(
                            {"business_checks": [item["title"] for item in checks]}
                            if checks
                            else {}
                        ),
                    }
                )
                browser_evidence = (
                    AISource(
                        uuid5(NAMESPACE_URL, report),
                        "navigation-check.json",
                        "prototype_browser_evidence",
                        "application/json",
                        report,
                    ),
                )
            if prior_application is not None and affected is not None:
                screens = [screen.screen_id for screen in plan.screens]
                protected = set(screens) - affected
                if validate_markup_scope(prior_application.html, value.html, protected):
                    await verify_shared_revision(
                        prior_application.html,
                        value.html,
                        screens,
                        protected,
                        sign_in=entry_transitions[0] if entry_transitions else None,
                        journeys=journeys,
                    )

        application = await generate(
            replace(
                request,
                system_instruction=load_agent_prompt(
                    AgentPromptName.PROTOTYPE_APPLICATION
                ),
                response_schema=PrototypeApplication,
                # Planning and independent review still use configured reasoning.
                # Reserve the HTML response budget for code rather than thinking.
                thinking_level="low",
                messages=evidence.generation_messages,
                sources=(
                    *sources,
                    AISource(
                        artifact_id=uuid5(NAMESPACE_URL, plan_json),
                        display_name="reviewed-screen-plan.json",
                        category="prototype_screen_plan",
                        media_type="application/json",
                        content=plan_json,
                    ),
                ),
            ),
            check_application,
            render_prompt(
                "interactive_prototype/drafting_messages", "application_review"
            ),
            max_attempts=5,
            review_sources=lambda: browser_evidence,
            covered_requirements={
                item.requirement_id
                for item in plan.coverage
                if item.disposition == "screens"
            },
            # Before rendered links were checked in a browser, these valid
            # documents could be parked as structural failures.
            recheck_rejected=lambda detail: detail.startswith(
                "Put the real button or link for each listed action"
            ),
            # A whole-prototype change can span the shared shell, every screen
            # and app state. Anchored replacements duplicate that source in the
            # response and can exhaust the token budget before JSON closes.
            # Keep patching for scoped edits, and recheck unchanged candidates.
            initial_candidate=(
                prior_application
                if affected is not None or not evidence.review_messages
                else None
            ),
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
