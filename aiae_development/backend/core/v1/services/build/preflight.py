"""Recover isolated test setup on approved plans without changing the sign-off.

The proposed schedule is an execution-only copy. Original artifact identities,
business outcomes, dependencies and all executable tests remain mandatory.
"""

from dataclasses import replace
from hashlib import sha256

from core.v1.services.agents.runtime.contracts import AIProvider, AIResult
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.build.fixture_preflight import prepare_named_records
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.structured_generation import BuildProvider, reported_total
from core.v1.services.build.validation import (
    open_build_decisions,
    source_contract,
    task_is_runnable,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.preflight import UnmappedTests
from core.v1.services.planning.schemas import PlanningBundle, TestPrerequisites
from core.v1.services.planning.test_dependencies import (
    audit_test_dependencies,
    place_recovered_tests,
    validate_prerequisites,
    validate_test_placement,
)
from core.v1.services.requirements.case_baseline import (
    case_requirement_links,
    case_sections,
    control_instructions,
)
from core.v1.storage.artifact_storage import ArtifactStorage


def _supply_setup(
    plan: PlanningBundle, baseline: str, missing: set[str]
) -> dict[str, dict[str, str]]:
    """Limit existing plans to quoted clock fixtures implemented by the test runner."""
    instructions = control_instructions(case_sections(baseline))
    links = case_requirement_links(baseline)
    owners = {}
    for case in plan.test_dependencies:
        key = case.test_id
        if key not in missing:
            continue
        setup = instructions.get(key, ())
        if len(setup) != 1 or case.test_quote.strip() != setup[0].strip():
            return {}
        control = setup[0].lower().removeprefix("an authorized ")
        if control.startswith("calendar and timezone test fixture "):
            method = (
                "Fix the UTC instant with an isolated test clock. Emulate browser "
                "timezones and verify the approved local-date boundaries."
            )
        elif control.startswith("authentication clock test fixture "):
            method = (
                "Inject an isolated session clock in the test process and "
                "advance authentication time."
            )
        else:
            return {}
        owners[key] = {}
        for task in plan.plan.tasks:
            if links[key].intersection(task.requirement_ids) and task_is_runnable(task):
                owners[key][task.task_id] = (
                    f"\nTest control {key}: {method} Preserve production behavior. "
                    "Do not add production overrides or endpoints."
                )
                task.description += owners[key][task.task_id]
    return owners


async def prepare_build(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage,
    usage: list[AIResult],
    progress: ProgressReporter | None = None,
    *,
    task_execution: bool = False,
) -> ApprovedEvidence:
    """Audit only verified fixture gaps before scheduling any implementation work."""
    evidence = await prepare_named_records(evidence, provider, storage, usage, progress)
    sources = {s.category: s for s in evidence.execution_sources()}
    original = sources["implementation_plan"]
    plan = PlanningBundle.model_validate_json(original.content)
    # Both Build runners validate the complete source contract on entry.
    # Avoid loading the prototype and validating all cases twice on the happy path.
    if not any(c.status == "unmapped" for c in plan.test_dependencies):
        return evidence
    scope = set() if task_execution else None
    try:
        source_contract(evidence, open_build_decisions(evidence), active_task_ids=scope)
    except UnmappedTests as error:
        conflict = error
    else:
        return evidence
    missing = conflict.ids
    baseline = str(sources["test_case_baseline"].content)
    validate_prerequisites(
        TestPrerequisites(cases=plan.test_dependencies), plan.plan, baseline
    )
    validate_test_placement(plan.plan, plan.test_dependencies, allow_unmapped=True)
    proposed = plan.model_copy(deep=True)
    owners = _supply_setup(proposed, baseline, missing)
    if missing != owners.keys() or not all(owners.values()):
        raise conflict
    report_progress(
        progress,
        stage="build",
        step="test_setup",
        message="Checking isolated test setup for " + ", ".join(sorted(missing)),
    )
    audit = await audit_test_dependencies(
        provider,
        initial_request(evidence),
        proposed.plan,
        usage,
        storage,
        case_ids=missing,
    )
    sections = case_sections(baseline)
    validate_prerequisites(
        audit,
        plan.plan,
        "\n".join(sections[key] for key in sorted(missing)),
        require_outcome_quote=True,
    )
    corrections = {c.test_id: c for c in audit.cases}
    if corrections.keys() != missing or any(
        c.status != "mapped" or owners[key].keys().isdisjoint(c.required_task_ids)
        for key, c in corrections.items()
    ):
        raise conflict

    plan.test_dependencies = [
        corrections.get(c.test_id, c) for c in plan.test_dependencies
    ]
    for task in plan.plan.tasks:
        for key, case in corrections.items():
            if task.task_id in case.required_task_ids:
                task.description += owners[key].get(task.task_id, "")
    place_recovered_tests(plan.plan, audit.cases)
    prepared = replace(
        evidence, execution_plan=replace(original, content=plan.model_dump_json())
    )
    source_contract(prepared, open_build_decisions(prepared), active_task_ids=scope)
    report_progress(
        progress,
        stage="build",
        step="test_setup",
        status="completed",
        message="Verified test assignments for " + ", ".join(sorted(missing)),
    )
    return prepared


def include_preflight_usage(
    result: AIResult[BuildBundle], preflight: BuildProvider
) -> AIResult[BuildBundle]:
    """Include actual setup and verification calls once, preserving unknown counts."""
    if not preflight.calls:
        return result
    bundle = result.output
    elapsed = sum(call.latency_ms for call in preflight.calls)
    timings = dict(bundle.stage_timings_ms)
    timings["test_setup"] = timings.get("test_setup", 0) + elapsed
    updated = bundle.model_copy(
        update={
            "model_requests": [*preflight.calls, *bundle.model_requests],
            "model_calls": bundle.model_calls + len(preflight.calls),
            "stage_timings_ms": timings,
            "latency_ms": bundle.latency_ms + elapsed,
            "invocation_latency_ms": (
                bundle.invocation_latency_ms + elapsed
                if bundle.invocation_latency_ms is not None
                else None
            ),
        }
    )
    counts = {}
    for field in (
        "input_token_count",
        "output_token_count",
        "cached_input_token_count",
    ):
        counts[field] = reported_total(
            getattr(item, field) for item in (result, *preflight.usage)
        )
    return replace(
        result,
        output=updated,
        latency_ms=result.latency_ms + elapsed,
        response_hash=sha256(updated.model_dump_json().encode()).hexdigest(),
        **counts,
    )
