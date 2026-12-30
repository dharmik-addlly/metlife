"""Audit acceptance prerequisites independently of the planner's test assignments.

Check original case evidence against task outcomes, then reject tests assigned
before their required capabilities exist in the task's dependency scope.
"""

import json
import re
from collections import Counter
from dataclasses import replace
from functools import partial
from graphlib import CycleError, TopologicalSorter
from itertools import batched
from math import ceil
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.planning.feedback import BOUNDARY_FEEDBACK
from core.v1.services.planning.schemas import (
    TaskPlan,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.schemas import PrototypeScreenSpec
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.baseline_contract import (
    executable_cases,
    scope_scenarios,
)
from core.v1.services.requirements.case_baseline import case_requirement_links
from core.v1.services.requirements.case_baseline import case_sections as case_sections
from core.v1.storage.artifact_storage import ArtifactStorage

AUDIT_BATCH_SIZE = 16
TEST_PLACEMENT_FEEDBACK = (
    "Move each integration case to the task that completes its required capabilities "
    "or repair the dependency graph. Preserve its business assertions."
)
UNMAPPED_TEST_NOTE = " · Approved acceptance test has no supported task mapping. "
_EXPECTED_RESULT = re.compile(r"(?ms)^- \*\*Expected result:\*\*\s*(.*?)(?=^- \*\*|\Z)")


def _expected_result(section: str) -> str:
    """Extract the approved outcome from one rendered test case."""
    match = _EXPECTED_RESULT.search(section)
    return match[1].strip() if match else ""


def review_prerequisite(case: TestPrerequisite, section: str) -> dict:
    """Point to the supplied full result without repeating it in review context."""
    row = case.model_dump()
    if case.status == "mapped" and case.test_quote == _expected_result(section):
        row["test_quote"] = "@expected"
    return row


def _missing_task_test_note(task_id: str) -> str:
    """Describe the test coverage missing from a task."""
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
    counts = Counter(c.test_id for c in value.cases)
    tasks = {t.task_id for t in plan.tasks}
    if counts.keys() - sections.keys():
        invalid("Audit every original TC exactly once: " + ", ".join(sorted(sections)))
    issues = [
        f"{key}: supply exactly one prerequisite mapping."
        for key in sections
        if counts[key] != 1
    ]
    for case in value.cases:
        if bool(case.required_task_ids) != (case.status == "mapped"):
            issues.append(
                case.test_id
                + ": map to at least one task or mark unmapped with no IDs."
            )
        if not case.reason.strip():
            issues.append(
                case.test_id + ": explain the mapped capabilities or coverage gap."
            )
        if (
            len(case.required_task_ids) != len(set(case.required_task_ids))
            or not set(case.required_task_ids) <= tasks
        ):
            issues.append(
                case.test_id + ": prerequisite tasks must be unique supplied IDs."
            )
        section = sections[case.test_id]
        quote = " ".join(case.test_quote.split())
        if not quote or quote not in " ".join(section.split()):
            issues.append(
                case.test_id
                + ": quote the prerequisite from this case's original text."
            )
        elif (
            require_outcome_quote
            and case.status == "mapped"
            and (expected := _expected_result(section))
            and quote not in " ".join(expected.split())
        ):
            issues.append(
                f"{case.test_id}: cite an exact clause from the Expected result. "
                "Explain which task implements each asserted effect and which tasks "
                "supply the prerequisites."
            )
    if issues:
        invalid("\n".join(issues))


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


def include_destination_screens(
    plan: TaskPlan,
    cases: list[TestPrerequisite],
    sections: dict[str, str],
    screens: list[PrototypeScreenSpec],
    held: set[str],
) -> None:
    """Place positive destination checks on a known downstream screen owner.

    Never invent a graph edge from text. Ambiguous ownership, blocked access
    and unrelated branches stay with the independent prerequisite review.
    """
    if not screens:
        return
    scopes = _task_scopes(plan)
    titles = Counter(screen.title.casefold() for screen in screens)
    owners: dict[str, set[str]] = {}
    for task in plan.tasks:
        if task.ui_impact == "screens":
            for key in re.findall(r"\bSCR-\d{3,}\b", task.description):
                owners.setdefault(key, set()).add(task.task_id)
    for screen in screens:
        ids = owners.get(screen.screen_id, set())
        if len(ids) != 1 or titles[screen.title.casefold()] != 1:
            continue
        owner = next(iter(ids))
        title = re.escape(screen.title.strip())
        positive = re.compile(
            rf"\b(?:opens|displays|is taken to|lands on|successfully loads) "
            rf"(?:(?:the|their|a) )?{title}\b(?! (?:error|denial|access denied))"
            rf"|\b{title} (?:request succeeds|loads successfully|is displayed)\b",
            re.I,
        )
        for case in cases:
            if case.status != "mapped" or case.test_id in held:
                continue
            if not set(case.required_task_ids) <= scopes[owner] - {owner}:
                continue
            expected = _expected_result(sections[case.test_id])
            if not expected:
                continue
            clauses = re.split(r"[.!?;]", " ".join(expected.split()))
            if any(
                positive.search(clause)
                and not re.search(
                    r"\b(?:never|not|no|denied|cannot|blocked|fails?)\b", clause, re.I
                )
                for clause in clauses
            ):
                case.required_task_ids.append(owner)
                case.reason += f" {owner} supplies the required {screen.title} screen."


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


def _destination(scopes: dict[str, set[str]], required: set[str]) -> str | None:
    """Find a task whose scope includes the required prerequisites."""
    eligible = [key for key, scope in scopes.items() if required <= scope]
    return next(
        (key for key in eligible if key in required), next(iter(eligible), None)
    )


def place_recovered_tests(plan: TaskPlan, cases: list[TestPrerequisite]) -> None:
    """Place newly verified tests without reshuffling approved work or blockers."""
    scopes = _task_scopes(plan)
    tasks = {task.task_id: task for task in plan.tasks}
    for case in cases:
        destination = _destination(scopes, set(case.required_task_ids))
        if destination is None:
            invalid(f"No task can execute {case.test_id} with its prerequisites.")
        tasks[destination].test_ids.append(case.test_id)
    prefixes = tuple(c.test_id + UNMAPPED_TEST_NOTE for c in cases)
    plan.open_decisions = [
        note for note in plan.open_decisions if not note.startswith(prefixes)
    ]


def placement_independent_plan(plan: TaskPlan, targets: set[str]) -> TaskPlan:
    """Ignore only assignments and their host-generated coverage notes."""
    copy = plan.model_copy(deep=True)
    prefixes = tuple(key + UNMAPPED_TEST_NOTE for key in targets)
    copy.open_decisions = [
        note for note in copy.open_decisions if not note.startswith(prefixes)
    ]
    for task in copy.tasks:
        task.test_ids = []
        gap = _missing_task_test_note(task.task_id)
        task.open_decisions = [note for note in task.open_decisions if note != gap]
        task.blockers = [note for note in task.blockers if note != gap]
    return copy


def generated_test_gaps(plan: TaskPlan) -> set[str]:
    """Return task locations where placement itself added a coverage blocker."""
    return {
        f"tasks[{i}]"
        for i, task in enumerate(plan.tasks)
        if not task.test_ids and _missing_task_test_note(task.task_id) in task.blockers
    }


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
        destination = _destination(scopes, required)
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
            BOUNDARY_FEEDBACK
            + " Repair the task boundaries before asking for review. Combine "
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


def test_audit_outcomes(plan: TaskPlan, *, include_dependencies: bool = True) -> dict:
    """Extract only the task properties used to determine test prerequisites."""
    fields = {
        "task_id",
        "title",
        "requirement_ids",
        "description",
        "acceptance_criteria",
        "ui_impact",
        "ui_intent",
    }
    if include_dependencies:
        fields.add("depends_on")
    return {task.task_id: task.model_dump(include=fields) for task in plan.tasks}


def _added_test_controls(
    previous: TaskPlan, current: TaskPlan, controls: set[str]
) -> set[str] | None:
    """Recognize only appended setup for a previously flagged control."""
    before, after = test_audit_outcomes(previous), test_audit_outcomes(current)
    if not controls or before.keys() != after.keys():
        return None
    edited = set()
    for key, task in after.items():
        if task == before[key]:
            continue
        old = before[key]["description"].rstrip()
        suffix = task["description"].removeprefix(old)
        lines = suffix.strip().splitlines()
        if not lines or task != {**before[key], "description": old + suffix}:
            return None
        for line in lines:
            match = re.fullmatch(r"Test control (TC-\d{3,}): \S.*", line)
            if not match or match[1] not in controls:
                return None
        edited.add(key)
    return edited


def _local_outcome_changes(
    previous: TaskPlan, current: TaskPlan, cases: list[TestPrerequisite], baseline: str
) -> set[str] | None:
    """Reuse only independently owned cases with unchanged prerequisite trees."""
    if not baseline:
        return None
    try:
        links = case_requirement_links(baseline)
    except ValueError:
        return None
    if links.keys() != {case.test_id for case in cases}:
        return None
    before, after = test_audit_outcomes(previous), test_audit_outcomes(current)
    changed = {
        key for key in before.keys() | after.keys() if before.get(key) != after.get(key)
    }
    owners = {
        owner
        for plan in (previous, current)
        for task in plan.tasks
        if task.task_id in changed
        for owner in task.requirement_ids
    }
    old, new = _task_scopes(previous), _task_scopes(current)
    affected = {
        case.test_id
        for case in cases
        if case.status == "unmapped"
        or owners.intersection(links[case.test_id])
        or any(
            changed.intersection(old[key] | new.get(key, set()))
            for key in case.required_task_ids
        )
    }
    # Keep cases that refer to each other in the same audit, in either direction.
    sections = case_sections(baseline)
    while True:
        size = len(affected)
        for key, body in sections.items():
            group = {key, *re.findall(r"\bTC-\d{3,}\b", body)}
            if not group <= links.keys():
                return None
            if group & affected:
                affected.update(group)
        if len(affected) == size:
            return affected


def affected_test_dependencies(
    previous: TaskPlan,
    current: TaskPlan,
    cases: list[TestPrerequisite],
    *,
    controls: set[str] | None = None,
    baseline: str = "",
) -> set[str] | None:
    """Recheck setup owners and gaps, or tests on changed dependency paths."""
    if controls and (edited := _added_test_controls(previous, current, controls)):
        return {
            case.test_id
            for case in cases
            if case.status == "unmapped"
            or case.test_id in controls
            or edited.intersection(case.required_task_ids)
        }
    if test_audit_outcomes(previous, include_dependencies=False) != test_audit_outcomes(
        current, include_dependencies=False
    ):
        return _local_outcome_changes(previous, current, cases, baseline)
    before, after = _task_scopes(previous), _task_scopes(current)
    touched = {key for key in before if before[key] != after[key]}
    return {
        case.test_id for case in cases if touched.intersection(case.required_task_ids)
    }


def _audit_batches(sections: dict[str, str], width: int) -> list[tuple[str, ...]]:
    """Keep transitive case references together, including backward references."""
    links = {key: set() for key in sections}
    for key, body in sections.items():
        for other in set(re.findall(r"\bTC-\d{3,}\b", body)) - {key}:
            if other not in sections:
                return [tuple(sections)]
            links[key].add(other)
            links[other].add(key)

    count = min(width, ceil(len(sections) / AUDIT_BATCH_SIZE))
    if not any(links.values()):
        return list(batched(sections, ceil(len(sections) / count), strict=False))

    components = []
    unseen = set(links)
    for key in links:
        if key not in unseen:
            continue
        component = set()
        pending = [key]
        while pending:
            current = pending.pop()
            if current in unseen:
                unseen.remove(current)
                component.add(current)
                pending.extend(links[current])
        components.append(component)
    # Balance the largest linked sets first. Preserve baseline order within
    # each prompt so the same input reuses the same checkpoint on resume.
    groups = [set() for _ in range(min(count, len(components)))]
    for component in sorted(components, key=len, reverse=True):
        min(groups, key=len).update(component)
    return [tuple(k for k in sections if k in group) for group in groups]


def _audit_parts(
    request: AIRequest, text: str, sections: dict[str, str], review_with_plan: bool
) -> list[tuple[AIRequest, str]]:
    """Compare actual scoped inputs before serializing a large prerequisite audit.

    Keep the existing limits on repeated evidence for unstructured cases. For
    large plans, require a 20% drop in the largest input before adding calls.
    Allow up to 20% above one complete input or the existing total, if higher.
    """
    slots = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    shared = sum(
        len(s.content.encode()) if isinstance(s.content, str) else len(s.content)
        for s in request.sources
        if s.category != "test_case_baseline"
    )
    text_size = len(text.encode())
    width = min(3, slots)
    if shared > text_size:
        width = (
            2
            if review_with_plan and len(sections) >= 64 and shared <= text_size * 1.25
            else 1
        )
        width = min(width, slots)
    prefix = text[: len(text) - sum(map(len, sections.values()))]

    def partition(limit: int) -> list[tuple[AIRequest, str]]:
        """Keep transitive test links and all shared controls together."""
        groups = _audit_batches(sections, limit)
        if len(groups) == 1:
            return [(request, text)]
        parts = []
        for keys in groups:
            body = prefix + "".join(sections[key] for key in keys)
            sources = tuple(
                replace(s, content=body) if s.category == "test_case_baseline" else s
                for s in request.sources
            )
            if all(
                re.search(r"(?m)^- \*\*Requirements:\*\* REQ-\d{3,}", sections[k])
                for k in keys
            ):
                sources = scope_scenarios(
                    sources, set(re.findall(r"\bREQ-\d{3,}\b", body))
                )
            parts.append((replace(request, sources=sources), body))
        return parts

    widest = min(slots, ceil(len(sections) / AUDIT_BATCH_SIZE))
    structured = all(
        "- **Expected result:**" in part and "- **Requirements:**" in part
        for part in sections.values()
    )
    if review_with_plan and structured:
        # Limit the number of verdicts returned together even when the shared
        # input is expensive. Keep the old four-way ceiling for structured cases.
        widest = min(widest, 4)
        width = max(width, min(widest, ceil(len(sections) / (4 * AUDIT_BATCH_SIZE))))
    parts = partition(width)
    if not review_with_plan or widest <= width:
        return parts

    fixed = (
        len(request.system_instruction.encode())
        + sum(len(m.text.encode()) for m in request.messages)
        + len(json.dumps(request.response_schema.model_json_schema()).encode())
    )

    def size(part: AIRequest) -> int:
        """Count UTF-8 bytes including the instructions repeated in each call."""
        return fixed + sum(
            len(s.content.encode()) if isinstance(s.content, str) else len(s.content)
            for s in part.sources
        )

    before = [size(part) for part, _ in parts]
    budget = max(sum(before), size(request) * 1.2)
    for limit in range(widest, width, -1):
        expanded = partition(limit)
        after = [size(part) for part, _ in expanded]
        if sum(after) <= budget and max(after) <= max(before) * 0.8:
            return expanded
    return parts


async def audit_test_dependencies(
    provider: AIProvider,
    request: AIRequest,
    plan: TaskPlan,
    usage: list[AIResult],
    storage: ArtifactStorage | None = None,
    *,
    review_with_plan: bool = False,
    light_first_pass: bool = False,
    refresh_feedback: str | None = None,
    case_ids: set[str] | None = None,
    merged: TestPrerequisites | None = None,
) -> TestPrerequisites:
    """Map prerequisites blind to test assignments, with review here or in planning."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    text = str(baseline.content)
    sections = case_sections(text)
    if merged is not None:
        validate_prerequisites(merged, plan, text, require_outcome_quote=True)
    if len(plan.tasks) == 1 and not review_with_plan and case_ids is None:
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
    if case_ids is not None and case_ids != sections.keys():
        text = "\n".join(body for key, body in sections.items() if key in case_ids)
        baseline = replace(baseline, content=text)
    outcomes = json.dumps(
        list(test_audit_outcomes(plan).values()),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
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
            s if s.category != "test_case_baseline" else executable_cases(baseline)
            for s in request.sources
            if s.category
            in {"requirement_baseline", "test_case_baseline", "planning_fixture_checks"}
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
        prompt_version=request.prompt_version + "-test-prerequisites-v6",
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=request.thinking_level
        if light_first_pass and review_with_plan
        else gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )

    async def audit(
        current: AIRequest, body: str, costs: list[AIResult]
    ) -> TestPrerequisites:
        """Review the tasks required to exercise the supplied test cases."""
        # A scoped correction has a different cache key. Validate and checkpoint
        # its merged rows under the same batch boundaries as a fresh audit.
        seed = None
        if merged is not None:
            keys = case_sections(body)
            seed = TestPrerequisites(
                cases=[c for c in merged.cases if c.test_id in keys]
            )
        approved = case_sections(body)

        def check(value: TestPrerequisites) -> None:
            """Expand outcome references before validating each prerequisite mapping."""
            for case in value.cases:
                if case.status == "mapped" and case.test_quote == "@expected":
                    expected = _expected_result(approved.get(case.test_id, ""))
                    if expected:
                        case.test_quote = expected
            validate_prerequisites(
                value,
                plan,
                body,
                require_outcome_quote=review_with_plan or case_ids is not None,
            )

        return await reviewed_draft(
            provider,
            current,
            check,
            None
            if review_with_plan
            else (
                "Check every original case's prerequisite against its actual setup, "
                "actions, denials and positive outcomes. Validate evidence and task "
                "ownership. The host has expanded @expected into each mapped "
                "test_quote. Compare that text to the case's full Expected result. "
                "Do not infer prerequisites from titles alone."
            ),
            costs,
            None,
            storage,
            stage="planning",
            max_attempts=3,
            required_coverage_ids=None if review_with_plan else case_ids,
            initial_candidate=seed,
            refresh_feedback=refresh_feedback,
        )

    if case_ids is not None or refresh_feedback or len(sections) <= AUDIT_BATCH_SIZE:
        return await audit(audit_request, text, usage)
    # Size batches from the actual executable text, excluding the duplicate UAT copy.
    body = str(executable_cases(baseline).content)
    parts = _audit_parts(audit_request, body, case_sections(body), review_with_plan)
    if len(parts) == 1:
        return await audit(audit_request, text, usage)
    costs = [[] for _ in parts]

    async def inspect_part(
        part: AIRequest, body: str, local: list[AIResult]
    ) -> TestPrerequisites | Exception:
        """Finish independent audits for reuse even if a sibling needs repair."""
        try:
            return await audit(part, body, local)
        except Exception as error:
            return error

    results = await run_independent(
        partial(inspect_part, part, body, local)
        for (part, body), local in zip(parts, costs, strict=True)
    )
    usage.extend(entry for local in costs for entry in local)
    rows = []
    for result in results:
        if isinstance(result, BaseException):
            raise result
        rows.extend(result.cases)
    order = {key: i for i, key in enumerate(sections)}
    rows.sort(key=lambda case: order.get(case.test_id, len(order)))
    combined = TestPrerequisites(cases=rows)
    validate_prerequisites(combined, plan, text, require_outcome_quote=review_with_plan)
    return combined
