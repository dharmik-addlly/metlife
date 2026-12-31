"""Bound a prototype correction to the evidence and implementation it affects.

Keep the full application available for changes with uncertain scope.
"""

import hashlib
import json
import re
from dataclasses import dataclass, replace

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    _candidate_locations,
    candidate_contract_id,
    candidate_pointer,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewFinding,
)
from core.v1.services.planning.validation import requirement_sections
from core.v1.services.prototype.application_revision import PrototypeApplicationRevision
from core.v1.services.prototype.revision_scope import _ScreenMarkup
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.validation import _SCREEN_SELECTOR
from core.v1.services.requirements.baseline_contract import executable_cases
from core.v1.services.requirements.case_baseline import case_sections


def application_fixes(review: ArtifactQualityReview) -> list[str]:
    """Keep each coverage failure with its explicit correction for the same control."""
    inferred = {
        (row.explanation, row.evidence, row.coverage_correction)
        for row in review.coverage
        if row.status != "covered"
    }
    groups = {}
    for finding in review.findings:
        if finding.severity not in {"blocker", "material"}:
            continue
        text = f"{finding.location}: {finding.issue}\n{finding.correction}"
        if (finding.issue, finding.evidence, finding.correction) in inferred:
            subject = COVERAGE_ID.match(finding.evidence)
            controls = set(re.findall(r"#[\w-]+", finding.issue))
            owners = [
                f
                for f in review.findings
                if subject
                and f.item_key == subject[1]
                and controls
                and controls <= set(re.findall(r"#[\w-]+", f.location))
                and f.repair_source_ids is not None
                and f.severity in {"blocker", "material"}
            ]
            if len(owners) == 1:
                owner = owners[0]
                text = f"{owner.location}: {owner.issue}\n{owner.correction}"
                # A shared selector can have more than one bug. Keep the evidence.
                groups.setdefault(text, set()).add(finding.issue)
                continue
        groups.setdefault(text, set())
    return [
        text
        + "".join(
            f"\nRelated check: {note}" for note in sorted(notes) if note not in text
        )
        for text, notes in groups.items()
    ]


def _prototype_patch_scope(
    request: AIRequest,
    feedback: list[str],
    *,
    trim: bool = True,
    repair_plan: PrototypePlan | None = None,
) -> tuple[AIRequest, set[str]]:
    """Use explicit reviewer selections, including on resumed drafts."""
    for note in reversed(feedback):
        try:
            review = ArtifactQualityReview.model_validate_json(note)
        except ValidationError:
            continue
        break
    else:
        return request, set()

    # The host adds a finding for each uncovered row. These rows still need
    # repair, but never supplied an independent source selection.
    gaps = {
        (
            row.candidate_location,
            row.explanation,
            row.evidence,
            row.coverage_correction,
        )
        for row in review.coverage
        if row.status != "covered"
    }
    decision_gaps = {
        (
            row.candidate_location,
            row.explanation,
            row.pending_decision,
            row.decision_correction,
        )
        for row in review.decision_checks
        if row.status != "consistent"
    }
    context_ids = {
        str(source.artifact_id)
        for source in request.sources
        if source.category == "context_package"
    }
    inferred = gaps | decision_gaps if context_ids else gaps
    findings = [
        f
        for f in review.findings
        if f.severity in {"blocker", "material"}
        and not (
            f.repair_source_ids is None
            and (f.location, f.issue, f.evidence, f.correction) in inferred
        )
    ]
    if repair_plan is not None:
        # A group rejection includes a host summary at /screens/i/title.
        # Its explicit finding already selected the evidence. Keep both in
        # the repair instructions and leave independent review untouched.
        owners = set()
        for f in findings:
            index = finding_screen_index(
                candidate_pointer(f.location, "PrototypePlan"), repair_plan
            )
            if index is None or f.confidence != "high" or not f.repair_source_ids:
                continue
            screen = repair_plan.screens[index]
            if f.item_key in {screen.screen_id, *screen.requirement_ids}:
                owners.add((screen.screen_id, f"/screens/{index}/title"))
        findings = [
            f
            for f in findings
            if not (
                f.item_key is None
                and f.repair_source_ids is None
                and f.confidence == "high"
                and f.severity == "material"
                and (f.evidence, f.location) in owners
            )
        ]
    if not findings or any(f.repair_source_ids is None for f in findings):
        return request, set()
    selected = {key for f in findings for key in f.repair_source_ids or ()}
    if decision_gaps:
        selected.update(context_ids)
    # Reviewers can cite the host's schema as well as uploaded artifacts.
    selected.discard(str(candidate_contract_id(request.response_schema)))
    if not selected <= {str(s.artifact_id) for s in request.sources}:
        return request, set()
    # Keep the same cache prefix even when different edits need different
    # supporting documents. Dynamic evidence still enters the exact review key.
    core = []
    extras = []
    for source in request.sources:
        if source.category in {"prototype_screen_plan", "requirement_baseline"}:
            core.append(source)
        elif str(source.artifact_id) in selected:
            extras.append(replace(source, cacheable=False))
    targets = {f.item_key for f in findings if f.item_key}
    for _, _, evidence, _ in gaps:
        match = COVERAGE_ID.match(evidence)
        if not match:
            return request, set()
        targets.add(match[1])
    scoped = replace(request, sources=(*core, *extras))
    if (
        trim
        and request.response_schema is PrototypeApplication
        and targets
        and not decision_gaps
        and all(f.item_key for f in findings)
    ):
        scoped = _prototype_requirement_evidence(scoped, targets)
    return scoped, targets


def _prototype_requirement_evidence(request: AIRequest, targets: set[str]) -> AIRequest:
    """Send complete relevant rules and their direct dependencies for local work."""
    baseline = next(
        (s for s in request.sources if s.category == "requirement_baseline"), None
    )
    if baseline is None or not isinstance(baseline.content, str):
        return request
    sections = requirement_sections(baseline.content)
    if not targets < sections.keys():
        return request

    # Retain explicit dependencies of the affected rules. In a related rule,
    # follow references in its text without recursively pulling in every
    # standalone dependency entry.
    preamble = baseline.content[: baseline.content.index(next(iter(sections.values())))]
    pending = list(targets)
    included = set(targets)
    while pending:
        key = pending.pop()
        section = sections[key]
        if key not in targets:
            section = re.sub(r"(?m)^\s*-\s+REQ-\d{3,}\s*$", "", section)
        linked = set(re.findall(r"\bREQ-\d{3,}\b", section)) & (
            sections.keys() - included
        )
        included.update(linked)
        pending.extend(linked)
    if included == sections.keys():
        return request
    # Keep project-wide headings that follow an otherwise unrelated rule.
    parts = [preamble]
    for key, text in sections.items():
        if key in included:
            parts.append(text)
            continue
        heading, _, body = text.partition("\n")
        level = len(heading) - len(heading.lstrip("#"))
        if tail := re.search(rf"(?m)^#{{1,{level}}}[ \t]+\S", body):
            parts.append(body[tail.start() :])
    # A different repair may need different rules. Keep all cacheable sources
    # ahead of the changing excerpt so the provider prefix stays reusable.
    return replace(
        request,
        sources=(
            *(s for s in request.sources if s.category == "prototype_screen_plan"),
            *(
                s
                for s in request.sources
                if s is not baseline
                and s.category != "prototype_screen_plan"
                and s.cacheable
            ),
            replace(baseline, content="".join(parts), cacheable=False),
            *(
                s
                for s in request.sources
                if s is not baseline
                and s.category != "prototype_screen_plan"
                and not s.cacheable
            ),
        ),
    )


def _one_source(request: AIRequest, category: str) -> str | None:
    """Select the single source matching the required category."""
    sources = [s.content for s in request.sources if s.category == category]
    return sources[0] if len(sources) == 1 and isinstance(sources[0], str) else None


def _linked_cases(request: AIRequest, ids: set[str]) -> AISource | None:
    """Carry the approved setup and eligibility rules for the conflicting clicks."""
    baseline = _one_source(request, "test_case_baseline")
    if not ids or not baseline:
        return None
    try:
        sections = case_sections(baseline)
    except ValueError:
        return None
    if not ids <= sections.keys():
        return None
    source = next(s for s in request.sources if s.category == "test_case_baseline")
    text = "".join(section for key, section in sections.items() if key in ids)
    return executable_cases(replace(source, content=text, cacheable=False))


def reviewed_click_corrections(
    request: AIRequest, feedback: list[str], failed: set[tuple[str, str]]
) -> tuple[list[str], AISource | None]:
    """Keep the last review's fixes for an affected action or selected record."""
    review = None
    for note in reversed(feedback):
        if note.startswith("{"):
            try:
                review = ArtifactQualityReview.model_validate_json(note)
            except ValidationError:
                continue
            break
    plan_json = _one_source(request, "prototype_screen_plan")
    if not review or not plan_json:
        return [], None
    try:
        plan = PrototypePlan.model_validate_json(plan_json)
    except ValidationError:
        return [], None
    fixes = {}
    test_ids = set()
    for number, position in sorted(failed):
        if not 1 <= int(number) <= len(plan.browser_checks):
            continue
        check = plan.browser_checks[int(number) - 1]
        if not 1 <= int(position) <= len(check.steps):
            continue
        index = int(position) - 1
        step = check.steps[index]
        if index and step.action in {"visible", "text", "item_text", "value", "count"}:
            step = check.steps[index - 1]
        if step.action != "click":
            continue
        action = re.search(r"""\[data-action=["']([\w-]+)["']\]""", step.selector)
        if not action:
            continue
        # A different screen can report a bad aggregate for this same record.
        records = set(
            re.findall(
                r"""\[data-(?!screen-)[\w-]+-id=["']([\w-]+)["']\]""", step.selector
            )
        )
        owners = set(check.screen_ids)
        for screen in plan.screens:
            if screen.screen_id in check.screen_ids:
                owners.update(screen.requirement_ids)
        for finding in review.findings:
            if finding.severity not in {"material", "blocker"}:
                continue
            if (
                finding.item_key in owners
                and action[1] in re.findall(r"[\w-]+", finding.location)
            ) or records.intersection(re.findall(r"[\w-]+", finding.issue)):
                fixes[f"{action[1]}: {finding.correction}"] = None
                test_ids.update(check.test_ids)
    return list(fixes), _linked_cases(request, test_ids)


def browser_repair_context(
    request: AIRequest, html: str, failed: set[tuple[str, str]]
) -> tuple[AIRequest, str | None]:
    """Project browser-only failures onto exact check paths and their screen markup."""
    inventory = _one_source(request, "prototype_screen_plan")
    if not inventory or not failed or request.messages:
        return request, None
    try:
        plan = PrototypePlan.model_validate_json(inventory)
        markup = _ScreenMarkup(html)
    except ValueError, AssertionError:
        return request, None
    if (
        plan.open_decisions
        or any(s.open_decisions for s in plan.screens)
        or markup.screens.keys() != {s.screen_id for s in plan.screens}
    ):
        return request, None
    checks = plan.browser_checks
    selected = set()
    for check, step in failed:
        index = int(check) - 1
        if not 0 <= index < len(checks) or not 0 < int(step) <= len(
            checks[index].steps
        ):
            return request, None
        selected.add(index)
    # Repeated controls may belong to several tests. Keep all of their checks
    # and the entire shared script, even when their screen markup is omitted.
    targets = {checks[int(c) - 1].steps[int(s) - 1].selector for c, s in failed}
    selected.update(
        index
        for index, item in enumerate(checks)
        if any(step.selector in targets for step in item.steps)
    )
    keep = {
        match[2]
        for index in selected
        for step in checks[index].steps
        if (match := _SCREEN_SELECTOR.match(step.selector.strip()))
    }
    if not keep:
        return request, None
    excerpt = screen_excerpt(markup, keep)
    if not excerpt:
        return request, None
    data = plan.model_dump(mode="json", exclude_defaults=True)
    # Retain the exact controls under test and the navigation contract for
    # other screens. The shared script stays in the excerpt for every repair.
    data["screens"] = [
        screen for screen in data["screens"] if screen["screen_id"] in keep
    ]
    data["shared_navigation"] = [
        {
            "screen_id": screen.screen_id,
            "title": screen.title,
            "route": screen.route,
            "roles": screen.roles,
            "targets": [
                action.target_screen_id
                for action in screen.interactions
                if action.target_screen_id
            ],
        }
        for screen in plan.screens
        if screen.screen_id not in keep
    ]
    required = {key for screen in data["screens"] for key in screen["requirement_ids"]}
    for key in ("coverage", "criterion_coverage"):
        if key in data:
            data[key] = [row for row in data[key] if row["requirement_id"] in required]
    if "journeys" in data:
        data["journeys"] = [
            row for row in data["journeys"] if keep.intersection(row["screen_ids"])
        ]
    data["browser_checks"] = [
        {"check_number": index + 1, **data["browser_checks"][index]}
        for index in sorted(selected)
    ]
    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(compact) >= len(inventory):
        return request, excerpt
    return replace(
        request,
        sources=tuple(
            replace(source, content=compact)
            if source.category == "prototype_screen_plan"
            else source
            for source in request.sources
        ),
    ), excerpt


def repair_markup(original: AIRequest, scoped: AIRequest, html: str) -> str | None:
    """Omit unrelated containers only when a review isolated specific UI rules."""
    baseline = _one_source(scoped, "requirement_baseline")
    inventory = _one_source(scoped, "prototype_screen_plan")
    if (
        not baseline
        or not inventory
        or baseline == _one_source(original, "requirement_baseline")
    ):
        return None
    try:
        plan = PrototypePlan.model_validate_json(inventory)
        markup = _ScreenMarkup(html)
    except ValueError, AssertionError:
        return None
    required = set(requirement_sections(baseline))
    coverage = {
        r.requirement_id: r.screen_ids
        for r in plan.coverage
        if r.disposition == "screens"
    }
    if (
        not required
        or not required < coverage.keys()
        or plan.open_decisions
        or any(s.open_decisions for s in plan.screens)
        or markup.stack
        or len(markup.screens) != len(markup.spans)
        or markup.screens.keys() != {s.screen_id for s in plan.screens}
    ):
        return None
    keep = {sid for key in required for sid in coverage[key]}
    keep.update(
        s.screen_id for s in plan.screens if required.intersection(s.requirement_ids)
    )
    if not keep or not keep < markup.screens.keys():
        return None
    return screen_excerpt(markup, keep)


def screen_excerpt(markup: _ScreenMarkup, keep: set[str]) -> str | None:
    """Retain all shared code and refuse ambiguous or nested screen boundaries."""
    if (
        markup.stack
        or len(markup.screens) != len(markup.spans)
        or not keep <= markup.screens.keys()
    ):
        return None
    html = markup.html
    parts = []
    cursor = 0
    for sid, (start, end) in zip(markup.screens, markup.spans, strict=True):
        if start < cursor:
            return None
        parts.append(html[cursor:start])
        block = markup.screens[sid]
        if sid in keep or re.search(r"<(?:script|style)\b", block, re.I):
            parts.append(block)
        else:
            parts.append(f"<!-- omitted {sid} -->")
        cursor = end
    parts.append(html[cursor:])
    excerpt = "".join(parts)
    return excerpt if len(html) - len(excerpt) >= 1024 else None


def _checked_plan(
    request: AIRequest, html: str, required: set[str]
) -> PrototypePlan | None:
    """A narrow review always needs current browser proof and complete UI rules."""
    evidence = _one_source(request, "prototype_browser_evidence")
    baseline = _one_source(request, "requirement_baseline")
    inventory = _one_source(request, "prototype_screen_plan")
    if (
        not evidence
        or not baseline
        or not inventory
        or not required <= requirement_sections(baseline).keys()
    ):
        return None
    try:
        report = json.loads(evidence)
        plan = PrototypePlan.model_validate_json(inventory)
    except ValueError:
        return None
    if (
        not isinstance(report, dict)
        or report.get("result") != "passed"
        or report.get("html_sha256") != hashlib.sha256(html.encode()).hexdigest()
        or {row.requirement_id for row in plan.coverage if row.disposition == "screens"}
        != required
        or report.get("business_checks", [])
        != [check.title for check in plan.browser_checks]
    ):
        return None
    return plan


def _changed_region(
    before: str, after: str, plan: PrototypePlan, required: set[str]
) -> tuple[str, set[str], set[str]] | None:
    """Only project a single, exact HTML region. Never join unrelated quote spans."""
    old, new = _ScreenMarkup(before), _ScreenMarkup(after)
    if old.screens.keys() != new.screens.keys() or set(new.screens) != {
        s.screen_id for s in plan.screens
    }:
        return None
    if old.shared_content() == new.shared_content():
        changed = [
            s
            for s in plan.screens
            if old.screens[s.screen_id] != new.screens[s.screen_id]
        ]
        if not changed or old.bindings != new.bindings:
            return None
        if len(changed) == 1:
            screen = changed[0]
            previous = old.screens[screen.screen_id]
            excerpt = new.screens[screen.screen_id]
            if before.partition(previous)[::2] != after.partition(excerpt)[::2]:
                return None
        else:
            # Keep one contiguous document for exact quotes. All shared code,
            # bindings and markup outside the edited screens are identical.
            if not plan.browser_checks or len(changed) == len(plan.screens):
                return None
            excerpt = after
        screen_ids = {s.screen_id for s in changed}
        affected = {key for s in changed for key in s.requirement_ids}
        affected.update(
            row.requirement_id
            for row in plan.coverage
            if screen_ids.intersection(row.screen_ids)
        )
        return excerpt, affected, screen_ids

    # A shared handler can affect every journey. Require the rendered checks
    # and prove that markup outside the single changed script stayed identical.
    if not plan.browser_checks:
        return None
    if len(old.executable) != len(new.executable):
        return None
    changed = [
        (a, b) for a, b in zip(old.executable, new.executable, strict=True) if a != b
    ]
    if len(changed) != 1:
        return None
    original, script = changed[0]
    if (
        not original.lower().startswith("<script")
        or before.count(original) != 1
        or after.count(script) != 1
        or original.partition(">")[0] != script.partition(">")[0]
        or before.partition(original)[::2] != after.partition(script)[::2]
    ):
        return None
    # Unchanged helpers may interact with the edited handler. Keep the entire
    # document for multiple scripts or roles and recheck every requirement.
    scripts = sum(block.lower().startswith("<script") for block in new.executable)
    roles = {role for screen in plan.screens for role in screen.roles}
    return (script if scripts == 1 and len(roles) == 1 else after), required, set()


@dataclass(frozen=True)
class ApplicationRejection:
    """A complete set of verified claims, bound to the exact rejected application."""

    base: PrototypeApplication
    review: ArtifactQualityReview

    def focused_review(
        self,
        request: AIRequest,
        output: PrototypeApplication,
        revision: PrototypeApplicationRevision,
        required: set[str],
    ) -> tuple[AIRequest, PrototypeApplication, set[str], str] | None:
        """Limit review to a small patch with verified requirement coverage."""
        if (
            any(row.status != "consistent" for row in self.review.decision_checks)
            or not self.review.findings
            or not revision.edits
            or sum(len(e.old_text) + len(e.new_text) for e in revision.edits)
            > min(65536, len(self.base.html) // 2)
        ):
            return None
        scoped, targets = _prototype_patch_scope(
            request, [self.review.model_dump_json()], trim=False
        )
        if not targets:
            return None
        plan = _checked_plan(request, output.html, required)
        if plan is None:
            return None
        region = _changed_region(self.base.html, output.html, plan, required)
        if not region:
            return None
        excerpt, affected, changed_screens = region
        if screen_keys := targets - required:
            # A group can cite its assigned screen instead of a requirement.
            # Only local markup with unchanged bindings proves that ownership.
            # Recheck all mapped requirements, including coverage-only links.
            if not screen_keys <= changed_screens or not affected:
                return None
            for finding in self.review.findings:
                if finding.item_key not in screen_keys:
                    continue
                named = set(re.findall(r"\bSCR-\d+\b", finding.location))
                if named != {finding.item_key} or finding.confidence != "high":
                    return None
            targets = targets - screen_keys
        if len(excerpt) < 100 or not targets <= affected <= required:
            return None

        # A global finding or decision may touch any handler. Recheck all UI
        # requirements with complete HTML and keep the recorded answers visible.
        shared = affected == required
        pending = bool(
            plan.open_decisions or any(s.open_decisions for s in plan.screens)
        )
        if pending:
            # An unresolved decision can affect any screen. Never inherit a
            # verdict here. Recheck every requirement against the full source
            # set, including the plan's open decisions and current browser proof.
            if not shared or not self.review.decision_checks:
                return None
            scoped = request
            excerpt = output.html
        # _prototype_patch_scope already rejected unknown source selections.
        # Its inferred coverage gaps have no item_key but are bound by targets.
        if self.review.decision_checks or any(
            not f.item_key and f.repair_source_ids is not None
            for f in self.review.findings
        ):
            if not shared:
                return None
            excerpt = output.html

        # Carry forward only covered claims whose exact proof survives the edit.
        covered = set()
        extra_claims = []
        for row in self.review.coverage:
            match = COVERAGE_ID.match(row.evidence)
            if not match or match[1] not in required:
                if (
                    not shared
                    or row.status != "covered"
                    or (match and match[1].startswith("REQ-"))
                ):
                    return None
                extra_claims.append(row.evidence)
                continue
            covered.add(match[1])
            if match[1] not in affected and (
                row.status != "covered"
                or not row.candidate_quote
                or row.candidate_quote not in output.html
            ):
                return None
        if covered != required:
            return None
        # Keep test fixtures and owner decisions for shared behavior. Source
        # selection from the reviewer takes precedence over these defaults.
        keep = {"prototype_browser_evidence"}
        changed_screens = {
            s.screen_id
            for s in plan.screens
            if affected.intersection(s.requirement_ids)
        }
        if shared:
            keep.update({"context_package", "test_case_baseline", "business_rules"})
        supplemental = tuple(
            executable_cases(s)
            for s in request.sources
            if (
                s.category in keep
                or (
                    s.category == "prototype_viewport"
                    and (shared or s.display_name.rsplit("-", 1)[0] in changed_screens)
                )
            )
            and s not in scoped.sources
        )
        scoped = _prototype_requirement_evidence(scoped, affected)
        if self.review.decision_checks or extra_claims:
            claims = {
                "previous_decisions_to_recheck": [
                    d.pending_decision for d in self.review.decision_checks
                ],
                "additional_claims_to_recheck": extra_claims,
            }
            excerpt = output.html
            scoped = replace(
                scoped,
                messages=(
                    *scoped.messages,
                    AIMessage("user", json.dumps(claims, ensure_ascii=False)),
                ),
            )
        scoped = replace(
            scoped,
            sources=(*scoped.sources, *supplemental),
            messages=(
                *scoped.messages,
                AIMessage("user", revision.model_dump_json(include={"edits"})),
            ),
        )
        focus = render_prompt(
            "interactive_prototype/drafting_messages",
            "application_patch_review",
        )
        return scoped, PrototypeApplication(html=excerpt), affected, focus


def patch_review_options(options: dict, affected: set[str], required: set[str]) -> dict:
    """Use normal reasoning for local corrections and full depth for shared paths."""
    if (
        affected < required
        and len(affected) <= 2
        and gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "high"
    ):
        return {**options, "thinking_level": gemini_config.GEMINI_THINKING_LEVEL}
    return options


def combine_patch_findings(
    previous: ArtifactQualityReview,
    latest: ArtifactQualityReview,
    affected: set[str],
    required: set[str],
) -> ArtifactQualityReview | None:
    """Carry intact evidence into a second correction, never a passing verdict."""
    # Only the exact, validated subset can replace old claims. A new issue
    # outside the supplied evidence needs an independent complete review.
    if any(f.item_key and f.item_key not in affected for f in latest.findings):
        return None
    if affected != required and any(
        f.item_key is None and f.repair_source_ids is not None for f in latest.findings
    ):
        return None
    changed = set()
    for row in latest.coverage:
        match = COVERAGE_ID.match(row.evidence)
        if not match or match[1] not in affected:
            return None
        changed.add(match[1])
    if changed != affected:
        return None
    untouched = []
    for row in previous.coverage:
        match = COVERAGE_ID.match(row.evidence)
        if not match or match[1] not in required:
            return None
        if match[1] in affected:
            continue
        if row.status != "covered" or not row.candidate_quote:
            return None
        untouched.append(row)
    # A shared decision cannot disappear when the reviewer narrows the scope.
    if not {d.pending_decision for d in previous.decision_checks} <= {
        d.pending_decision for d in latest.decision_checks
    }:
        return None
    return latest.model_copy(update={"coverage": [*latest.coverage, *untouched]})


def recurring_repair(
    previous: ApplicationRejection | None, review: ArtifactQualityReview
) -> list[str]:
    """Change repair strategy when a requirement fails again."""
    if not previous:
        return []
    owners = {f.item_key for f in previous.review.findings if f.item_key}
    repeated = owners.intersection(f.item_key for f in review.findings)
    if not repeated:
        return []
    return [
        render_prompt(
            "interactive_prototype/draft_cache_messages",
            "recurring_repair",
            owners=", ".join(sorted(repeated)),
        )
    ]


def _plan_changes(base: PrototypePlan, plan: PrototypePlan) -> dict[str, set[str]]:
    """Never inherit verdicts across changed journeys, identities or policies."""
    local = {"screens", "coverage", "browser_checks"}
    if base.model_dump(exclude=local) != plan.model_dump(exclude=local):
        return {}
    if len(base.browser_checks) > len(plan.browser_checks):
        return {}
    if [s.screen_id for s in base.screens] != [s.screen_id for s in plan.screens]:
        return {}
    changes = {}
    for i, (old, new) in enumerate(zip(base.screens, plan.screens, strict=True)):
        if old == new:
            continue
        local_fields = {"title", "purpose", "fields", "interactions", "states"}
        if old.model_dump(exclude=local_fields) != new.model_dump(exclude=local_fields):
            return {}
        changes[f"/screens/{i}"] = set(new.requirement_ids) | {
            row.requirement_id
            for row in plan.coverage
            if new.screen_id in row.screen_ids
        }
    if len(base.coverage) != len(plan.coverage):
        return {}
    for i, (old, new) in enumerate(zip(base.coverage, plan.coverage, strict=True)):
        if old == new:
            continue
        if old.model_dump(exclude={"rationale"}) != new.model_dump(
            exclude={"rationale"}
        ):
            return {}
        changes[f"/coverage/{i}"] = {new.requirement_id}
    for i, check in enumerate(plan.browser_checks):
        if i >= len(base.browser_checks) or base.browser_checks[i] != check:
            changes[f"/browser_checks/{i}"] = set()
    return changes


def finding_screen_index(location: str, plan: PrototypePlan) -> int | None:
    """Resolve one screen, checking an explicit label against its actual index."""
    label = re.fullmatch(r"(SCR-\d+)\s+\(([^()]+)\)", location)
    if label:
        location = label[2]
    paths = re.split(r"\s+and\s+|,\s*", location)
    indices = set()
    for path in paths:
        match = re.fullmatch(r"/screens/([0-9]{1,6})(?:/[\w-]+)*", path)
        if not match:
            return None
        indices.add(int(match[1]))
    if len(indices) != 1:
        return None
    index = indices.pop()
    if index >= len(plan.screens) or (
        label and label[1] != plan.screens[index].screen_id
    ):
        return None
    return index


def omitted_screen_fixes(
    base: PrototypePlan, plan: PrototypePlan, review: ArtifactQualityReview
) -> list[ReviewFinding]:
    """Find explicit repair targets still untouched by a partial screen-plan edit."""
    if [s.screen_id for s in base.screens] != [s.screen_id for s in plan.screens]:
        return []
    guidance_only = (
        base.design_guidance != plan.design_guidance
        and base.model_copy(update={"design_guidance": plan.design_guidance}) == plan
    )
    if not guidance_only and base.screens == plan.screens:
        return []
    missing = []
    check_owners = {row.requirement_id for row in base.coverage}
    checks_unchanged = base.browser_checks == plan.browser_checks
    for finding in review.findings:
        if (
            finding.severity == "minor"
            or finding.confidence != "high"
            or finding.repair_source_ids is None
        ):
            continue
        location = candidate_pointer(finding.location, "PrototypePlan")
        # A screen-only edit cannot strengthen a missing step assertion.
        # A new or altered check could prove it elsewhere. Leave that call
        # to the independent review, which still checks the combined patch.
        if checks_unchanged and (
            step := re.fullmatch(
                r"/browser_checks/([0-9]{1,6})/steps/([0-9]{1,6})", location
            )
        ):
            index, position = int(step[1]), int(step[2])
            if index >= len(base.browser_checks):
                continue
            check = base.browser_checks[index]
            if position < len(check.steps) and any(
                screen.screen_id in check.screen_ids
                and finding.item_key in screen.requirement_ids
                for screen in base.screens
            ):
                missing.append(finding)
            continue
        # A changed interaction or journey can repair a state or navigation
        # finding elsewhere. The broader targets are conclusive only when
        # the patch exclusively edited presentation guidance.
        if guidance_only and finding.item_key in check_owners:
            check = re.fullmatch(r"/browser_checks(?:/([0-9]{1,6}))?", location)
            if check and (check[1] is None or int(check[1]) < len(base.browser_checks)):
                missing.append(finding)
                continue
        index = finding_screen_index(location, base)
        if index is None:
            continue
        screen = base.screens[index]
        if finding.item_key not in {screen.screen_id, *screen.requirement_ids}:
            continue
        if guidance_only and location in {
            f"/screens/{index}",
            f"/screens/{index}/states",
        }:
            missing.append(finding)
            continue
        control = re.search(r"/(fields|interactions)\)?$", location)
        if control and getattr(screen, control[1]) == getattr(
            plan.screens[index], control[1]
        ):
            missing.append(finding)
    return missing


def plan_patch_review(
    request: AIRequest,
    base: PrototypePlan,
    plan: PrototypePlan,
    history: list[str],
    required: set[str],
) -> tuple[AIRequest, PrototypePlan, set[str], str] | None:
    """Reuse only unchanged proof from a complete, explicitly scoped review."""
    changes = _plan_changes(base, plan)
    if not changes or not history or not required:
        return None
    try:
        review = ArtifactQualityReview.model_validate_json(history[-1])
    except ValidationError:
        return None
    if any(row.status != "consistent" for row in review.decision_checks):
        return None
    if any(
        not f.item_key
        for f in review.findings
        if f.severity in {"blocker", "material"} and f.repair_source_ids is not None
    ):
        return None
    scoped, targets = _prototype_patch_scope(request, [history[-1]])
    if not targets:
        return None
    if screens := targets - required:
        # A local review sometimes cites its screen key. Resolve it against
        # the unchanged inventory and the actual edit, never the path alone.
        bound = set()
        for finding in review.findings:
            if finding.item_key not in screens:
                continue
            index = finding_screen_index(finding.location, plan)
            if (
                index is None
                or not changes.get(f"/screens/{index}")
                or plan.screens[index].screen_id != finding.item_key
                or finding.confidence != "high"
            ):
                return None
            bound.add(finding.item_key)
        if bound != screens:
            return None
        targets -= screens
    checks_changed = any(path.startswith("/browser_checks/") for path in changes)
    for path, owners in changes.items():
        if not owners:
            owners.update(
                f.item_key
                for f in review.findings
                if f.item_key in required
                and (f.location == path or f.location.startswith(path + "/"))
            )
        if not owners and path.startswith("/browser_checks/"):
            # A browser check may span screens and have no stable owner.
            # Keep all obligations even when a screen was also patched.
            owners.update(required)
        if not owners or not owners <= required:
            return None
        targets.update(owners)

    old = _candidate_locations(base.model_dump())
    new = _candidate_locations(plan.model_dump())
    covered = set()
    for row in review.coverage:
        match = COVERAGE_ID.match(row.evidence)
        if not match or match[1] not in required:
            return None
        owner = match[1]
        covered.add(owner)
        path = candidate_pointer(row.candidate_location, "PrototypePlan")
        if (
            row.status != "covered"
            or not row.candidate_quote
            or not isinstance(old.get(path), str)
            or row.candidate_quote not in old[path]
            or old[path] != new.get(path)
        ):
            targets.add(owner)
    if covered != required or (targets == required and not checks_changed):
        return None
    # Keep the full plan, shared decisions and executable cases so the reviewer
    # can follow related journeys and detect cross-screen regressions.
    shared = tuple(
        executable_cases(s)
        for s in request.sources
        if s.category
        in {"context_package", "test_case_baseline", "implementation_plan"}
        and s not in scoped.sources
    )
    scoped = _prototype_requirement_evidence(scoped, targets)
    context = replace(scoped, sources=(*scoped.sources, *shared))
    focus = render_prompt(
        "interactive_prototype/drafting_messages",
        "plan_patch_review",
        paths=", ".join(sorted(changes)),
    )
    return context, plan, targets, focus
