"""Read and validate the rendered requirement baseline contract before

downstream stages use its identifiers, section headings, and traceability links.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import replace
from datetime import datetime, timedelta
from graphlib import CycleError, TopologicalSorter

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
    ReviewFinding,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    BusinessUATView,
    RequirementOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
    TestCaseRetirement,
    TestCaseRevisionOutput,
)
from core.v1.services.requirements.case_baseline import (
    case_sections,
    has_browser_reload,
)
from utils.v1.errors import ProviderUnavailableError

_HEADING = re.compile(
    r"(?m)^(?:#{2,3}[ \t]+)?((?:TC|REQ)-\d{3,}(?:-SC-\d{2,})?)"
    r"(?:[ \t]+·[ \t]+|:[ \t]*)([^\n]+)$"
)
_UAT_LINE = re.compile(r"(?m)^- \*\*Business UAT:\*\* [^\n]*\n?")
_CASE_FIELD = re.compile(r"(?m)^- \*\*([^*]+):\*\*[ \t]*")


def executable_cases(source: AISource) -> AISource:
    """Draft from executable cases. Review still sees the business walkthrough."""
    if source.category != "test_case_baseline" or not isinstance(source.content, str):
        return source
    # Only drop the display copy in a fully rendered, structured case.
    text = re.sub(
        r"(?m)^- \*\*Business UAT:\*\* \{[^\n]+\}\n"
        r"(?=- \*\*Preconditions:\*\*\n(?:(?!^#)[^\n]*\n)*?"
        r"^- \*\*Steps:\*\*\n\d+\. )",
        "",
        source.content,
    )
    return replace(source, content=text) if text != source.content else source


def _shared_scenarios(part: str) -> str:
    """Preserve decisions and sensitive controls in unassigned stories."""
    sections = re.split(r"(?m)(?=^### REQ-\d+-SC-\d+ · )", part)
    if len(sections) == 1 and "decision_required" not in part:
        # Older baselines use a single unnumbered acceptance block.
        intro, marker, body = part.partition("### Acceptance scenarios\n")
        return (
            intro
            + marker
            + re.sub(
                r"(?m)^- \*\*(?:Coverage rationale|Given|When|Then):\*\* [^\n]*\n?",
                "",
                body,
            )
        )
    for index, scenario in enumerate(sections[1:], 1):
        if "decision_required" in scenario or re.match(
            r"### REQ-\d+-SC-\d+ · (Consent|Permission|Recovery) · ", scenario
        ):
            continue
        sections[index] = re.sub(
            r"(?m)^- \*\*(?:Coverage rationale|Given|When|Then):\*\* [^\n]*\n?",
            "",
            scenario,
        )
    return "".join(sections)


_SCENARIO = re.compile(
    r"(?m)^### (REQ-\d{3,}-SC-\d{2,} · [^\n]+)\n\n"
    r"- \*\*Coverage status:\*\* ([^\n]+)\n"
    r"- \*\*Coverage rationale:\*\* ([^\n]+)\n"
    r"- \*\*Given:\*\* ([^\n]+)\n"
    r"- \*\*When:\*\* ([^\n]+)\n"
    r"- \*\*Then:\*\* ([^\n]+)(?=\Z|\n(?:#|\n|- \*\*Exclusions:\*\*|\Z))"
)


def scenario_conditions(markdown: str) -> Iterator[tuple[str, str, str, str]]:
    """Read complete Given, When and Then clauses from canonical approved cases."""
    for row in _SCENARIO.finditer(markdown):
        yield row[1].partition(" · ")[0], row[4], row[5], row[6]


def compact_scenario_rows(source: AISource, *, keep_headings: bool = False) -> AISource:
    """Share field names on prompt copies. Preserve headings for later scoping."""
    text = source.content
    if (
        source.category != "requirement_baseline"
        or not isinstance(text, str)
        or not text.startswith("# Requirement Story Baseline\n")
    ):
        return source

    def row(match: re.Match[str]) -> str:
        """Keep the exact order and contents of each matched scenario."""
        fields = match.groups()
        prefix = ""
        if keep_headings:
            prefix = f"### {fields[0]}\n"
            fields = fields[1:]
        return prefix + json.dumps(fields, ensure_ascii=False, separators=(",", ":"))

    legend = (
        "Scenario rows contain "
        + ("" if keep_headings else "heading, ")
        + "Coverage status, Coverage rationale, Given, When, Then.\n"
    )
    compact, count = _SCENARIO.subn(row, text)
    if not count or len(legend) + len(compact) >= len(text):
        return source
    heading, _, body = compact.partition("\n")
    return replace(source, content=heading + "\n" + legend + body)


def pack_review_scenarios(source: AISource) -> AISource:
    """Share unanimous status across packed scenarios without losing any clause."""
    compact = compact_scenario_rows(source, keep_headings=True)
    if compact.category != "requirement_baseline" or not isinstance(
        compact.content, str
    ):
        return compact
    legend = (
        "Scenario rows contain Coverage status, Coverage rationale, Given, When, Then."
    )
    if (
        not compact.content.startswith(f"# Requirement Story Baseline\n{legend}\n")
        or compact.content.count(legend) != 1
    ):
        return compact
    # Keep per-row labels on mixed, incomplete or legacy baselines.
    heading = r"(?m)^### REQ-\d+-SC-\d+\b"
    text, count = re.subn(
        heading + r'[^\n]+\n\["specified",',
        lambda match: match[0].removesuffix('"specified",'),
        compact.content,
    )
    if count < 16 or count != len(re.findall(heading, compact.content)):
        return compact
    return replace(
        compact,
        content=text.replace(
            legend,
            "All scenario rows have Coverage status specified. "
            "Columns: Coverage rationale, Given, When, Then.",
        ),
    )


def scope_scenarios(
    sources: tuple[AISource, ...],
    owners: set[str],
    *,
    instructions_only: bool = False,
    assigned: set[str] | None = None,
) -> tuple[AISource, ...]:
    """Keep linked rules for generation. Local wording edits need only their owners."""
    primary = [s for s in sources if s.category == "requirement_baseline"]
    if len(primary) != 1 or not owners or not isinstance(primary[0].content, str):
        return sources
    source = primary[0]
    index_data = source.evidence_index
    if index_data and index_data.sections and index_data.matches(source.content):
        sections_by_start = index_data.sections
        parts = [source.content[: sections_by_start[0].start]]
        parts.extend(source.content[row.start : row.end] for row in sections_by_start)
    else:
        index_data = None
        parts = re.split(r"(?m)(?=^## )", source.content)
    if parts[0].strip() != "# Requirement Story Baseline":
        return sources
    sections = {}
    dependencies = {}
    keep = set(owners)
    shared = set()
    for i, part in enumerate(parts):
        if not (match := re.match(r"## (REQ-\d{3,}) · ", part)):
            continue
        key = match[1]
        if key in sections or part.count("### Acceptance scenarios\n") != 1:
            return sources
        sections[key] = part
        row = index_data.sections[i - 1] if index_data and i else None
        if row and row.owner != key:
            return sources
        if row:
            dependencies[key] = row.dependencies
        is_shared = (
            row.shared
            if row
            else not re.search(r"(?m)^- \*\*Type:\*\* (functional|business)$", part)
        )
        if is_shared:
            shared.add(key)
    if instructions_only and owners <= sections.keys():
        text = "".join(
            part
            for part in parts
            if not (match := re.match(r"## (REQ-\d{3,}) · ", part))
            or match[1] in owners
        )
        return (replace(source, content=text, cacheable=False),)
    pending = list(keep)
    while pending:
        current = pending.pop()
        if current not in sections:
            return sources
        refs = set(
            dependencies.get(current)
            or re.findall(r"\bREQ-\d{3,}\b", sections[current])
        )
        pending.extend(refs - keep)
        keep.update(refs)
    # Preserve shared controls without recursively pulling every story that
    # depends on one. Rules, exclusions and unresolved decisions stay visible.
    references = {}
    if assigned is not None:
        references = (
            index_data.scenario_counts
            if index_data
            else Counter(re.findall(r"\bREQ-\d+-SC-\d+\b", source.content))
        )
    for index, part in enumerate(parts):
        match = re.match(r"## (REQ-\d{3,}) · ", part)
        if (
            match
            and assigned is not None
            and match[1] in keep
            and match[1] not in shared
        ):
            # Keep the full rules, dependencies and outcomes for linked
            # stories. Only routine, standalone scenarios can omit setup.
            def sibling(row: re.Match[str]) -> str:
                """Keep linked scenarios intact and retain routine outcomes."""
                key, _, category = row[1].partition(" · ")
                if (
                    key in assigned
                    or row[2] != "specified"
                    or not category.startswith(
                        ("Positive · ", "Negative · ", "Boundary · ", "Edge · ")
                    )
                    or references.get(key) != 1
                    or re.search(r"\bREQ-\d+-SC-\d+\b", row[0].partition("\n")[2])
                ):
                    return row[0]
                return f"### {row[1]}\n\n- **Then:** {row[6]}"

            parts[index] = _SCENARIO.sub(sibling, part)
        elif match and match[1] not in keep | shared:
            parts[index] = _shared_scenarios(part)
    return tuple(
        replace(s, content="".join(parts)) if s is source else s for s in sources
    )


def scenario_heading_ids(markdown: str, requirement_id: str) -> tuple[str, ...]:
    """Read declared acceptance scenarios owned by this story, in document order."""
    prefix = f"{requirement_id}-SC-"
    return tuple(
        match[1]
        for match in _HEADING.finditer(markdown)
        if match[0].startswith("#") and match[1].startswith(prefix)
    )


def saved_cases(markdown: str) -> dict[str, TestCaseOutput]:
    """Rehydrate the rendered cases so a revision sends only its changes."""
    parsed = {}
    try:
        for key, section in case_sections(markdown).items():
            heading, _, body = section.partition("\n")
            fields = _CASE_FIELD.split(body)[1:]
            values = dict(zip(fields[::2], map(str.strip, fields[1::2]), strict=True))
            uat = values.get("Business UAT")
            audience = values["Audience"]
            parsed[key] = TestCaseOutput(
                case_id=key,
                title=heading.split(" · ", 1)[1],
                requirement_ids=values["Requirements"].split(", "),
                scenario_ids=values["Scenarios"].split(", "),
                category=values["Category"],
                mandatory=values["Mandatory"] == "Yes",
                audience=audience,
                business_workflow=values.get("Business workflow"),
                business_uat=BusinessUATView.model_validate_json(uat) if uat else None,
                preconditions=(
                    re.split(r"\n- ", values["Preconditions"].removeprefix("- "))
                    if values["Preconditions"] != "- None recorded"
                    else []
                ),
                steps=re.split(r"(?m)^\d+\. ", values["Steps"])[1:],
                expected_result=values["Expected result"],
            )
            parsed[key].steps = [step.removesuffix("\n") for step in parsed[key].steps]
    except KeyError, IndexError, ValidationError, ValueError:
        return {}
    return parsed


def saved_case_retirements(markdown: str) -> list[TestCaseRetirement]:
    """Read the migration notes saved before the active test cases."""
    header = re.split(r"(?m)^## TC-", markdown, maxsplit=1)[0]
    return [
        TestCaseRetirement(
            prior_case_id=old, replacement_case_id=new or None, reason=reason
        )
        for old, new, reason in re.findall(
            r"(?m)^- (TC-[0-9]{3,}) (?:replaced by (TC-[0-9]{3,})|retired)\. (.+)$",
            header,
        )
    ]


def merge_case_revision(
    prior: dict[str, TestCaseOutput], edits: TestCaseRevisionOutput
) -> TestCaseBaselineOutput:
    """Apply explicit edits, preserving every untouched case verbatim in substance."""
    changes = {case.case_id: case for case in edits.cases}
    retired = {entry.prior_case_id for entry in edits.retirements}
    if len(changes) != len(edits.cases):
        _invalid("Return each changed or new case ID only once.")
    if retired & changes.keys():
        _invalid("A retired case cannot also be returned in cases.")
    if not changes and not retired:
        _invalid("Return the requested case changes or retirements.")
    merged = {
        key: changes.pop(key, case) for key, case in prior.items() if key not in retired
    }
    if not merged and not changes:
        _invalid("A revised baseline must keep at least one acceptance test.")
    return TestCaseBaselineOutput(
        cases=[*merged.values(), *changes.values()], retirements=edits.retirements
    )


def _invalid(detail: str) -> None:
    """Produce a provider error with the exact requirement contract violation."""
    error = ProviderUnavailableError("provider_invalid_response")
    error.detail = detail
    raise error


class DependencyReview(ScopedRepairReview):
    """Only local prerequisite checks can request a link-only correction."""


class StoryDependencyError(QualityReviewError):
    """Distinguish malformed links from a graph that still needs cycle repair."""

    validation_locations = ("requirements.dependencies",)

    def __init__(
        self,
        review: ArtifactQualityReview,
        invalid_rows: set[str],
        *,
        circular: bool,
    ) -> None:
        """Retain the invalid baseline rows alongside their review findings."""
        super().__init__(review)
        self.invalid_rows = invalid_rows
        self.message = (
            "Some stories depend on each other in a loop. "
            "Retry to check which stories must be implemented first."
            if circular
            else "Some stories have missing or repeated prerequisite IDs. "
            "Retry to correct the story links."
        )
        self.args = (self.message,)


def is_internal_dependency(value: str) -> bool:
    """Separate story links from external prerequisites."""
    return re.fullmatch(r"REQ-[0-9]+", value.strip()) is not None


def require_acyclic_story_dependencies(stories: Iterable[RequirementOutput]) -> None:
    """Validate internal prerequisites and send defects to the scoped story repair."""
    dependencies = {
        story.requirement_id: [
            name.strip() for name in story.dependencies if is_internal_dependency(name)
        ]
        for story in stories
    }
    findings: dict[str, list[ReviewFinding]] = {}

    def reject(key: str, issue: str, evidence: str) -> None:
        """Record an invalid dependency on the story that must be repaired."""
        findings.setdefault(key, []).append(
            ReviewFinding(
                item_key=key,
                location=f"{key}.dependencies",
                issue=issue,
                evidence=evidence,
                correction=(
                    "Keep only real implementation prerequisites. Put runtime "
                    "transitions and later consumers in behavior or scenarios."
                ),
                severity="material",
                confidence="high",
            )
        )

    for key, targets in dependencies.items():
        unknown = sorted(set(targets) - dependencies.keys())
        if unknown:
            reject(
                key,
                "Internal prerequisite IDs are absent from the baseline.",
                ", ".join(unknown),
            )
        repeated = sorted(
            target for target, count in Counter(targets).items() if count > 1
        )
        if repeated:
            reject(key, "Internal prerequisite IDs repeat.", ", ".join(repeated))

    invalid_rows = set(findings)
    circular = False
    try:
        TopologicalSorter(dependencies).prepare()
    except CycleError:
        circular = True
        for key, targets in dependencies.items():
            if key in targets:
                invalid_rows.add(key)
            pending = [(target, (key, target)) for target in dict.fromkeys(targets)]
            seen = set()
            while pending:
                target, chain = pending.pop()
                if target == key:
                    reject(
                        key,
                        "Circular requirement prerequisites prevent build ordering.",
                        " depends on ".join(chain),
                    )
                    break
                if target in seen:
                    continue
                seen.add(target)
                pending.extend(
                    (prerequisite, (*chain, prerequisite))
                    for prerequisite in dependencies.get(target, ())
                )

    if findings:
        error = StoryDependencyError(
            ArtifactQualityReview(
                coverage=[
                    CoverageCheck(
                        evidence="Declared internal requirement prerequisites",
                        candidate_location="/requirements",
                        status="conflict",
                        explanation="The prerequisite graph has invalid links.",
                    )
                ],
                decision_checks=[],
                findings=[finding for story in findings.values() for finding in story],
            ),
            invalid_rows,
            circular=circular,
        )
        error.item_reviews = {
            key: DependencyReview(coverage=[], decision_checks=[], findings=items)
            for key, items in findings.items()
        }
        raise error


def context_has_no_open_items(sources: Iterable[AISource]) -> bool:
    """Read the open-item classification saved by the Context Package renderer."""
    context = next(
        (source for source in sources if source.category == "context_package"), None
    )
    return (
        context is not None
        and isinstance(context.content, str)
        and not any(
            line.startswith("- **Open item:** ")
            for line in context.content.splitlines()
        )
    )


def require_no_new_owner_decisions(
    *, has_open_questions: bool = False, stories: Iterable[RequirementOutput] = ()
) -> None:
    """Keep a closed Context from acquiring a new owner dependency in Requirements."""
    if has_open_questions or any(
        any(
            detail.status == "decision_required"
            for detail in story.implementation_details
        )
        or any(
            scenario.coverage_status == "decision_required"
            for scenario in story.acceptance_scenarios
        )
        for story in stories
    ):
        _invalid(
            "The approved Context Package records no open owner decisions. Remove new "
            "open questions and owner dependencies. Verify the evidenced outcomes "
            "without inventing rules or testing unspecified parameters. Leave routine "
            "engineering choices to solution design."
        )


class CaseInstructionReview(ScopedRepairReview):
    """A local instruction defect cannot change case identity or approved coverage."""


def require_instruction_patch(
    original: dict[str, TestCaseOutput],
    output: TestCaseBaselineOutput,
    *,
    require_reload: bool = True,
) -> None:
    """Keep existing business assertions and the exact set of cases on local repair."""
    if {case.case_id for case in output.cases} != original.keys():
        _invalid("Keep exactly the supplied case IDs.")
    for case in output.cases:
        prior = original[case.case_id]
        allowed = {"steps"} if prior.business_uat else {"steps", "business_uat"}
        if case.model_dump(exclude=allowed) != prior.model_dump(exclude=allowed):
            _invalid(f"{case.case_id}: change only steps or a missing business view.")
    require_business_views(output, require_reload=require_reload)


def case_instruction_issues(
    output: TestCaseBaselineOutput,
    *,
    require_reload: bool = True,
) -> dict[str, CaseInstructionReview]:
    """Collect instruction defects together so only the affected cases are repaired."""
    reviews = {}
    for case in output.cases:
        uat = case.business_uat
        expected = [case.expected_result]
        if uat:
            expected.extend([*uat.steps, uat.expected_result])
        issues = []
        if case.audience == "business" and not uat:
            issues.append("Supply a business_uat view for the existing business case.")
        if (
            require_reload
            and any(map(has_browser_reload, expected))
            and not any(map(has_browser_reload, case.steps))
        ):
            issues.append(
                "Include the required browser reload and same-record check "
                "in the executable steps."
            )
        if not issues:
            continue
        finding = ReviewFinding(
            item_key=case.case_id,
            location=case.case_id,
            issue=" ".join(issues),
            evidence="The executable case must agree with its business view.",
            correction="Add the missing instruction only. Preserve existing "
            "business views, outcomes, ownership and all other fields.",
            severity="material",
            confidence="high",
            repair_source_ids=[],
        )
        reviews[case.case_id] = CaseInstructionReview(
            coverage=[], decision_checks=[], findings=[finding]
        )
    return reviews


def require_business_views(
    output: TestCaseBaselineOutput,
    *,
    require_reload: bool = True,
) -> None:
    """Enforce the same checks on final, resumed and revised cases."""
    if reviews := case_instruction_issues(output, require_reload=require_reload):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = " ".join(
            f"{key}: {review.findings[0].issue}" for key, review in reviews.items()
        )
        error.item_reviews = reviews
        raise error


def _reminder_window_issue(case: TestCaseOutput) -> str | None:
    """Match fixed clocks and named recipients only for explicitly in-window setups."""
    setup = "\n".join(case.preconditions)
    if not re.search(r"\bwithin\b[^.\n]*\b(?:reminder|notification)\b", setup, re.I):
        return None
    clock = re.findall(r"\bclock\b[^\n]*?(\d{4}-\d\d-\d\dT[^\s,;)]+)", setup, re.I)
    if len(clock) != 1:
        return None
    stamps = re.findall(
        r"\bassigned to\s+([\w.@-]+),\s*due[_ ]date\s*(?:=|:|is|of)?\s*"
        r"(\d{4}-\d\d-\d\dT[^\s,;)]+)",
        setup,
        re.I,
    )
    text = "\n".join([setup, *case.steps])
    leads = re.findall(
        r"([\w.@-]+)\s*\((\d{1,6})\s*(minutes?|hours?|days?)\)", text, re.I
    )
    if not stamps or not leads:
        return None
    for actor, due in stamps:
        windows = {
            timedelta(**{unit.lower().rstrip("s") + "s": int(amount)})
            for name, amount, unit in leads
            if name.casefold() == actor.casefold()
        }
        if len(windows) != 1:
            continue
        try:
            fixed = datetime.fromisoformat(clock[0].rstrip("."))
            deadline = datetime.fromisoformat(due.rstrip("."))
            interval = deadline - fixed
        except ValueError, TypeError:
            continue
        window = windows.pop()
        if interval < timedelta(0) or interval > window:
            return (
                f"{actor} has a due time {due} outside the {window} reminder window "
                f"at {clock[0].rstrip('.')}. Correct the setup and any linked "
                "retry key together."
            )
    return None


def approved_optional_scenarios(approved: str) -> set[str]:
    """Only explicit markings on the approved story can exempt a scenario."""
    optional = set()
    for section in re.split(r"(?m)(?=^#{2,3} )", approved):
        if not (match := re.match(r"^### (REQ-\d+-SC-\d+)\b", section)):
            continue
        if re.search(
            r"(?im)^- \*\*(?:Mandatory:\*\* No|Test obligation:\*\* optional)\s*$",
            section,
        ):
            optional.add(match[1])
    return optional


def case_on_hold(case: TestCaseOutput) -> bool:
    """Recognize blocked and post-deployment prerequisites."""
    return any(
        p.lstrip().lower().startswith(("blocked until:", "post-deployment:"))
        for p in case.preconditions
    )


def _missing_owner_status_checks(
    active: list[TestCaseOutput], approved: str
) -> set[str]:
    """Find an untested operation under an explicit owner-only management rule."""
    sections = _sections(approved)
    covered = set()
    missing = {}
    for case in active:
        if case.category != "permission" or len(case.requirement_ids) != 1:
            continue
        owner = case.requirement_ids[0]
        story = sections.get(owner, ("", ""))[1]
        if not re.search(
            r"\bmanage only [^.\n]+\b(?:own|owned by)\b", story, re.I
        ) or not re.search(
            r"\b(?:change|toggle|update) (?:its |the )?status\b", story, re.I
        ):
            continue
        steps = " ".join(case.steps)
        if not re.search(
            r"\b(?:another user|other user|user [A-Z]'s|another owner)\b",
            " ".join([case.title, *case.preconditions, steps]),
            re.I,
        ):
            continue
        if re.search(
            r"\b(?:change|set|update|toggle|modify|patch)\b[^.\n]*"
            r"\bstatus\b(?!\s+code\b)|\bmark\b[^.\n]*\bas\b",
            steps,
            re.I,
        ):
            covered.add(owner)
        elif re.search(r"\b(?:update|edit|modify)\b", steps, re.I):
            missing.setdefault(owner, case.case_id)
    return {case_id for owner, case_id in missing.items() if owner not in covered}


class CasePolicyReview(ScopedRepairReview):
    """A deterministic case defect must be corrected before independent review."""


def enforce_case_policy(
    baseline: TestCaseBaselineOutput,
    approved: str,
    scenarios: set[str],
) -> TestCaseBaselineOutput:
    """Require executable proof unless the approved scenario allows deferral."""
    optional = approved_optional_scenarios(approved)
    active = [case for case in baseline.cases if not case_on_hold(case)]
    required = scenarios - optional
    covered = {key for case in active if case.mandatory for key in case.scenario_ids}
    pending = required - covered
    promoted = set()
    # A single existing case may prove several scenarios with the same setup.
    for case in sorted(
        active, key=lambda c: (-len(pending.intersection(c.scenario_ids)), c.case_id)
    ):
        if pending.intersection(case.scenario_ids):
            promoted.add(case.case_id)
            pending.difference_update(case.scenario_ids)
    # A blocked case must remain visible for a decision. Never promote it to
    # executable proof or ask the generator to choose an unresolved business rule.
    if pending - {k for case in baseline.cases for k in case.scenario_ids}:
        _invalid("Supply test cases for every approved scenario.")
    errors = {}
    missing_status = _missing_owner_status_checks(active, approved)
    for case in active:
        issue = _reminder_window_issue(case)
        correction = "Use a consistent reminder time and retry key."
        evidence = "Due and lead times conflict with the fixed clock."
        if case.case_id in missing_status:
            evidence = "The approved story restricts status changes to the owner."
            issue = "The owner-only management rule also covers status changes."
            correction = (
                "Attempt the status change as the other user, assert the denial, "
                "and confirm the original status as the owner. Keep existing checks."
            )
        if issue:
            errors[case.case_id] = CasePolicyReview(
                coverage=[],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        item_key=case.case_id,
                        location=case.case_id,
                        issue=issue,
                        evidence=evidence,
                        correction=correction,
                        confidence="high",
                        severity="material",
                        repair_source_ids=[],
                    )
                ],
            )
    if errors:
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = " ".join(
            f"{key}: {item.findings[0].issue}" for key, item in errors.items()
        )
        error.item_reviews = errors
        raise error
    if not promoted:
        return baseline
    return baseline.model_copy(
        update={
            "cases": [
                case.model_copy(update={"mandatory": True})
                if case.case_id in promoted
                else case
                for case in baseline.cases
            ]
        }
    )


def historical_ids(rows: list[tuple[str, str | None]]) -> set[str]:
    """Retain the identities present in stored work-item revisions."""
    return {key for key, _ in rows} | {
        match[1]
        for key, criteria in rows
        if key.startswith("REQ-")
        for match in _HEADING.finditer(criteria or "")
        if "-SC-" in match[1]
    }


def _sections(markdown: str) -> dict[str, tuple[str, str]]:
    """Split the artifact into named sections without changing their content."""
    matches = list(_HEADING.finditer(markdown))
    return {
        match[1]: (
            match[2],
            markdown[
                match.end() : matches[i + 1].start() if i + 1 < len(matches) else None
            ],
        )
        for i, match in enumerate(matches)
    }


def _identity(key: str, section: tuple[str, str]) -> tuple[str, ...]:
    """Read the identifier and title from one baseline section."""
    title, text = section
    if not key.startswith("TC-"):
        # Titles can stay the same during refinements and identify an unchanged
        # proof even when an optional field or the order of sections changes.
        owner = key.partition("-SC-")[0] if "-SC-" in key else "REQ"
        return owner, " ".join(title.casefold().split())
    facts = re.split(
        r"(?m)^- \*\*(?:Preconditions|Steps|Expected result):\*\*",
        _UAT_LINE.sub("", text),
    )
    if len(facts) == 1:
        return "legacy TC", " ".join(title.casefold().split()), " ".join(text.split())
    links = _links(text)
    return (
        key[:2],
        *links,
        *(" ".join(part.split()) for part in facts[1:]),
    )


def _links(text: str) -> tuple[str, ...]:
    """Extract the requirement or scenario identifiers linked from a section."""
    lines = re.findall(r"(?m)^- \*\*(?:Requirements|Scenarios):\*\* ([^\n]+)", text)
    return tuple(
        sorted(
            {
                key
                for line in lines
                for key in re.findall(r"\bREQ-\d{3,}(?:-SC-\d{2,})?\b", line)
            }
        )
    )


def require_revision_identity(previous: str, current: str, retired: set[str]) -> None:
    """Protect carried-forward identities and disallow reassigning old case links."""
    prior, draft = _sections(previous), _sections(current)
    old_by_identity: dict[tuple[str, ...], list[str]] = {}
    for key, section in prior.items():
        old_by_identity.setdefault(_identity(key, section), []).append(key)
    problems = []
    for key, section in draft.items():
        prior_keys = old_by_identity.get(_identity(key, section), [])
        if len(prior_keys) == 1 and key not in prior_keys:
            problems.append(
                f"Keep {prior_keys[0]} for its unchanged proof or story, not {key}."
            )
        if key in retired and key not in prior:
            problems.append(
                f"{key} was retired. Assign a new ID above the historical IDs."
            )
        if key.startswith("TC-") and key in prior:
            old_links, new_links = _links(prior[key][1]), _links(section[1])
            if old_links and old_links != new_links:
                problems.append(
                    f"{key} belongs to {', '.join(old_links)}. "
                    "A case with different coverage needs a new ID."
                )
    if problems:
        _invalid(" ".join(problems))


def highest_case_number(keys: Iterable[str]) -> int:
    """Return the allocation floor for the supplied acceptance inventory."""
    return max((int(key[3:]) for key in keys if key.startswith("TC-")), default=0)


def require_case_revision(
    previous: str, current: str, history: set[str], output: TestCaseBaselineOutput
) -> None:
    """Account for every old ID and reserve retained IDs for the same outcome."""
    before, after = case_sections(previous), case_sections(current)
    removed = before.keys() - after.keys()
    additions = after.keys() - before.keys()
    retired_ids = [entry.prior_case_id for entry in output.retirements]
    if len(retired_ids) != len(set(retired_ids)) or set(retired_ids) != removed:
        _invalid(
            "Account for exactly these removed case IDs in retirements: "
            + (", ".join(sorted(removed)) or "none")
            + "."
        )
    high_water = highest_case_number(set(before) | history)
    if any(int(key[3:]) <= high_water for key in additions):
        _invalid(f"New case IDs must be above TC-{high_water:03d}.")
    for entry in output.retirements:
        if not entry.reason.strip():
            _invalid(f"Explain the change to {entry.prior_case_id}.")
        if entry.replacement_case_id:
            if entry.replacement_case_id not in additions:
                _invalid(f"{entry.prior_case_id} must point to a new replacement ID.")
        elif any(
            _links(before[entry.prior_case_id]) == _links(after[key])
            for key in additions
        ):
            _invalid(f"Link the replacement for {entry.prior_case_id} explicitly.")
    for key in before.keys() & after.keys():
        original = re.split(r"(?m)^- \*\*Expected result:\*\*", before[key], maxsplit=1)
        revised = re.split(r"(?m)^- \*\*Expected result:\*\*", after[key], maxsplit=1)
        if (
            len(original) == len(revised) == 2
            and original[1].split() != revised[1].split()
        ):
            _invalid(
                f"Keep the approved expected result for {key} "
                "or replace it with a new ID."
            )
