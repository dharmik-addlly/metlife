"""Draft the two architecture views concurrently over approved design evidence.

A draft is never an approval. The assembled design enters the same reference,
deployment, permission, claim and whole-design checks as the single writer.
"""

import json
from dataclasses import replace
from time import perf_counter
from typing import Literal

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    _schema_contract,
    combine_results,
    request_digest,
)
from core.v1.services.agents.runtime.draft_groups import repair_groups
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.flow_scope import (
    approved_paths,
    pack_scenario_routes,
    scoped_path_baseline,
)
from core.v1.services.delivery_stages.azure_deployment import (
    SERVICES,
    ArchitectureDraft,
    InvalidBindings,
    ProductionBindings,
    expand_deployment,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureCoverage,
    ArchitectureDesign,
    ArchitectureEvidence,
    ArchitectureStackItem,
    ArchitectureView,
)
from core.v1.storage.artifact_storage import ArtifactStorage


class PackageUse(StructuredOutput):
    """One selected feature dependency and its consuming nodes in this view."""

    name: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    component_ids: list[str] = Field(min_length=1)


class ServiceUse(StructuredOutput):
    """A service node and only the adjacent nodes using it."""

    node_id: str
    layer: Literal["azure", "deployment"]
    consumers: list[str]


class ViewDraft(StructuredOutput):
    """One diagram and its application-specific constraints."""

    view: ArchitectureView
    packages: list[PackageUse]
    services: list[ServiceUse]
    decisions: list[str]
    unresolved_inputs: list[str]


class DesignNote(StructuredOutput):
    """An approved obligation without a diagram component."""

    requirement_id: str
    rationale: str = Field(min_length=1)


class InfrastructureDraft(ViewDraft):
    """The infrastructure writer owns deployment and non-diagram obligations."""

    title: str = Field(min_length=1)
    deployment_override: ArchitectureEvidence | None
    design_notes: list[DesignNote]


def _view_instruction(request: AIRequest, kind: str, required: set[str]) -> str:
    """Keep shared evidence rules and the workspace policy for both assignments."""
    intro, body = request.system_instruction.split(
        "# Design the project's infrastructure and AI architecture", 1
    )
    common, roles = body[body.index("## Evidence and decisions") :].split(
        "## Infrastructure view", 1
    )
    infrastructure, ai = roles.split("## AI architecture and orchestration view", 1)
    ai, policy = ai.split("## Workspace deployment and AI preferences", 1)
    inventory = render_prompt(
        "shared/service_messages",
        "architecture_inventory",
        count=str(len(required)),
        ids=", ".join(sorted(required)),
    )
    policy = policy.removesuffix(inventory)
    brief = render_prompt(
        "solution_design/architecture_draft_messages",
        "view",
        kind=kind,
        prefix="INF" if kind == "infrastructure" else "AI",
        ownership=render_prompt(
            "solution_design/architecture_draft_messages",
            "infrastructure" if kind == "infrastructure" else "ai",
        ),
    )
    instruction = "\n\n".join(
        (
            intro,
            common,
            infrastructure if kind == "infrastructure" else ai,
            policy,
            brief,
        )
    )
    return (
        _deployment_instruction(instruction, split=True)
        if kind == "infrastructure"
        else _strip_azure_defaults(instruction)
    )


def _strip_azure_defaults(instruction: str) -> str:
    """Omit hosting-only Azure service lists from the AI view writer."""
    start = "### Default Azure services"
    end = "### Workload services"
    before, marker, rest = instruction.partition(start)
    if not marker or end not in rest:
        return instruction
    return before + end + rest.partition(end)[2]


def _deployment_instruction(instruction: str, *, split: bool) -> str:
    """Replace only the standard inventory instructions for an initial draft."""
    start = "For the default deployment, use the exact names below"
    end = "### Default Azure services"
    before, marker, rest = instruction.partition(start)
    if not marker or end not in rest:
        return instruction
    compact = render_prompt("solution_design/architecture_draft_messages", "bindings")
    contract = render_prompt(
        "solution_design/architecture_draft_messages",
        "view_bindings" if split else "production_bindings",
    )
    policy = end + rest.partition(end)[2]
    if not split:
        start = "For each default Azure service, start component_ids"
        before_inventory, marker, after_inventory = policy.partition(start)
        if marker and "Copy artifact quotes" in after_inventory:
            policy = (
                before_inventory
                + "Copy artifact quotes"
                + after_inventory.partition("Copy artifact quotes")[2]
            )
    return before + compact + "\n" + contract + "\n\n" + policy


def _size(request: AIRequest) -> int:
    """Compare complete local request bytes before paying for a second writer."""
    return (
        sum(
            len(s.content.encode() if isinstance(s.content, str) else s.content)
            for s in request.sources
        )
        + sum(len(m.text.encode()) for m in request.messages)
        + len(request.system_instruction.encode())
        + len(json.dumps(_schema_contract(request.response_schema)).encode())
    )


def _single_writer_request(request: AIRequest, required: set[str] | None) -> AIRequest:
    """Keep the complete graph and original documents when a split would cost more."""
    if (
        not required
        or request.recovery
        or any(s.category.startswith("prior_") for s in request.sources)
        or not request.system_instruction.startswith(
            load_agent_prompt(AgentPromptName.ARCHITECTURE)
        )
    ):
        return request
    flows = [s for s in request.sources if s.category == "data_flow_design"]
    baselines = [s for s in request.sources if s.category == "requirement_baseline"]
    if len(flows) != 1 or len(baselines) != 1:
        return request
    baseline = baselines[0]
    flow = flows[0]
    try:
        paths = approved_paths(flow, require_outcomes=True)
        scoped = scoped_path_baseline(baseline, required, paths)
    except KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError:
        return request
    packed = pack_scenario_routes(flow)
    if len(scoped.content) >= len(baseline.content):
        scoped = baseline
    instruction = _deployment_instruction(request.system_instruction, split=False)
    if (
        scoped is baseline
        and packed is flow
        and instruction == request.system_instruction
    ):
        return request
    sources = {"requirement_baseline": scoped, "data_flow_design": packed}
    return replace(
        request,
        system_instruction=instruction,
        sources=tuple(sources.get(s.category, s) for s in request.sources),
        prompt_version=request.prompt_version
        + ("-paths-v1" if packed is flow else "-routes-v1"),
    )


def view_requests(
    request: AIRequest,
    required: set[str] | None,
    *,
    single_writer: AIRequest | None = None,
) -> list[AIRequest]:
    """Split only complete, compatible initial designs that reduce total input."""
    if (
        not required
        or request.recovery
        or request.thinking_level != "high"
        or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 2
        or any(s.category.startswith("prior_") for s in request.sources)
        or not request.system_instruction.startswith(
            load_agent_prompt(AgentPromptName.ARCHITECTURE)
        )
    ):
        return []
    core = {
        "data_flow_design",
        "entity_relationship_design",
        "context_package",
        "requirement_baseline",
        "data_mapping_feasibility",
    }
    sources = [s for s in request.sources if s.category in core]
    by_kind = {s.category: s for s in sources}
    if len(sources) != len(core) or by_kind.keys() != core:
        return []
    try:
        raw_flow = by_kind["data_flow_design"]
        packed_flow = pack_scenario_routes(raw_flow)
        paths = approved_paths(raw_flow)
        parts = [
            replace(
                request,
                sources=tuple(
                    scoped_path_baseline(s, required, paths)
                    if s.category == "requirement_baseline"
                    else packed_flow
                    if s.category == "data_flow_design"
                    else s
                    for s in request.sources
                ),
                system_instruction=_view_instruction(request, kind, required),
                response_schema=schema,
                prompt_version=f"{request.prompt_version}-{kind}-v1",
            )
            for kind, schema in (
                ("infrastructure", InfrastructureDraft),
                ("ai", ViewDraft),
            )
        ]
    except KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError:
        # Preserve all evidence on legacy or partially recognized formats.
        return []
    single_writer = single_writer or _single_writer_request(request, required)
    return parts if sum(map(_size, parts)) < _size(single_writer) else []


def _stack(parts: tuple[ViewDraft, ...]) -> list[ArchitectureStackItem]:
    """Resolve local service edges and union package consumers across views."""
    items = {}
    for part in parts:
        nodes = {n.node_id: n for n in part.view.nodes}
        for service in part.services:
            if (
                part is parts[0]
                and service.node_id in SERVICES
                and service.node_id not in nodes
            ):
                continue
            node = nodes[service.node_id]
            neighbors = {
                e.target if e.source == service.node_id else e.source
                for e in part.view.edges
                if service.node_id in (e.source, e.target)
            }
            key = (service.layer, node.label.casefold())
            if key in items or not set(service.consumers) <= neighbors:
                raise ValueError("Ambiguous service binding")
            items[key] = ArchitectureStackItem(
                layer=service.layer,
                name=node.label,
                purpose=node.responsibility,
                component_ids=list(dict.fromkeys([node.node_id, *service.consumers])),
            )
        for package in part.packages:
            if not set(package.component_ids) <= nodes.keys():
                raise ValueError("Unknown package consumer")
            key = ("backend", package.name.casefold())
            if key not in items:
                items[key] = ArchitectureStackItem(
                    layer="backend", **package.model_dump()
                )
            else:
                item = items[key]
                item.component_ids = list(
                    dict.fromkeys([*item.component_ids, *package.component_ids])
                )
                if item.purpose != package.purpose:
                    item.purpose += " " + package.purpose
    return list(items.values())


def assemble_views(
    infrastructure: InfrastructureDraft, ai: ViewDraft, required: set[str]
) -> ArchitectureDesign:
    """Derive coverage from exact node and edge citations before independent review."""
    if infrastructure.view.kind != "infrastructure" or ai.view.kind != "ai":
        raise ValueError("Wrong architecture assignment")
    parts = (infrastructure, ai)
    views = [p.view for p in parts]
    ids = [n.node_id for v in views for n in v.nodes]
    if len(set(ids)) != len(ids):
        raise ValueError("Ambiguous component ID")
    coverage = {}
    for note in infrastructure.design_notes:
        if note.requirement_id in coverage or note.requirement_id not in required:
            raise ValueError("Unknown or duplicate note")
        coverage[note.requirement_id] = ArchitectureCoverage(
            **note.model_dump(), node_ids=[], representation="design_note"
        )
    for view in views:
        links = [(n.evidence, [n.node_id], n.responsibility) for n in view.nodes]
        links.extend((e.evidence, [e.source, e.target], e.label) for e in view.edges)
        for evidence, components, claim in links:
            for ref in evidence:
                key = ref if isinstance(ref, str) else ref.reference_id
                if key not in required:
                    continue
                if key not in coverage:
                    coverage[key] = ArchitectureCoverage(
                        requirement_id=key, node_ids=[], rationale=claim
                    )
                row = coverage[key]
                if row.representation == "diagram":
                    row.node_ids.extend(
                        cid for cid in components if cid not in row.node_ids
                    )
    if set(coverage) != required:
        raise ValueError("Incomplete requirement binding")
    design = ArchitectureDesign(
        title=infrastructure.title,
        views=views,
        technology_stack=_stack(parts),
        deployment_override=infrastructure.deployment_override,
        coverage=[coverage[k] for k in sorted(coverage)],
        decisions=list(dict.fromkeys(d for p in parts for d in p.decisions)),
        unresolved_inputs=list(
            dict.fromkeys(d for p in parts for d in p.unresolved_inputs)
        ),
    )
    bindings = [
        service
        for service in infrastructure.services
        if service.node_id in SERVICES and service.node_id not in ids
    ]
    if not bindings:
        return design
    consumers = {item.node_id: item.consumers for item in bindings}
    if (
        len(consumers) != len(bindings)
        or consumers.keys() != {"azure-aks", "azure-monitor", "azure-vnet"}
        or any(item.layer != "azure" for item in bindings)
    ):
        raise ValueError("Incomplete Azure service bindings")
    return expand_deployment(design, consumers)


async def _repair_bindings(
    provider: AIProvider,
    request: AIRequest,
    draft: ArchitectureDraft,
) -> AIResult:
    """Correct only a rejected endpoint list against the selected application."""
    infra = next(view for view in draft.views if view.kind == "infrastructure")
    instruction = render_prompt(
        "solution_design/architecture_draft_messages", "repair_bindings"
    )
    payload = json.dumps(
        {
            "infrastructure": infra.model_dump(),
            "bindings": draft.production.model_dump() if draft.production else None,
        },
        ensure_ascii=False,
    )
    return await provider.generate(
        replace(
            request,
            system_instruction=instruction,
            messages=(AIMessage("user", payload),),
            sources=(),
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            response_schema=ProductionBindings,
            prompt_version="azure-bindings-v1",
            evidence_selection=None,
        )
    )


async def draft_architecture(
    provider: AIProvider,
    storage: ArtifactStorage | None,
    required: set[str] | None,
    request: AIRequest,
) -> AIResult:
    """Restore interrupted view work only against the same full input contract."""
    started = perf_counter()
    single_writer = _single_writer_request(request, required)
    parts = view_requests(request, required, single_writer=single_writer)
    if not parts:
        if single_writer.system_instruction != request.system_instruction:
            single_writer = replace(single_writer, response_schema=ArchitectureDraft)
        result = await provider.generate(single_writer)
        if not isinstance(result.output, ArchitectureDraft):
            return result
        results = [result]
        try:
            try:
                output = result.output.assemble()
            except InvalidBindings:
                repair = await _repair_bindings(provider, single_writer, result.output)
                results.append(repair)
                output = result.output.model_copy(
                    update={"production": repair.output}
                ).assemble()
        except KeyError, ValueError:
            full = await provider.generate(request)
            results.append(full)
            output = full.output
        return combine_results(results, output, started)
    results = await repair_groups(
        provider,
        parts,
        storage,
        request_digest(request, provider, stage="architecture-views-v2"),
    )
    try:
        output = assemble_views(results[0].output, results[1].output, required)
    except KeyError, ValueError:
        # Keep the complete graph and charge both partial drafts.
        fallback = replace(single_writer, system_instruction=request.system_instruction)
        results.append(await provider.generate(fallback))
        output = results[-1].output
    return combine_results(results, output, started)
