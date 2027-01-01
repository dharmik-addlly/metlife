"""Generate an evidence-derived inventory and one coherent HTML application.

The model owns layout, screen content and shared in-memory behavior. Both inventory
and application use the existing bounded review/cache pipeline before persistence.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable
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
    reported_total,
    request_digest,
    single_revision_target,
    source_identity,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.data_design.complexity import simple_application_design
from core.v1.services.data_design.evidence import compact_flow_sources
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle, TaskPlan
from core.v1.services.planning.validation import requirement_sections
from core.v1.services.prototype.application_revision import (
    assignment_hint,
    generate_plan_revision,
)
from core.v1.services.prototype.browser_review import (
    precheck_failed_journeys,
    prepare_prototype_browser,
    verify_rendered_navigation,
    verify_shared_revision,
)
from core.v1.services.prototype.check_repair import (
    BrowserCheckGap,
    apply_check_revision,
    check_findings,
    check_revision_request,
    plan_check_targets,
)
from core.v1.services.prototype.controls import (
    application_instruction,
    refresh_preview_controls,
)
from core.v1.services.prototype.draft_cache import (
    _first_implementation_pass,
    _first_prototype_request,
    _simple_screen_plan,
    reviewed_draft,
)
from core.v1.services.prototype.revision_scope import (
    affected_screens,
    appearance_screen,
    keep_screen_plan,
    retain_protected_markup,
    validate_appearance,
    validate_markup_scope,
    validate_plan_scope,
)
from core.v1.services.prototype.role_actions import (
    RoleAction,
    check_role_actions,
    role_actions,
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
    bind_shared_navigation,
    complete_scoped_actions,
    criterion_catalog,
    invalid,
    validate_navigation,
    validate_plan,
)
from core.v1.services.requirements.baseline_contract import (
    case_on_hold,
    case_sections,
    saved_cases,
)
from core.v1.services.requirements.case_baseline import has_browser_reload
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES


def _planned_entry(plan: PrototypePlan) -> list[tuple[str, str]]:
    """Exercise sign-in and its immediate onward action with shared login state."""
    if plan.journeys:
        journey = plan.journeys[0].screen_ids
        entry = next(s for s in plan.screens if s.screen_id == journey[0])
        if any(
            field.name.casefold()
            in {"password", "password_plaintext", "submitted_password"}
            for field in entry.fields
        ):
            return list(pairwise(journey[:3]))
    return []


def _check_fresh_entry(plan: PrototypePlan) -> None:
    """Check the starting controls before generating an app for isolated tests."""
    ambiguous = []
    for index, check in enumerate(plan.browser_checks):
        for position, step in enumerate(check.steps):
            if step.action == "click" and re.search(
                r"\[data-action\s*=[^\]]+\]\s*:(?:first|last|nth)-child\b"
                r"|(?:^|\s)\[data-(?:[\w-]+-)?row\]\s+(?:>\s*)?"
                r"\[data-action\s*=[^\]]+\]$",
                step.selector,
                re.I,
            ):
                ambiguous.append(f"browser_checks[{index}].steps[{position}]")
    if ambiguous:
        invalid(
            "Select a unique record by stable ID before its data-action in "
            + ", ".join(ambiguous)
            + ". A button's position or a generic row cannot identify a record. "
            "Keep all actors, actions and expected effects unchanged."
        )
    if not (entry := _planned_entry(plan)):
        return
    screen = entry[0][0]
    public = re.compile(
        rf"""\[data-screen-id\s*=\s*['"]?{re.escape(screen)}['"]?\s*\]|\[data-demo-account\b"""
    )
    missing = [
        f"browser_checks[{index}] ({check.title})"
        for index, check in enumerate(plan.browser_checks)
        if check.steps
        and check.steps[0].action == "click"
        and not public.search(check.steps[0].selector)
    ]
    if missing:
        invalid(
            f"Each check starts signed out on {screen}. Patch the setup of "
            + ", ".join(missing)
            + ". Fill the intended actor's credentials or choose [data-demo-account], "
            "submit sign-in and navigate to the record before private actions. "
            "Remove any initial sign-out that assumes a previous session. "
            f'Scope public first clicks to [data-screen-id="{screen}"]. '
            "Keep every business action, role and outcome. "
            "Never expose private controls before sign-in."
        )


def _inventory_request(
    evidence: ApprovedEvidence,
    source_documents: tuple[AISource, ...],
    *,
    actions: tuple[RoleAction, ...] = (),
) -> tuple[AIRequest, set[str], TaskPlan | None, bool]:
    """Build the same inventory inputs for the first writer and independent review."""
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
                                ],
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ),
                        ),
                    ),
                )
                if tasks
                else ()
            ),
            *(
                (
                    AIMessage(
                        "user",
                        render_prompt(
                            "interactive_prototype/drafting_messages",
                            "bind_role_actions",
                            actions="\n".join(
                                f"{a.step} · {a.role} · {a.name} · {a.evidence}"
                                for a in actions
                            ),
                        ),
                    ),
                )
                if actions
                else ()
            ),
            *evidence.generation_messages,
        ),
        sources=sources,
        response_schema=PrototypePlan,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
        thinking_level="low"
        if gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL in {"low", "adaptive"}
        else gemini_config.GEMINI_THINKING_LEVEL,
    )
    simple = not (
        evidence.prior or tasks or evidence.review_messages
    ) and simple_application_design(request, requirement_ids)
    from core.v1.services.data_design.flow_scope import pack_scenario_routes

    sources = tuple(
        pack_scenario_routes(source)
        for source in compact_flow_sources(sources, include_flow=True, include_er=True)
    )
    writer = bind_evidence_selection(
        replace(request, sources=sources),
        request.sources,
        targets=requirement_ids,
        reason="stage_projection",
        decisions=evidence.decision_messages,
        version=evidence.system_version_id,
    )
    return writer, requirement_ids, tasks, simple


def _inventory_key(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    documents: tuple[AISource, ...],
) -> str:
    """Bind the compact writer prompt to the complete versioned inputs."""
    digest = request_digest(
        request,
        provider,
        version=str(evidence.system_version_id),
        classification=str(evidence.classification),
        objects=[
            (str(item.artifact_id), str(item.object_id), item.checksum_sha256)
            for item in (evidence, *evidence.additional)
        ],
        originals=[source_identity(source) for source in documents],
    )
    return f"prototype-cache/{digest}.initial-inventory.json"


async def prepare_screen_inventory(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
    source_documents: tuple[AISource, ...],
) -> None:
    """Draft only the first inventory while its source test cases await approval."""
    if (
        evidence.prior
        or evidence.review_messages
        or not any(
            row.source.category == "test_case_baseline" for row in evidence.additional
        )
    ):
        return
    actions = role_actions(tuple(item.source for item in evidence.additional))
    request, _, _, _ = _inventory_request(evidence, source_documents, actions=actions)
    if source_documents:
        request = _first_implementation_pass(request, source_documents)
    request = _first_prototype_request(request)
    key = _inventory_key(provider, request, evidence, source_documents)
    if await read_draft(storage, key, request) is None:
        result = await provider.generate(request)
        await save_draft(storage, key, PrototypePlan.model_validate(result.output))


async def _run_navigation_and_shared(
    *,
    needs_nav: bool,
    needs_shared: bool,
    html: str,
    prior_html: str | None,
    transitions: list,
    entry_transitions: list,
    checks: list,
    shared: list,
    journeys: list,
    screens: list,
    plan_screens: list,
    protected: set,
    browser_cache: dict,
    start_browser: Callable[[], Awaitable[str]],
    progress: ProgressReporter | None,
) -> tuple[AISource, ...] | None:
    """Run independent navigation and shared-revision browser checks concurrently."""
    browser_image = (
        await start_browser()
        if (needs_shared or (needs_nav and (entry_transitions or checks or shared)))
        else None
    )

    async def _run_nav() -> tuple[AISource, ...] | None:
        """Execute offline Chromium navigation and business checks."""
        status_screens = [s.screen_id for s in plan_screens if s.system_status]
        options = {"status_screens": status_screens} if status_screens else {}
        report_progress(
            progress,
            stage="prototype",
            step="browser_checks",
            message=f"Checking navigation and {len(checks)} browser tests",
        )
        if entry_transitions or checks or shared:
            return await verify_rendered_navigation(
                html,
                transitions,
                **options,
                entry_transitions=entry_transitions,
                journeys=journeys,
                browser_image=browser_image,
                **({"checks": checks} if checks else {}),
                **({"shared_transitions": shared} if shared else {}),
                **(
                    {"screen_roles": {s.screen_id: s.roles for s in plan_screens}}
                    if entry_transitions and transitions
                    else {}
                ),
                **browser_cache,
            )
        return await verify_rendered_navigation(
            html, transitions, **options, **browser_cache
        )

    async def _run_shared() -> None:
        """Verify protected screens match the prior approved prototype."""
        assert prior_html is not None
        await verify_shared_revision(
            prior_html,
            html,
            screens,
            protected,
            sign_in=entry_transitions[0] if entry_transitions else None,
            checks=checks,
            journeys=journeys,
            browser_image=browser_image,
            **browser_cache,
        )

    if needs_nav and needs_shared:
        async with asyncio.TaskGroup() as group:
            nav_task = group.create_task(_run_nav())
            group.create_task(_run_shared())
        return nav_task.result() or ()
    if needs_nav:
        return (await _run_nav()) or ()
    if needs_shared:
        await _run_shared()
    return None


async def draft_prototype(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    source_documents: tuple[AISource, ...] = (),
    on_inventory: Callable[[PrototypePlan], None] | None = None,
) -> AIResult:
    """Return a reviewed prototype bound to the exact approved input identities."""
    actions = (
        role_actions(tuple(item.source for item in evidence.additional))
        if evidence.prior is None
        else ()
    )
    request, requirement_ids, tasks, simple = _inventory_request(
        evidence, source_documents, actions=actions
    )
    sources = request.sources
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
    recheck_plan_first = False
    appearance_target = None
    affected = None
    edit_prior = bool(evidence.review_messages)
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
                        content=prior_bundle.plan.model_dump_json(
                            exclude_defaults=True
                        ),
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
            # A changed upstream input requires a new review. Keep the old
            # deliverable as the patch base, never as proof of current coverage.
            prior_application = prior_bundle.application
            previous_plan = prior_bundle.plan
            # Earlier prototypes predate action references. Preserve bindings on
            # subsequent revisions without retrofitting an unrelated screen edit.
            bound = {
                step
                for screen in previous_plan.screens
                for interaction in screen.interactions
                for step in interaction.flow_step_ids
            }
            if bound:
                actions = tuple(
                    action
                    for action in role_actions(
                        tuple(item.source for item in evidence.additional)
                    )
                    if action.step in bound
                )
            selected = single_revision_target(
                evidence.review_messages, mode="appearance_only"
            )
            if (
                selected
                and prior_inputs == current_inputs
                and not evidence.revalidate_prior
                and prior_application is not None
                and selected in {s.screen_id for s in previous_plan.screens}
                and not previous_plan.open_decisions
                and not any(s.open_decisions for s in previous_plan.screens)
                and appearance_screen(prior_application.html, selected)
            ):
                appearance_target = selected
            recheck_plan_first = (
                prior_inputs == current_inputs
                and not evidence.revalidate_prior
                and not previous_plan.open_decisions
                and not any(s.open_decisions for s in previous_plan.screens)
                and (
                    appearance_target is not None
                    or keep_screen_plan(evidence.review_messages)
                )
            )
            if (
                prior_inputs == current_inputs
                or qa_only_change
                or evidence.revalidate_prior
            ):
                affected = (
                    {appearance_target}
                    if appearance_target
                    else affected_screens(evidence.review_messages, previous_plan)
                )
            else:
                edit_prior = True
        except ValidationError:
            pass

    # The derived plan, model and prompt may change during recovery. Keep
    # the same project, input versions, original evidence and user decisions.
    scope = hashlib.sha256(
        json.dumps(
            [
                str(evidence.system_version_id),
                evidence.fingerprint,
                [(str(a), str(o), k, h) for a, o, k, h in identities],
                str(evidence.prior.object_id) if evidence.prior else None,
                [(m.role, m.text) for m in evidence.generation_messages],
                *(
                    [
                        [
                            (m.revision_target, m.revision_mode)
                            for m in evidence.review_messages
                        ]
                    ]
                    if any(m.revision_target for m in evidence.review_messages)
                    else []
                ),
                [
                    (
                        str(s.artifact_id),
                        s.category,
                        hashlib.sha256(
                            s.content.encode()
                            if isinstance(s.content, str)
                            else s.content
                        ).hexdigest(),
                    )
                    for s in request.sources
                ],
            ]
        ).encode()
    ).hexdigest()

    recheck_notes: tuple[AIMessage, ...] = ()

    cases = next(
        (i for i in evidence.additional if i.source.category == "test_case_baseline"),
        None,
    )

    baseline = str(cases.source.content) if cases else ""
    approved_cases = set(case_sections(baseline))
    parsed_cases = saved_cases(baseline)
    reload_cases = {
        key
        for key, case in parsed_cases.items()
        if not case_on_hold(case)
        and any(
            re.search(
                r"^(?:reload|refresh) (?:the |this |current )?(?:browser|page|tab)\b",
                step,
                re.I,
            )
            for step in case.steps
        )
    }

    reload_evidence = {
        key
        for key, body in case_sections(baseline).items()
        if re.search(r"\b(?:reload(?:ing|s|ed)?|refresh(?:ing|es|ed)?)\b", body, re.I)
    }
    # An approved implementation rule can require a reload even when its
    # linked test describes only another part of the same journey.
    reload_requirements = {
        key
        for key, section in requirement_sections(evidence.source.content).items()
        if any(
            has_browser_reload(line)
            for line in section.splitlines()
            if line.startswith("- **") and "(specified):**" in line
        )
    }

    async def prepared_inventory(writer: AIRequest) -> AIResult | None:
        """Join the matching private writer and recheck its exact input identity."""
        from core.v1.services.agents.runtime.review_work import join_review_draft

        assert storage is not None and cases is not None
        key = _inventory_key(provider, writer, evidence, source_documents)
        saved = await read_draft(storage, key, writer)
        if saved is None and await join_review_draft(
            "prototype", str(cases.artifact_id)
        ):
            saved = await read_draft(storage, key, writer)
        if saved is not None:
            from core.v1.services.telemetry.observations import record_preparation_reuse

            record_preparation_reuse("interactive_prototype")
        return saved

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
        simple_preview: bool = False,
        precheck: Callable | None = None,
        route_check_gap: Callable | None = None,
        affected_screens: set[str] | None = None,
    ) -> BaseModel:
        """Reuse one reviewed draft or generate and validate its replacement."""
        plan_only = current.response_schema is PrototypePlan and recheck_plan_first
        if plan_only:
            # The plan under review already contains the previous inventory.
            # Leave HTML-only feedback with the HTML writer and reviewer. The
            # independent plan review still checks every approved source and
            # decision, and its normal cache requires the exact same candidate.
            current = replace(current, sources=sources)
        return await reviewed_draft(
            provider,
            current,
            check,
            focus,
            usage,
            progress,
            storage,
            max_attempts=max_attempts,
            # A markup or browser repair can consume the last drafting turn
            # just before the first business review. Keep one bounded patch
            # for that first rejection, using the reviewed candidate.
            reserve_review_repair=current.response_schema is PrototypeApplication,
            initial_candidate=initial_candidate,
            recheck_rejected=recheck_rejected,
            review_messages=(
                evidence.decision_messages
                if plan_only
                else (*evidence.generation_messages, *recheck_notes)
            ),
            edit_prior=edit_prior and not plan_only,
            review_sources=review_sources,
            required_coverage_ids=covered_requirements,
            prototype_scope=scope,
            original_documents=source_documents,
            screen_designs=tuple(item.source for item in evidence.additional),
            light_first_review=simple_preview,
            prepared_inventory=prepared_inventory
            if current.response_schema is PrototypePlan
            and cases is not None
            and storage is not None
            and evidence.prior is None
            and not evidence.review_messages
            else None,
            precheck=precheck,
            repair_review_evidence=route_check_gap,
            affected_screens=affected_screens,
        )

    report_progress(
        progress,
        stage="prototype",
        step="inventory",
        message="Designing every screen and user journey",
    )

    browser: asyncio.Task[str] | None = None

    def check_inventory(value: PrototypePlan) -> None:
        """Derive task links, then verify model-owned inventory and coverage."""
        bind_screen_coverage(value)
        bind_criterion_tasks(value, tasks)
        if evidence.prior is None and not evidence.review_messages:
            bind_shared_navigation(value)
        validate_plan(
            value,
            requirement_ids,
            tasks,
            reload_cases=reload_cases if cases and previous_plan is None else None,
        )
        screen_rules = {s.screen_id: set(s.requirement_ids) for s in value.screens}
        for check in value.browser_checks:
            checked_rules = set().union(
                *(screen_rules[key] for key in check.screen_ids)
            )
            if parsed_cases and previous_plan is None:
                if not check.screen_ids:
                    invalid(
                        f"{check.title} must name the screens its controls exercise."
                    )
                if not check.test_ids and not check.design_reason:
                    invalid(f"{check.title} needs a case ID or design-only reason.")
                for key in check.test_ids:
                    if key in parsed_cases and not checked_rules.intersection(
                        parsed_cases[key].requirement_ids
                    ):
                        invalid(
                            f"{key} (requirements: "
                            f"{', '.join(sorted(parsed_cases[key].requirement_ids))}) "
                            f"and {check.title} screens "
                            f"{list(check.screen_ids)} (requirements: "
                            f"{', '.join(sorted(checked_rules))}) must share a "
                            "requirement."
                        )
            unknown = set(check.test_ids) - approved_cases
            if unknown:
                invalid(
                    f"{check.title} references unknown test cases: "
                    + ", ".join(sorted(unknown))
                    + "."
                )
            if any(step.action == "reload" for step in check.steps) and not any(
                key in reload_evidence
                or (
                    key in parsed_cases
                    and checked_rules.intersection(
                        parsed_cases[key].requirement_ids, reload_requirements
                    )
                )
                for key in check.test_ids
            ):
                invalid(
                    f"{check.title} needs an approved browser reload or refresh "
                    "in a linked test or its owning screen requirement."
                )
        check_role_actions(value, actions)
        if previous_plan is None:
            _check_fresh_entry(value)
        if previous_plan is not None and affected is not None:
            validate_plan_scope(previous_plan, value, affected)
        # Image preparation is independent of the candidate. Share it across
        # inventory revisions, but only start it after local validation passes.
        if value.browser_checks or _planned_entry(value):
            start_browser()

    def start_browser() -> asyncio.Task[str]:
        """Share one browser image across prechecks, navigation and repairs."""
        nonlocal browser
        browser = browser or asyncio.create_task(prepare_prototype_browser())
        return browser

    async def draft_application(
        plan: PrototypePlan,
    ) -> tuple[PrototypePlan, PrototypeApplication]:
        """Draft HTML while the browser starts and join it at the first probe."""
        nonlocal scope, recheck_notes
        planned_entry = _planned_entry(plan)
        # Prompt copy only. A missing default reconstructs the same typed plan.
        plan_json = plan.model_dump_json(exclude_defaults=True)
        journeys = [(journey.actor, journey.screen_ids) for journey in plan.journeys]
        checks = [item.model_dump(mode="json") for item in plan.browser_checks]
        verified_navigation: dict[bytes, tuple[AISource, ...]] = {}
        browser_cache = (
            {"storage": storage, "cache_scope": str(evidence.artifact_id)}
            if storage is not None
            else {}
        )
        shared = [
            (screen.screen_id, action.target_screen_id)
            for screen in plan.screens
            for action in screen.interactions
            if action.shared_navigation and action.target_screen_id
        ]
        browser_evidence: tuple[AISource, ...] = ()
        warned_assignment = False

        async def precheck(value: PrototypeApplication, finding: str) -> None:
            """Replay failed journeys before running the full browser checks."""
            if checks:
                await precheck_failed_journeys(
                    value.html, checks, finding, await start_browser()
                )

        async def check_application(value: PrototypeApplication) -> None:
            """Validate generated markup against the approved prototype plan."""
            nonlocal browser_evidence, warned_assignment
            browser_evidence = ()
            screens: list[str] = []
            protected: set[str] = set()
            if appearance_target and prior_application is not None:
                validate_appearance(
                    prior_application.html, value.html, appearance_target
                )
            if prior_application is not None and affected is not None:
                screens = [screen.screen_id for screen in plan.screens]
                protected = set(screens) - affected
                value.html = retain_protected_markup(
                    prior_application.html, value.html, protected
                )
            if previous_plan is None and not evidence.review_messages:
                value.html = complete_scoped_actions(
                    plan, refresh_preview_controls(value.html)
                )
            transitions, demo_login = validate_navigation(
                value, plan, defer_rendered_navigation=True
            )
            if not warned_assignment and (hint := assignment_hint(plan, value.html)):
                warned_assignment = True
                invalid(hint)
            entry_transitions = (
                list(pairwise(journeys[0][1][:3])) if demo_login else planned_entry
            )
            needs_shared = bool(
                prior_application is not None
                and affected is not None
                and validate_markup_scope(prior_application.html, value.html, protected)
            )
            has_nav = bool(
                transitions
                or entry_transitions
                or checks
                or appearance_target
                or any(s.system_status for s in plan.screens)
            )
            key = hashlib.sha256(value.html.encode()).digest()
            needs_nav = has_nav and key not in verified_navigation
            nav_images = await _run_navigation_and_shared(
                needs_nav=needs_nav,
                needs_shared=needs_shared,
                html=value.html,
                prior_html=prior_application.html if prior_application else None,
                transitions=transitions,
                entry_transitions=entry_transitions,
                checks=checks,
                shared=shared,
                journeys=journeys,
                screens=screens,
                plan_screens=plan.screens,
                protected=protected,
                browser_cache=browser_cache,
                start_browser=start_browser,
                progress=progress,
            )
            if needs_nav:
                verified_navigation[key] = nav_images or ()
            if has_nav:
                report = json.dumps(
                    {
                        "html_sha256": key.hex(),
                        "result": "passed",
                        "check": "Offline Chromium exercised the listed navigation "
                        "and business checks on this preview.",
                        "sign_in_journey": entry_transitions,
                        "primary_tour_outcome_checked": bool(
                            journeys and checks and "prototypeTour" in value.html
                        ),
                        "additional_transitions": transitions,
                        **(
                            {
                                "business_checks": [item["title"] for item in checks],
                                "case_links": [
                                    {
                                        k: item[k]
                                        for k in ("title", "test_ids", "screen_ids")
                                        if k in item
                                    }
                                    for item in checks
                                    if item.get("test_ids") or item.get("screen_ids")
                                ],
                            }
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
                        cacheable=False,
                    ),
                    *verified_navigation[key],
                )

        async def route_gap(
            value: PrototypeApplication, failure: QualityReviewError
        ) -> bool:
            """A plan assertion cannot be added by the HTML-only editor."""
            targets = plan_check_targets(plan, check_findings(failure.review))
            if not targets:
                return False
            if recheck_notes:
                # Never loop on a second plan correction in the same draft.
                raise failure
            raise BrowserCheckGap(value, failure.review, targets)

        async def build_application(base: PrototypeApplication | None) -> BaseModel:
            """Bind each HTML review and browser run to the current checks."""
            review = render_prompt(
                "interactive_prototype/drafting_messages", "application_review"
            )
            if any(screen.system_status for screen in plan.screens):
                review += "\n\n" + render_prompt(
                    "interactive_prototype/drafting_messages", "system_status_review"
                )
            return await generate(
                replace(
                    request,
                    system_instruction=application_instruction(
                        plan, base.html if base else ""
                    ),
                    response_schema=PrototypeApplication,
                    thinking_level="low"
                    if gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL == "low"
                    or (
                        gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL == "adaptive"
                        and not evidence.review_messages
                        and len(plan.screens) <= 5
                    )
                    else request.thinking_level,
                    owner_patch_target=appearance_target,
                    messages=evidence.generation_messages,
                    sources=(
                        AISource(
                            artifact_id=uuid5(NAMESPACE_URL, plan_json),
                            display_name="reviewed-screen-plan.json",
                            category="prototype_screen_plan",
                            media_type="application/json",
                            content=plan_json,
                        ),
                        *sources,
                    ),
                ),
                check_application,
                review,
                max_attempts=2 if recheck_notes else 5,
                precheck=precheck,
                simple_preview=simple and bool(checks) and _simple_screen_plan(plan),
                review_sources=lambda: browser_evidence,
                covered_requirements={
                    item.requirement_id
                    for item in plan.coverage
                    if item.disposition == "screens"
                },
                # Before rendered links were checked in a browser, these valid
                # documents could be parked as structural failures.
                recheck_rejected=lambda detail: detail.startswith(
                    (
                        "Put the real button or link for each listed action",
                        "The syntax repair was invalid.",
                        "Preserve the exact HTML containers for unrelated screens:",
                    )
                ),
                initial_candidate=base,
                route_check_gap=route_gap
                if previous_plan is None and not edit_prior
                else None,
            )

        try:
            application = await build_application(prior_application)
        except BrowserCheckGap as gap:
            report_progress(
                progress,
                stage="prototype",
                step="refining",
                message="Checking that each change affects the intended record",
            )
            edit = check_revision_request(
                request, plan, gap.application, check_findings(gap.review), gap.targets
            )
            # Isolate all follow-up checkpoints from the original plan and HTML.
            # Reuse only an exact patch, and repeat the preservation checks on read.
            scope = request_digest(edit, provider, original_scope=scope)
            key = f"prototype-cache/{scope}.checks.json"
            saved = await read_draft(storage, key, edit) if storage else None
            result = saved or await generate_plan_revision(provider, edit, plan)
            usage.append(result)
            revised = apply_check_revision(plan, result.output, gap.targets)
            check_inventory(revised)
            plan = revised
            plan_json = plan.model_dump_json(exclude_defaults=True)
            checks = [item.model_dump(mode="json") for item in plan.browser_checks]
            verified_navigation.clear()
            # An unsupported new assertion must never drive an HTML change.
            await check_application(gap.application)
            if storage is not None and saved is None:
                await save_draft(storage, key, result.output)
            affected_screens = {
                sid
                for check in revised.browser_checks
                if check.title in gap.targets
                for sid in check.screen_ids
            }
            verified = await generate(
                request,
                check_inventory,
                render_prompt(
                    "interactive_prototype/drafting_messages", "inventory_review"
                ),
                initial_candidate=revised,
                max_attempts=1,
                covered_requirements=requirement_ids,
                affected_screens=affected_screens,
            )
            if verified != revised:
                raise gap
            # Retain mixed application findings and all original decisions.
            recheck_notes = (
                AIMessage(
                    "user",
                    render_prompt(
                        "shared/quality_review_messages",
                        "previous_findings",
                        findings=gap.detail,
                    ),
                ),
            )
            application = await build_application(gap.application)
        assert isinstance(application, PrototypeApplication)
        return plan, application

    try:
        plan = await generate(
            request,
            check_inventory,
            render_prompt(
                "interactive_prototype/drafting_messages", "inventory_review"
            ),
            initial_candidate=previous_plan,
            covered_requirements=requirement_ids,
            affected_screens=affected,
        )
        assert isinstance(plan, PrototypePlan)
        if on_inventory and plan.screens and plan.journeys:
            on_inventory(plan.model_copy(deep=True))
        report_progress(
            progress,
            stage="prototype",
            step="application",
            message=(
                f"Building one connected application with {len(plan.screens)} screens"
            ),
        )
        application = None
        if plan.screens:
            plan, application = await draft_application(plan)
    finally:
        if browser is not None:
            browser.cancel()
            await asyncio.gather(browser, return_exceptions=True)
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
        input_token_count=reported_total(item.input_token_count for item in usage),
        output_token_count=reported_total(item.output_token_count for item in usage),
        cached_input_token_count=reported_total(
            item.cached_input_token_count for item in usage
        ),
        latency_ms=sum(item.latency_ms for item in usage),
        response_hash=hashlib.sha256(bundle.model_dump_json().encode()).hexdigest(),
    )
