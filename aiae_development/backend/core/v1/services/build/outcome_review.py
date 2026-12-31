"""Define structured findings from build outcome review so each assessment can

be traced back to an observable criterion and the evidence checked.
"""

import hashlib
import json
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Self, TypedDict

from pydantic import Field, create_model, model_validator
from pydantic.json_schema import SkipJsonSchema

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.schemas import TestCaseBaselineOutput
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.coding_contracts import SourceRead
from core.v1.services.build.coding_tools import read_source
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildProject,
    BuildReview,
    TaskBuildExecution,
)
from core.v1.services.build.source_evidence import INLINE_SOURCE_BUDGET, SourceEvidence
from core.v1.services.build.structured_generation import request_digest
from core.v1.services.build.validation import files_hash
from core.v1.services.data_design.evidence import pack_rows
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    saved_cases,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.services.requirements.rendering import RequirementsRenderer
from model.api.v1.code_change import (
    BuildOutcomeCheck,
    CodeReviewAssessment,
    CodeReviewFinding,
)
from utils.v1.errors import ProviderUnavailableError


class Outcome(TypedDict):
    """Represent one observable build-review criterion and its finding."""

    criterion: str
    paths: list[str]


def open_repair_outcomes(
    reviews: tuple[BuildReview, ...],
    project: BuildProject,
    outcomes: dict[str, Outcome] | None = None,
) -> dict[str, Outcome]:
    """Carry material findings until a later review supplies resolution evidence."""
    pending: dict[str, Outcome] = {}
    current_hash = files_hash(project.files) if reviews else None
    sources = {file.path: file.content for file in project.files}
    paths = [path for path in sources if _implementation_path(path)]
    test_paths = [path for path in sources if _developer_test_path(path)]
    for review in reviews:
        reported = set()
        for finding in review.assessment.findings:
            if finding.severity not in {"medium", "high"}:
                continue
            # An unsupported repair outcome produces a normal review finding.
            # Keep its original obligation instead of nesting the same defect.
            if (key := finding.evidence.partition(":")[0]) in pending:
                reported.add(key)
                continue
            # The host already requires every approved outcome in this pass.
            # Its mechanically generated missing-outcome finding adds no new
            # obligation. Retain all independently worded source findings.
            original = (outcomes or {}).get(finding.evidence.partition(":")[0])
            if (
                original
                and finding.recommendation
                == (
                    "Implement and verify the approved outcome: "
                    + original["criterion"]
                )[:1200]
            ):
                continue
            # Key by path and normalized evidence so re-worded recommendations
            # or severity changes update the same obligation instead of snowballing.
            key = (
                "REPAIR-"
                + hashlib.sha256(
                    json.dumps(
                        [finding.path, " ".join(finding.evidence.split()).lower()]
                    ).encode()
                ).hexdigest()[:16]
            )
            test_finding = _developer_test_path(finding.path)
            proof = (
                "Cite current developer test source exercising the requested behavior "
                "and asserting the effect. A passing report alone is insufficient."
                if test_finding
                else "Cite current implementation that resolves it, including indirect "
                "fixes or removal of the faulty path. An unrelated edit or passing "
                "test alone does not close this finding."
            )
            pending[key] = Outcome(
                criterion=(
                    f"Verify resolution of the earlier {finding.severity} finding in "
                    f"{finding.path}. Evidence: {finding.evidence}\n"
                    f"Required correction: {finding.recommendation}\n{proof}"
                ),
                paths=test_paths if test_finding else paths,
            )
            reported.add(key)
        for row in review.assessment.outcome_checks:
            if (
                review.project_sha256 == current_hash
                and row.outcome_id in pending
                and row.path in pending[row.outcome_id]["paths"]
                and row.outcome_id not in reported
                and row.status == "supported"
                and row.quote
                and row.quote in sources.get(row.path, "")
            ):
                pending.pop(row.outcome_id, None)
    return pending


class _ReviewCitation(BuildOutcomeCheck, from_attributes=True):
    """Ask for a bounded span and persist the original inclusive line contract."""

    # Internal revalidation receives canonical rows, including previous reviews.
    # Only line_start and line_count are advertised to the provider.
    line_start: int | None = Field(default=None, ge=1, strict=True)
    line_end: SkipJsonSchema[int | None] = Field(default=None, ge=1, strict=True)
    line_count: int | None = Field(default=None, ge=1, le=12, strict=True, exclude=True)

    @model_validator(mode="after")
    def inclusive_end(self) -> Self:
        """Translate the stated span exactly, leaving file bounds to source checks."""
        if self.line_count is not None:
            if self.line_start is None or self.line_end is not None:
                raise ValueError("A line count requires only a starting line.")
            self.line_end = self.line_start + self.line_count - 1
            self.line_count = None
        return self


_REVIEW_SCHEMA = create_model(
    CodeReviewAssessment.__name__,
    __base__=CodeReviewAssessment,
    outcome_checks=(list[_ReviewCitation], Field(default_factory=list)),
)


def _developer_test_path(path: str) -> bool:
    """Recognize executable developer tests in the candidate project."""
    return path.rpartition(".")[2] in {"py", "js", "jsx", "ts", "tsx"} and (
        path.rsplit("/", 1)[-1].startswith("test_")
        or any(marker in path for marker in (".test.", ".spec."))
        or any(part in {"tests", "test", "__tests__"} for part in path.split("/"))
    )


def _implementation_path(path: str) -> bool:
    """Restrict application evidence to implementation files."""
    return (
        path.rpartition(".")[2]
        in {"py", "js", "jsx", "ts", "tsx", "css", "html", "sql"}
        and path != "prototype.html"
        and not _developer_test_path(path)
    )


def link_task_edits(
    project: BuildProject,
    baseline: BuildProject,
    task_id: str,
    protected_paths: frozenset[str],
) -> BuildProject:
    """Include changed application files in an existing task's review scope."""
    task = next((item for item in project.tasks if item.task_id == task_id), None)
    if task is None:
        return project
    prior = {file.path: file.content for file in baseline.files}
    excluded = protected_paths.union(task.paths)
    added = sorted(
        file.path
        for file in project.files
        if file.path not in excluded
        and _implementation_path(file.path)
        and prior.get(file.path) != file.content
    )
    if not added:
        return project
    linked = task.model_copy(update={"paths": [*task.paths, *added]})
    return project.model_copy(
        update={"tasks": [linked if item is task else item for item in project.tasks]}
    )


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
    paths = {
        task.task_id: [path for path in task.paths if not _developer_test_path(path)]
        for task in project.tasks
    }
    if scope and scope.mode == "implementation" and scope.task_id not in paths:
        # The controller is reviewing inherited source before assigning its files
        # to this task. Supported outcomes must cite the actual application files.
        paths[scope.task_id] = [
            file.path for file in project.files if _implementation_path(file.path)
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
        or any(item.severity != "low" for item in assessment.findings)
    ):
        return {}
    flagged_paths = {item.path for item in assessment.findings}
    retained = {
        row.outcome_id: row.model_copy(deep=True)
        for row in assessment.outcome_checks
        if row.outcome_id in basis
        and row.path not in flagged_paths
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
    sources = {file.path: file.content for file in project.files}
    # High blockers or path-grounded medium defects may go straight to repair.
    # Unanchored medium complaints cannot bypass complete outcome verification.
    if (
        assessment.verdict != "ready"
        and not assessment.outcome_checks
        and any(
            item.severity == "high"
            or (
                item.severity == "medium"
                and item.path in sources
                and bool(item.evidence.strip())
            )
            for item in assessment.findings
        )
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
    # The retry includes one issue for every pending ID. Repeating the full
    # missing list in each issue made an incomplete assessment quadratic.
    invalid = {key: f"Missing: {[key]}" for key in missing}
    numbered: dict[str, list[str]] = {}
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
                if item.path not in numbered:
                    numbered[item.path] = source.splitlines(keepends=True)
                lines = numbered[item.path]
                first = item.line_start
                last = item.line_end if item.line_end is not None else first
                if first is None or last is None:
                    reason = "Missing start."
                elif last < first:
                    reason = "Reversed range."
                elif first < 1 or last > len(lines):
                    reason = "Outside file."
                elif last - first >= 12:
                    reason = "Range exceeds 12 lines."
                else:
                    reason = ""
                if reason:
                    invalid[key] = (
                        f"{key}: {item.path} has {len(lines)} lines. {reason} "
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
            finding = CodeReviewFinding(
                path=path,
                severity="medium",
                evidence=f"{key}: {item.rationale}"[:1200],
                recommendation=(
                    "Implement and verify the approved outcome: "
                    + outcomes[key]["criterion"]
                )[:1200],
            )
            # Citation retries can revalidate retained outcomes. One copy per
            # finding leaves room for distinct defects in the bounded list.
            if finding not in assessment.findings:
                assessment.findings.append(finding)


def _outcome_catalog(
    catalog: dict[str, Outcome],
) -> tuple[dict[str, list[str]], dict[str, dict[str, str]]]:
    """Send each distinct set of allowed files once, including on citation retries."""
    groups = {}
    rows = {}
    for key, outcome in catalog.items():
        group = groups.setdefault(tuple(outcome["paths"]), f"P{len(groups) + 1}")
        rows[key] = {"criterion": outcome["criterion"], "path_group": group}
    return {group: list(paths) for paths, group in groups.items()}, rows


def compact_review_json(text: str) -> str:
    """Share repeated field names in the checked review's own typed records."""
    packed = json.dumps(
        pack_rows(json.loads(text)), ensure_ascii=False, separators=(",", ":")
    )
    return packed if len(packed.encode()) < len(text.encode()) else text


def delta_sources(
    sources: tuple[AISource, ...],
    current: set[str],
    executed: set[str],
) -> tuple[AISource, ...]:
    """Keep task checks verbatim and every prior check inline on a runtime delta."""
    if not current or not current < executed:
        return sources
    cases = [s for s in sources if s.category == "test_case_baseline"]
    if len(cases) != 1 or not isinstance(cases[0].content, str):
        return sources
    text = cases[0].content
    if not text.startswith("## TC-"):
        return sources
    try:
        sections = case_sections(text)
        if sections.keys() != executed:
            return sources
        prior = {k: body for k, body in sections.items() if k not in current}
        rows = saved_cases("".join(prior.values()))
        if rows.keys() != prior.keys():
            return sources
        # Only canonical rows round-trip. Preserve legacy text, extra controls
        # and any evidence the typed case renderer does not represent.
        rendered = RequirementsRenderer.test_cases(
            TestCaseBaselineOutput(cases=list(rows.values())),
            {key for row in rows.values() for key in row.requirement_ids},
            {key for row in rows.values() for key in row.scenario_ids},
        )
        restored = case_sections(rendered.markdown)
        if any(
            restored[key].rstrip("\n") != body.rstrip("\n")
            for key, body in prior.items()
        ):
            return sources
    except KeyError, ValueError, ProviderUnavailableError:
        return sources
    packed = "".join(body for key, body in sections.items() if key in current)
    packed += "\nRegression cases in column order:\n" + json.dumps(
        pack_rows([row.model_dump(mode="json") for row in rows.values()]),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(packed.encode()) >= len(text.encode()):
        return sources
    return tuple(
        replace(source, content=packed)
        if source is cases[0]
        else compact_scenario_rows(source)
        for source in sources
    )


def _range_repair(
    request: AIRequest,
    evidence: SourceEvidence,
    assessment: CodeReviewAssessment,
    catalog: dict[str, Outcome],
) -> AIRequest:
    """Repair invalid citations using only their criteria and current source."""
    rows = [row for row in assessment.outcome_checks if row.outcome_id in catalog]
    if len(rows) != len(catalog) or {row.outcome_id for row in rows} != catalog.keys():
        return request
    if any(row.status != "supported" for row in rows):
        return request
    allowed = {path for outcome in catalog.values() for path in outcome["paths"]}
    files = [
        f
        for f in evidence.project.files
        if f.path in allowed and f.path not in evidence.preserved and f.content.strip()
    ]
    if not files:
        return request
    anchored = all(
        row.line_start is not None
        and row.path in catalog[row.outcome_id]["paths"]
        and row.path not in evidence.preserved
        and evidence.line_counts.get(row.path)
        for row in rows
    )
    if not anchored and sum(len(f.content) for f in files) > INLINE_SOURCE_BUDGET:
        return request
    if anchored and (
        not evidence.inline_source or len(evidence.inline_source) > INLINE_SOURCE_BUDGET
    ):
        cited = {row.path for row in rows}
        files = [f for f in files if f.path in cited]
    if sum(len(f.content) for f in files) > INLINE_SOURCE_BUDGET:
        # A misplaced range in a large file should not replay the entire
        # assessment. The reviewer can still read any other allowed lines.
        anchors = dict.fromkeys(
            (row.path, max(1, min(row.line_start, evidence.line_counts[row.path]) - 16))
            for row in rows
        )
        excerpts = []
        remaining = INLINE_SOURCE_BUDGET
        next_line: dict[str, int] = {}
        for path, start in sorted(anchors):
            # Adjacent citations often have overlapping 48-line windows.
            # Skip only lines actually returned, respecting read_source's cap.
            first = max(start, next_line.get(path, 1))
            if first >= start + 48 or first > evidence.line_counts[path]:
                continue
            page = read_source(
                evidence.project,
                SourceRead(path=path, start_line=first, line_count=start + 48 - first),
            )
            if not page.get("partial_line"):
                next_line[path] = page.get("next_start_line", page["total_lines"] + 1)
            remaining -= len(page["text"])
            if remaining < 0:
                return request
            excerpts.append(page)
        source = json.dumps(
            {"excerpts": excerpts}, ensure_ascii=False, separators=(",", ":")
        )
    else:
        snapshot = evidence.project.model_copy(
            update={"files": files, "tasks": [], "limitations": []}
        )
        source = prompt_project(snapshot, number_lines=True)
    message = render_prompt(
        "build/model_generation_messages",
        "citation_file",
        prior=json.dumps([row.model_dump(exclude={"quote"}) for row in rows]),
        source=source,
    )
    return replace(
        request,
        sources=(),
        messages=(AIMessage(role="user", text=message), request.messages[-1]),
        system_instruction=render_prompt(
            "build/model_generation_messages", "citation_only"
        ),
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
        groups, rows = _outcome_catalog(catalog)
        message = render_prompt(
            "build/model_generation_messages",
            "review_build_outcomes",
            path_groups=json.dumps(groups, ensure_ascii=False),
            outcome_catalog=json.dumps(rows, ensure_ascii=False),
        )
        return replace(
            request,
            response_schema=_REVIEW_SCHEMA,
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
        catalog = {key: outcomes[key] for key in pending}
        scoped = prompt(catalog, "\n" + instruction)
        if isinstance(error, InvalidOutcomeCitations) and assessed is not None:
            return _range_repair(scoped, evidence, assessed, catalog)
        return scoped

    def validate(response: CodeReviewAssessment) -> None:
        """Keep prior findings and validate every row against the same candidate."""
        nonlocal assessed, pending
        check_paths(response)
        candidate = response
        if pending:
            if assessed is None:
                raise RuntimeError("No prior assessment for the citation repair.")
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
            policy="outcome-review-v3",
            source=files_hash(evidence.project.files),
        )
        cache = cache_root / "outcome-reviews" / (digest + ".json")
        with suppress(OSError, ValueError):
            cached = CodeReviewAssessment.model_validate_json(cache.read_text())
            check_paths(cached)
            validate_outcome_review(cached, outcomes, evidence.project)
            if reusable(cached):
                return cached
    await evidence.generate(
        provider,
        full_request,
        validate,
        retry_request=retry,
        lookup_cache=cache.with_suffix(".reads.json") if cache else None,
    )
    if assessed is None:
        raise RuntimeError("Source review returned no validated assessment.")
    final = CodeReviewAssessment.model_validate(assessed.model_dump())
    if cache is not None and reusable(final):
        with suppress(OSError):
            save_snapshot(cache, final)
    return final
