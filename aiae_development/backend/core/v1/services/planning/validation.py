"""Validate implementation-task coverage and dependency integrity.

Business decomposition stays model-driven. Structural checks reject missing or invented
requirements/tests, mismatched coverage and cyclic task dependencies before review.
"""

import re
from collections import defaultdict
from difflib import get_close_matches
from graphlib import CycleError, TopologicalSorter

from core.v1.services.planning.feedback import TASK_LINK_FEEDBACK
from core.v1.services.planning.schemas import (
    ImplementationTask,
    TaskCriterion,
    TaskPlan,
)
from core.v1.services.prototype.validation import invalid
from utils.v1.errors import ProviderUnavailableError


def validate_task_plan(
    plan: TaskPlan,
    requirement_ids: set[str],
    test_ids: set[str],
    *,
    requirement_text: str | None = None,
    obligations: list[TaskCriterion] | None = None,
) -> None:
    """Require exact requirement accounting and a valid task dependency graph."""
    tasks = {task.task_id: task for task in plan.tasks}
    sections = requirement_sections(requirement_text or "")
    if len(tasks) != len(plan.tasks):
        invalid("Implementation task IDs must be unique.")
    issues: list[str] = []
    covered = {item.requirement_id for item in plan.coverage}
    if len(covered) != len(plan.coverage) or covered != requirement_ids:
        issues.append(f"Account for every requirement once: {sorted(requirement_ids)}")
    tasks_by_requirement: dict[str, set[str]] = defaultdict(set)
    for task in plan.tasks:
        if requirement_text is not None:
            try:
                validate_task_evidence(task, requirement_text, sections)
            except ProviderUnavailableError as error:
                issues.append(error.detail)
        requirements = set(task.requirement_ids)
        tests = set(task.test_ids)
        dependencies = set(task.depends_on)
        if (
            len(requirements) != len(task.requirement_ids)
            or len(tests) != len(task.test_ids)
            or len(dependencies) != len(task.depends_on)
        ):
            issues.append(f"{task.task_id} has duplicate relation IDs.")
        if not requirements <= requirement_ids:
            issues.append(f"{task.task_id} references an unknown requirement.")
        if not tests <= test_ids:
            issues.append(f"{task.task_id} references an unsupplied test ID.")
        if not dependencies <= tasks.keys():
            issues.append(f"{task.task_id} depends on an unknown task.")
        for requirement in requirements:
            tasks_by_requirement[requirement].add(task.task_id)
    for item in plan.coverage:
        mapped = tasks_by_requirement[item.requirement_id]
        if (
            not mapped
            or set(item.task_ids) != mapped
            or len(item.task_ids) != len(mapped)
        ):
            issues.append(
                f"{item.requirement_id} coverage must match its task links. "
                f"Owners: {sorted(mapped)}."
            )
    try:
        order = tuple(
            TopologicalSorter(
                {k: v.depends_on for k, v in tasks.items()}
            ).static_order()
        )
    except CycleError as error:
        order = ()
        issues.append(
            f"Implementation task dependencies must not contain cycles. {error.args[1]}"
        )
    if requirement_text is not None:
        blocked = set()
        for key in order:
            if key not in tasks:  # Unknown prerequisites are reported above.
                continue
            task = tasks[key]
            has_blocked_parent = any(parent in blocked for parent in task.depends_on)
            if has_blocked_parent and task.readiness == "ready":
                issues.append(f"{key}: a blocked prerequisite prevents ready status.")
            if has_blocked_parent or task.readiness == "blocked":
                blocked.add(key)
    if obligations is not None:
        represented = {
            (source.requirement_id, source.source_quote, outcome)
            for task in plan.tasks
            for source in task.source_criteria
            for outcome in source.acceptance_criteria
        }
        for source in obligations:
            for outcome in source.acceptance_criteria:
                if (
                    source.requirement_id,
                    source.source_quote,
                    outcome,
                ) not in represented:
                    issues.append(
                        f"Missing source-first outcome for {source.requirement_id}: "
                        f"{outcome!r}. Preserve its exact quote "
                        f"{source.source_quote!r} and criterion "
                        "in an implementing task's source_criteria."
                    )
    if issues:
        invalid(TASK_LINK_FEEDBACK + "\n" + "\n".join(dict.fromkeys(issues)))


def requirement_sections(text: str) -> dict[str, str]:
    """Locate requirement quotation boundaries without interpreting their meaning."""
    headings = list(re.finditer(r"(?m)^#{1,6}\s+(REQ-\d{3,})\b(?!-)[^\n]*", text))
    return {
        match[1]: text[
            match.start() : headings[index + 1].start()
            if index + 1 < len(headings)
            else None
        ]
        for index, match in enumerate(headings)
    }


def validate_obligations(
    criteria: list[TaskCriterion], requirement_ids: set[str], text: str
) -> None:
    """Check source-first citation integrity; the AI reviewer judges completeness."""
    if {source.requirement_id for source in criteria} != requirement_ids:
        invalid("Source-first obligations must account for every requirement.")
    sections = requirement_sections(text)
    issues = []
    for source in criteria:
        section = sections.get(source.requirement_id, "") if sections else text
        if not source.source_quote or source.source_quote not in " ".join(
            section.split()
        ):
            nearby = get_close_matches(
                source.source_quote,
                [
                    " ".join(line.split())
                    for line in section.splitlines()
                    if line.strip()
                ],
                n=2,
                cutoff=0.1,
            )
            issues.append(
                "Source-first quote must occur verbatim under "
                f"{source.requirement_id}. "
                f"Received: {source.source_quote!r}. Copy an exact contiguous span; "
                "do not reconstruct or simplify its wording. Nearby original lines:\n"
                + "\n".join(nearby)[:2000]
            )
    if issues:
        invalid("\n".join(issues))


def validate_task_evidence(
    task: ImplementationTask, requirement_text: str, sections: dict[str, str]
) -> None:
    """Reject all ungrounded criteria together so one model repair can address them."""
    issues = []
    if task.ui_impact == "blocked":
        issues.append(
            "Use readiness=blocked and blockers; ui_impact is screens or no_ui."
        )
    if (task.readiness == "blocked") != bool(task.blockers):
        issues.append(
            f"{task.task_id}: blocked readiness requires concrete blockers only."
        )
    if task.blockers and not task.open_decisions:
        issues.append(f"{task.task_id}: explain unresolved blockers in open_decisions.")
    linked_requirements, linked_criteria = set(), set()
    for index, source in enumerate(task.source_criteria):
        if source.requirement_id not in task.requirement_ids:
            issues.append(f"{task.task_id}: criterion cites an unrelated requirement.")
        text = sections.get(source.requirement_id, "") if sections else requirement_text
        if not source.source_quote or source.source_quote not in " ".join(text.split()):
            nearby = get_close_matches(
                source.source_quote,
                [" ".join(line.split()) for line in text.splitlines() if line.strip()],
                n=1,
                cutoff=0.1,
            )
            issues.append(
                f"{task.task_id}.source_criteria[{index}].source_quote must occur "
                f"verbatim under {source.requirement_id}'s heading, not another "
                "requirement. Copy a contiguous original span without changing words. "
                f"Received: {source.source_quote!r}. Nearby original line: "
                + "\n".join(nearby)[:1200]
            )
        missing = set(source.acceptance_criteria) - set(task.acceptance_criteria)
        if missing:
            issues.append(
                f"{task.task_id}: criterion references an unknown task outcome: "
                f"{sorted(missing)}. "
                "Copy these exact strings into acceptance_criteria; "
                "a paraphrase is not the same declared outcome."
            )
        linked_requirements.add(source.requirement_id)
        linked_criteria.update(source.acceptance_criteria)
    if linked_requirements != set(task.requirement_ids) or linked_criteria != set(
        task.acceptance_criteria
    ):
        issues.append(
            f"{task.task_id}: link every requirement and acceptance criterion "
            "to source_criteria. Unlinked requirements: "
            + str(sorted(set(task.requirement_ids) - linked_requirements))
            + ". Unlinked task outcomes: "
            + str(sorted(set(task.acceptance_criteria) - linked_criteria))
        )
    if issues:
        invalid("\n".join(issues))
