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
    invalid: list[str] = []
    for key, item in checks.items():
        paths = outcomes[key]["paths"]
        source = sources.get(item.path, "")
        if item.status == "supported":
            if item.path not in paths or not source:
                invalid.append(
                    f"{key}: cite verbatim current source or its numbered line range "
                    "using a nonempty file from this outcome's allowed paths."
                )
                continue
            if item.line_start is not None or item.line_end is not None:
                lines = source.splitlines(keepends=True)
                first, last = item.line_start, item.line_end or item.line_start
                if (
                    first is None
                    or last is None
                    or not 1 <= first <= last <= len(lines)
                    or last - first >= 12
                ):
                    invalid.append(
                        f"{key}: {item.path} has {len(lines)} lines. "
                        "Use a valid inclusive range of 1–12 lines."
                    )
                    continue
                quote = "".join(lines[first - 1 : last]).strip()
                if not quote or len(quote) > 1200:
                    invalid.append(
                        f"{key}: cite 1–1200 characters of code from {item.path}."
                    )
                    continue
                item.quote = quote
            elif not item.quote or not item.quote.strip() or item.quote not in source:
                invalid.append(
                    f"{key}: quote not found in {item.path}. Use its printed line "
                    "numbers or copy an exact contiguous excerpt without ellipses."
                )
    if invalid:
        raise ValueError("Correct every invalid citation:\n" + "\n".join(invalid))
    for key, item in checks.items():
        if item.status != "supported" and len(assessment.findings) < 12:
            paths = outcomes[key]["paths"]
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
