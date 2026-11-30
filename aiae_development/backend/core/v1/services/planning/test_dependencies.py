"""Audit acceptance prerequisites independently of the planner's test assignments.

Check original case evidence against task outcomes, then reject tests assigned
before their required capabilities exist in the task's dependency scope.
"""

import json
import re
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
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
from core.v1.storage.artifact_storage import ArtifactStorage


def case_sections(text: str) -> dict[str, str]:
    """Keep quotes within an original TC's own Markdown/plain-text boundary."""
    matches = list(re.finditer(r"(?m)^(?:#{1,6}\s+)?(TC-\d{3,})\b[^\n]*", text))
    if len({m[1] for m in matches}) != len(matches):
        invalid("Acceptance case headings must be unique before prerequisite audit.")
    return {
        m[1]: text[m.start() : matches[i + 1].start() if i + 1 < len(matches) else None]
        for i, m in enumerate(matches)
    }


def validate_prerequisites(value: TestPrerequisites, plan: TaskPlan, text: str) -> None:
    """Reject missing cases, invented task IDs and cross-case or fabricated quotes."""
    sections = case_sections(text)
    keys = [c.test_id for c in value.cases]
    tasks = {t.task_id for t in plan.tasks}
    if len(keys) != len(set(keys)) or set(keys) != set(sections):
        invalid("Audit every original TC exactly once: " + ", ".join(sorted(sections)))
    for case in value.cases:
        if (
            len(case.required_task_ids) != len(set(case.required_task_ids))
            or not set(case.required_task_ids) <= tasks
        ):
            invalid(case.test_id + ": prerequisite tasks must be unique supplied IDs.")
        if not case.test_quote.strip() or " ".join(
            case.test_quote.split()
        ) not in " ".join(sections[case.test_id].split()):
            invalid(
                case.test_id
                + ": quote the prerequisite from this case's original text."
            )


def validate_test_placement(plan: TaskPlan, cases: list[TestPrerequisite]) -> None:
    """Require each assigned test's prerequisites in that task's transitive scope."""
    tasks = {t.task_id: t for t in plan.tasks}
    prerequisites = {c.test_id: set(c.required_task_ids) for c in cases}
    issues = []
    unassigned = prerequisites.keys() - {
        key for task in plan.tasks for key in task.test_ids
    }
    if unassigned:
        issues.append(
            "Original tests have no implementing task: " + ", ".join(sorted(unassigned))
        )
    for task in plan.tasks:
        available, pending = set(), [task.task_id]
        while pending:
            key = pending.pop()
            if key in available:
                continue
            if key not in tasks:
                invalid("Unknown prerequisite task: " + key)
            available.add(key)
            pending.extend(tasks[key].depends_on)
        for test_id in task.test_ids:
            if test_id not in prerequisites:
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
        invalid(
            "\n".join(issues)
            + "\nMove each integration case to the task that completes "
            "its required capabilities or repair the dependency graph. "
            "Preserve its business assertions."
        )


async def audit_test_dependencies(
    provider: AIProvider,
    request: AIRequest,
    plan: TaskPlan,
    usage: list[AIResult],
    storage: ArtifactStorage | None = None,
) -> TestPrerequisites:
    """Cache a reviewed audit keyed to outcomes and tests, excluding claimed links."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    text = str(baseline.content)
    sections = case_sections(text)
    if len(plan.tasks) == 1:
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
                text="Identify prerequisites independently of test assignments.",
            ),
        ),
        sources=tuple(
            s
            for s in request.sources
            if s.category in {"requirement_baseline", "test_case_baseline"}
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
        prompt_version=request.prompt_version + "-test-prerequisites-v1",
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    return await reviewed_draft(
        provider,
        audit_request,
        lambda v: validate_prerequisites(v, plan, text),
        "Check every original case's prerequisite against its actual setup, "
        "actions and positive outcomes. Validate quoted evidence and task capability "
        "ownership. Do not infer prerequisites from titles alone.",
        usage,
        None,
        storage,
        stage="planning",
        max_attempts=3,
    )
