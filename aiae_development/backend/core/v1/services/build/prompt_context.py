"""Render build instructions and scope approved evidence for model requests.

Prompt formatting and evidence filtering are shared by coding, runtime selection,
and review without depending on any generation or review workflow.
"""

import json
from dataclasses import replace
from html.parser import HTMLParser

from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.build_profile import public_profile
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.build.request_scope import targeted_requests
from core.v1.services.build.verification_integrity import baseline_case_links
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    compact_prompt_flow,
)
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.requirements.baseline_contract import (
    executable_cases,
    scope_scenarios,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.services.requirements.case_design import (
    case_design_sources,
    owner_scenarios,
)
from model.api.v1.build_runtime import BuildRuntimeProfile


def native_acceptance_instruction(profile: BuildRuntimeProfile) -> str:
    """Describe the runner's evidence channels without exposing settings."""
    if profile.acceptance_server:
        boundary = render_prompt(
            "build/prompt_context_messages",
            "isolated_http_acceptance",
            developer_reports=json.dumps(profile.developer_reports),
        )
    else:
        boundary = render_prompt(
            "build/prompt_context_messages", "in_process_acceptance"
        )
    if profile.acceptance_server and profile.id in {"react-fastapi", "python-browser"}:
        boundary += "\n\n" + render_prompt(
            "build/prompt_context_messages", "isolated_browser_acceptance"
        )
    if profile.acceptance_server and profile.id == "react-fastapi":
        boundary += "\n\n" + render_prompt(
            "build/prompt_context_messages", "isolated_privileged_account"
        )
    return (
        boundary
        + "\n\n"
        + render_prompt("build/prompt_context_messages", "external_service_evidence")
    )


def runtime_instruction(profile: BuildRuntimeProfile | None) -> str:
    """Provide the actual stack contract to the coder, verifier and reviewer."""
    if profile is None:
        return load_agent_prompt(AgentPromptName.BUILD_PYTHON_STDLIB)
    runtime = render_prompt(
        "build/prompt_context_messages",
        "runtime_instruction",
        model_dump_json_indent=json.dumps(
            public_profile(profile), separators=(",", ":"), ensure_ascii=False
        ),
        profile_id=profile.id,
    )
    return f"{runtime}\n\n{native_acceptance_instruction(profile)}"


class _PrototypeStyles(HTMLParser):
    """Read stylesheet text while ignoring HTML, scripts and HTML comments."""

    def __init__(self) -> None:
        """Initialize the stylesheet collection and element state."""
        super().__init__()
        self.styles: list[str] = []
        self.in_style = False

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        """Start collecting text only inside a style element."""
        if tag == "style":
            self.in_style = True

    def handle_endtag(self, tag: str) -> None:
        """Stop collecting stylesheet text when its element closes."""
        if tag == "style":
            self.in_style = False

    def handle_data(self, data: str) -> None:
        """Keep CSS text without including page content or scripts."""
        if self.in_style:
            self.styles.append(data)


def prototype_context(
    request: AIRequest, *, include_visual_reference: bool = False
) -> AIRequest:
    """Retain the approved plan and optionally CSS evidence for visual decisions."""
    sources = []
    for source in request.sources:
        content = source.content
        if source.category == "html_prototype":
            document = json.loads(content)
            plan = document["plan"]
            context: dict[str, object] = {"plan": plan}
            if include_visual_reference and plan.get("screens"):
                styles = document.get("visual_reference_css", "")
                html = (document.get("application") or {}).get("html")
                if html:
                    parser = _PrototypeStyles()
                    parser.feed(html)
                    parser.close()
                    if parser.styles:
                        styles = "\n".join(parser.styles)
                if styles:
                    context["visual_reference_css"] = styles
            content = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def _selected_case_text(content: str, selected: set[str]) -> str:
    """Keep the original text and order of exactly the selected acceptance cases."""
    sections = case_sections(content)
    if not selected <= sections.keys():
        raise ValueError("Cannot scope the exact selected baseline cases.")
    return "\n".join(body for key, body in sections.items() if key in selected)


def _selected_fixtures(content: str, selected: set[str]) -> str:
    """Validate selected references and retain a single copy of each shared table."""
    try:
        dataset = json.loads(content)
    except ValueError, TypeError:
        return content  # Earlier evidence can be plain text.
    if not isinstance(dataset, dict) or not isinstance(
        dataset.get("scenario_coverage"), list
    ):
        return content
    entries = dataset["scenario_coverage"]
    if any(
        not isinstance(entry, dict) or not isinstance(entry.get("test_id"), str)
        for entry in entries
    ):
        return content
    keys = [entry["test_id"] for entry in entries]
    if len(set(keys)) != len(keys) or not selected <= set(keys):
        return content
    raw_tables = dataset.get("tables", [])
    if not isinstance(raw_tables, list) or any(
        not isinstance(table, dict)
        or not isinstance(table.get("entity_id"), str)
        or not isinstance(table.get("columns"), list)
        or not isinstance(table.get("rows"), list)
        for table in raw_tables
    ):
        return content
    tables = {table["entity_id"]: table for table in raw_tables}
    if len(tables) != len(raw_tables):
        return content
    coverage = []
    referenced: dict[str, set[int]] = {}
    for case in dataset["scenario_coverage"]:
        if case["test_id"] not in selected:
            continue
        rows = case.get("rows", [])
        if not isinstance(rows, list):
            return content
        for reference in rows:
            if (
                not isinstance(reference, dict)
                or not isinstance(reference.get("entity_id"), str)
                or type(reference.get("row")) is not int
            ):
                return content
            table = tables.get(reference["entity_id"])
            if table is None:
                return content
            number = reference["row"]
            if not 1 <= number <= len(table["rows"]):
                raise ValueError("Approved fixture row reference is outside its table.")
            cells = table["rows"][number - 1]
            if not isinstance(cells, list) or len(table["columns"]) != len(cells):
                raise ValueError("Approved fixture row does not match its columns.")
            referenced.setdefault(reference["entity_id"], set()).add(number)
        coverage.append(case)
    # Isolated tests load exactly their approved rows (including parents).
    # Preserve one-based offsets so a second, narrower projection is safe.
    if (
        selected
        and all(
            isinstance(c, dict) and c.get("seed_mode") == "isolated" for c in coverage
        )
        and {c["test_id"] for c in coverage} == selected
    ):
        dataset["row_scope"] = (
            "Only referenced rows are included. Null slots are omitted records."
        )
        for entity, table in tables.items():
            keep = referenced.get(entity, set())
            rows = (
                table["rows"][: max(keep, default=0)]
                if targeted_requests.get()
                else table["rows"]
            )
            table["rows"] = [
                row if index in keep else None for index, row in enumerate(rows, 1)
            ]
    return json.dumps(
        {**dataset, "scenario_coverage": coverage},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _case_scope(request: AIRequest, selected: set[str]) -> AIRequest:
    """Keep full requirements if approved case ownership is ambiguous."""
    try:
        links = baseline_case_links(request.sources)
    except ValueError:
        return request
    if not selected <= links.keys():
        return request
    owners = set().union(*(links[key] for key in selected))
    designs = case_design_sources(
        request.sources,
        owners,
        required_scenarios=owner_scenarios(request.sources, owners),
    )
    if targeted_requests.get():
        designs = tuple(
            replace(s, content=_screen_scope(s.content, owners, selected))
            if s.category == "html_prototype" and isinstance(s.content, str)
            else s
            for s in designs
        )
    return replace(request, sources=scope_scenarios(designs, owners))


def _screen_scope(content: str, owners: set[str], selected: set[str]) -> str:
    """Narrow independent screens with complete reviewed ownership and links."""
    try:
        document = json.loads(content)
        plan = PrototypePlan.model_validate(document["plan"])
    except TypeError, KeyError, ValueError:
        return content
    covered = {r.requirement_id for r in plan.coverage}
    if not plan.independent_screens or not owners <= covered:
        return content
    focus = {
        s.screen_id for s in plan.screens if owners.intersection(s.requirement_ids)
    }
    known = {s.screen_id for s in plan.screens}
    if len(known) != len(plan.screens):
        return content
    for row in plan.coverage:
        if (
            row.requirement_id in owners
            and row.disposition == "screens"
            and (not row.screen_ids or not set(row.screen_ids) <= focus)
        ):
            return content
    for check in plan.browser_checks:
        if (
            not check.test_ids
            or not check.screen_ids
            or selected.intersection(check.test_ids)
        ):
            if not check.screen_ids:
                return content
            focus.update(check.screen_ids)
    while True:
        needed = {
            i.target_screen_id
            for s in plan.screens
            if s.screen_id in focus
            for i in s.interactions
            if i.target_screen_id and not i.shared_navigation
        }
        needed.update(
            key
            for journey in plan.journeys
            if focus.intersection(journey.screen_ids)
            for key in journey.screen_ids
        )
        if not (focus | needed) <= known:
            return content
        if needed <= focus:
            break
        focus.update(needed)
    for screen in document["plan"]["screens"]:
        if (
            screen["screen_id"] not in focus
            and not screen["open_decisions"]
            and "denied" not in screen["states"]
        ):
            screen.pop("fields")
            screen["interactions"] = [
                i for i in screen["interactions"] if i.get("shared_navigation")
            ]
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


def source_gate_context(request: AIRequest) -> AIRequest:
    """Static compiler and lint fixes need the stack and rules, not test datasets."""
    unrelated = {
        "implementation_plan",
        "context_package",
        "data_mapping_feasibility",
        "data_flow_design",
        "html_prototype",
        "synthetic_dataset",
        "entity_relationship_design",
        "test_case_baseline",
        "repository_baseline",
    }
    return replace(
        request,
        sources=tuple(
            source for source in request.sources if source.category not in unrelated
        ),
    )


def pack_build_sources(
    request: AIRequest, *, executable_only: bool = False
) -> AIRequest:
    """Share design column names and citation keys only on outbound copies."""
    packed = compact_flow_sources(request.sources, include_er=True)
    packed = tuple(compact_prompt_flow(source) for source in packed)
    sources = tuple(map(compact_context_citations, packed))
    if executable_only:
        sources = tuple(map(executable_cases, sources))
    return replace(request, sources=sources)


def verification_context(
    request: AIRequest,
    selected: set[str] | None = None,
    *,
    include_visual_reference: bool = False,
) -> AIRequest:
    """Remove implementation duplication while retaining complete QA obligations."""
    request = prototype_context(
        request, include_visual_reference=include_visual_reference
    )
    excluded = {"implementation_plan"}
    request = replace(
        request,
        sources=tuple(s for s in request.sources if s.category not in excluded),
    )
    return _selected_context(request, selected) if selected else request


def _selected_context(request: AIRequest, selected: set[str]) -> AIRequest:
    """Slice only case-dependent evidence, leaving shared designs untouched."""
    request = _case_scope(request, selected)
    sources = []
    for source in request.sources:
        if source.category == "test_case_baseline":
            source = replace(
                source, content=_selected_case_text(source.content, selected)
            )
        elif source.category == "synthetic_dataset":
            source = replace(
                source, content=_selected_fixtures(source.content, selected)
            )
        sources.append(source)
    return replace(request, sources=tuple(sources))


def stable_build_prefix(request: AIRequest, *, frozen_task: bool = False) -> AIRequest:
    """Order sources invariant -> task-scoped cacheable -> volatile."""
    task_mutated = {
        "architecture_design",
        "html_prototype",
        "implementation_plan",
        "coding_inventory",
    }
    changing = {
        "requirement_baseline",
        "test_case_baseline",
        "synthetic_dataset",
        "build_task_scope",
        "original_verification_and_diagnosis",
    }
    invariant, scoped, local = [], [], []
    for source in request.sources:
        # QA partitions change case selection. Inside a coding session the
        # approved task slice is immutable and the cache key binds its bytes.
        if (
            not source.cacheable
            or source.category
            in {"original_verification_and_diagnosis", "candidate_for_review"}
            or (source.category in changing and not frozen_task)
        ):
            local.append(replace(source, cacheable=False))
        elif source.category in task_mutated:
            scoped.append(source)
        else:
            invariant.append(source)
    return replace(request, sources=(*invariant, *scoped, *local))


def verification_partition(request: AIRequest, selected: set[str]) -> AIRequest:
    """Keep the reusable evidence prefix independent of the selected TC IDs."""
    return stable_build_prefix(_selected_context(request, selected))


def coding_context(
    request: AIRequest, *, repair_cases: set[str] | None = None
) -> AIRequest:
    """Show cumulative active cases while retaining approved design and shared rules."""
    request = prototype_context(request, include_visual_reference=True)
    scope = next((s for s in request.sources if s.category == "build_task_scope"), None)
    if scope is None:
        return _selected_context(request, repair_cases) if repair_cases else request
    selected = set(json.loads(str(scope.content))["active_test_ids"])
    if not selected:
        raise ValueError("Feature coding context requires active acceptance cases")
    if repair_cases and repair_cases <= selected:
        selected = repair_cases
    request = _case_scope(request, selected)
    sources = []
    for source in request.sources:
        content = source.content
        if source.category == "test_case_baseline":
            content = _selected_case_text(executable_cases(source).content, selected)
        elif source.category == "synthetic_dataset":
            content = _selected_fixtures(content, selected)
        sources.append(replace(source, content=content))
    return replace(request, sources=tuple(sources))


def repair_context(
    request: AIRequest, *, repair_cases: set[str] | None = None
) -> AIRequest:
    """Keep active decisions, fixtures and criteria alongside the checked source."""
    current = coding_context(request, repair_cases=repair_cases)
    sources = []
    for source in current.sources:
        if source.category == "repository_baseline":
            continue
        sources.append(source)
    return pack_build_sources(
        replace(current, sources=tuple(sources)), executable_only=True
    )
