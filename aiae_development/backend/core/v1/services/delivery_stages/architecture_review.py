"""Apply bounded architecture patches and verify claims in each view.

Successful component checks can survive a local edit. The assembled design
receives a separate requirements review, scoped to a verified control edit when safe.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from functools import partial
from uuid import UUID

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    _schema_contract,
    request_digest,
    single_revision_target,
)
from core.v1.services.agents.runtime.decision_evidence import (
    question_key,
    substantive_answer,
)
from core.v1.services.agents.runtime.evidence_scope import scoped_evidence_request
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.conversation.review_reply import (
    DISCUSSION_SEPARATOR,
    REVIEW_HEADER,
)
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    design_prompt_sources,
    scope_flow_baseline,
)
from core.v1.services.data_design.flow_scope import approved_paths, scoped_path_baseline
from core.v1.services.data_design.mapping_repair import mapping_scope
from core.v1.services.data_design.prompt_scope import scope_context
from core.v1.services.delivery_stages.architecture_profile import (
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEdge,
    ArchitectureEvidenceRevision,
    ArchitectureNode,
    ArchitectureReferenceIssues,
    ArchitectureRevision,
    ArchitectureView,
    ArchitectureViewPatch,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.requirements.baseline_contract import pack_review_scenarios
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import DomainError, ProviderUnavailableError

_CORE = {"requirement_baseline", "context_package"}
_REQUIREMENT = re.compile(r"\bREQ-\d+\b")


def architecture_draft_request(request: AIRequest, requirements: set[str]) -> AIRequest:
    """Keep the architecture budget across simple and complex designs."""
    instruction = request.system_instruction
    if requirements:
        instruction += "\n\n" + render_prompt(
            "shared/service_messages",
            "architecture_inventory",
            count=str(len(requirements)),
            ids=", ".join(sorted(requirements)),
        )
    return replace(
        request,
        system_instruction=instruction,
        sources=architecture_sources_for_prompt(request.sources, request.messages),
        thinking_level=gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL,
    )


def architecture_sources_for_prompt(
    sources: tuple[AISource, ...],
    messages: tuple[AIMessage, ...] = (),
) -> tuple[AISource, ...]:
    """Keep stable inputs first for prefix caching."""
    from core.v1.services.data_design.flow_scope import pack_scenario_routes

    packed = (
        pack_scenario_routes(pack_review_scenarios(s))
        for s in design_prompt_sources(sources, messages)
    )
    # The same prefix survives a change in the supplemental documents required
    # by a repair. Only the suffix varies from one request to the next.
    stable = _CORE | {"data_flow_design"}
    return tuple(
        s if s.category in stable else replace(s, cacheable=False)
        for s in sorted(
            packed, key=lambda s: (s.category not in stable, s.category not in _CORE)
        )
    )


def align_proposed_protocols(draft: ArchitectureDesign) -> None:
    """Resolve explicit proposal contradictions before independent review."""
    for view in draft.views:
        for node in view.nodes:
            if node.status == "approved" and re.match(
                r"^proposed\b", node.technology.strip(), re.I
            ):
                node.status = "proposed"
        engines = [
            n.status for n in view.nodes if re.search(r"\blanggraph\b", n.label, re.I)
        ]
        proposed_engine = set(engines) == {"proposed"}
        for edge in view.edges:
            if edge.status != "approved":
                continue
            protocol = edge.protocol.strip()
            if re.match(r"^proposed\b", protocol, re.I) or (
                proposed_engine
                and re.match(r"^langgraph\b", protocol, re.I)
                and edge.evidence
                and all(ref.reference_id.startswith("REQ-") for ref in edge.evidence)
            ):
                edge.status = "proposed"


def _invalid_patch(message: str) -> ProviderUnavailableError:
    """Report a rejected architecture patch to the repair loop."""
    return ProviderUnavailableError("provider_invalid_response", message=message)


def _patch_view(
    view: ArchitectureView, patch: ArchitectureViewPatch
) -> ArchitectureView:
    """Apply all removals against the exact draft, before appending new edges."""
    nodes = {n.node_id: n for n in view.nodes}
    updates = {n.node_id: n for n in patch.nodes}
    removed = set(patch.remove_node_ids)
    if (
        len(nodes) != len(view.nodes)
        or len(updates) != len(patch.nodes)
        or len(removed) != len(patch.remove_node_ids)
        or removed - nodes.keys()
        or removed & updates.keys()
    ):
        raise _invalid_patch(
            f"Use unique node edits and known removals in {view.kind}."
        )
    deleted = set(patch.remove_edge_indices)
    if len(deleted) != len(patch.remove_edge_indices) or any(
        i >= len(view.edges) for i in deleted
    ):
        raise _invalid_patch(f"Use distinct existing edge indices in {view.kind}.")
    nodes.update(updates)
    edges = [edge for i, edge in enumerate(view.edges) if i not in deleted]
    metadata = patch.model_dump(
        include={"controls", "assumptions", "title", "runtime_model"}, exclude_none=True
    )
    return view.model_copy(
        update={
            **metadata,
            "nodes": [v for k, v in nodes.items() if k not in removed],
            "edges": edges + patch.add_edges,
        }
    )


def apply_architecture_revision(
    draft: ArchitectureDesign,
    revision: ArchitectureRevision,
    *,
    view_target: str | None = None,
) -> ArchitectureDesign:
    """Merge named changes before the caller validates the whole design."""
    views = {v.kind: v for v in draft.views}
    changes = [v.kind for v in (*revision.views, *revision.patches)]
    if view_target and any(kind != view_target for kind in changes):
        raise _invalid_patch("Only edit the selected architecture view.")
    if len(set(changes)) != len(changes):
        raise _invalid_patch("Patch or replace a view at most once per revision.")
    for patch in revision.patches:
        if patch.kind not in views:
            raise _invalid_patch("Patch only existing architecture views.")
        views[patch.kind] = _patch_view(views[patch.kind], patch)
    views.update((v.kind, v) for v in revision.views)
    edits = revision.model_dump(
        exclude={"patches", "views", "coverage_updates"}, exclude_none=True
    )
    if revision.coverage_updates:
        rows = {r.requirement_id: r for r in draft.coverage}
        updated = {r.requirement_id: r for r in revision.coverage_updates}
        if (
            revision.coverage is not None
            or len(updated) != len(revision.coverage_updates)
            or len(rows) != len(draft.coverage)
        ):
            raise _invalid_patch(
                "Use unique coverage_updates or one replacement coverage list."
            )
        edits["coverage"] = list((rows | updated).values())
    merged = ArchitectureDesign.model_validate(
        {**draft.model_dump(), **edits, "views": list(views.values())}
    )
    if merged == draft:
        raise _invalid_patch(
            "The patch was unchanged. Correct the reported issue in the draft."
        )
    return merged


def _claim_rows(view: ArchitectureView, pending: set[str]) -> dict[str, set[int]]:
    """Keep assigned nodes, their incident edges and both endpoints in place."""
    prefix = f"ARCH-{view.kind.upper()}"
    nodes = {
        node.node_id
        for i, node in enumerate(view.nodes, 1)
        if f"{prefix}-NODE-{i:03d}" in pending
    }
    edges = {
        i
        for i, edge in enumerate(view.edges)
        if edge.source in nodes
        or edge.target in nodes
        or f"{prefix}-EDGE-{i + 1:03d}" in pending
    }
    for i in edges:
        nodes.update((view.edges[i].source, view.edges[i].target))
    return {
        "nodes": {i for i, node in enumerate(view.nodes) if node.node_id in nodes},
        "edges": edges,
    }


type _Claims = dict[str, ArchitectureNode | ArchitectureEdge]


def local_architecture_claims(draft: ArchitectureDesign, feedback: str) -> _Claims:
    """Row keys are reserved for evidence and missing status errors."""
    try:
        report = json.loads(feedback)
    except ValueError, TypeError:
        return {}
    errors = report.get("architecture_errors") if isinstance(report, dict) else None
    if not isinstance(errors, dict) or len(report) != 1 or not 0 < len(errors) <= 8:
        return {}
    rows = {
        f"{view.kind}.{section}[{index}]": row
        for view in draft.views
        for section in ("nodes", "edges")
        for index, row in enumerate(getattr(view, section))
        if f"{view.kind}.{section}[{index}]" in errors
    }
    return rows if rows.keys() == errors.keys() else {}


def apply_evidence_revision(
    draft: ArchitectureDesign,
    revision: ArchitectureEvidenceRevision,
    history: list[str],
) -> ArchitectureDesign:
    """Bind the correction to the exact rejected rows of a private draft copy."""
    updated = draft.model_copy(deep=True)
    claims = local_architecture_claims(updated, history[-1]) if history else {}
    if (
        len(claims) != len(revision.edits)
        or {e.location for e in revision.edits} != claims.keys()
    ):
        raise _invalid_patch(
            "Supply exactly one edit per rejected architecture location."
        )
    for edit in revision.edits:
        row = claims[edit.location]
        if row.status is not None and row.status != edit.status:
            raise _invalid_patch("Preserve existing architecture statuses.")
        row.status = edit.status
        row.evidence = edit.evidence
    if updated == draft:
        raise _invalid_patch("The evidence patch did not correct the reported issue.")
    return updated


def _claim_repair_request(
    request: AIRequest, draft: ArchitectureDesign, claims: _Claims, feedback: str
) -> AIRequest:
    """Send exact rows and their dependencies, keeping the full model for review."""
    nodes = {
        item.node_id for item in claims.values() if isinstance(item, ArchitectureNode)
    }
    links = [
        (edge.source, edge.target, edge.label)
        for view in draft.views
        for index, edge in enumerate(view.edges)
        if f"{view.kind}.edges[{index}]" in claims
        or edge.source in nodes
        or edge.target in nodes
    ]
    related = nodes | {node for source, target, _ in links for node in (source, target)}
    context = {
        "claims": {key: item.model_dump(mode="json") for key, item in claims.items()},
        "components": {
            node.node_id: node.label
            for view in draft.views
            for node in view.nodes
            if node.node_id in related
        },
        "connections": links,
        "requirements": [
            c.model_dump(mode="json")
            for c in draft.coverage
            if related.intersection(c.node_ids)
        ],
    }
    cited = {
        ref if isinstance(ref, str) else ref.reference_id
        for item in claims.values()
        for ref in item.evidence
    }
    available = {str(s.artifact_id) for s in request.sources}
    known = available | {r.requirement_id for r in draft.coverage}
    sources = request.sources
    if cited and cited <= known and all(item.evidence for item in claims.values()):
        sources = tuple(
            s for s in sources if s.category in _CORE or str(s.artifact_id) in cited
        )
    prompt = render_prompt(
        "interactive_prototype/draft_cache_messages",
        "repair_architecture_evidence",
        claims=json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        findings=feedback,
    )
    initial = render_prompt(
        "shared/service_messages",
        "create_the_complete_deliverable_from_approved_evidence",
    )
    messages = request.messages
    if messages and messages[0] == AIMessage("user", initial):
        messages = messages[1:]
    return replace(
        request,
        sources=sources,
        response_schema=ArchitectureEvidenceRevision,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        messages=(*messages, AIMessage("user", prompt)),
    )


def _small_correction(review: ArtifactQualityReview) -> bool:
    """Limit routine repairs to one view and explicitly addressed claims."""
    locations = {f.location for f in review.findings}
    failed = {
        row.candidate_location for row in review.coverage if row.status != "covered"
    }
    return (
        0 < len(review.findings) <= 4
        and failed <= locations
        and len({loc.partition(".")[0] for loc in locations}) == 1
        and all(
            re.fullmatch(r"(?:ai|infrastructure)\.(?:nodes|edges)\[\d+\]\.\w+", loc)
            for loc in locations
        )
    )


@dataclass(frozen=True)
class ControlEdit:
    """A verified review boundary, tied to the original control and affected stories."""

    view: int
    index: int
    requirements: set[str]
    sources: tuple[AISource, ...]

    def only_change(self, old: ArchitectureDesign, new: ArchitectureDesign) -> bool:
        """Verify that the selected control is the sole change in the design."""
        if len(new.views) != len(old.views):
            return False
        before = old.views[self.view].controls
        after = new.views[self.view].controls
        if len(before) != len(after) or before[self.index] == after[self.index]:
            return False
        if not set(_REQUIREMENT.findall(after[self.index])) <= self.requirements:
            return False
        expected = old.model_copy(deep=True)
        expected.views[self.view].controls[self.index] = after[self.index]
        return expected == new


def control_edit(
    draft: ArchitectureDesign,
    review: ArtifactQualityReview,
    sources: tuple[AISource, ...],
) -> ControlEdit | None:
    """Limit the repair to a single control with no other failures."""
    if not review.findings or any(
        d.status != "consistent" for d in review.decision_checks
    ):
        return None
    locations = {f.location for f in review.findings}
    if len(locations) != 1 or any(f.repair_source_ids is None for f in review.findings):
        return None
    match = re.fullmatch(r"/views/(\d+)/controls/(\d+)", next(iter(locations)))
    if not match:
        return None
    view, index = map(int, match.groups())
    if view >= len(draft.views) or index >= len(draft.views[view].controls):
        return None
    failed = [c for c in review.coverage if c.status != "covered"]
    if any(c.candidate_location not in locations for c in failed):
        return None
    requirements = set(_REQUIREMENT.findall(QualityReviewError(review).repair_detail))
    if not requirements:
        return None
    requirements.update(_REQUIREMENT.findall(draft.views[view].controls[index]))
    selected = {s for f in review.findings for s in f.repair_source_ids or ()}
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if (
        len(baselines) != 1
        or not requirements <= {r.requirement_id for r in draft.coverage}
        or not selected <= {str(s.artifact_id) for s in sources}
    ):
        return None
    baseline = baselines[0].content
    if not isinstance(baseline, str):
        return None
    # The flow selector treats a bare story ID as its summary only.
    # Each control also needs its full allow, deny and recovery cases.
    scenarios = {
        key
        for key in FLOW_SCENARIO_SECTIONS.findall(baseline)
        if key.partition("-SC-")[0] in requirements
    }
    scoped = []
    for source in sources:
        if source is baselines[0]:
            scoped.append(
                replace(
                    source,
                    content=scope_flow_baseline(baseline, requirements | scenarios),
                    cacheable=False,
                )
            )
        elif (
            source.category
            in {
                "context_package",
                "business_requirements",
                "business_rules",
                "general_document",
                "source_document",
            }
            or str(source.artifact_id) in selected
        ):
            scoped.append(source)
    return ControlEdit(view, index, requirements, tuple(scoped))


async def review_control_edit(
    provider: AIProvider,
    request: AIRequest,
    old: ArchitectureDesign,
    new: ArchitectureDesign,
    feedback: list[str],
    storage: ArtifactStorage | None,
) -> AIResult | None:
    """Recheck affected requirements after complete Python validation."""
    if not feedback:
        return None
    try:
        review = ArtifactQualityReview.model_validate_json(feedback[-1])
    except ValidationError:
        return None
    edit = control_edit(old, review, request.sources)
    if edit is None or not edit.only_change(old, new):
        return None
    return await review_artifact(
        provider,
        replace(
            request,
            sources=edit.sources,
            prompt_version=request.prompt_version + "-control",
        ),
        new,
        required_coverage_ids=edit.requirements,
        focus=render_prompt(
            "interactive_prototype/draft_cache_messages",
            "architecture_control_recheck",
            location=f"/views/{edit.view}/controls/{edit.index}",
        ),
        review_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
        include_generation_contract=False,
        enforce_source_inventory=False,
        require_candidate_quotes=True,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        storage=storage,
    )


def _reference_context(draft: ArchitectureDesign, feedback: str) -> str | None:
    """Show original edge indices and affected requirements with the node inventory."""
    try:
        report = json.loads(feedback)
        if not isinstance(report, dict) or set(report) != {
            "architecture_errors",
            "reference_repairs",
        }:
            return None
        repairs = ArchitectureReferenceIssues.model_validate(
            report["reference_repairs"]
        )
    except TypeError, ValueError:
        return None
    views = {view.kind: view for view in draft.views}
    if not repairs.edges.keys() <= views.keys():
        return None
    affected = set(repairs.requirements)
    rows = [row for row in draft.coverage if row.requirement_id in affected]
    related = {node for row in rows for node in row.node_ids}
    edits = []
    for kind, indices in repairs.edges.items():
        view = views[kind]
        for index in indices:
            if index >= len(view.edges):
                return None
            edge = view.edges[index]
            related.update((edge.source, edge.target))
            edits.append({"view": kind, "index": index, "edge": edge.model_dump()})
    if not edits and not affected:
        return None
    context = {
        "nodes": {v.kind: {n.node_id: n.label for n in v.nodes} for v in draft.views},
        "affected_edges": edits,
        "connections": {
            v.kind: [[i, e.source, e.target] for i, e in enumerate(v.edges)]
            for v in draft.views
        },
        "coverage": [
            row.model_dump()
            for row in draft.coverage
            if row.requirement_id in affected or related.intersection(row.node_ids)
        ],
        "stack_links": {
            item.name: item.component_ids
            for item in draft.technology_stack
            if related.intersection(item.component_ids)
        },
    }
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"))


def _compact_revision_context(context: dict) -> str:
    """Use bare requirement IDs in the writer's copy, preserving artifact quotes."""
    for view in context["views"]:
        for row in (*view["nodes"], *view["edges"]):
            row["evidence"] = [
                ref["reference_id"]
                if isinstance(ref, dict)
                and ref["quote"] is None
                and _REQUIREMENT.fullmatch(ref["reference_id"])
                else ref
                for ref in row["evidence"]
            ]
    return json.dumps(context, ensure_ascii=False, separators=(",", ":"))


def _selected_components(
    draft: ArchitectureDesign, view: ArchitectureView, comments: tuple[AIMessage, ...]
) -> set[str]:
    """Require a named component in every comment on the selected diagram."""
    if not comments or draft.unresolved_inputs:
        return set()
    selected = {node.node_id for node in view.nodes}
    # Reviewers see labels. A repeated label must keep the wider context.
    names: dict[str, set[str]] = {}
    for item in draft.views:
        for node in item.nodes:
            for name in (node.node_id, node.label):
                if name and name.casefold() not in {"ai", "infrastructure"}:
                    names.setdefault(name.casefold(), set()).add(node.node_id)
    targets = set()
    for comment in comments:
        named = set()
        for name, ids in names.items():
            if re.search(
                rf"(?<![\w.-]){re.escape(name)}(?![\w-])", comment.text.casefold()
            ):
                if len(ids) != 1 or not ids <= selected:
                    return set()
                named.update(ids)
        if not named:
            return set()
        targets.update(named)
    return targets


def _component_context(
    draft: ArchitectureDesign, view: ArchitectureView, selected: set[str]
) -> tuple[str, list[ArchitectureNode | ArchitectureEdge]]:
    """Keep original edge indices and every direct dependency of the named nodes."""
    rows = _claim_rows(
        view,
        {
            f"ARCH-{view.kind.upper()}-NODE-{index:03d}"
            for index, node in enumerate(view.nodes, 1)
            if node.node_id in selected
        },
    )
    nodes = [view.nodes[i] for i in sorted(rows["nodes"])]
    edges = [view.edges[i] for i in sorted(rows["edges"])]
    related = {node.node_id for node in nodes}
    context = draft.model_dump(
        mode="json", exclude={"views", "coverage", "technology_stack"}
    )
    context["views"] = [
        view.model_copy(update={"nodes": nodes, "edges": edges}).model_dump(mode="json")
    ]
    context["original_edge_indices"] = sorted(rows["edges"])
    context["component_ids"] = {
        item.kind: [node.node_id for node in item.nodes] for item in draft.views
    }
    context["coverage"] = [
        row.model_dump() for row in draft.coverage if related.intersection(row.node_ids)
    ]
    context["technology_stack"] = [
        row.model_dump()
        for row in draft.technology_stack
        if related.intersection(row.component_ids)
    ]
    return _compact_revision_context(context), [*nodes, *edges]


def architecture_repair_request(
    request: AIRequest,
    draft: ArchitectureDesign,
    history: list[str],
    *,
    view_target: str | None = None,
    owner_comments: tuple[AIMessage, ...] = (),
) -> AIRequest:
    """Keep open findings and structural errors without repeating passed checks."""
    claims = local_architecture_claims(draft, history[-1]) if history else {}
    if claims:
        return _claim_repair_request(request, draft, claims, history[-1])
    notes = history
    candidate = (
        _compact_revision_context(draft.model_dump(mode="json"))
        if owner_comments
        else draft.model_dump_json()
    )
    targets = set()
    visible = []
    selected = next((v for v in draft.views if v.kind == view_target), None)
    if selected is not None:
        context = draft.model_dump(mode="json", exclude={"views"})
        context["views"] = [selected.model_dump(mode="json")]
        context["other_view_components"] = {
            view.kind: {node.node_id: node.label for node in view.nodes}
            for view in draft.views
            if view.kind != view_target
        }
        candidate = (
            _compact_revision_context(context)
            if owner_comments
            else json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        )
        notes = [
            *notes,
            f"Edit the selected {view_target} view. Preserve the other view and "
            "update affected cross-view references.",
        ]
        request = replace(request, revision_binding=("architecture_view", view_target))
        targets = _selected_components(draft, selected, owner_comments)
        if targets:
            excerpt, visible = _component_context(draft, selected, targets)
            if len(excerpt.encode()) < len(candidate.encode()):
                candidate = excerpt
                notes.append(
                    "This excerpt contains the named components, their incident edges "
                    "and endpoints. Use original_edge_indices in the order shown. "
                    "Patch only the requested components and affected connections. "
                    "Preserve all unlisted rows and shared decisions."
                )
            else:
                targets.clear()
    if (
        len(history) == 1
        and (context := _reference_context(draft, history[0]))
        and len(context) < len(candidate)
    ):
        candidate = context
        notes = [
            *history,
            "This excerpt lists the original edge indices. Correct only the indicated "
            "references using patches and coverage_updates. Preserve all other fields.",
        ]
    sources = tuple(
        s for s in request.sources if s.category != "prior_architecture_design"
    )
    if targets:
        sources = _claim_sources(
            replace(request, sources=sources), draft, visible, global_check=True
        )
    edit = None
    local = False
    for index in reversed(range(len(history))):
        try:
            review = ArtifactQualityReview.model_validate_json(history[index])
        except ValidationError:
            continue
        notes = [QualityReviewError(review).repair_detail, *history[index + 1 :]]
        # A reviewer must explicitly identify the supplemental inputs. Unknown
        # references, mixed evidence or a conflicting decision keep all sources.
        wanted = {k for f in review.findings for k in f.repair_source_ids or ()}
        edit = control_edit(draft, review, sources) if len(notes) == 1 else None
        if edit:
            view = draft.views[edit.view]
            sources = edit.sources
            candidate = json.dumps(
                {
                    "kind": view.kind,
                    "controls": view.controls,
                    "edit_index": edit.index,
                    "coverage": [
                        row.model_dump()
                        for row in draft.coverage
                        if row.requirement_id in edit.requirements
                    ],
                    "unresolved_inputs": draft.unresolved_inputs,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
            notes.append(
                "Patch only the indicated control. Preserve all other entries. "
                "If unresolved, include the precise question in unresolved_inputs."
            )
        elif (
            review.findings
            and all(f.repair_source_ids is not None for f in review.findings)
            and wanted <= {str(s.artifact_id) for s in sources}
            and all(d.status == "consistent" for d in review.decision_checks)
        ):
            # A single local correction with explicit evidence needs no new
            # cross-view reasoning. Keep the full budget for mixed feedback.
            local = len(notes) == 1 and _small_correction(review)
            sources = tuple(
                s
                for s in sources
                if s.category in _CORE
                or (not local and s.category == "data_flow_design")
                or str(s.artifact_id) in wanted
            )
        break
    prompt = render_prompt(
        "interactive_prototype/draft_cache_messages",
        "repair_architecture",
        findings="\n".join(dict.fromkeys(notes)),
    )
    instruction = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        if edit is not None
        else request.system_instruction
    )
    revision = replace(
        request,
        system_instruction=instruction,
        response_schema=ArchitectureRevision,
        thinking_level=(
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            if local
            else gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
        ),
        sources=sources,
        messages=(
            *request.messages,
            AIMessage("assistant", candidate),
            AIMessage("user", prompt),
        ),
    )
    if targets:
        requirements = {
            ref if isinstance(ref, str) else ref.reference_id
            for item in visible
            for ref in item.evidence
        } & {row.requirement_id for row in draft.coverage}
        return scoped_evidence_request(
            request, revision, requirements, reason="stage_projection"
        )
    return revision


def _fingerprint(*values: object) -> str:
    """Hash the canonical review inputs for cache lookup."""
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def _claim_hashes(
    draft: ArchitectureDesign, view: ArchitectureView, *, global_check: bool
) -> dict[str, str]:
    """Recheck edited components, their neighbours and the connecting edges."""
    # With a guaranteed cross-view review, global decisions, controls and
    # assumptions are checked there. Keep local changes and dependencies here.
    shared = (
        _fingerprint(view.kind, view.runtime_model)
        if global_check
        else _fingerprint(
            draft.model_dump(exclude={"views", "coverage", "technology_stack"}),
            view.model_dump(exclude={"nodes", "edges"}),
        )
    )
    if view.not_applicable is not None:
        return {
            "ARCH-AI-NOT-APPLICABLE": _fingerprint(
                shared, view.not_applicable.model_dump()
            )
        }
    nodes = {
        n.node_id: _fingerprint(
            shared,
            n.model_dump(),
            [r.model_dump() for r in draft.coverage if n.node_id in r.node_ids],
            [
                s.model_dump()
                for s in draft.technology_stack
                if n.node_id in s.component_ids
            ],
        )
        for n in view.nodes
    }
    incident = {key: [] for key in nodes}
    prefix = f"ARCH-{view.kind.upper()}"
    claims = {}
    for i, edge in enumerate(view.edges, 1):
        digest = _fingerprint(edge.model_dump(), nodes[edge.source], nodes[edge.target])
        claims[f"{prefix}-EDGE-{i:03d}"] = digest
        incident[edge.source].append(digest)
        incident[edge.target].append(digest)
    for i, (key, digest) in enumerate(nodes.items(), 1):
        claims[f"{prefix}-NODE-{i:03d}"] = _fingerprint(digest, sorted(incident[key]))
    return claims


def _single_component_edit(
    base: ArchitectureDesign, current: ArchitectureDesign, target: str
) -> bool:
    """Require one existing node or edge edit and preserve all shared decisions."""
    if base.model_copy(update={"views": current.views}) != current:
        return False
    if len(base.views) != len(current.views):
        return False
    changes = [(a, b) for a, b in zip(base.views, current.views, strict=True) if a != b]
    if len(changes) != 1:
        return False
    old, new = changes[0]
    if (
        old.kind != target
        or old.model_copy(update={"nodes": new.nodes, "edges": new.edges}) != new
    ):
        return False
    if [n.node_id for n in old.nodes] != [n.node_id for n in new.nodes] or [
        (e.source, e.target) for e in old.edges
    ] != [(e.source, e.target) for e in new.edges]:
        return False
    return (
        sum(
            a != b
            for a, b in zip(old.nodes + old.edges, new.nodes + new.edges, strict=True)
        )
        == 1
    )


def _same_answer(comments: tuple[AIMessage, ...], record: tuple[str, str, str]) -> bool:
    """Recognize the original attached answer alongside its saved decision."""
    if not comments:
        return True
    if len(comments) != 1:
        return False
    key, question, answer = record
    comment = comments[0]
    body = comment.text.split("\n", 2)[-1]
    context, separator, reply = body.partition(DISCUSSION_SEPARATOR)
    header = REVIEW_HEADER.match(context)
    return bool(
        header
        and header["artifact"] == "Architecture"
        and header["item"] == "Question"
        and separator
        and context[header.end() :] == question
        and reply == answer
        and comment
        == AIMessage(
            "user",
            render_prompt(
                "shared/evidence_service_messages", "review_comment", id=key, body=body
            ),
        )
    )


def _resolved_control(
    base: ArchitectureDesign,
    draft: ArchitectureDesign,
    evidence: ApprovedEvidence,
) -> tuple[AIMessage, set[str]] | None:
    """Bind a single resolved question to its answer and affected requirements."""
    if len(base.unresolved_inputs) != 1 or draft.unresolved_inputs:
        return None
    if draft.decisions[:-1] != base.decisions or not draft.decisions:
        return None
    question = base.unresolved_inputs[0]
    answers = [
        (message, answer)
        for message in evidence.decision_messages
        for key, asked, answer in message.decision_records
        if key in evidence.architecture_answer_ids
        and question_key(asked) == question_key(question)
        and substantive_answer(answer)
    ]
    if len(answers) != 1 or len(answers[0][0].decision_records) != 1:
        return None
    message, answer = answers[0]
    if not _same_answer(evidence.review_messages, message.decision_records[0]):
        return None
    expected = base.model_copy(deep=True)
    expected.decisions = draft.decisions
    expected.unresolved_inputs = []
    changed = []
    for old, new in zip(expected.views, draft.views, strict=True):
        if len(old.controls) != len(new.controls):
            return None
        for index, (before, after) in enumerate(
            zip(old.controls, new.controls, strict=True)
        ):
            if before != after:
                changed.extend((before, after))
                old.controls[index] = after
    if len(changed) != 2 or expected != draft:
        return None
    required = set(_REQUIREMENT.findall(question))
    if not required:
        return None
    required.update(
        _REQUIREMENT.findall(" ".join([*changed, answer, draft.decisions[-1]]))
    )
    if not required <= {row.requirement_id for row in draft.coverage}:
        return None
    return message, required


def _dependent_claims(draft: ArchitectureDesign, requirements: set[str]) -> set[str]:
    """Include all mapped and cited components, their incident links and endpoints."""
    nodes = {
        node
        for row in draft.coverage
        if row.requirement_id in requirements
        for node in row.node_ids
    }
    affected = set()
    for view in draft.views:
        if view.not_applicable is not None and any(
            ref.reference_id in requirements for ref in view.not_applicable.evidence
        ):
            affected.add("ARCH-AI-NOT-APPLICABLE")
        prefix = f"ARCH-{view.kind.upper()}"
        seeds = {
            f"{prefix}-{name}-{i:03d}"
            for name, items in (("NODE", view.nodes), ("EDGE", view.edges))
            for i, item in enumerate(items, 1)
            if any(
                (ref if isinstance(ref, str) else ref.reference_id) in requirements
                for ref in item.evidence
            )
            or (isinstance(item, ArchitectureNode) and item.node_id in nodes)
        }
        for name, indices in _claim_rows(view, seeds).items():
            affected.update(
                f"{prefix}-{name[:-1].upper()}-{i + 1:03d}" for i in indices
            )
    return affected


def _same_shared_design(base: ArchitectureDesign, draft: ArchitectureDesign) -> bool:
    """Confirm every field excluded from global-check claim hashes stayed identical."""
    if (
        base.decisions != draft.decisions
        or base.unresolved_inputs != draft.unresolved_inputs
        or base.title != draft.title
        or base.deployment_override != draft.deployment_override
        or base.build_profile_id != draft.build_profile_id
        or [r for r in base.coverage if r.representation == "design_note"]
        != [r for r in draft.coverage if r.representation == "design_note"]
    ):
        return False
    base_views = {view.kind: view for view in base.views}
    draft_views = {view.kind: view for view in draft.views}
    if base_views.keys() != draft_views.keys():
        return False
    return all(
        base_views[kind].controls == draft_views[kind].controls
        and base_views[kind].assumptions == draft_views[kind].assumptions
        and base_views[kind].runtime_model == draft_views[kind].runtime_model
        and base_views[kind].not_applicable == draft_views[kind].not_applicable
        and base_views[kind].title == draft_views[kind].title
        for kind in base_views
    )


@dataclass
class ArchitectureClaimHistory:
    """Bind completed claim checks to the actual published architecture and inputs."""

    evidence: ApprovedEvidence
    checked: tuple[str, str, dict[str, str]] | None = None
    inherited: set[str] = field(default_factory=set, init=False)
    question_messages: tuple[AIMessage, ...] = ()

    def scope(
        self,
        request: AIRequest,
        provider: AIProvider,
        policy: dict,
        *,
        without: AIMessage | None = None,
    ) -> str:
        """Owner feedback stays in every new review; match all stable inputs here."""
        stable = replace(
            request,
            messages=tuple(
                m for m in self.evidence.decision_messages if m is not without
            ),
            thinking_level=gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL,
            # This reuse check already pins the version, each underlying input
            # object, policy, decisions and selected source content below.
            evidence_selection=None,
            sources=tuple(
                s for s in request.sources if s.category != "prior_architecture_design"
            ),
        )
        return request_digest(
            stable,
            provider,
            policy=policy,
            project_version=str(self.evidence.system_version_id),
            inputs=[
                (str(e.artifact_id), str(e.object_id), e.checksum_sha256)
                for e in (self.evidence, *self.evidence.additional)
            ],
        )

    async def previous(
        self,
        storage: ArtifactStorage,
        request: AIRequest,
        provider: AIProvider,
        policy: dict,
        draft: ArchitectureDesign,
        *,
        allow_revision_diff: bool = False,
    ) -> dict[str, str]:
        """Read only the predecessor selected and verified by the evidence service."""
        prior = self.evidence.prior
        target = single_revision_target(self.evidence.review_messages)
        if prior is None or self.evidence.revalidate_prior:
            return {}
        raw = prior.source.content
        if (
            hashlib.sha256(raw.encode() if isinstance(raw, str) else raw).hexdigest()
            != prior.checksum_sha256
        ):
            return {}
        with suppress(ValidationError, DomainError, OSError):
            base = ArchitectureDesign.model_validate_json(raw)
            answer = None
            affected = set()
            if self.question_messages and target is None:
                resolved = _resolved_control(base, draft, self.evidence)
                if resolved is None:
                    return {}
                answer, requirements = resolved
                affected = _dependent_claims(draft, requirements)
                if not affected:
                    return {}
            elif target not in {"ai", "infrastructure"} or not (
                _same_shared_design(base, draft)
                if allow_revision_diff
                else _single_component_edit(base, draft, target)
            ):
                return {}
            scope = self.scope(request, provider, policy, without=answer)
            key = (
                f"review-cache/published-architecture/{scope}/"
                f"{prior.checksum_sha256}.json"
            )
            saved = await read_json(storage, key, 5_000_000) or {}
            claims = saved.get("claims")
            if isinstance(claims, dict) and saved.get("checksum") == _fingerprint(
                key, claims
            ):
                return {k: v for k, v in claims.items() if k not in affected}
        return {}

    async def review_small(
        self,
        storage: ArtifactStorage,
        request: AIRequest,
        provider: AIProvider,
        focus: str,
        draft: ArchitectureDesign,
        subjects: dict[str, tuple[str, str]],
        review: partial,
    ) -> AIResult:
        """Keep one whole-design review, including every requirement and question."""
        if request.recovery or request.messages != (
            *self.evidence.generation_messages,
            *self.question_messages,
        ):
            return await review()
        policy = dict(
            contract="architecture-integrated-v1",
            focus=focus,
            schema=_schema_contract(ArtifactQualityReview),
            reviewer=gemini_config.GEMINI_REVIEW_MODEL,
            thinking=gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL,
        )
        claims = {
            key: value
            for view in draft.views
            for key, value in _claim_hashes(draft, view, global_check=True).items()
        }
        if not claims.keys() <= subjects.keys():
            return await review()
        previous = await self.previous(storage, request, provider, policy, draft)
        inherited = {
            key for key, digest in claims.items() if previous.get(key) == digest
        }
        pending = {key: row for key, row in subjects.items() if key not in inherited}
        result = await review(coverage_subjects=pending)
        self.inherited = inherited
        self.checked = (
            self.scope(request, provider, policy),
            hashlib.sha256(draft.model_dump_json().encode()).hexdigest(),
            claims,
        )
        return result

    async def save(
        self,
        storage: ArtifactStorage,
        reviewed: ArchitectureDesign,
        published: ArchitectureDesign,
    ) -> None:
        """Publish proof only after a successful whole-design and local review."""
        if not self.checked:
            return
        scope, digest, claims = self.checked
        if digest != hashlib.sha256(reviewed.model_dump_json().encode()).hexdigest():
            return
        published_id = hashlib.sha256(published.model_dump_json().encode()).hexdigest()
        key = f"review-cache/published-architecture/{scope}/{published_id}.json"
        # Host normalization can change a component after review. Only claims
        # checked in the exact published form qualify, even if an owner later
        # reverts a normalized component to its original pre-publication value.
        if published_id != digest:
            claims = {
                subject: value
                for view in published.views
                for subject, value in _claim_hashes(
                    published, view, global_check=True
                ).items()
                if claims.get(subject) == value
            }
        with suppress(DomainError, OSError):
            await save_json(
                storage, key, {"claims": claims, "checksum": _fingerprint(key, claims)}
            )
            groups = [
                {
                    "check": "independent_review",
                    "items": sorted(keys),
                    "reused": inherited,
                }
                for inherited, keys in [
                    (True, self.inherited & claims.keys()),
                    (False, claims.keys() - self.inherited),
                ]
                if keys
            ]
            summary_key = (
                f"evidence/architecture-checks/{self.evidence.system_version_id}/"
                f"{self.evidence.fingerprint}/{published_id}.json"
            )
            await save_json(
                storage,
                summary_key,
                {"groups": groups, "checksum": _fingerprint(summary_key, groups)},
            )


async def architecture_check_summary(
    storage: ArtifactStorage, version: UUID, input_hash: str, digest: str
) -> list[dict]:
    """Read the checks for the exact saved artifact and input hash."""
    key = f"evidence/architecture-checks/{version}/{input_hash}/{digest}.json"
    saved = await read_json(storage, key, 5_000_000)
    if (
        saved
        and isinstance(saved.get("groups"), list)
        and saved.get("checksum") == _fingerprint(key, saved["groups"])
    ):
        return saved["groups"]
    return []


def _passed_locations(review: ArtifactQualityReview, assigned: set[str]) -> set[str]:
    """Reuse only explicit passes outside the reported rows or collections."""
    if any(d.status != "consistent" for d in review.decision_checks):
        return set()
    passed = {r.candidate_location for r in review.coverage if r.status == "covered"}
    failed = {r.candidate_location for r in review.coverage if r.status != "covered"}
    if not (passed | failed) <= assigned:
        return set()
    clean = passed - failed
    for finding in review.findings:
        # A status/evidence finding can refer to an otherwise covered label.
        match = re.fullmatch(
            r"((?:infrastructure|ai)\.(?:nodes|edges))(?:\[(\d+)\](?:\.\w+)?)?",
            finding.location,
        )
        if not match:
            if finding.location.startswith(
                ("/views/", "/coverage", "/technology_stack")
            ):
                continue
            return set()
        section, index = match.groups()
        prefix = f"{section}[" if index is None else f"{section}[{index}]."
        affected = {loc for loc in assigned if loc.startswith(prefix)}
        if not affected:
            return set()
        clean -= affected
    return clean


async def check_permissions(
    provider: AIProvider,
    request: AIRequest,
    draft: ArchitectureDesign,
    storage: ArtifactStorage | None,
    usage: list[AIResult],
) -> ArtifactQualityReview | None:
    """Check the authority behind controls against original decisions."""
    # Only scheduled alongside the full cross-view review. Keep original control
    # positions, decisions, scope, assumptions and open questions. Rechecking
    # links and provisioning here would also invalidate an unchanged permission
    # verdict whenever a citation or diagram connection is corrected.
    controls = draft.model_copy(
        update={
            "title": "",
            "coverage": [],
            "views": [
                view.model_copy(update={"nodes": [], "edges": []})
                for view in draft.views
            ],
            "technology_stack": [],
        }
    )
    subjects = {
        f"ARCH-{view.kind.upper()}-CONTROL-{index + 1:03d}": (
            f"/views/{position}/controls/{index}",
            control,
        )
        for position, view in enumerate(draft.views)
        for index, control in enumerate(view.controls)
    }
    scoped = replace(
        request,
        sources=tuple(
            source
            for source in request.sources
            if source.category
            not in {
                "data_mapping_feasibility",
                "entity_relationship_design",
                "prior_architecture_design",
            }
        ),
        prompt_version=request.prompt_version + "-permissions-v2",
    )
    try:
        usage.append(
            await review_artifact(
                provider,
                scoped,
                controls,
                coverage_subjects=subjects,
                review_instruction=load_agent_prompt(
                    AgentPromptName.SHARED_EVIDENCE_CONTRACT
                )
                + "\n\n"
                + render_prompt(
                    "interactive_prototype/draft_cache_messages",
                    "architecture_permissions",
                ),
                include_generation_contract=False,
                enforce_source_inventory=False,
                resume_coverage=True,
                require_candidate_quotes=True,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                storage=storage,
            )
        )
    except QualityReviewError as exc:
        return exc.review
    return None


def _claim_mapping(source: AISource, quotes: set[str]) -> AISource:
    """Retain the full feasibility assessment for claims citing only its rows."""
    if not quotes or not isinstance(source.content, str):
        return source
    try:
        packed = json.loads(source.content)
        design = packed["evidence"]
        table = design["feature_feasibility"]
        if (
            set(packed) - {"format", "evidence", "citation_key"}
            or set(design)
            != {
                "target_entities",
                "design_rationale",
                "mappings",
                "unmapped_fields",
                "feature_feasibility",
                "unresolved_questions",
            }
            or set(table) != {"columns", "rows"}
            or "requirement_id" not in table["columns"]
            or len(set(table["columns"])) != len(table["columns"])
            or any(
                not isinstance(row, list) or len(row) != len(table["columns"])
                for row in table["rows"]
            )
        ):
            return source
        rows = json.dumps(table["rows"], ensure_ascii=False, separators=(",", ":"))
        if not all(quote in rows for quote in quotes):
            return source
        del design["target_entities"], design["mappings"]
        packed.pop("citation_key", None)
        packed["format"] = "Read each row in the order of the listed columns."
        text = json.dumps(packed, ensure_ascii=False, separators=(",", ":"))
    except KeyError, TypeError, ValueError, RecursionError:
        return source
    return replace(source, content=text, cacheable=False)


def _dependency_cases(
    request: AIRequest,
    draft: ArchitectureDesign,
    baseline: AISource,
    required: set[str],
    direct: set[str],
) -> AISource:
    """Keep dependent rules and remove only unreferenced, graph-covered examples."""
    flows = [s for s in request.sources if s.category == "data_flow_design"]
    if len(flows) != 1 or direct == required or not isinstance(baseline.content, str):
        return baseline
    pattern = r"\bREQ-\d+-SC-\d+\b"
    counts = Counter(re.findall(pattern, baseline.content))
    linked = set(re.findall(pattern, draft.model_dump_json()))
    for message in request.messages:
        linked.update(re.findall(pattern, message.text))
    try:
        paths = approved_paths(flows[0], require_outcomes=True)
        cases = set(FLOW_SCENARIO_SECTIONS.findall(baseline.content))
        if not (paths | linked) <= cases:
            return baseline
        removable = {
            key
            for key in paths - linked
            if counts[key] == 1 and key.partition("-SC-")[0] not in direct
        }
        return (
            scoped_path_baseline(baseline, required, removable)
            if removable
            else baseline
        )
    except KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError:
        return baseline


def _claim_sources(
    request: AIRequest,
    draft: ArchitectureDesign,
    visible: list[ArchitectureNode | ArchitectureEdge],
    *,
    global_check: bool,
) -> tuple[AISource, ...]:
    """Scope cited claims only when a whole-design review sees all inputs."""
    cited = {
        ref if isinstance(ref, str) else ref.reference_id
        for item in visible
        for ref in item.evidence
    }
    sources = tuple(
        s if s.category in _CORE else replace(s, cacheable=False)
        for s in request.sources
        if s.category in _CORE or str(s.artifact_id) in cited
    )
    if not global_check:
        return sources
    if not visible or not all(item.evidence for item in visible):
        return request.sources
    required = {row.requirement_id for row in draft.coverage}
    known = {str(s.artifact_id): s for s in sources}
    if len(known) != len(sources) or not cited <= required | known.keys():
        return request.sources
    quotes: dict[str, set[str]] = {}
    for item in visible:
        for ref in item.evidence:
            key = ref if isinstance(ref, str) else ref.reference_id
            if key in known:
                text = known[key].content
                if (
                    isinstance(ref, str)
                    or not ref.quote
                    or not isinstance(text, str)
                    or ref.quote not in text
                ):
                    return request.sources
                quotes.setdefault(key, set()).add(ref.quote)
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if len(baselines) != 1 or not isinstance(baselines[0].content, str):
        return sources
    baseline = baselines[0]
    if str(baseline.artifact_id) in cited or "decision_required" in baseline.content:
        return sources
    headings = re.findall(r"(?m)^## (REQ-\d+)\b", baseline.content)
    if sorted(headings) != sorted(required):
        return sources
    owners = cited & required
    if not owners:
        return sources
    # Include coverage for each assigned component and its connection endpoints.
    nodes = {n.node_id for n in visible if isinstance(n, ArchitectureNode)}
    for edge in visible:
        if isinstance(edge, ArchitectureEdge):
            nodes.update((edge.source, edge.target))
    owners.update(
        row.requirement_id for row in draft.coverage if nodes.intersection(row.node_ids)
    )
    message_refs = {
        key
        for message in request.messages
        for key in re.findall(r"\bREQ-\d+(?:-SC-\d+)?\b", message.text)
    }
    owners.update(message_refs & required)
    for section in re.split(r"(?m)(?=^## )", baseline.content):
        match = re.match(r"## (REQ-\d+)\b", section)
        if not match:
            continue
        # Cross-cutting obligations and open decisions belong to every reviewer.
        if not re.search(r"(?m)^- \*\*Type:\*\* (functional|business)$", section):
            owners.add(match[1])
    if not owners <= required:
        return sources
    compact = _dependency_cases(request, draft, baseline, required, owners)
    owners.update(key.partition("-SC-")[0] for key in message_refs)
    if not owners <= required:
        return sources
    selected = tuple(compact if s is baseline else s for s in sources)
    _, scoped = mapping_scope(selected, owners, required, propagate=False)
    owners.update(
        key
        for s in scoped
        if s.category == "requirement_baseline"
        for key in _REQUIREMENT.findall(str(s.content))
    )
    anchors = {
        quote
        for source in sources
        if source.category == "context_package"
        for quote in quotes.get(str(source.artifact_id), ())
    }
    scoped = scope_context(scoped, owners=owners, references=anchors, cited_only=True)
    return tuple(
        _claim_mapping(s, quotes.get(str(s.artifact_id), set()))
        if s.category == "data_mapping_feasibility"
        else s
        for s in scoped
    )


async def review_architecture_claims(
    provider: AIProvider,
    request: AIRequest,
    draft: ArchitectureDesign,
    subjects: dict[str, tuple[str, str]],
    storage: ArtifactStorage | None,
    usage: list[AIResult],
    focus: str,
    passed: dict[str, set[str]],
    *,
    cross_review: Callable[[], Awaitable[AIResult]] | None = None,
    history: ArchitectureClaimHistory | None = None,
) -> None:
    """Check large views independently. Only successful checks are reusable."""
    if (
        history is not None
        and cross_review is not None
        and history.question_messages
        and request.messages
        == (*history.evidence.generation_messages, *history.question_messages)
    ):
        # Only the whole-design reviewer can see decisions and open questions.
        # Local reviewers still receive the complete owner answers and comments.
        request = replace(request, messages=history.evidence.generation_messages)
    policy = workspace_architecture_policy()
    instruction = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt(
            "interactive_prototype/draft_cache_messages", "architecture_claims"
        )
    )
    contract = dict(
        contract="architecture-claims-v4",
        global_check=cross_review is not None,
        local_thinking=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        focus=focus,
        instruction=instruction,
        workspace_policy=policy,
        schema=_schema_contract(ArtifactQualityReview),
        reviewer=gemini_config.GEMINI_REVIEW_MODEL,
        thinking=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    scope = request_digest(request, provider, **contract)
    proof_scope = None
    parent_claims = {}
    checked_claims = {}
    inherited = set()
    if (
        history is not None
        and storage is not None
        and cross_review is not None
        and request.messages == history.evidence.generation_messages
    ):
        proof_scope = history.scope(request, provider, contract)
        parent_claims = await history.previous(
            storage,
            request,
            provider,
            contract,
            draft,
            allow_revision_diff=True,
        )

    async def check(view: ArchitectureView) -> ArtifactQualityReview | None:
        """Review one architecture view against its matching cache entry."""
        key = f"review-cache/architecture-{scope}-{view.kind}.json"
        claims = _claim_hashes(draft, view, global_check=cross_review is not None)
        checked_claims.update(claims)
        if storage is not None and key not in passed:
            prior = await read_json(storage, key, 5_000_000) or {}
            hashes = prior.get("passed")
            if (
                isinstance(hashes, list)
                and all(isinstance(h, str) for h in hashes)
                and prior.get("checksum") == _fingerprint(key, hashes)
            ):
                passed[key] = set(hashes)
        known = passed.get(key, set())
        pending = {
            k: subjects[k]
            for k, digest in claims.items()
            if digest not in known and parent_claims.get(k) != digest
        }
        inherited.update(claims.keys() - pending.keys())
        if not pending:
            return None
        rows = (
            _claim_rows(view, set(pending))
            if cross_review is not None and len(pending) < len(claims)
            else None
        )
        visible = [
            item
            for name in ("nodes", "edges")
            for i, item in enumerate(getattr(view, name))
            if rows is None or i in rows[name]
        ]
        sources = _claim_sources(
            request, draft, visible, global_check=cross_review is not None
        )
        local = replace(
            request, sources=sources, prompt_version=request.prompt_version + "-claims"
        )
        try:
            result = await review_artifact(
                provider,
                local,
                view,
                coverage_subjects=pending,
                review_rows=rows,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
                storage=storage,
                review_instruction=instruction,
                focus=(
                    policy
                    if any(item.status == "proposed" for item in visible)
                    else ""
                ),
                include_generation_contract=False,
                resume_coverage=True,
                enforce_source_inventory=False,
            )
        except QualityReviewError as exc:
            rejection = exc.review
            clean = _passed_locations(rejection, {loc for loc, _ in pending.values()})
            if not clean:
                return rejection
            passed[key] = known | {
                claims[k] for k, (loc, _) in pending.items() if loc in clean
            }
        else:
            rejection = None
            usage.append(result)
            passed[key] = set(claims.values())
        if storage is not None:
            hashes = sorted(passed[key])
            await save_json(
                storage, key, {"passed": hashes, "checksum": _fingerprint(key, hashes)}
            )
        return rejection

    async def check_connections(
        review: Callable[[], Awaitable[AIResult]],
    ) -> ArtifactQualityReview | None:
        """Review dependencies across the architecture views."""
        try:
            usage.append(await review())
        except QualityReviewError as exc:
            return exc.review
        return None

    checks = [partial(check, view) for view in draft.views if view.nodes]
    controls = [control for view in draft.views for control in view.controls]
    needs_permissions = any(view.not_applicable for view in draft.views) or any(
        re.search(
            r"\b(?:role|permission|access|authoriz|authoris|rbac|scope|visibility|grant|denied|privilege)",
            control,
            re.I,
        )
        for control in controls
    )
    if cross_review is not None and controls and needs_permissions:
        checks.append(
            partial(check_permissions, provider, request, draft, storage, usage)
        )
    if cross_review is not None:
        # The cross-view check reads the entire architecture. Give it a slot
        # immediately, then keep the canonical diagnostic order for repairs.
        shared, *outcomes = await run_independent(
            [partial(check_connections, cross_review), *checks]
        )
        outcomes.append(shared)
    else:
        outcomes = await run_independent(checks)
    QualityReviewError.raise_for_failures(outcomes)
    if proof_scope is not None:
        history.inherited = inherited
        history.checked = (
            proof_scope,
            hashlib.sha256(draft.model_dump_json().encode()).hexdigest(),
            checked_claims,
        )
