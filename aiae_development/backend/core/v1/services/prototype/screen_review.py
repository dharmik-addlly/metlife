"""Review detailed screen behavior independently of the complete shared contract.

Group results can veto a shared pass. They never replace the whole application's
requirement coverage or authorize a change outside the reviewed screens.
"""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from hashlib import sha256
from itertools import batched
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewFinding,
)
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    compact_review_mapping,
    indexed_flow_prompt,
    packed_evidence,
)
from core.v1.services.data_design.schemas import DataFlowDesign
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.prototype.patch_review import (
    _one_source,
    _prototype_requirement_evidence,
    application_fixes,
    finding_screen_index,
    screen_excerpt,
)
from core.v1.services.prototype.revision_scope import _ScreenMarkup
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.validation import browser_outcome_hints
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    executable_cases,
)
from core.v1.services.requirements.case_baseline import (
    case_requirement_links,
    case_sections,
)
from core.v1.services.requirements.case_design import (
    case_design_sources,
    owner_scenarios,
)
from core.v1.storage.artifact_storage import ArtifactStorage

GROUP_PROMPT = render_prompt(
    "interactive_prototype/drafting_messages", "screen_group_review"
)
SHARED_PROMPT = render_prompt(
    "interactive_prototype/drafting_messages", "screen_shared_review"
)
_HTML_REVIEW_SCOPE = render_prompt(
    "interactive_prototype/drafting_messages", "offline_review_scope"
)
SHARED_HTML_PROMPT = (
    SHARED_PROMPT
    + "\n"
    + _HTML_REVIEW_SCOPE
    + "\n"
    + render_prompt("interactive_prototype/drafting_messages", "screen_shared_handlers")
)
_REVIEW_INPUTS = {"requirement_baseline", *deliverable_inputs("html_prototype")}


def _local_browser_report(source: AISource, document_hash: str) -> AISource:
    """Verify the full receipt before projecting observations to an excerpt."""
    if (
        source.category != "prototype_browser_evidence"
        or source.display_name != "navigation-check.json"
        or not isinstance(source.content, str)
        or source.artifact_id != uuid5(NAMESPACE_URL, source.content)
    ):
        return source
    try:
        report = json.loads(source.content)
    except ValueError:
        return source
    if (
        not isinstance(report, dict)
        or report.get("result") != "passed"
        or report.get("html_sha256") != document_hash
    ):
        return source
    del report["html_sha256"]
    content = json.dumps(report)
    return replace(source, content=content, artifact_id=uuid5(NAMESPACE_URL, content))


def _relevant_layout(source: AISource, screens: set[str]) -> bool:
    """Keep an observation intact for its owners and the full shared review."""
    if source.category != "prototype_layout" or not isinstance(source.content, str):
        return True
    measured = set(re.findall(r'"(SCR-[0-9]{3,8})-(?:320|390|1440)"', source.content))
    return not measured or not measured.isdisjoint(screens)


def _local_cases(source: AISource, targets: set[str]) -> AISource:
    """Keep complete linked cases. Ambiguous legacy baselines remain intact."""
    source = executable_cases(source)
    if source.category != "test_case_baseline" or not isinstance(source.content, str):
        return source
    try:
        links = case_requirement_links(source.content)
        sections = case_sections(source.content)
    except ValueError:
        return source
    if not links:
        return source
    selected = [text for key, text in sections.items() if targets & links[key]]
    if not selected or len(selected) == len(sections):
        return source
    prefix = source.content[: source.content.index(next(iter(sections.values())))]
    return replace(source, content=prefix + "".join(selected), cacheable=False)


def review_source(source: AISource) -> AISource:
    """Compact approved evidence only after resolving screen and case ownership."""
    if source.category == "requirement_baseline":
        return compact_scenario_rows(source, keep_headings=True)
    if source.category == "data_flow_design":
        return _local_review_flow(source, source)
    if source.category != "prototype_screen_plan" or not isinstance(
        source.content, str
    ):
        return compact_review_mapping(source)
    try:
        # Only the host's canonical serialization is safe to turn into tables.
        plan = PrototypePlan.model_validate_json(source.content)
        if plan.model_dump_json(exclude_defaults=True) != source.content:
            return source
        text = packed_evidence(json.loads(source.content))
    except ValueError, RecursionError:
        return source
    if len(text.encode()) >= len(source.content.encode()):
        return source
    return replace(source, content=text)


def _local_review_flow(source: AISource, packed: AISource) -> AISource:
    """Index repeated citations on a verified slice, keeping all workflow views."""
    if (
        source.category != "data_flow_design"
        or not isinstance(source.content, str)
        or not isinstance(packed.content, str)
    ):
        return packed
    try:
        graph = DataFlowDesign.model_validate_json(source.content)
        if graph.model_dump(mode="json") != json.loads(source.content):
            return packed
        text = indexed_flow_prompt(graph, tables=True)
    except ValueError, RecursionError:
        return packed
    if len(text.encode()) >= len(packed.content.encode()):
        return packed
    return replace(packed, content=text)


def screen_evidence(
    request: AIRequest,
    targets: set[str],
    designs: tuple[AISource, ...] = (),
    *,
    for_review: bool = False,
) -> AIRequest:
    """Keep linked rules and cases for local work and all sources for shared review."""
    scoped = _prototype_requirement_evidence(request, targets)
    # Table packing changes the JSON schema. Select linked paths on the original
    # approved artifacts, then pack only the selected rows. Never add sources
    # absent from this request or replace its complete shared review evidence.
    originals = {
        (s.artifact_id, s.category): s
        for s in designs
        if s.category
        in {
            "data_flow_design",
            "data_mapping_feasibility",
            "entity_relationship_design",
            "architecture_design",
        }
    }
    raw = tuple(originals.get((s.artifact_id, s.category), s) for s in scoped.sources)
    selected = case_design_sources(
        raw, targets, required_scenarios=owner_scenarios(request.sources, targets)
    )
    sources = (
        scoped.sources
        if selected is raw
        else compact_flow_sources(
            selected, include_flow=True, include_er=True, index_citations=True
        )
    )
    if for_review and selected is not raw:
        sources = tuple(
            _local_review_flow(s, packed)
            for s, packed in zip(selected, sources, strict=True)
        )
    return replace(scoped, sources=tuple(_local_cases(s, targets) for s in sources))


def _screen_repairs(
    review: ArtifactQualityReview, plan: PrototypePlan
) -> list[ReviewFinding]:
    """Keep the source selections when adding a failed screen's coverage summary.

    A group verdict is keyed by screen. Its explicit findings can name the
    screen or a rule unique to it in this group. Preserve the full requirement
    baseline, every correction and every selected supplement. An unassigned
    gap, an uncertain reviewer or a shared rule alone needs the full request.
    """
    group = {row.evidence for row in review.coverage}
    owners = {
        s.screen_id: set(s.requirement_ids)
        for s in plan.screens
        if s.screen_id in group
    }
    if not owners or owners.keys() != group:
        return review.findings
    gaps = {
        (r.evidence, r.candidate_location, r.explanation, r.coverage_correction)
        for r in review.coverage
        if r.status != "covered"
    }
    if not gaps:
        return review.findings
    summaries = []
    assigned = set()
    selected = set()
    for i, f in enumerate(review.findings):
        if f.severity == "minor":
            continue
        if (
            f.item_key is None
            and f.repair_source_ids is None
            and (f.evidence, f.location, f.issue, f.correction) in gaps
        ):
            summaries.append(i)
            continue
        if f.confidence != "high" or f.repair_source_ids is None:
            return review.findings
        selected.update(f.repair_source_ids)
        matches = [
            sid
            for sid, rules in owners.items()
            if f.item_key == sid or f.item_key in rules
        ]
        if len(matches) == 1:
            assigned.add(matches[0])
    if not summaries or any(key not in assigned for key, *_ in gaps):
        return review.findings
    result = review.findings.copy()
    for i in summaries:
        # A screen key cannot be treated as a checked requirement, so this
        # changes patch input only. The full independent review still runs.
        result[i] = result[i].model_copy(
            update={
                "item_key": result[i].evidence,
                "repair_source_ids": sorted(selected),
            }
        )
    return result


def _labelled_owner(
    finding: ReviewFinding, review: ArtifactQualityReview, plan: PrototypePlan
) -> int | None:
    """Route a descriptive location only with a matching bound screen gap."""
    if finding.confidence != "high" or not finding.item_key:
        return None
    label = re.fullmatch(
        r"(SCR-\d+)\s+\((/screens/[0-9]{1,6})/[^()]+\)(?: at /[\w/-]+)?",
        finding.location,
    )
    if not label:
        return None
    index = finding_screen_index(label[2], plan)
    if index is None or plan.screens[index].screen_id != label[1]:
        return None
    # Reviewers sometimes list multiple subfields with ranges and commentary.
    # They may identify the reminder's owner, never a patch path or a verdict.
    for path in re.findall(r"/[^\s,()]+", finding.location):
        if not re.fullmatch(rf"/screens/{index}(?:/[\w-]+)+(?:\.\.[0-9]+)?\??", path):
            return None
    if not any(
        gap.evidence == label[1]
        and gap.location == f"/screens/{index}/title"
        and gap.item_key is None
        and gap.repair_source_ids is None
        and gap.severity == "material"
        and gap.confidence == "high"
        for gap in review.findings
    ):
        return None
    return index


def plan_checklist_screens(
    plan: object, prior: object, history: list[str]
) -> set[str] | None:
    """Locate an exclusively screen-local repair reminder in a stable inventory."""
    if not isinstance(plan, PrototypePlan) or len(history) != 1:
        return None
    ids = [s.screen_id for s in plan.screens]
    if (
        not isinstance(prior, PrototypePlan)
        or [s.screen_id for s in prior.screens] != ids
    ):
        return None
    try:
        review = ArtifactQualityReview.model_validate_json(history[0])
    except ValidationError:
        return None
    if any(d.status != "consistent" for d in review.decision_checks):
        return None
    targets = set()
    reminders = []
    # Keep the shared review complete. An unrelated screen group can reuse
    # its exact successful input when every gap has a verified screen owner.
    for row in review.coverage:
        if row.status == "covered":
            continue
        index = finding_screen_index(row.candidate_location, plan)
        owner = COVERAGE_ID.match(row.evidence)
        if index is None or not owner:
            return None
        screen = plan.screens[index]
        if owner[1] not in screen.requirement_ids:
            return None
        targets.add(screen.screen_id)
        reminders.append(row.model_dump_json())
    for finding in review.findings:
        if finding.severity == "minor":
            continue
        index = finding_screen_index(finding.location, plan)
        if index is None:
            index = _labelled_owner(finding, review, plan)
        if index is None:
            return None
        screen = plan.screens[index]
        if finding.item_key and finding.item_key not in {
            screen.screen_id,
            *screen.requirement_ids,
        }:
            return None
        targets.add(screen.screen_id)
        reminders.append(finding.model_dump_json())
    # A correction can also name a second screen by pointer alone.
    text = "\n".join(reminders)
    if re.search(
        r"/(?:browser_checks|journeys|coverage|criterion_coverage|open_decisions)\b",
        text,
    ):
        return None
    for path in re.findall(r"/screens/[\w-]*", text):
        other = finding_screen_index(path, plan)
        if other is None:
            return None
        targets.add(ids[other])
    targets.update(re.findall(r"\bSCR-\d+\b", text))
    return targets if targets and targets <= set(ids) else None


def _local_reminders(
    request: AIRequest,
    prior: ArtifactQualityReview,
    omitted: set[str],
    subjects: set[str],
) -> AIRequest:
    """Keep the shared checklist intact and scope only the host's last reminder."""
    if not omitted or not request.messages:
        return request

    def reminder(review: ArtifactQualityReview) -> str:
        """Reproduce the exact host checklist before replacing it."""
        return render_prompt(
            "shared/quality_review_messages",
            "previous_findings",
            findings="\n".join(application_fixes(review)),
        )

    last = request.messages[-1]
    if last.text != reminder(prior):
        # User feedback and extra structural or browser failures stay verbatim.
        return request
    local = []
    for finding in prior.findings:
        if (
            finding.item_key in omitted
            and finding.confidence == "high"
            and finding.repair_source_ids is not None
        ):
            text = " ".join(
                (finding.location, finding.issue, finding.evidence, finding.correction)
            )
            if not any(key in text for key in subjects):
                continue
        local.append(finding)
    if len(local) == len(prior.findings):
        return request
    messages = request.messages[:-1]
    if any(f.severity != "minor" for f in local):
        note = reminder(prior.model_copy(update={"findings": local}))
        messages = (*messages, replace(last, text=note))
    return replace(request, messages=messages)


async def review_screens(
    provider: AIProvider,
    request: AIRequest,
    output: PrototypePlan | PrototypeApplication,
    storage: ArtifactStorage | None,
    usage: list[AIResult],
    cross_review: Callable,
    *,
    minimum: int = 6,
    affected: set[str] | None = None,
    designs: tuple[AISource, ...] = (),
    checklist_screens: set[str] | None = None,
    prior_review: ArtifactQualityReview | None = None,
) -> None:
    """Collect all group and shared findings before one coordinated repair."""
    plan = output
    markup = None
    if isinstance(output, PrototypeApplication):
        inventory = _one_source(request, "prototype_screen_plan")
        try:
            plan = PrototypePlan.model_validate_json(inventory) if inventory else None
        except ValueError:
            plan = None
        if plan and len(plan.screens) >= minimum:
            markup = _ScreenMarkup(output.html)
    if not plan or len(plan.screens) < minimum:
        usage.append(await cross_review())
        return

    failed = False

    async def check(call: Callable) -> ArtifactQualityReview:
        """Record usage and retain rejected verdicts for a combined repair."""
        nonlocal failed
        try:
            result = await call()
        except QualityReviewError as error:
            failed = True
            usage.extend(error.usage)
            return error.review
        usage.append(result)
        return result.output

    shared_focus = SHARED_HTML_PROMPT if markup is not None else SHARED_PROMPT
    shared_focus += browser_outcome_hints(plan)
    document_hash = sha256(markup.html.encode()).hexdigest() if markup else ""
    jobs = [partial(check, partial(cross_review, focus=shared_focus))]
    # General-purpose selectors end the reusable prefix at the first slice.
    # Screen groups repeat the same approved slices across repairs. The provider
    # keys each ordered prefix by its actual bytes. Respect either input's opt-out.
    cacheable = {
        (s.artifact_id, s.category)
        for s in request.sources
        if s.category in _REVIEW_INPUTS
    }
    for source in (*request.sources, *designs):
        if not source.cacheable:
            cacheable.discard((source.artifact_id, source.category))
    for group in batched(range(len(plan.screens)), 3, strict=False):
        screens = [plan.screens[i] for i in group]
        ids = {s.screen_id for s in screens}
        if affected is not None and ids.isdisjoint(affected):
            continue
        targets = {key for s in screens for key in s.requirement_ids}
        scoped = screen_evidence(request, targets, designs, for_review=True)
        if markup is None and checklist_screens and ids.isdisjoint(checklist_screens):
            # Only the host-appended previous-findings message is local. The
            # complete shared review retains it. Reuse still requires the exact
            # visible candidate, dependencies, user messages and contract.
            scoped = replace(scoped, messages=scoped.messages[:-1])
        plan_sources = tuple(
            s for s in request.sources if s.category == "prototype_screen_plan"
        )
        viewport_sources = tuple(
            s
            for s in request.sources
            if s.category == "prototype_viewport"
            and s.display_name.rpartition("-")[0] in ids
        )
        other_sources = tuple(
            s
            for s in scoped.sources
            if s.category
            not in {"source_document", "prototype_viewport", "prototype_screen_plan"}
            and _relevant_layout(s, ids)
        )
        sources = (
            (*plan_sources, *other_sources, *viewport_sources)
            if markup is not None
            else (*other_sources, *plan_sources, *viewport_sources)
        )
        sources = tuple(
            replace(s, cacheable=(s.artifact_id, s.category) in cacheable)
            for s in sources
        )
        candidate = output
        rows = {"screens": set(group)}
        subjects = {
            plan.screens[i].screen_id: (f"/screens/{i}/title", plan.screens[i].title)
            for i in group
        }
        if markup is not None:
            rows = None
            excerpt = screen_excerpt(markup, ids)
            if excerpt:
                candidate = PrototypeApplication(html=excerpt)
                # The shared reviewer retains the complete receipt. A local
                # review still depends on every observation, image and check.
                sources = tuple(
                    _local_browser_report(s, document_hash) for s in sources
                )
                if prior_review is not None:
                    omitted = {
                        sid
                        for sid, block in markup.screens.items()
                        if sid not in ids and block not in excerpt
                    }
                    scoped = _local_reminders(
                        scoped, prior_review, omitted, ids | targets
                    )
            subjects = {sid: ("/html", sid) for sid in ids}
        call = partial(
            review_artifact,
            provider,
            # The shared review accounts for the round. First reads of
            # changed screens are independent. Duplicate requests and
            # citation repairs still count against the recovery limit.
            replace(scoped, sources=tuple(map(review_source, sources)), recovery=False),
            candidate,
            review_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            )
            + "\n\n"
            + GROUP_PROMPT
            + ("\n" + _HTML_REVIEW_SCOPE if markup is not None else ""),
            include_generation_contract=False,
            require_candidate_quotes=True,
            coverage_subjects=subjects,
            review_rows=rows,
            enforce_source_inventory=False,
            storage=storage,
        )
        jobs.append(partial(check, call))

    shared, *groups = await run_independent(jobs)
    if not failed:
        return
    findings = {item.model_dump_json(): item for item in shared.findings}
    for review in groups:
        items = _screen_repairs(review, plan) if markup is not None else review.findings
        findings.update((item.model_dump_json(), item) for item in items)
    decisions = {
        item.model_dump_json(): item
        for review in [shared, *groups]
        for item in review.decision_checks
    }
    raise QualityReviewError(
        shared.model_copy(
            update={
                "findings": list(findings.values()),
                "decision_checks": list(decisions.values()),
            }
        )
    )
