"""Define structured findings from build outcome review so each assessment can

be traced back to an observable criterion and the evidence checked.
"""

from typing import TypedDict

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.build.schemas import BuildProject, TaskBuildExecution
from core.v1.services.planning.schemas import PlanningBundle
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding


class Outcome(TypedDict):
    """Represent one observable build-review criterion and its finding."""
    criterion: str
    paths: list[str]


def build_review_outcomes(
    request: AIRequest, project: BuildProject, scope: TaskBuildExecution | None
) -> dict[str, Outcome]:
    """Include only delivered and currently authorized task outcomes."""
    baseline = next(
        (s.content for s in request.sources if s.category == "implementation_plan"),
        None,
    )
    if baseline is None:
        raise ValueError("Build review requires the approved implementation plan.")
    plan = PlanningBundle.model_validate_json(baseline).plan
    paths = {task.task_id: task.paths for task in project.tasks}
    active = (
        {scope.task_id, *scope.completed_task_ids}
        if scope
        else {t.task_id for t in plan.tasks}
    )
    outcomes = {
        f"{task.task_id}-OUT-{index:03d}": Outcome(
            criterion=text, paths=paths.get(task.task_id, [])
        )
        for task in plan.tasks
        if task.task_id in active
        for index, text in enumerate(task.acceptance_criteria, 1)
    }
    if not outcomes:
        raise ValueError(
            "Build review requires approved outcomes for the active tasks."
        )
    return outcomes


def validate_outcome_review(
    assessment: CodeReviewAssessment,
    outcomes: dict[str, Outcome],
    project: BuildProject,
) -> None:
    """Fail a ready verdict without complete, path-bound source evidence."""
    # A concrete blocker can go straight to repair. Ready still requires full evidence.
    if (
        assessment.verdict != "ready"
        and not assessment.outcome_checks
        and any(item.severity in {"high", "medium"} for item in assessment.findings)
    ):
        return
    checks = {item.outcome_id: item for item in assessment.outcome_checks}
    missing = sorted(outcomes.keys() - checks.keys())
    unknown = sorted(checks.keys() - outcomes.keys())
    if missing or unknown or len(checks) != len(assessment.outcome_checks):
        raise ValueError(
            f"Report each Build outcome once. Missing: {missing}; "
            f"unknown: {unknown}; no duplicate IDs."
        )
    sources = {file.path: file.content for file in project.files}
    for key, item in checks.items():
        paths = outcomes[key]["paths"]
        if item.status == "supported" and (
            item.path not in paths
            or not item.quote
            or not item.quote.strip()
            or item.quote not in sources.get(item.path, "")
        ):
            raise ValueError(
                f"{key}: cite verbatim current source from one of {paths}."
            )
        if item.status != "supported" and len(assessment.findings) < 12:
            path = (
                item.path
                if item.path in sources
                else next((p for p in paths if p in sources), next(iter(sources)))
            )
            assessment.findings.append(
                CodeReviewFinding(
                    path=path,
                    severity="medium",
                    evidence=f"{key}: {item.rationale}"[:1200],
                    recommendation=(
                        "Implement and verify the approved outcome: "
                        + outcomes[key]["criterion"]
                    )[:1200],
                )
            )
