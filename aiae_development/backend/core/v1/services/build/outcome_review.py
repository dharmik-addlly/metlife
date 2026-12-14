"""Define structured findings from build outcome review so each assessment can

be traced back to an observable criterion and the evidence checked.
"""

import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TypedDict

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildProject,
    TaskBuildExecution,
)
from core.v1.services.build.source_evidence import SourceEvidence
from core.v1.services.build.structured_generation import request_digest
from core.v1.services.build.validation import files_hash
from core.v1.services.planning.schemas import PlanningBundle
from model.api.v1.code_change import (
    BuildOutcomeCheck,
    CodeReviewAssessment,
    CodeReviewFinding,
)


class Outcome(TypedDict):
    """Represent one observable build-review criterion and its finding."""

    criterion: str
    paths: list[str]


def build_review_scope(
    request: AIRequest, project: BuildProject, scope: TaskBuildExecution | None
) -> tuple[dict[str, Outcome], set[str], bool]:
    """Return cumulative outcomes, task-owned cases and visual review eligibility."""
    baseline = next(
        (s.content for s in request.sources if s.category == "implementation_plan"),
        None,
    )
    if baseline is None:
        raise ValueError("Build review requires the approved implementation plan.")
    plan = PlanningBundle.model_validate_json(baseline).plan
    paths = {task.task_id: task.paths for task in project.tasks}
    if scope and scope.mode == "implementation" and scope.task_id not in paths:
        # The controller is reviewing inherited source before assigning its files
        # to this task. Supported outcomes must cite the actual application files.
        paths[scope.task_id] = [
            file.path
            for file in project.files
            if file.path.rpartition(".")[2]
            in {"py", "js", "jsx", "ts", "tsx", "css", "html", "sql"}
            and file.path != "prototype.html"
            and not file.path.rsplit("/", 1)[-1].startswith("test_")
            and not any(marker in file.path for marker in (".test.", ".spec."))
            and not any(
                part in {"tests", "test", "__tests__"} for part in file.path.split("/")
            )
        ]
    active = (
        {scope.task_id, *scope.completed_task_ids}
        if scope
        else {t.task_id for t in plan.tasks}
    )
    if scope and scope.revision_review:
        # Scheduled sibling outcomes are assessed at their own checkpoint and
        # again on the integrated source. The native regression suite stays full.
        active.difference_update(scope.revision_review.pending_task_ids)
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
    current_cases = {
        case_id
        for task in plan.tasks
        if scope and task.task_id == scope.task_id
        for case_id in task.test_ids
        if case_id in scope.active_test_ids
    }
    review_visuals = scope is None or not any(
        task.task_id == scope.task_id and task.ui_impact == "no_ui"
        for task in plan.tasks
    )
    return outcomes, current_cases, review_visuals


class InvalidOutcomeCitations(ValueError):
    """Carry the precise outcomes that need a fresh source citation."""

    def __init__(self, issues: dict[str, str]) -> None:
        """Keep the per-outcome diagnostics alongside the readable failure."""
        self.issues = issues
        super().__init__(
            "Correct every invalid citation:\n" + "\n".join(issues.values())
        )


def inherited_outcomes(
    previous: BuildBundle | None,
    project: BuildProject,
    check: BuildCheck,
    evidence_sha256: str,
    visual_sha256: str | None,
    outcomes: dict[str, Outcome],
    basis: dict[str, str],
) -> dict[str, BuildOutcomeCheck]:
    """Carry verified rows across identical source and cumulative native checks."""
    if not previous or previous.status != "checks_passed" or not previous.reviews:
        return {}
    prior, review = previous.checks[-1], previous.reviews[-1]
    assessment = review.assessment
    if (
        not prior.passed
        or not check.passed
        or not prior.executed_test_ids
        or not check.executed_test_ids
        or not set(prior.executed_test_ids) <= set(check.executed_test_ids)
        or not prior.runtime_sha256
        or not prior.executor_sha256
        or prior.runtime_sha256 != check.runtime_sha256
        or prior.executor_sha256 != check.executor_sha256
        or prior.image_id != check.image_id
        or prior.verification_sha256 != check.verification_sha256
        or prior.attempt != review.attempt
        or review.project_sha256 != prior.project_sha256
        or prior.project_sha256 != check.project_sha256
        or files_hash(project.files) != check.project_sha256
        or files_hash(previous.project.files) != prior.project_sha256
        or review.evidence_sha256 != evidence_sha256
        or review.visual_sha256 != visual_sha256
        or assessment.verdict != "ready"
        or assessment.findings
    ):
        return {}
    retained = {
        row.outcome_id: row.model_copy(deep=True)
        for row in assessment.outcome_checks
        if row.outcome_id in basis
        and basis[row.outcome_id] == review.outcome_basis.get(row.outcome_id)
        and row.status == "supported"
    }
    if retained:
        # A receipt with citations that no longer validate needs a fresh review.
        try:
            validate_outcome_review(
                assessment.model_copy(
                    update={"outcome_checks": list(retained.values())}
                ),
                {key: outcomes[key] for key in retained},
                project,
            )
        except ValueError:
            return {}
    return retained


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
    if unknown:
        raise ValueError(
            f"Report each Build outcome once. Missing: {missing}; "
            f"unknown: {unknown}; no duplicate IDs."
        )
    sources = {file.path: file.content for file in project.files}
    invalid = {key: f"{key}: Missing: {missing}" for key in missing}
    if len(checks) != len(assessment.outcome_checks):
        seen: set[str] = set()
        for item in assessment.outcome_checks:
            if item.outcome_id in seen:
                invalid[item.outcome_id] = (
                    f"{item.outcome_id}: supply one verdict only."
                )
            seen.add(item.outcome_id)
    for key, item in checks.items():
        paths = outcomes[key]["paths"]
        source = sources.get(item.path, "")
        if item.status == "supported":
            if item.path not in paths or not source:
                invalid[key] = (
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
                    invalid[key] = (
                        f"{key}: {item.path} has {len(lines)} lines. "
                        "Use a valid inclusive range of 1–12 lines."
                    )
                    continue
                quote = "".join(lines[first - 1 : last]).strip()
                if not quote or len(quote) > 1200:
                    invalid[key] = (
                        f"{key}: cite 1–1200 characters of code from {item.path}."
                    )
                    continue
                item.quote = quote
            elif not item.quote or not item.quote.strip() or item.quote not in source:
                invalid[key] = (
                    f"{key}: quote not found in {item.path}. Use its printed line "
                    "numbers or copy an exact contiguous excerpt without ellipses."
                )
    if invalid:
        raise InvalidOutcomeCitations(invalid)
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


async def review_build_outcomes(
    provider: AIProvider,
    request: AIRequest,
    outcomes: dict[str, Outcome],
    evidence: SourceEvidence,
    check_paths: Callable[[CodeReviewAssessment], None],
    *,
    cache_root: Path | None = None,
) -> CodeReviewAssessment:
    """Re-evaluate invalid citations within this review’s original retry budget."""
    assessed: CodeReviewAssessment | None = None
    pending: dict[str, str] = {}

    def prompt(catalog: dict[str, Outcome], detail: str = "") -> AIRequest:
        """Include the current source, governance evidence and requested criteria."""
        message = render_prompt(
            "build/model_generation_messages",
            "review_build_outcomes",
            outcome_catalog=json.dumps(catalog, ensure_ascii=False),
        )
        return replace(
            request,
            messages=(*request.messages, AIMessage(role="user", text=message + detail)),
        )

    def retry(error: Exception) -> AIRequest | None:
        """Limit the next response to the remaining citation IDs on this candidate."""
        if not pending:
            return None
        instruction = render_prompt(
            "build/model_generation_messages",
            "repair_outcome_citations",
            issues="\n".join(pending.values()),
            validation_error=(
                "" if isinstance(error, InvalidOutcomeCitations) else str(error)
            ),
        )
        return prompt({key: outcomes[key] for key in pending}, "\n" + instruction)

    def validate(response: CodeReviewAssessment) -> None:
        """Keep prior findings and validate every row against the same candidate."""
        nonlocal assessed, pending
        check_paths(response)
        candidate = response
        if pending:
            assert assessed is not None
            replacements = {row.outcome_id for row in response.outcome_checks}
            if not replacements <= pending.keys():
                raise ValueError(
                    "Only replace the outcome IDs listed in the repair request."
                )
            combined = assessed.model_dump()
            retained = [
                row for row in assessed.outcome_checks if row.outcome_id not in pending
            ]
            combined.update(
                outcome_checks=sorted(
                    [*retained, *response.outcome_checks],
                    key=lambda row: row.outcome_id,
                ),
                findings=[
                    *assessed.findings,
                    *(f for f in response.findings if f not in assessed.findings),
                ],
                limitations=list(
                    dict.fromkeys([*assessed.limitations, *response.limitations])
                ),
            )
            if response.verdict == "needs_attention":
                combined.update(verdict=response.verdict, summary=response.summary)
            candidate = CodeReviewAssessment.model_validate(combined)
        try:
            validate_outcome_review(candidate, outcomes, evidence.project)
        except InvalidOutcomeCitations as error:
            assessed, pending = candidate, error.issues
            raise
        assessed = candidate

    full_request = prompt(outcomes)

    def reusable(assessment: CodeReviewAssessment) -> bool:
        """Cache passing reviews with supported outcomes and no blocking findings."""
        return (
            assessment.verdict == "ready"
            and all(item.severity == "low" for item in assessment.findings)
            and all(item.status == "supported" for item in assessment.outcome_checks)
        )

    cache = None
    if cache_root is not None:
        digest = request_digest(
            full_request,
            provider,
            policy="outcome-review-v2",
            source=files_hash(evidence.project.files),
        )
        cache = cache_root / "outcome-reviews" / (digest + ".json")
        with suppress(OSError, ValueError):
            cached = CodeReviewAssessment.model_validate_json(cache.read_text())
            check_paths(cached)
            validate_outcome_review(cached, outcomes, evidence.project)
            if reusable(cached):
                return cached
    await evidence.generate(provider, full_request, validate, retry_request=retry)
    assert assessed is not None
    final = CodeReviewAssessment.model_validate(assessed.model_dump())
    if cache is not None and reusable(final):
        with suppress(OSError):
            save_snapshot(cache, final)
    return final
