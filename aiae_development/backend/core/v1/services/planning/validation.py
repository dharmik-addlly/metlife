"""Validate implementation-task coverage and dependency integrity.

Business decomposition stays model-driven. Structural checks reject missing or invented
requirements/tests, mismatched coverage and cyclic task dependencies before review.
"""

import re
from graphlib import CycleError, TopologicalSorter

from core.v1.services.planning.schemas import (
    ImplementationTask,
    TaskCriterion,
    TaskPlan,
)
from core.v1.services.prototype.validation import invalid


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
    covered = [item.requirement_id for item in plan.coverage]
    if len(covered) != len(set(covered)) or set(covered) != requirement_ids:
        invalid(f"Account for every requirement once: {sorted(requirement_ids)}")
    for task in plan.tasks:
        if requirement_text is not None:
            validate_task_evidence(task, requirement_text, sections)
        if any(
            len(values) != len(set(values))
            for values in (task.requirement_ids, task.test_ids, task.depends_on)
        ):
            invalid(f"{task.task_id} has duplicate relation IDs.")
        if not set(task.requirement_ids) <= requirement_ids:
            invalid(f"{task.task_id} references an unknown requirement.")
        if not set(task.test_ids) <= test_ids:
            invalid(f"{task.task_id} references an unsupplied test ID.")
        if not set(task.depends_on) <= tasks.keys():
            invalid(f"{task.task_id} depends on an unknown task.")
    for item in plan.coverage:
        mapped = {
            task.task_id
            for task in plan.tasks
            if item.requirement_id in task.requirement_ids
        }
        if (
            not mapped
            or set(item.task_ids) != mapped
            or len(item.task_ids) != len(mapped)
        ):
            invalid(f"{item.requirement_id} coverage must match its task links.")
    try:
        order = tuple(
            TopologicalSorter(
                {k: v.depends_on for k, v in tasks.items()}
            ).static_order()
        )
    except CycleError:
        invalid("Implementation task dependencies must not contain cycles.")
    if requirement_text is not None:
        blocked = set()
        for key in order:
            task = tasks[key]
            if any(parent in blocked for parent in task.depends_on):
                if task.readiness == "ready":
                    invalid(f"{key}: a blocked prerequisite prevents ready status.")
                blocked.add(key)
            if task.readiness == "blocked":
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
                    invalid(
                        f"Missing source-first outcome for {source.requirement_id}: "
                        f"{outcome!r}. Preserve its exact quote and criterion "
                        "in an implementing task's source_criteria."
                    )


def requirement_sections(text: str) -> dict[str, str]:
    """Locate requirement quotation boundaries without interpreting their meaning."""
    headings = list(re.finditer(r"(?m)^#{1,6}\s+(REQ-\d{3,})\b[^\n]*", text))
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
    for source in criteria:
        section = sections.get(source.requirement_id, "") if sections else text
        if not source.source_quote or source.source_quote not in " ".join(
            section.split()
        ):
            invalid(
                f"Source-first quote must occur verbatim under {source.requirement_id}."
            )


def validate_task_evidence(
    task: ImplementationTask, requirement_text: str, sections: dict[str, str]
) -> None:
    """Reject ungrounded task criteria and ambiguous execution/UI classifications."""
    if task.ui_impact == "blocked":
        invalid("Use readiness=blocked and blockers; ui_impact is screens or no_ui.")
    if (task.readiness == "blocked") != bool(task.blockers):
        invalid(f"{task.task_id}: blocked readiness requires concrete blockers only.")
    if task.blockers and not task.open_decisions:
        invalid(f"{task.task_id}: explain unresolved blockers in open_decisions.")
    linked_requirements, linked_criteria = set(), set()
    for index, source in enumerate(task.source_criteria):
        if source.requirement_id not in task.requirement_ids:
            invalid(f"{task.task_id}: criterion cites an unrelated requirement.")
        text = sections.get(source.requirement_id, "") if sections else requirement_text
        if not source.source_quote or source.source_quote not in " ".join(text.split()):
            invalid(
                f"{task.task_id}.source_criteria[{index}].source_quote must occur "
                f"verbatim under {source.requirement_id}'s heading, not another "
                "requirement. Preserve original words and punctuation; "
                "line wrapping may differ. Correct the quote or its requirement link."
            )
        if not set(source.acceptance_criteria) <= set(task.acceptance_criteria):
            invalid(f"{task.task_id}: criterion references an unknown task outcome.")
        linked_requirements.add(source.requirement_id)
        linked_criteria.update(source.acceptance_criteria)
    if linked_requirements != set(task.requirement_ids) or linked_criteria != set(
        task.acceptance_criteria
    ):
        invalid(
            f"{task.task_id}: link every requirement and acceptance criterion "
            "to source_criteria."
        )
