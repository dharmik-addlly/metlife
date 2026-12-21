"""Read and validate the rendered requirement baseline contract before

downstream stages use its identifiers, section headings, and traceability links.
"""

import re
from collections import Counter
from collections.abc import Iterable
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
from core.v1.services.requirements.case_baseline import case_sections
from utils.v1.errors import ProviderUnavailableError

_HEADING = re.compile(
    r"(?m)^(?:#{2,3}[ \t]+)?((?:TC|REQ)-\d{3,}(?:-SC-\d{2,})?)"
    r"(?:[ \t]+·[ \t]+|:[ \t]*)([^\n]+)$"
)
_UAT_LINE = re.compile(r"(?m)^- \*\*Business UAT:\*\* [^\n]*\n?")
_CASE_FIELD = re.compile(r"(?m)^- \*\*([^*]+):\*\*[ \t]*")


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
            if audience == "business" and not uat:
                return {}  # Older baselines need the existing full-output repair path.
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


def require_acyclic_story_dependencies(stories: Iterable[RequirementOutput]) -> None:
    """Validate internal prerequisites and send defects to the scoped story repair."""
    dependencies = {
        story.requirement_id: [
            name.strip()
            for name in story.dependencies
            if re.fullmatch(r"REQ-[0-9]+", name.strip())
        ]
        for story in stories
    }
    findings: dict[str, list[ReviewFinding]] = {}

    def reject(key: str, issue: str, evidence: str) -> None:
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

    try:
        TopologicalSorter(dependencies).prepare()
    except CycleError:
        for key, targets in dependencies.items():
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
        error = QualityReviewError(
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
            )
        )
        error.item_reviews = {
            key: ScopedRepairReview(coverage=[], decision_checks=[], findings=items)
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


def require_business_views(output: TestCaseBaselineOutput) -> None:
    """Reject new AI-authored business cases without executable UAT instructions."""
    missing = [
        case.case_id
        for case in output.cases
        if case.audience == "business" and not case.business_uat
    ]
    if missing:
        _invalid(
            "Supply a business_uat projection for every business case: "
            + ", ".join(missing)
            + "."
        )
    from core.v1.services.requirements.case_baseline import has_browser_reload

    missing_reload = [
        case.case_id
        for case in output.cases
        if has_browser_reload(
            case.expected_result
            + " "
            + (
                " ".join([*case.business_uat.steps, case.business_uat.expected_result])
                if case.business_uat
                else ""
            )
        )
        and not any(has_browser_reload(step) for step in case.steps)
    ]
    if missing_reload:
        _invalid(
            "Include the required browser reload and same-record check "
            "in the executable steps: " + ", ".join(missing_reload) + "."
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
