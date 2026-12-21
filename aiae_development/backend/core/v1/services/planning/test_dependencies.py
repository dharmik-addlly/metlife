"""Audit acceptance prerequisites independently of the planner's test assignments.

Check original case evidence against task outcomes, then reject tests assigned
before their required capabilities exist in the task's dependency scope.
"""

import json
import re
from dataclasses import replace
from graphlib import CycleError, TopologicalSorter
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
from core.v1.services.planning.schemas import (
    TaskPlan,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.case_baseline import case_sections as case_sections
from core.v1.storage.artifact_storage import ArtifactStorage

TEST_PLACEMENT_FEEDBACK = (
    "Move each integration case to the task that completes its required capabilities "
    "or repair the dependency graph. Preserve its business assertions."
)
UNMAPPED_TEST_NOTE = " · Approved acceptance test has no supported task mapping. "
_EXPECTED_RESULT = re.compile(r"(?ms)^- \*\*Expected result:\*\*\s*(.*?)(?=^- \*\*|\Z)")


def _missing_task_test_note(task_id: str) -> str:
    return (
        f"{task_id} · No approved acceptance test verifies this task "
        "when it completes. Add coverage to the test case baseline and "
        "regenerate the implementation plan before Build."
    )


def validate_prerequisites(
    value: TestPrerequisites,
    plan: TaskPlan,
    text: str,
    *,
    require_outcome_quote: bool = False,
) -> None:
    """Reject missing cases, invented task IDs and cross-case or fabricated quotes."""
    sections = case_sections(text)
    keys = [c.test_id for c in value.cases]
    tasks = {t.task_id for t in plan.tasks}
    if len(keys) != len(set(keys)) or set(keys) != set(sections):
        invalid("Audit every original TC exactly once: " + ", ".join(sorted(sections)))
    for case in value.cases:
        if bool(case.required_task_ids) != (case.status == "mapped"):
            invalid(
                case.test_id
                + ": map to at least one task or mark unmapped with no IDs."
            )
        if not case.reason.strip():
            invalid(case.test_id + ": explain the mapped capabilities or coverage gap.")
        if (
            len(case.required_task_ids) != len(set(case.required_task_ids))
            or not set(case.required_task_ids) <= tasks
        ):
            invalid(case.test_id + ": prerequisite tasks must be unique supplied IDs.")
        section = sections[case.test_id]
        quote = " ".join(case.test_quote.split())
        if not quote or quote not in " ".join(section.split()):
            invalid(
                case.test_id
                + ": quote the prerequisite from this case's original text."
            )
        if (
            require_outcome_quote
            and case.status == "mapped"
            and (expected := _EXPECTED_RESULT.search(section))
            and expected[1].strip()
            and quote not in " ".join(expected[1].split())
        ):
            invalid(
                f"{case.test_id}: cite an exact clause from the Expected result. "
                "Explain which task implements each asserted effect and which tasks "
                "supply the prerequisites."
            )


def _task_scopes(plan: TaskPlan) -> dict[str, set[str]]:
    """List tasks in dependency order and include their transitive prerequisites."""
    dependencies = {task.task_id: task.depends_on for task in plan.tasks}
    for task_ids in dependencies.values():
        if missing := set(task_ids) - dependencies.keys():
            invalid("Unknown prerequisite task: " + min(missing))
    try:
        order = tuple(TopologicalSorter(dependencies).static_order())
    except CycleError:
        invalid("Implementation task dependencies must not contain cycles.")
    scopes = {}
    for task_id in order:
        scopes[task_id] = {task_id}.union(
            *(scopes[parent] for parent in dependencies[task_id])
        )
    return scopes


def connect_test_prerequisites(
    plan: TaskPlan, cases: list[TestPrerequisite], held_ids: set[str]
) -> bool:
    """Order independent branches only when an executable case needs both."""
    changed = False
    tasks = {task.task_id: task for task in plan.tasks}
    scopes = _task_scopes(plan)
    for case in cases:
        if case.status != "mapped" or case.test_id in held_ids:
            continue
        required = set(case.required_task_ids)
        if not required or any(required <= scopes[key] for key in required):
            continue
        relevant = set().union(*(scopes[key] for key in required))
        if any(tasks[key].readiness == "blocked" for key in relevant):
            continue
        # The last capability owner in the existing topological order can
        # acquire prerequisites without introducing a cycle or a new task.
        destination = next(key for key in reversed(scopes) if key in required)
        missing = required - scopes[destination]
        redundant = set().union(*(scopes[key] - {key} for key in missing))
        tasks[destination].depends_on.extend(
            key for key in scopes if key in missing - redundant
        )
        scopes = _task_scopes(plan)
        changed = True
    return changed


def repair_test_placement(
    plan: TaskPlan,
    cases: list[TestPrerequisite],
    *,
    optional_holds: dict[str, str] | None = None,
) -> bool:
    """Move early or unassigned tests without changing task scope or dependencies."""
    scopes = _task_scopes(plan)
    prerequisites = {
        case.test_id: set(case.required_task_ids)
        for case in cases
        if case.status == "mapped"
    }
    unmapped = {case.test_id for case in cases if case.status == "unmapped"}
    assignments = {
        task.task_id: [
            test_id
            for test_id in task.test_ids
            if test_id not in unmapped
            and (
                test_id not in prerequisites
                or prerequisites[test_id] <= scopes[task.task_id]
            )
        ]
        for task in plan.tasks
    }
    assigned = {test_id for test_ids in assignments.values() for test_id in test_ids}
    for test_id in sorted(prerequisites.keys() - assigned):
        required = prerequisites[test_id]
        eligible = [task_id for task_id, scope in scopes.items() if required <= scope]
        destination = next(
            (task_id for task_id in eligible if task_id in required),
            eligible[0] if eligible else None,
        )
        if destination is None:
            return False
        assignments[destination].append(test_id)
    gaps = set()
    for task_id, task_tests in assignments.items():
        if task_tests:
            continue
        eligible = sorted(
            test_id
            for test_id, required in prerequisites.items()
            if task_id in required and required <= scopes[task_id]
        )
        if eligible:
            task_tests.append(eligible[0])
        else:
            gaps.add(task_id)
    changed = any(task.test_ids != assignments[task.task_id] for task in plan.tasks)
    plan.open_decisions = [
        note for note in plan.open_decisions if UNMAPPED_TEST_NOTE not in note
    ]
    for case in cases:
        if case.status != "unmapped":
            continue
        hold = (optional_holds or {}).get(case.test_id)
        if not hold:
            reason = (
                f"{case.reason} Reconcile the approved requirements and test "
                "baseline, then regenerate the plan before Build."
            )
        elif hold.startswith("Post-deployment:"):
            reason = hold
        else:
            reason = f"Optional check deferred. Blocked until: {hold}"
        plan.open_decisions.append(f"{case.test_id}{UNMAPPED_TEST_NOTE}{reason}")
    for task in plan.tasks:
        task.test_ids = assignments[task.task_id]
        gap = _missing_task_test_note(task.task_id)
        if task.task_id in gaps:
            task.readiness = "blocked"
            if gap not in task.blockers:
                task.blockers.append(gap)
            if gap not in task.open_decisions:
                task.open_decisions.append(gap)
        else:
            if gap in task.blockers:
                task.blockers.remove(gap)
                if not task.blockers:
                    task.readiness = "proposed"
            if gap in task.open_decisions:
                task.open_decisions.remove(gap)
            if task.readiness == "ready" and gaps & scopes[task.task_id]:
                task.readiness = "proposed"
    return changed


def require_testable_delivery_units(
    plan: TaskPlan, cases: list[TestPrerequisite], held_ids: set[str]
) -> None:
    """Return a repairable plan defect when an existing case can prove combined work."""
    gaps = {
        task.task_id
        for task in plan.tasks
        if task.blockers == [_missing_task_test_note(task.task_id)]
    }
    if not gaps:
        return
    blocked = {task.task_id for task in plan.tasks if task.blockers} - gaps
    scopes = _task_scopes(plan)
    case_gaps = {
        case.test_id: gaps.intersection(case.required_task_ids)
        for case in cases
        if case.status == "mapped" and case.test_id not in held_ids
    }
    findings = []
    for task in plan.tasks:
        if scopes[task.task_id] & blocked:
            continue
        for test_id in task.test_ids:
            if missing := case_gaps.get(test_id):
                findings.append(
                    f"{', '.join(sorted(missing))} can be verified by {test_id}, "
                    f"which runs after {task.task_id}."
                )
    if findings:
        invalid(
            "Approved executable tests already exist for work split across delivery "
            "tasks. Repair the task boundaries before asking for review. Combine "
            "the related scopes or move the minimum prerequisite capability into "
            "the earlier task so it can be tested on completion. Preserve every "
            "approved outcome, test assertion and genuine blocker. Keep IDs for "
            "unaffected tasks and update dependencies and coverage.\n"
            + "\n".join(findings)
        )


def validate_test_placement(
    plan: TaskPlan, cases: list[TestPrerequisite], *, allow_unmapped: bool = False
) -> None:
    """Require each assigned test's prerequisites in that task's transitive scope."""
    scopes = _task_scopes(plan)
    prerequisites = {
        c.test_id: set(c.required_task_ids) for c in cases if c.status == "mapped"
    }
    unmapped = {c.test_id for c in cases if c.status == "unmapped"}
    issues = []
    if unmapped and not allow_unmapped:
        invalid("Unmapped approved acceptance tests: " + ", ".join(sorted(unmapped)))
    unassigned = prerequisites.keys() - {
        key for task in plan.tasks for key in task.test_ids
    }
    stranded = {
        test_id
        for test_id, required in prerequisites.items()
        if not any(required <= scope for scope in scopes.values())
    }
    if stranded:
        issues.extend(
            f"{test_id} requires {', '.join(sorted(prerequisites[test_id]))}, "
            "but no task's dependency scope includes all prerequisites."
            for test_id in sorted(stranded)
        )
    elif unassigned:
        issues.append(
            "Original tests have no implementing task: " + ", ".join(sorted(unassigned))
        )
    for task in plan.tasks:
        available = scopes[task.task_id]
        for test_id in task.test_ids:
            if test_id in unmapped:
                issues.append(task.task_id + ": cannot assign unmapped test " + test_id)
            elif test_id not in prerequisites:
                issues.append(
                    task.task_id + ": missing prerequisite audit for " + test_id
                )
            elif missing := prerequisites[test_id] - available:
                issues.append(
                    task.task_id
                    + " assigns "
                    + test_id
                    + " before required tasks "
                    + ", ".join(sorted(missing))
                )
    if issues:
        invalid("\n".join(issues) + "\n" + TEST_PLACEMENT_FEEDBACK)


async def audit_test_dependencies(
    provider: AIProvider,
    request: AIRequest,
    plan: TaskPlan,
    usage: list[AIResult],
    storage: ArtifactStorage | None = None,
    *,
    review_with_plan: bool = False,
    refresh_feedback: str | None = None,
) -> TestPrerequisites:
    """Map prerequisites blind to test assignments, with review here or in planning."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    text = str(baseline.content)
    sections = case_sections(text)
    if len(plan.tasks) == 1 and not review_with_plan:
        return TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id=key,
                    test_quote=body.splitlines()[0],
                    required_task_ids=[plan.tasks[0].task_id],
                    reason="The only task implements the complete application scope.",
                )
                for key, body in sections.items()
            ]
        )
    outcomes = json.dumps(
        [
            t.model_dump(
                include={
                    "task_id",
                    "title",
                    "requirement_ids",
                    "description",
                    "acceptance_criteria",
                    "depends_on",
                    "ui_impact",
                    "ui_intent",
                }
            )
            for t in plan.tasks
        ]
    )
    audit_request = replace(
        request,
        system_instruction=load_agent_prompt(
            AgentPromptName.PLANNING_TEST_DEPENDENCIES
        ),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/test_dependencies_messages",
                    "identify_prerequisites_independently_of_test_assignments",
                ),
            ),
        ),
        sources=tuple(
            s
            for s in request.sources
            if s.category
            in {
                "requirement_baseline",
                "test_case_baseline",
                "planning_fixture_checks",
            }
        )
        + (
            AISource(
                uuid5(NAMESPACE_URL, outcomes),
                "task-outcomes.json",
                "implementation_task_outcomes",
                "application/json",
                outcomes,
            ),
        ),
        response_schema=TestPrerequisites,
        prompt_version=request.prompt_version + "-test-prerequisites-v3",
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    return await reviewed_draft(
        provider,
        audit_request,
        lambda v: validate_prerequisites(
            v, plan, text, require_outcome_quote=review_with_plan
        ),
        None
        if review_with_plan
        else (
            "Check every original case's prerequisite against its actual setup, "
            "actions and positive outcomes. Validate quoted evidence and task "
            "capability ownership. Do not infer prerequisites from titles alone."
        ),
        usage,
        None,
        storage,
        stage="planning",
        max_attempts=3,
        refresh_feedback=refresh_feedback,
    )
