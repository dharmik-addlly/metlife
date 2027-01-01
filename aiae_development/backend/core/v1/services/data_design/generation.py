"""Generate the four governed Data Design deliverables.

This service prepares approved and raw evidence, invokes the configured provider with a
strict schema, validates cross references, and delegates atomic JSON persistence.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import replace
from functools import partial
from time import perf_counter
from uuid import UUID, uuid4

from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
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
    AISource,
    ProviderMeter,
    json_safe_asdict,
    reported_total,
    request_digest,
    single_revision_target,
    source_identity,
)
from core.v1.services.agents.runtime.decision_evidence import (
    question_key,
    substantive_answer,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.evidence_scope import (
    bind_evidence_selection,
    draft_sources,
    scoped_evidence_request,
)
from core.v1.services.agents.runtime.model_work import (
    defer_preparation,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.data_design.catalog_repair import (
    CatalogRepair,
    catalog_draft_request,
    repair_authorities,
    restore_catalog_references,
    validate_catalog_preflight,
)
from core.v1.services.data_design.complexity import simple_design
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    DataDesignEvidenceService,
    compact_flow_sources,
    compact_mapping_sources,
    compact_review_mapping,
    design_prompt_sources,
    flow_prompt_sources,
    pack_rows,
)
from core.v1.services.data_design.field_rename import rename_candidate
from core.v1.services.data_design.flow_draft import (
    complete_scenario_owners,
    draft_sections,
)
from core.v1.services.data_design.flow_review import (
    LARGE_FLOW_EDIT_STEPS,
    FlowChecks,
    FlowRepairBudget,
    ScenarioReviewError,
    defect_key,
    flow_fields,
    flow_patch_prompt,
    flow_repair_detail,
    owner_route_locks,
    require_editable_flow_rows,
    required_route_ids,
    review_flow,
    shared_route_focus,
    unresolved_flow_items,
)
from core.v1.services.data_design.flow_scope import pack_request_routes
from core.v1.services.data_design.flow_views import (
    INLINE_SCENARIOS,
    FlowViewAdditions,
    FlowViewRevision,
    GraphAndRouteError,
    RoutePlanError,
    RoutePlanRevision,
    check_route_plan,
    complete_required_decisions,
    complete_router_journey,
    draft_graph,
    retain_valid_views,
    select_views,
)
from core.v1.services.data_design.flow_write_history import recover_generated_write
from core.v1.services.data_design.flow_write_repair import (
    bind_generated_write,
    verified_write_contract,
)
from core.v1.services.data_design.group_receipts import record_review
from core.v1.services.data_design.mapping_batches import (
    can_plan_entities,
    compact_mapping_eligible,
    generate_mapping,
    prepare_plan,
)
from core.v1.services.data_design.mapping_repair import MappingRepair
from core.v1.services.data_design.mapping_review import (
    can_review_groups,
    local_mapping_edit,
    mapping_review_binding,
    record_mapping_review,
    review_mapping,
    scoped_request,
    selected_mapping_scope,
    verified_mapping,
)
from core.v1.services.data_design.model_draft import (
    LocalDecisionError,
    QuestionDraft,
    generate_design,
    model_draft_request,
)
from core.v1.services.data_design.model_integrity import (
    FlowRevisionRequired,
    VerifiedERWrite,
    apply_generated_write,
    needs_deletion_question_review,
    prepare_model_review,
)
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.model_repair import (
    BlockedModel,
    ModelRepair,
    blocked_model_key,
    model_edit_context,
    model_patch_view,
    model_revision_context,
    patch_sources,
    require_local_edit,
    restore_bindings,
    restore_model_references,
    structural_sources,
)
from core.v1.services.data_design.model_repair import (
    blocked_model_reference as model_reference,
)
from core.v1.services.data_design.model_review import review_model
from core.v1.services.data_design.persistence import (
    DataDesignPersistence,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    MappingValidationError,
    ModelValidationError,
    RenderedDataDesign,
    WorkflowValidationError,
    separate_store_notice,
)
from core.v1.services.data_design.revisions import (
    MappingRevision,
    SourceCatalogRevision,
    apply_inventory_revision,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataFlowRevision,
    DataFlowStep,
    DataModelRevision,
    DataSource,
    DataSourceCatalog,
    DataSourceInventoryDraft,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
    SourceNameRevision,
    TargetEntity,
)
from core.v1.services.data_design.source_inventory import DataDesignSourceInventory
from core.v1.services.data_design.source_reconciliation import (
    CatalogInventoryError,
    SourceNameRepair,
    qualify_catalog_evidence,
    reconcile_database_references,
    validate_catalog_inventory,
)
from core.v1.services.data_design.specs import (
    MAPPING_SPEC,
    MODEL_SPEC,
    SPECS,
    DataDesignSpec,
)
from core.v1.services.data_design.tabular_evidence import (
    mapped_samples,
    prepare_workbooks,
)
from core.v1.services.lifecycle.evidence_queries import approved_requirement_items
from core.v1.services.lifecycle.execution_service import (
    ExecutionService,
    SaveInterrupted,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.lifecycle.review_draft import (
    FLOW_REVIEW_PENDING,
    MODEL_QUESTIONS_PENDING,
    ReviewDraft,
)
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    scenario_heading_ids,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignArtifactResponse, DataDesignStep
from model.database.v1 import System, WorkItem
from utils.v1.errors import (
    DomainError,
    MappingRevisionRequired,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)
_MAX_ATTEMPTS = 5
_MAX_FLOW_REVIEW_PASSES = 3


def _unresolved_contract_fields(
    catalog: dict, output: MappingFeasibilityDesign, evidence: DataDesignEvidence
) -> set[tuple[str, str]]:
    """Keep unknown fields blocked unless a confirmed binding cites its saved answer."""
    unknown = {
        (item["source_id"], field["name"])
        for item in catalog["sources"]
        if item.get("origin") == "application_created"
        and item.get("creation_authority")
        for field in item["fields"]
        if field["availability"] == "unknown"
    }
    pending = {question_key(q) for q in catalog.get("unresolved_questions", [])}
    proofs = {
        "Recorded answer: " + answer
        for question, answer in getattr(evidence, "catalog_answers", ())
        if question_key(question) in pending
    }
    if not proofs:
        return unknown
    # Every binding of the same field must retain its artifact citation.
    # Independent review checks the quoted decision actually settles its meaning.
    return {
        (row.source_id, row.source_field)
        for row in output.mappings
        if (row.source_id, row.source_field) in unknown
        and not (
            proofs.intersection(row.source_references)
            and any(
                not ref.startswith("Recorded answer: ") for ref in row.source_references
            )
        )
    }


def _simple_catalog(catalog: DataSourceCatalog, requirements: set[str]) -> bool:
    """Bound the cheaper reasoning path to small application-owned contracts."""
    return (
        len(requirements) <= 6
        and len(catalog.sources) <= 4
        and sum(len(s.fields) for s in catalog.sources) <= 24
        and all(
            s.origin == "application_created"
            and s.creation_authority
            and all(f.availability != "unknown" for f in s.fields)
            for s in catalog.sources
        )
    )


def _simple_mapping(output: MappingFeasibilityDesign) -> bool:
    """Escalate complex state, unresolved bindings and mixed evidence."""
    return (
        len(output.target_entities) <= 6
        and len(output.mappings) <= 32
        and not output.unmapped_fields
        and not any(e.state_role for e in output.target_entities)
        and all(m.status == "confirmed" for m in output.mappings)
    )


def _repair_thinking_level(
    step: DataDesignStep,
    attempt: int,
    exc: BaseException,
    *,
    local_mapping_fix: bool,
    local_model_fix: bool,
) -> str:
    """Use low thinking on initial mechanical flow repairs; keep medium on reviews."""
    if step is DataDesignStep.FLOW:
        local_flow_fix = (
            attempt < 2
            and not isinstance(exc, QualityReviewError)
            and isinstance(
                exc, (RoutePlanError, DataDesignValidationError, GraphAndRouteError)
            )
        )
        return (
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            if local_flow_fix
            else gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
        )
    if local_mapping_fix:
        return gemini_config.GEMINI_DESIGN_THINKING_LEVEL
    if attempt == 0 and local_model_fix:
        return gemini_config.GEMINI_THINKING_LEVEL
    return gemini_config.GEMINI_REVIEW_THINKING_LEVEL


def _local_mapping_fix(
    repair: MappingRepair | None, issue: ProviderUnavailableError, simple_catalog: bool
) -> bool:
    """Use standard reasoning for a small correction with an exact scope."""
    if not repair or repair.whole_assessment:
        return False
    if isinstance(issue, MappingValidationError):
        return (
            len(repair.fields) <= 4
            and len(repair.feasibility_ids) <= 4
            and len(repair.draft.mappings) <= 32
            and not any(e.state_role for e in repair.draft.target_entities)
        )
    if isinstance(issue, QualityReviewError) and any(
        f.severity == "blocker" for f in issue.review.findings
    ):
        return False
    return (simple_catalog and _simple_mapping(repair.draft)) or (
        not repair.target_fields
        and not repair.fields
        and 0 < len(repair.feasibility_ids) <= 3
        and all(
            f.requirement_id in repair.verified_ids | repair.feasibility_ids
            for f in repair.draft.feature_feasibility
        )
    )


def _mapping_review(
    request: AIRequest,
    options: dict,
    repair: MappingRepair,
    output: MappingFeasibilityDesign,
    *,
    original: AISource | None = None,
) -> tuple[AIRequest, dict]:
    """Narrow the next pass only after a validated, traceable local repair."""
    scope = repair.review_scope(output, request.sources, original=original)
    if scope is None:
        return request, options
    owners, sources, rows = scope
    if owners <= repair.feasibility_ids:
        sources = repair.patch_sources(sources)
    return replace(request, sources=sources), _mapping_review_options(
        options, owners, rows
    )


def _mapping_review_options(
    options: dict, owners: set[str], rows: dict[str, set[int]]
) -> dict:
    """Limit the mapping reviewer to the affected owners and verified row positions."""
    return {
        **options,
        "required_coverage_ids": owners,
        "review_rows": rows,
        "focus": options["focus"]
        + "\n"
        + render_prompt(
            "data_design/generation_messages",
            "mapping_patch_review",
            owners=json.dumps(sorted(owners)),
        ),
    }


def _apply_entity_edits(merged: dict, edits: dict, removed: set[str]) -> None:
    """Keep field and uniqueness changes independent of whole-table replacements."""
    field_edits = edits.pop("field_edits", [])
    rule_edits = edits.pop("rule_edits", [])
    if field_edits or rule_edits:
        entities = {row["entity_id"]: row for row in merged["entities"]}
        replaced = {row["entity_id"] for row in edits["entities"]} | removed
        seen_rules = set()
        for update in rule_edits:
            key = update["entity_id"]
            if key not in entities or key in replaced or key in seen_rules:
                raise DataDesignValidationError("Edit rules once per existing entity.")
            entities[key]["unique_rules"] = update["unique_rules"]
            seen_rules.add(key)
        seen = set()
        for change in field_edits:
            key, field = change["entity_id"], change["field"]
            target = key, field["name"]
            if key not in entities or key in replaced or target in seen:
                raise DataDesignValidationError(
                    "Edit each field once on an existing, unchanged entity."
                )
            seen.add(target)
            fields = {row["name"]: row for row in entities[key]["fields"]}
            fields[field["name"]] = field
            entities[key]["fields"] = list(fields.values())


def _extended_branch_labels(
    before: DataFlowStep, after: DataFlowStep
) -> dict[tuple[str, str], str]:
    """Track label extensions on unambiguous, unchanged connections only."""
    old = Counter(edge.to_step_id for edge in before.transitions)
    new = Counter(edge.to_step_id for edge in after.transitions)
    labels = {edge.to_step_id: edge.condition for edge in after.transitions}
    original = {edge.condition for edge in before.transitions}
    current = {edge.condition for edge in after.transitions}
    return {
        (before.step_id, edge.condition): labels[edge.to_step_id]
        for edge in before.transitions
        if old[edge.to_step_id] == new[edge.to_step_id] == 1
        and edge.condition not in current
        and labels[edge.to_step_id] not in original
        and labels[edge.to_step_id].startswith(edge.condition + " ")
    }


def _forced_overviews(draft: DataFlowDesign, changed: DataFlowStep) -> list[dict]:
    """Refresh an inherited pointer only when every valid overview needs the edge."""
    steps = {s.step_id: s for s in draft.steps}
    original = steps.get(changed.step_id)
    editable = {"description", "rules", "transitions"}
    if (
        not original
        or original.kind != "decision"
        or original.model_dump(exclude=editable) != changed.model_dump(exclude=editable)
    ):
        return []
    before, after = original.transitions, changed.transitions
    destinations = [e.to_step_id for e in before]
    if destinations != [e.to_step_id for e in after] or any(
        len({e.condition.strip().casefold() for e in edges}) != len(edges)
        for edges in (before, after)
    ):
        return []
    edits = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
    if len(edits) != 1:
        return []
    old, new = edits[0]
    targets = {t.label: t for t in draft.required_views}
    if destinations.count(old.to_step_id) != 1 or any(
        b.from_step_id == changed.step_id
        for t in targets.values()
        for b in t.required_branches
    ):
        return []
    # Test the full graph, not just the prior selection. A bypass anywhere
    # means the author must select a route again.
    outgoing = {k: [e.to_step_id for e in s.transitions] for k, s in steps.items()}
    if any(dest not in steps for row in outgoing.values() for dest in row):
        return []
    destinations.remove(old.to_step_id)
    without = outgoing | {changed.step_id: destinations}
    refreshed = []
    for view in draft.workflows or ():
        if view.scenario_ids:
            return []
        indexes = [
            i
            for i, b in enumerate(view.branches)
            if b.from_step_id == changed.step_id and b.condition == old.condition
        ]
        if not indexes:
            continue
        target, entry = targets.get(view.label), view.entry_step_id
        if not target or entry not in steps or len(indexes) != 1:
            return []
        required = set(target.required_step_ids)
        available = DataDesignRenderer._reachable([entry], outgoing)
        bypass = DataDesignRenderer._reachable([entry], without)
        if not required <= available or required <= bypass:
            return []
        row = view.model_dump()
        row["branches"][indexes[0]]["condition"] = new.condition
        refreshed.append(row)
    return refreshed


def _apply_design_revision(
    draft: DataFlowDesign | EntityRelationshipDesign,
    revision: DataFlowRevision | DataModelRevision,
    review_targets: frozenset[str] = frozenset(),
) -> BaseModel:
    """Merge agent-selected edits by stable ID, then validate the entire design."""
    if isinstance(revision, DataFlowRevision) and isinstance(draft, DataFlowDesign):
        sections = {"steps": "step_id"}
        removed = set(revision.remove_step_ids)
        removal_field = "remove_step_ids"
    elif isinstance(revision, DataModelRevision) and isinstance(
        draft, EntityRelationshipDesign
    ):
        sections = {"entities": "entity_id", "relationships": "relationship_id"}
        removed = set(revision.remove_ids)
        removal_field = "remove_ids"
    else:
        raise DataDesignValidationError("Return a revision for the current design.")
    edits = {
        key: value
        for key, value in revision.model_dump(
            mode="json", exclude={removal_field}
        ).items()
        if value is not None
    }
    merged = draft.model_dump(mode="json")
    if isinstance(revision, FlowViewRevision) and isinstance(draft, DataFlowDesign):
        edits.pop("step_edits")
        steps = revision.expanded(draft)
        if (
            len(steps) == 1
            and review_targets == {steps[0].step_id}
            and not removed
            and not revision.remove_workflow_labels
            and edits.keys() <= {"steps", "remove_workflow_labels"}
        ):
            edits["workflows"] = _forced_overviews(draft, steps[0])
        edits["steps"] = [step.model_dump(mode="json") for step in steps]
        updated_targets = set()
        for field, identity in (
            ("scenario_paths", "scenario_id"),
            ("required_views", "label"),
        ):
            if field in edits:
                existing = {row[identity]: row for row in merged.get(field, [])}
                for row in edits[field]:
                    if existing.get(row[identity]) != row:
                        updated_targets.add(row[identity])
                    existing[row[identity]] = row
                edits[field] = list(existing.values())
        new_exclusions = edits.pop("non_flow_scenarios", [])
        if new_exclusions or revision.scenario_paths:
            excluded = {row["scenario_id"]: row for row in new_exclusions}
            added_paths = {path.scenario_id for path in revision.scenario_paths or ()}
            if len(excluded) != len(new_exclusions) or excluded.keys() & added_paths:
                raise DataDesignValidationError(
                    "Give each revised scenario one path or one exclusion."
                )
            updated_targets.update(excluded)
            retained_exclusions = {
                row["scenario_id"]: row
                for row in merged["non_flow_scenarios"]
                if row["scenario_id"] not in added_paths
            }
            edits["non_flow_scenarios"] = list(
                (retained_exclusions | excluded).values()
            )
            edits["scenario_paths"] = [
                row
                for row in edits.get("scenario_paths", merged.get("scenario_paths", []))
                if row["scenario_id"] not in excluded
            ]
        # Only the named edits belong to this patch. Other paths keep their identity.
        changes = edits.pop("workflows", [])
        # A renamed scenario view replaces the previous selection for its ID.
        for view in changes:
            updated_targets.update(view["scenario_ids"])
        by_label = {view["label"]: view for view in changes}
        dropped = set(edits.pop("remove_workflow_labels", []))
        if dropped:
            edits["required_views"] = [
                row
                for row in edits.get("required_views", merged.get("required_views", []))
                if row["label"] not in dropped
            ]
        current_views = {
            view.label: view.model_dump() for view in draft.workflows or []
        }
        if (
            len(by_label) != len(changes)
            or dropped & by_label.keys()
            or dropped - current_views.keys() - {t.label for t in draft.required_views}
        ):
            raise DataDesignValidationError(
                "Use distinct view labels and remove only existing views."
            )
        # A branch can keep its label but lead somewhere else after a correction.
        # Reselect only workflows that used a changed connection.
        revised = {step.step_id: step for step in steps}
        # A view stores an exact condition as its pointer. Refresh inherited
        # pointers only. Explicit edits and ambiguous changes must validate as-is.
        renamed = {}
        for step in draft.steps:
            if step.step_id in revised:
                renamed.update(_extended_branch_labels(step, revised[step.step_id]))
        if renamed:
            explicit = {target.label for target in revision.required_views or []}
            for target in edits.get("required_views", merged["required_views"]):
                if target["label"] in explicit:
                    continue
                for branch in target["required_branches"]:
                    key = branch["from_step_id"], branch["condition"]
                    if key in renamed:
                        branch["condition"] = renamed[key]
                        updated_targets.add(target["label"])
        stale = {
            (step.step_id, edge.condition)
            for step in draft.steps
            if step.step_id in revised or step.step_id in removed
            for edge in step.transitions
            if step.step_id in removed or edge not in revised[step.step_id].transitions
        }
        for view in draft.workflows or []:
            if view.label not in by_label and (
                view.label in updated_targets
                or updated_targets.intersection(view.scenario_ids)
                or any((b.from_step_id, b.condition) in stale for b in view.branches)
            ):
                dropped.add(view.label)
        current_views.update(by_label)
        if changes or dropped:
            edits["workflows"] = [
                view for label, view in current_views.items() if label not in dropped
            ]
    if isinstance(revision, DataModelRevision):
        _apply_entity_edits(merged, edits, removed)
    existing_ids = set()
    for section, id_field in sections.items():
        current = {row[id_field]: row for row in merged[section]}
        existing_ids.update(current)
        replacements = edits.pop(section)
        changed = {row[id_field]: row for row in replacements}
        if len(changed) != len(replacements) or changed.keys() & removed:
            raise DataDesignValidationError("Give each revised item one operation.")
        current.update(changed)
        merged[section] = [row for key, row in current.items() if key not in removed]
    if removed - existing_ids:
        raise DataDesignValidationError("Remove only IDs present in this draft.")
    merged.update(edits)
    if merged == draft.model_dump(mode="json"):
        if isinstance(revision, FlowViewRevision):
            repeated = {
                "steps": [row.step_id for row in revision.steps + revision.step_edits][
                    :12
                ],
                "scenarios": [
                    row.scenario_id for row in (revision.scenario_paths or [])
                ][:12],
                "workflows": len(revision.workflows or []),
            }
            raise DataDesignValidationError(
                render_prompt(
                    "data_design/generation_messages",
                    "unchanged_flow",
                    repeated=json.dumps(repeated),
                )
            )
        raise DataDesignValidationError("Revise the affected design before rechecking.")
    return type(draft).model_validate(merged)


def _visible_flow(
    flow: DataFlowDesign, requested_paths: frozenset[str] = frozenset()
) -> dict:
    """Compare what readers see in the diagram, ignoring citation-only changes."""
    visible = flow.business_flow().model_dump(
        include={"start_step_id", "steps", "workflows"},
        exclude={"steps": {"__all__": {"evidence"}}},
    )
    if requested_paths:
        visible["scenario_paths"] = {
            path.scenario_id: path.model_dump()
            for path in flow.scenario_paths
            if path.scenario_id in requested_paths
        }
    return visible


def _only_view_titles_changed(
    previous: DataFlowDesign, current: DataFlowDesign
) -> bool:
    """Require the same graph, paths, decisions, citations and selected branches."""

    def normalized(flow: DataFlowDesign) -> dict:
        """Ignore labels and display order when comparing workflow views."""
        data = flow.model_dump()
        for key in ("required_views", "workflows"):
            rows = data.get(key) or []
            for row in rows:
                row.pop("label")
            rows.sort(key=lambda row: json.dumps(row, sort_keys=True))
        return data

    return previous != current and normalized(previous) == normalized(current)


def _progress_stage(step: DataDesignStep) -> str:
    """Map source feasibility work to the Field Mapping progress stage."""
    return "data_mapping" if step is DataDesignStep.SOURCES else f"data_{step.value}"


def _review_checkpoint_key(
    provider: AIProvider,
    request: AIRequest,
    evidence: DataDesignEvidence,
    requirement_ids: set[str],
    scenario_ids: set[str],
    correlation_id: UUID,
    step: DataDesignStep,
) -> str:
    """Bind resumable Data Design work to the exact inputs and originating run."""
    digest = request_digest(
        request,
        provider,
        inputs=evidence.fingerprint,
        requirements=sorted(requirement_ids),
        scenarios=sorted(scenario_ids),
    )
    return f"data-design/review/{correlation_id}/{step.value}/{digest}.json"


def _unique_questions(result: AIResult, inherited: list[str]) -> AIResult:
    """Keep questions answerable at mapping approval with stable source wording."""
    original = {question_key(q): q for q in reversed(inherited)}
    questions = {}
    for question in result.output.unresolved_questions:
        key = question_key(question)
        if key:
            questions.setdefault(key, original.get(key, question))
    return _with_questions(result, list(questions.values()))


def _reconcile_flow_questions(
    result: AIResult,
    prior: DataFlowDesign | None,
    answers: tuple[tuple[str, str], ...],
) -> AIResult:
    """Remove repeats on fresh drafts and inherited questions on targeted edits."""
    if not answers or not result.output.unresolved_questions:
        return result
    answered = {question_key(q) for q, a in answers if substantive_answer(a)}
    if prior is not None:
        answered.intersection_update(
            question_key(q) for q in prior.unresolved_questions
        )
    if not answered:
        return result
    return _with_questions(
        result,
        [
            q
            for q in result.output.unresolved_questions
            if question_key(q) not in answered
        ],
    )


def _with_questions(result: AIResult, unique: list[str]) -> AIResult:
    """Keep the response hash aligned with the reviewed candidate."""
    if unique == result.output.unresolved_questions:
        return result
    output = result.output.model_copy(update={"unresolved_questions": unique})
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


def _design_review(
    step: DataDesignStep,
    request: AIRequest,
    evidence: DataDesignEvidence,
    generation_sources: tuple[AISource, ...],
    required_ids: set[str],
) -> tuple[AIRequest, dict]:
    """Keep the working draft and edit instructions out of review evidence."""
    # Require approved baseline IDs without making every raw source ID in scope.
    review_options = dict(
        require_candidate_quotes=True,
        enforce_source_inventory=False,
        required_coverage_ids=required_ids,
        repair_review_citations=True,
        include_generation_contract=False,
    )
    review_request = replace(
        request,
        # A previous verdict guides the writer only. Independent checks see the
        # same approved evidence, allowing reuse for unchanged scenario paths.
        messages=(
            *evidence.decision_messages,
            *evidence.review_messages,
            *evidence.generated_write_messages,
        )
        if step is DataDesignStep.FLOW
        else evidence.generation_messages,
        sources=tuple(
            source
            for source in generation_sources
            if evidence.prior is None
            or source.artifact_id != evidence.prior.artifact_id
        ),
    )
    if step is DataDesignStep.MAPPING:
        review_request = replace(
            review_request,
            sources=compact_flow_sources(review_request.sources, index_citations=True),
        )
    if step in {DataDesignStep.MAPPING, DataDesignStep.MODEL}:
        review_options["focus"] = render_prompt(
            "data_design/generation_messages",
            "data_mapping_review_focus"
            if step is DataDesignStep.MAPPING
            else "data_model_review_focus",
        )
    return review_request, review_options


async def _resume_draft(
    storage: ArtifactStorage | None,
    review_checkpoint: str | None,
    spec: DataDesignSpec,
    split_flow: bool,
) -> tuple[AIResult | None, dict | None, dict[str, list[str]]]:
    """Only resume a checkpoint that validates against the current output schema."""
    resume = saved = None
    route_corrections = {}
    if storage is not None and review_checkpoint is not None:
        saved = await read_json(storage, review_checkpoint, 5_000_000)
        if saved is not None:
            try:
                pending_views = saved.pop("pending_views", None) if split_flow else None
                resume = AIResult(
                    **{
                        **saved,
                        "output": spec.schema.model_validate(saved["output"]),
                    }
                )
                if pending_views is not None:
                    route_corrections = TypeAdapter(
                        dict[str, list[str]]
                    ).validate_python(pending_views)
                    saved = None  # Redo selection and all validation before review.
            except KeyError, TypeError, ValidationError:
                resume = None
                await storage.delete(review_checkpoint)
                saved = None
    return resume, saved, route_corrections


def _prepare_catalog(
    result: AIResult,
    requirement_ids: set[str],
    reviewed_sources: list[DataSource],
    tabular_profiles: tuple[AISource, ...],
    evidence: tuple[AISource, ...],
) -> AIResult:
    """Reconcile and qualify source rows before validating their evidence."""
    try:
        catalog = DataSourceCatalog.model_validate(result.output)
    except ValidationError as error:
        raise DataDesignValidationError(
            "Return a Data Sources catalog with the required fields."
        ) from error
    # Some structured responses leak the beginning of the next field into
    # a description. Never edit literal input examples or reviewed rows.
    suffix = '}{"name":""'
    if any(
        f.business_meaning.endswith(suffix) for s in catalog.sources for f in s.fields
    ) and not any(isinstance(s.content, str) and suffix in s.content for s in evidence):
        catalog = catalog.model_copy(deep=True)
        for source in catalog.sources:
            for field in source.fields:
                if field.business_meaning.endswith(suffix) and not any(
                    field in prior.fields for prior in reviewed_sources
                ):
                    clean = field.business_meaning.removesuffix(suffix).rstrip()
                    if clean:
                        field.business_meaning = clean
    DataDesignRenderer.source_structure(catalog, requirement_ids)
    catalog, _ = separate_store_notice(catalog)
    sources = reconcile_database_references(catalog.sources, reviewed_sources)
    output = catalog.model_copy(
        update={"sources": qualify_catalog_evidence(sources, tabular_profiles)}
    )
    return replace(
        result,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


def _catalog_patch(
    error: ProviderUnavailableError,
    draft: object,
    integrity: str | None,
    evidence: tuple[AISource, ...],
) -> SourceNameRepair | CatalogRepair | None:
    """Patch combined failures when the invalid references are identifiable."""
    if isinstance(error, CatalogInventoryError):
        if isinstance(draft, DataSourceCatalog) and error.targets:
            return CatalogRepair(draft, error.targets, False)
        return None
    if not integrity:
        patch = SourceNameRepair.from_failure(
            error, draft
        ) or CatalogRepair.from_failure(error, draft)
        if patch or not isinstance(error, DataDesignValidationError):
            return patch
    return CatalogRepair.with_invalid_references(error, draft, evidence)


def _mapping_repair(
    catalog: DataSourceCatalog | None,
    result: AIResult | None,
    exc: Exception,
    requirement_ids: set[str],
    attempt: int,
    previous: MappingRepair | None,
    review_sources: tuple[AISource, ...],
) -> MappingRepair | None:
    """Return a targeted patch only for an identifiable mapping defect."""
    if (
        catalog is None
        or result is None
        or not gemini_config.AIAE_MAPPING_SCOPED_REPAIR_ENABLED
    ):
        return None
    if isinstance(exc, QualityReviewError):
        repair = MappingRepair.from_review(result.output, exc.review)
        if previous and repair and not repair.whole_assessment:
            # A scoped reviewer never sees the unaffected verdicts. Retain
            # only those excluded by the same validated scope on this draft.
            scope = previous.review_scope(result.output, review_sources)
            if scope is not None:
                retained = previous.verified_ids - scope[0] - repair.feasibility_ids
                repair = replace(repair, verified_ids=repair.verified_ids | retained)
        return repair
    if not isinstance(exc, MappingValidationError):
        return None
    repair = MappingRepair.from_validation(result.output, exc, catalog, requirement_ids)
    logger.info(
        "Mapping validation attempt=%d section=%s rules=%s fields=%d "
        "requirements=%s scoped=%s",
        attempt + 1,
        exc.section,
        sorted(exc.rules),
        len(exc.fields),
        sorted(exc.requirements),
        repair is not None,
    )
    return repair


async def _repair_catalog(
    provider: AIProvider,
    request: AIRequest,
    evidence: DataDesignEvidence,
    catalog_repair: SourceNameRepair | CatalogRepair,
    catalog_feedback: str,
) -> AIResult:
    """Apply an isolated correction without drafting a second catalog."""
    if isinstance(catalog_repair, CatalogRepair):
        return await catalog_repair.revise(
            provider,
            replace(request, messages=evidence.generation_messages),
            catalog_feedback,
        )
    rows = [
        {
            k: row.get(k)
            for k in (
                "source_id",
                "name",
                "object_name",
                "system_name",
                "gaps",
                "source_references",
            )
        }
        for row in catalog_repair.targets.values()
    ]
    patch_request = replace(
        request,
        response_schema=SourceNameRevision,
        thinking_level=(
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            if request.thinking_level == "medium"
            else request.thinking_level
        ),
        recovery=True,
        messages=(
            *evidence.generation_messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "data_design/generation_messages",
                    "repair_source_names",
                    rows=json.dumps(rows, ensure_ascii=False),
                    detail=catalog_feedback,
                ),
            ),
        ),
    )
    revision = await provider.generate(patch_request)
    try:
        output = catalog_repair.apply(
            SourceNameRevision.model_validate(revision.output)
        )
    except ValidationError as error:
        raise DataDesignValidationError("Return valid source name updates.") from error
    return replace(
        revision,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


def _refresh_mapping_citations(
    graph: DataFlowDesign, previous: AISource, current: AISource
) -> DataFlowDesign:
    """Rebind exact, unchanged mapping rows on a private copy before full review."""

    def index(source: AISource) -> dict:
        """Index only unambiguous rows and nonempty sections."""
        mapping = MappingFeasibilityDesign.model_validate_json(source.content)
        sections = {
            "target_entities": mapping.target_entities,
            "mappings": mapping.mappings,
            "feature_feasibility": mapping.feature_feasibility,
        }
        rows = (
            {e.entity_id: e for e in mapping.target_entities}
            | {m.mapping_id: m for m in mapping.mappings}
            | {f.requirement_id: f for f in mapping.feature_feasibility}
        )
        if len(rows) != sum(map(len, sections.values())):
            return {}
        return rows | {key: value for key, value in sections.items() if value}

    before, after = index(previous), index(current)
    unchanged = {key for key, row in before.items() if row == after.get(key)}
    prefixes = {
        "target_entities": "ENT-",
        "mappings": "MAP-",
        "feature_feasibility": "REQ-",
    }

    def verified(locator: str) -> bool:
        """Require every ID in a list or inclusive range to be unchanged."""
        if locator in prefixes:
            return locator in unchanged
        entity = before.get(locator.partition(" ")[0])
        if isinstance(entity, TargetEntity) and locator == (
            f"{entity.entity_id} {entity.name}"
        ):
            return entity.entity_id in unchanged
        section = re.match(
            r"(target_entities|mappings|feature_feasibility)(?:\s*(?:->|·|:)\s*|\s+)",
            locator,
        )
        allowed = ("ENT-", "MAP-")
        if section:
            allowed = (prefixes[section[1]],)
            locator = locator[section.end() :]
        for part in locator.split(","):
            key = part.strip()
            if not key.startswith(allowed):
                return False
            if key in unchanged:
                continue
            span = re.fullmatch(r"MAP-([0-9]{3})(?: to |\.\.)MAP-([0-9]{3})", key)
            if not span:
                return False
            first, last = map(int, span.groups())
            if first > last or any(
                f"MAP-{i:03}" not in unchanged for i in range(first, last + 1)
            ):
                return False
        return True

    updated = graph.model_copy(deep=True)
    for step in updated.steps:
        for citation in step.evidence:
            if citation.artifact_id == previous.artifact_id and verified(
                citation.locator
            ):
                citation.artifact_id = current.artifact_id
    return updated


def _saved_design(
    spec: DataDesignSpec, evidence: DataDesignEvidence
) -> BaseModel | None:
    """Legacy formats remain available as context when they cannot be merged."""
    if evidence.prior is not None:
        with suppress(ValidationError):
            base = spec.schema.model_validate_json(evidence.prior.source.content)
            if not isinstance(base, DataFlowDesign):
                return base
            graph = base.business_flow()
            if previous := getattr(evidence, "previous_mapping", None):
                current = next(
                    item.source
                    for item in evidence.inputs
                    if item.source.category == "data_mapping_feasibility"
                )
                with suppress(ValidationError):
                    return _refresh_mapping_citations(graph, previous, current)
            return graph
    return None


def _repair_feedback(
    exc: ProviderUnavailableError,
    *,
    integrity_detail: str | None,
    split_flow: bool,
) -> str:
    """Combine source inventory, structural and review findings for one retry."""
    correction = ""
    detail = getattr(exc, "detail", None)
    if isinstance(exc, QualityReviewError):
        detail = flow_repair_detail(exc) if split_flow else exc.repair_detail
    if detail:
        if integrity_detail is not None:
            detail = f"Integrity: {integrity_detail}\nQuality: {detail}"
        correction += render_prompt(
            "data_design/generation_messages",
            "retry_validation_issue",
            detail=detail,
        )
    return correction


def _edit_context(
    candidate: BaseModel, read_only: set[str], *, route_plan: bool = False
) -> str:
    """Keep stable IDs and field order in mapping edits without repeating keys."""
    if isinstance(candidate, DataFlowDesign):
        return flow_patch_prompt(candidate, read_only, route_plan=route_plan)
    if isinstance(candidate, EntityRelationshipDesign):
        return model_edit_context(candidate)
    original = candidate.model_dump_json()
    if not isinstance(candidate, MappingFeasibilityDesign):
        return original
    packed = json.dumps(
        pack_rows(candidate.model_dump(mode="json")),
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return packed if len(packed) < len(original) else original


def _revision_instruction(base: BaseModel, split_flow: bool, correction: str) -> str:
    """Select the edit prompt for a saved inventory, flow or model."""
    if isinstance(base, (DataSourceCatalog, MappingFeasibilityDesign)):
        return render_prompt(
            "data_design/generation_messages",
            "revise_saved_design",
            correction=correction,
        )
    return render_prompt(
        "data_design/generation_messages",
        "repair_flow_items" if split_flow else "repair_design_items",
        correction=correction,
    )


def _requested_route_ids(
    draft: BaseModel | None, messages: tuple[AIMessage, ...]
) -> frozenset[str]:
    """Require targeted path edits only for explicit, stable review locations."""
    if not isinstance(draft, DataFlowDesign):
        return frozenset()
    requested = {
        key
        for message in messages
        if message.role == "user"
        for key in re.findall(r"/scenario_paths/(REQ-\d+-SC-\d+)\b", message.text)
    }
    if target := single_revision_target(messages):
        requested.add(target)
    return frozenset(
        path.scenario_id
        for path in draft.scenario_paths
        if path.scenario_id in requested
    )


def _start_revision(
    request: AIRequest,
    evidence: DataDesignEvidence,
    prior: BaseModel,
    requirement_ids: set[str],
    split_flow: bool,
    read_only: set[str] | None = None,
) -> tuple[AIRequest, BaseModel | None, AIResult | None]:
    """Patch explicit changes, otherwise check whether the old design still works."""
    if isinstance(prior, DataFlowDesign) and evidence.generated_write is not None:
        candidate = apply_generated_write(prior, evidence.generated_write)
        if candidate is not None:
            if not evidence.review_messages:
                # Recheck this exact correction against the current evidence.
                # Older machine findings never stand in for a fresh review.
                return (
                    request,
                    None,
                    AIResult(
                        candidate,
                        "local-validation",
                        request.model,
                        0,
                        0,
                        0,
                        hashlib.sha256(
                            candidate.model_dump_json().encode()
                        ).hexdigest(),
                    ),
                )
            # The owner also requested an edit. Seed the verified create and
            # give the normal revision writer the remaining instructions.
            prior = candidate
    changed_coverage = (
        isinstance(prior, MappingFeasibilityDesign)
        and {row.requirement_id for row in prior.feature_feasibility} != requirement_ids
    )
    if (
        not evidence.review_messages
        and not (isinstance(prior, DataFlowDesign) and evidence.flow_repair_messages)
        and not changed_coverage
    ):
        return (
            request,
            None,
            AIResult(
                prior,
                "saved-artifact",
                request.model,
                0,
                0,
                0,
                hashlib.sha256(prior.model_dump_json().encode()).hexdigest(),
            ),
        )
    target = single_revision_target(evidence.review_messages)
    if isinstance(prior, EntityRelationshipDesign):
        scoped = model_revision_context(
            prior,
            tuple(item.source for item in evidence.inputs),
            evidence.generation_messages,
            requirement_ids,
            target=target,
        )
        if scoped:
            text, sources = scoped
            request = replace(
                request,
                sources=sources,
                revision_binding=("entity", target) if target else None,
            )
        else:
            text = model_edit_context(prior)
    elif isinstance(prior, DataFlowDesign):
        text = flow_patch_prompt(prior, read_only or set(), route_plan=bool(read_only))
    elif (
        isinstance(prior, MappingFeasibilityDesign)
        and target
        and (row := next((r for r in prior.mappings if r.mapping_id == target), None))
    ):
        # Include other consumers of the binding and the full target-field inventory.
        related = [
            r
            for r in prior.mappings
            if (r.source_id, r.source_field) == (row.source_id, row.source_field)
            or (r.target_entity_id, r.target_field)
            == (row.target_entity_id, row.target_field)
        ]
        owners = set(row.requirement_ids)
        assessments = [
            f
            for f in prior.feature_feasibility
            if f.requirement_id in owners or target in f.mapping_ids
        ]
        text = _edit_context(
            prior.model_copy(
                update={"mappings": related, "feature_feasibility": assessments}
            ),
            set(),
        )
        text += "\nAll existing mapping IDs: " + ", ".join(
            m.mapping_id for m in prior.mappings
        )
        request = replace(
            request,
            revision_binding=("mapping", target),
        )
    else:
        text = _edit_context(prior, set())
    messages = (
        *evidence.generation_messages,
        AIMessage(role="assistant", text=text),
        AIMessage(role="user", text=_revision_instruction(prior, split_flow, "")),
    )
    return replace(request, messages=messages), prior, None


async def _resume_blocked_model(
    request: AIRequest,
    evidence: DataDesignEvidence,
    storage: ArtifactStorage | None,
    spec: DataDesignSpec,
    checkpoint: BlockedModel | None,
    previous: AIResult | None,
) -> tuple[AIRequest, EntityRelationshipDesign | None]:
    """Reassess a blocked draft on retry or after an upstream revision."""
    if evidence.prior or evidence.review_messages or storage is None:
        return request, None
    if previous is not None:
        checkpoint = None
    elif checkpoint is not None:
        previous, _, _ = await _resume_draft(storage, checkpoint.key, spec, False)
    if not previous or not previous.output.mapping_blockers:
        return request, None
    draft = previous.output
    if checkpoint is not None:
        draft = checkpoint.refresh_flow(draft, request.sources)
    correction = render_prompt(
        "data_design/generation_messages", "reconcile_model_mapping"
    )
    messages = (
        *evidence.generation_messages,
        AIMessage("assistant", model_edit_context(draft)),
        AIMessage("user", _revision_instruction(draft, False, correction)),
    )
    return replace(request, messages=messages), draft


def _view_addition_request(
    request: AIRequest, draft: DataFlowDesign, error: QualityReviewError
) -> AIRequest | None:
    """Translate explicit overview omissions without changing graph behavior."""
    review = error.review
    if (
        not review.findings
        or any(row.status != "covered" for row in review.coverage)
        or any(row.status != "consistent" for row in review.decision_checks)
        or any(
            "required_views" not in f.location
            or "workflows" not in f.location
            or "branch_ids" not in f.correction
            or "add" not in f.correction.lower()
            for f in review.findings
        )
    ):
        return None
    data = json.loads(draft.prompt_json())
    if "branch_key" not in data:
        return None
    data["steps"] = [
        {k: step[k] for k in ("step_id", "name", "transitions")}
        for step in data["steps"]
    ]
    context = {k: data[k] for k in ("steps", "required_views", "workflows")}
    return replace(
        request,
        system_instruction=render_prompt(
            "data_design/generation_messages", "add_view_branches"
        ),
        sources=(),
        messages=(
            AIMessage(
                role="user",
                text=json.dumps(
                    {"graph": context, "review": json.loads(error.repair_detail)},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            ),
        ),
        response_schema=FlowViewAdditions,
        thinking_level=gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
    )


async def _revise_design(
    provider: AIProvider,
    request: AIRequest,
    draft: BaseModel,
    split_flow: bool,
    model_scope: set[str] | None = None,
    read_only: set[str] | None = None,
    path_ids: frozenset[str] = frozenset(),
    mixed_repair: bool = False,
    review_targets: frozenset[str] = frozenset(),
) -> AIResult:
    """Request only changed items and hash the merged document."""
    schema = {
        DataFlowDesign: FlowViewRevision if split_flow else DataFlowRevision,
        EntityRelationshipDesign: DataModelRevision,
        DataSourceCatalog: SourceCatalogRevision,
        MappingFeasibilityDesign: MappingRevision,
    }[type(draft)]
    if schema is FlowViewRevision and request.response_schema is FlowViewAdditions:
        schema = FlowViewAdditions
    if schema is FlowViewRevision:
        request = replace(
            request, sources=tuple(map(compact_review_mapping, request.sources))
        )
    if path_ids and schema is FlowViewRevision:
        schema = RoutePlanRevision
        instruction = request.system_instruction
        if not mixed_repair and instruction == load_agent_prompt(
            AgentPromptName.DATA_FLOW
        ):
            # Pure route-plan repairs omit workflows; drop unused view-selection prose.
            instruction = instruction.partition("\n## Select workflow views\n")[
                0
            ].rstrip()
        request = replace(
            request,
            system_instruction=instruction,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "data_design/generation_messages",
                        "repair_mixed_paths"
                        if mixed_repair
                        else "repair_unreachable_paths",
                        ids=json.dumps(sorted(path_ids)),
                    ),
                ),
            ),
        )
    if (
        issubclass(schema, FlowViewRevision)
        and isinstance(draft, DataFlowDesign)
        and len(draft.steps) - len(read_only or ()) >= LARGE_FLOW_EDIT_STEPS
        and request.thinking_level == "high"
    ):
        # Reasoning and edits share the provider's output ceiling.
        request = replace(request, thinking_level="medium")
    if schema is DataModelRevision:
        request = pack_request_routes(request)
        if model_scope or (
            request.revision_binding and request.revision_binding[0] == "entity"
        ):
            request = replace(
                request,
                system_instruction=load_agent_prompt(
                    AgentPromptName.SHARED_EVIDENCE_CONTRACT
                ),
            )
    revision = await provider.generate(
        replace(request, response_schema=schema, recovery=True)
    )
    try:
        edit = schema.model_validate(revision.output)
        if (
            isinstance(edit, MappingRevision)
            and request.revision_binding
            and request.revision_binding[0] == "mapping"
        ):
            edit.require_selected_row(draft, request.revision_binding[1])
        if isinstance(edit, FlowViewAdditions):
            edit = edit.expand(draft)
        if isinstance(edit, RoutePlanRevision):
            edit.require_routes(path_ids, allow_related=mixed_repair)
        if read_only and isinstance(edit, FlowViewRevision):
            require_editable_flow_rows(draft, edit, read_only)
        if model_scope and isinstance(edit, DataModelRevision):
            require_local_edit(edit, draft, model_scope)
        if isinstance(draft, (DataSourceCatalog, MappingFeasibilityDesign)):
            output = apply_inventory_revision(draft, edit)
        else:
            output = _apply_design_revision(draft, edit, review_targets)
            if (
                isinstance(output, EntityRelationshipDesign)
                and request.revision_binding
                and request.revision_binding[0] == "entity"
            ):
                target = request.revision_binding[1]

                def unaffected(model: EntityRelationshipDesign) -> tuple[list, list]:
                    """Retain checks independent of the branches under repair."""
                    return (
                        [e for e in model.entities if e.entity_id != target],
                        [
                            r
                            for r in model.relationships
                            if target not in (r.from_entity_id, r.to_entity_id)
                        ],
                    )

                if unaffected(draft) != unaffected(output):
                    raise DataDesignValidationError(
                        "Only edit the selected entity and its incident relationships."
                    )
    except ValidationError as error:
        raise DataDesignValidationError(
            "The revision produced an invalid design."
        ) from error
    return replace(
        revision,
        output=output,
        response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
    )


def _catalog_conflict_feedback(
    step: DataDesignStep, exc: ProviderUnavailableError, prior_conflicts: dict[str, str]
) -> str:
    """Carry forward earlier decisions without duplicating the current error."""
    correction = ""
    if prior_conflicts:
        correction += render_prompt(
            "data_design/generation_messages",
            "prior_catalog_conflicts",
            conflicts=json.dumps(prior_conflicts, ensure_ascii=False),
        )
    if step is DataDesignStep.SOURCES and isinstance(exc, QualityReviewError):
        # Earlier source IDs and array positions may now point to
        # different rows. Retain the decision, not the old location.
        for check in exc.review.decision_checks:
            if check.status == "conflict":
                prior_conflicts[check.pending_decision] = check.explanation
    return correction


def _can_revise(
    candidate: object, prior: object, error: Exception, stalled: bool
) -> bool:
    """Prefer named edits even when the first inventory review has broad findings."""
    if stalled or candidate is None:
        return False
    if prior is not None or isinstance(
        candidate, (DataSourceCatalog, MappingFeasibilityDesign)
    ):
        return True
    return isinstance(
        error, (QualityReviewError, DataDesignValidationError)
    ) and isinstance(candidate, (DataFlowDesign, EntityRelationshipDesign))


def _check_repeated_defects(
    step: DataDesignStep,
    result: AIResult | None,
    exc: ProviderUnavailableError,
    route_corrections: dict[str, list[str]],
    rejected: set,
    correction: str,
    split_flow: bool,
) -> bool:
    """Stop recurring local repairs and retain evidence for route-specific fixes."""
    findings = (
        frozenset((row.location, row.issue) for row in exc.review.findings)
        if isinstance(exc, QualityReviewError)
        else None
    )
    if (
        step is DataDesignStep.FLOW
        and isinstance(exc, QualityReviewError)
        and result is not None
    ):
        route_corrections.clear()
        for row in exc.review.findings:
            if row.item_key:
                route_corrections.setdefault(row.item_key, []).append(
                    f"{row.issue} {row.correction}"
                )
        findings = frozenset(
            (row.item_key, *defect_key(result.output, row))
            for row in exc.review.findings
        )
        if findings and findings in rejected:
            # The same unresolved defects survived the targeted revision.
            # Keep the checkpoint instead of redrafting an unchanged plan.
            exc.retry_stopped = True
            raise exc
    signature = findings or (
        correction,
        result.response_hash if result else None,
    )
    stalled = signature in rejected
    if stalled and (
        split_flow
        or step
        in {DataDesignStep.MODEL, DataDesignStep.SOURCES, DataDesignStep.MAPPING}
        or isinstance(exc, MappingValidationError)
    ):
        exc.retry_stopped = True
        raise exc
    rejected.add(signature)
    return stalled


class _DesignUsage(ProviderMeter):
    """Count actual responses across retries, parallel groups and review patches."""

    def __init__(self, provider: AIProvider) -> None:
        """Start tracking elapsed time and usage for one design draft."""
        self.provider = provider
        self.started = perf_counter()
        self.calls = 0
        self.inputs: int | None = 0
        self.outputs: int | None = 0
        self.cached: int | None = 0
        self.explicit = False

    @property
    def concurrency_limit(self) -> int:
        """Honor the observed provider's live limit when overlapping flow reviews."""
        return getattr(
            self.provider,
            "concurrency_limit",
            gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
        )

    async def generate(self, request: AIRequest) -> AIResult:
        """Record each completed provider response before returning it."""
        result = await self.provider.generate(request)
        self.record(result)
        return result

    def record(self, result: AIResult) -> None:
        """Accumulate token counts and retain any explicit cache hit."""
        self.calls += 1
        self.inputs = reported_total((self.inputs, result.input_token_count))
        self.outputs = reported_total((self.outputs, result.output_token_count))
        self.cached = reported_total((self.cached, result.cached_input_token_count))
        self.explicit |= bool(result.explicit_cache_used)

    async def aclose(self) -> None:
        """Leave the shared provider open for its owner."""

    def total(self, result: AIResult) -> AIResult:
        """Attach aggregate usage and elapsed time to the final result."""
        return replace(
            result,
            input_token_count=self.inputs,
            output_token_count=self.outputs,
            cached_input_token_count=self.cached,
            explicit_cache_used=self.explicit,
            latency_ms=round((perf_counter() - self.started) * 1000),
        )


class _FlowReviewRecovery:
    """Keep the last renderable graph separate from any unvalidated repair."""

    def __init__(self, *, recovered: bool) -> None:
        """Initialize the recovery state before inspecting a resumed workflow review."""
        self.recovered = recovered
        self.draft: tuple[ReviewDraft, RenderedDataDesign] | None = None
        self.usage: _DesignUsage | None = None
        self.passes = 0
        self.auto_rechecks = 0

    def retain(
        self,
        usage: _DesignUsage,
        result: AIResult,
        rendered: RenderedDataDesign,
        error: ProviderUnavailableError,
    ) -> None:
        """Called only after all local validation and a failed independent review."""
        self.passes += 1
        self.usage = usage
        findings = (
            unresolved_flow_items(error)
            if isinstance(error, QualityReviewError)
            else []
        )
        self.draft = (
            ReviewDraft(
                **{
                    name: getattr(result, name)
                    for name in AIResult.__dataclass_fields__
                },
                incomplete=not findings,
                findings=findings
                or [
                    {
                        "item_key": None,
                        "issue": "The independent review could not finish.",
                        "correction": "Recheck the saved draft.",
                    }
                ],
            ),
            rendered,
        )

    def can_continue(
        self,
        budget: FlowRepairBudget,
        scoped_repair: tuple[DataFlowDesign, tuple[AISource, ...]] | None,
        result: AIResult | None,
    ) -> bool:
        """Reserve one last scoped edit when the unresolved set is shrinking."""
        if self.passes < _MAX_FLOW_REVIEW_PASSES:
            return True
        return (
            self.passes == _MAX_FLOW_REVIEW_PASSES
            and budget.allow_last
            and scoped_repair is not None
            and result is not None
            and scoped_repair[0] is not result.output
        )

    def eligible_auto_recheck(
        self,
        error: ProviderUnavailableError,
        *,
        split_flow: bool,
        result: AIResult | None,
    ) -> bool:
        """Allow bounded self-repair only for non-blocker technical flow findings."""
        if (
            not split_flow
            or result is None
            or self.auto_rechecks >= gemini_config.GEMINI_FLOW_AUTO_RECHECK_PASSES
            or not isinstance(error, QualityReviewError)
            or error.retry_stopped
        ):
            return False
        if any(d.status != "consistent" for d in error.review.decision_checks):
            return False
        if any(f.severity == "blocker" for f in error.review.findings):
            return False
        findings = unresolved_flow_items(error)
        return 0 < len(findings) <= 8

    def try_auto_recheck(
        self,
        error: ProviderUnavailableError,
        *,
        split_flow: bool,
        result: AIResult | None,
    ) -> bool:
        """Consume one auto-recheck slot instead of holding for a manual recheck."""
        if not self.eligible_auto_recheck(error, split_flow=split_flow, result=result):
            return False
        self.auto_rechecks += 1
        logger.info(
            "Auto-rechecking Data Flow technical findings (%d/%d) without human hold",
            self.auto_rechecks,
            gemini_config.GEMINI_FLOW_AUTO_RECHECK_PASSES,
        )
        return True

    def attempt_exhausted(
        self,
        attempt: int,
        attempt_limit: int,
        error: ProviderUnavailableError,
        *,
        split_flow: bool,
        result: AIResult | None,
    ) -> bool:
        """Stop once attempts are exhausted unless an auto-recheck slot applies."""
        return attempt >= attempt_limit and not self.eligible_auto_recheck(
            error, split_flow=split_flow, result=result
        )

    def resolve_auto_recheck(
        self,
        attempt: int,
        attempt_limit: int,
        budget: FlowRepairBudget,
        scoped_repair: tuple[DataFlowDesign, tuple[AISource, ...]] | None,
        error: ProviderUnavailableError,
        *,
        split_flow: bool,
        result: AIResult | None,
    ) -> tuple[bool, int]:
        """Continue normally, consume an auto-recheck slot, or raise to hold draft."""
        if attempt < attempt_limit and self.can_continue(budget, scoped_repair, result):
            return False, attempt_limit
        if not self.try_auto_recheck(error, split_flow=split_flow, result=result):
            raise error
        return True, max(attempt_limit, attempt + 1)

    def recover(
        self, error: BaseException
    ) -> tuple[AIResult, RenderedDataDesign] | None:
        """Let the worker resume a first outage using its durable checkpoint."""
        if self.draft is None or not isinstance(error, ProviderUnavailableError):
            return None
        if error.error_code not in {
            "provider_invalid_response",
            "provider_output_truncated",
            "provider_timeout",
            "provider_unavailable",
            "provider_quota",
            "provider_rate_limit",
        }:
            return None
        result, rendered = self.draft
        if (
            result.incomplete
            and self.passes == 1
            and not self.recovered
            and error.retryable_generation
        ):
            return None
        # Charge any work spent on a later, unusable edit to this execution.
        assert self.usage is not None
        return self.usage.total(result), rendered


class _DesignInputs:
    """Keep approved evidence and review settings separate from mutable retries."""

    def __init__(
        self,
        request: AIRequest,
        spec: DataDesignSpec,
        evidence: DataDesignEvidence,
        requirement_ids: set[str],
        scenario_ids: set[str] | None,
    ) -> None:
        """Prepare stage-specific evidence once, retaining the originals for repairs."""
        self.group_history: list[dict] | None = None
        self.step = step = spec.step
        self.spec = spec
        self.evidence = evidence
        self.requirement_ids = requirement_ids
        self.scenario_ids = scenario_ids
        self.original_sources = request.sources
        self.generation_messages = request.messages
        self.generation_sources = self.original_sources
        self.mapping_inventory: MappingInventory | None = None
        self.approved_mapping = None
        self.approved_flow: DataFlowDesign | None = None
        if step is DataDesignStep.MODEL:
            self.generation_sources = design_prompt_sources(
                self.original_sources, evidence.decision_messages
            )
            mapping = next(
                s
                for s in self.original_sources
                if s.category == "data_mapping_feasibility"
            )
            self.mapping_id = str(mapping.artifact_id)
            self.approved_mapping = MappingFeasibilityDesign.model_validate_json(
                mapping.content
            )
        elif step is DataDesignStep.FLOW:
            self.mapping_inventory = MappingInventory.from_sources(
                tuple(item.source for item in evidence.inputs)
            )
            self.generation_sources = compact_flow_sources(self.original_sources)
        elif step is DataDesignStep.MAPPING:
            self.generation_sources = compact_mapping_sources(self.original_sources)
        self.split_flow = (
            step is DataDesignStep.FLOW and len(scenario_ids or ()) > INLINE_SCENARIOS
        )
        self.prior = _saved_design(spec, evidence)
        edits = evidence.review_messages
        if isinstance(self.prior, DataFlowDesign):
            edits = (*edits, *evidence.flow_repair_messages)
        self.requested_paths = _requested_route_ids(self.prior, edits)
        self.owner_target = single_revision_target(evidence.review_messages)
        self.early_checks = FlowChecks()
        self.previous_flow = (
            _visible_flow(self.prior, self.requested_paths)
            if isinstance(self.prior, DataFlowDesign) and edits
            else None
        )
        self.previous_model = (
            self.prior.model_dump(
                mode="json",
                include={"entities", "relationships", "recovery_records"},
            )
            if isinstance(self.prior, EntityRelationshipDesign)
            and any(
                "reopened for technical review"
                not in str(getattr(msg, "content", msg)).casefold()
                and str(getattr(msg, "content", msg)).strip()
                for msg in edits
            )
            and self.owner_target is not None
            else None
        )
        if self.prior is not None:
            # The editable base appears once in the patch message. It is not
            # an approved input to the independent reviewer.
            self.generation_sources = tuple(
                source
                for source in self.generation_sources
                if source.artifact_id != evidence.prior.source.artifact_id
            )
            self.generation_messages = evidence.generation_messages
        self.prior_mapping_verified = False
        self.selected_mapping: (
            tuple[AIRequest, set[str], dict[str, set[int]]] | None
        ) = None
        self.mapping_review_binding: str | None = None
        self.approved_catalog = None
        self.simple_mapping = False
        if step is DataDesignStep.MAPPING:
            catalog = next(
                s for s in request.sources if s.category == "data_source_catalog"
            )
            self.approved_catalog = DataSourceCatalog.model_validate_json(
                catalog.content
            )
            answered = {question_key(text) for text, _ in evidence.catalog_answers}
            if answered and any(
                question_key(q) in answered
                for q in self.approved_catalog.unresolved_questions
            ):
                request = replace(
                    request,
                    system_instruction=request.system_instruction
                    + "\n"
                    + render_prompt(
                        "data_design/generation_messages",
                        "mapping_answer_contract",
                    ),
                )
            self.simple_mapping = _simple_catalog(
                self.approved_catalog, requirement_ids
            )
        self.review_request, self.review_options = _design_review(
            step,
            request,
            evidence,
            self.generation_sources,
            requirement_ids | (scenario_ids or set()),
        )
        if step in {
            DataDesignStep.FLOW,
            DataDesignStep.MAPPING,
            DataDesignStep.SOURCES,
            DataDesignStep.MODEL,
        }:
            self.review_options["thinking_level"] = (
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            )
        self.evidence_sources = (
            *request.sources,
            *(evidence.raw_context.sources if evidence.raw_context else ()),
        )
        self.request = request

    async def prepare_mapping_binding(
        self, provider: AIProvider, storage: ArtifactStorage | None
    ) -> None:
        """Bind the prior mapping verdict to its approved input contract."""
        step, request, evidence = self.step, self.request, self.evidence
        prior, requirement_ids = self.prior, self.requirement_ids
        if step is DataDesignStep.MAPPING and storage is not None:
            self.mapping_review_binding = mapping_review_binding(
                request, evidence, provider, requirement_ids
            )
            if (
                isinstance(prior, MappingFeasibilityDesign)
                and evidence.prior_reviewed
                and (self.owner_target or evidence.catalog_answers)
            ):
                self.prior_mapping_verified = await verified_mapping(
                    storage, evidence.prior, self.mapping_review_binding
                )
            if self.prior_mapping_verified and self.owner_target:
                self.selected_mapping = selected_mapping_scope(
                    prior,
                    self.owner_target,
                    self.review_request,
                    self.approved_catalog,
                    requirement_ids,
                )

    async def start_draft(
        self,
        provider: AIProvider,
        request: AIRequest,
        storage: ArtifactStorage | None,
        blocked_checkpoint: BlockedModel | None,
        resume: AIResult | None,
        saved: dict | None,
        progress: ProgressReporter | None,
    ) -> tuple[
        AIRequest, BaseModel | None, AIResult | None, dict | None, FlowRepairBudget
    ]:
        """Prepare the eligible saved draft, local revision or fresh generation."""
        spec, step, prior = self.spec, self.step, self.prior
        evidence, requirement_ids = self.evidence, self.requirement_ids
        stage, split_flow = _progress_stage(step), self.split_flow
        revision_base = None
        flow_budget = FlowRepairBudget()
        if prior is not None and resume is None:
            if (
                split_flow
                and self.owner_target
                and self.owner_target in self.requested_paths
            ):
                flow_budget.read_only = owner_route_locks(prior, self.owner_target)
            request, revision_base, resume = _start_revision(
                request,
                evidence,
                prior,
                requirement_ids,
                split_flow,
                flow_budget.read_only,
            )
            if self.selected_mapping:
                selected_request = self.selected_mapping[0]
                request = replace(
                    request,
                    sources=selected_request.sources,
                    messages=(
                        *selected_request.messages,
                        *request.messages[len(evidence.generation_messages) :],
                    ),
                )
        elif step is DataDesignStep.MODEL and (blocked_checkpoint or resume):
            request, revision_base = await _resume_blocked_model(
                request, evidence, storage, spec, blocked_checkpoint, resume
            )
            if revision_base is not None:
                # Replaying the same verdict cannot resolve a mapping blocker.
                # Patch the draft and run all structural and independent checks.
                resume = saved = None
        elif (
            step is DataDesignStep.MODEL
            and storage is not None
            and resume is None
            and prior is None
            and not evidence.review_messages
            and not request.recovery
        ):
            resume = await read_draft(
                storage, _model_key(provider, self, request), request
            )
            if resume is not None:
                from core.v1.services.telemetry.observations import (
                    record_preparation_reuse,
                )

                record_preparation_reuse("data_model")
                report_progress(
                    progress,
                    stage=stage,
                    step="drafting",
                    message="Checking the ER draft prepared during data flow review",
                )
        return request, revision_base, resume, saved, flow_budget

    def initial_request(self) -> AIRequest:
        """Compact only the first draft, leaving all review evidence intact."""
        request = self.request
        initial_sources = self.generation_sources
        if (
            self.evidence.prior is None
            and not request.recovery
            and not self.evidence.review_messages
        ):
            if self.step is DataDesignStep.SOURCES:
                return scoped_evidence_request(
                    request,
                    catalog_draft_request(request),
                    self.requirement_ids,
                    reason="stage_projection",
                )
            initial_sources = draft_sources(
                self.generation_sources,
                set(self.spec.input_kinds),
                originals=self.generation_sources,
            )
            if self.step in {DataDesignStep.FLOW, DataDesignStep.MODEL}:
                initial_sources = mapped_samples(initial_sources, self.original_sources)
            # Keep scenario headings for ownership and route selection. The
            # independent review and local validation use the original text.
            initial_sources = tuple(
                compact_scenario_rows(s, keep_headings=True) for s in initial_sources
            )
        if initial_sources != request.sources:
            request = replace(request, sources=initial_sources)
        return scoped_evidence_request(
            self.request, request, self.requirement_ids, reason="stage_projection"
        )

    async def generate(
        self,
        provider: AIProvider,
        request: AIRequest,
        attempt: int,
        rejected: LocalDecisionError | None,
    ) -> AIResult:
        """Use a regular retry slot for a narrow compact ER correction."""
        if rejected is not None:
            return await rejected.correct(provider, request, self.approved_mapping)
        fresh = (
            self.evidence.prior is None
            and not self.evidence.review_messages
            and not request.recovery
        )
        return await generate_design(
            provider,
            replace(request, recovery=attempt > 0),
            self.approved_mapping if fresh else None,
        )

    def bind_model(
        self,
        result: AIResult,
        request: AIRequest,
        *,
        checkpoint: bool,
        approved_write: VerifiedERWrite | None = None,
    ) -> AIResult:
        """Restore the approved mapping bindings on every generated ER model."""
        if self.approved_mapping is not None:
            # Older review checkpoints can predate scoped repairs or changes
            # to approved mappings. Their original alias register is unknown.
            bound = restore_bindings(
                restore_model_references(
                    result.output,
                    None if checkpoint else request,
                    self.original_sources,
                ),
                self.approved_mapping,
                mapping_id=self.mapping_id,
            )
            if approved_write is not None:
                bound = approved_write.restore(bound)
            if bound is not result.output:
                result = replace(
                    result,
                    output=bound,
                    response_hash=hashlib.sha256(
                        bound.model_dump_json().encode()
                    ).hexdigest(),
                )
        return result

    def reconcile_questions(
        self, result: AIResult, saved: dict | None
    ) -> tuple[AIResult, dict | None]:
        """Discard a checkpoint whenever its pending questions have changed."""
        original = result
        if self.step is DataDesignStep.FLOW:
            result = _reconcile_flow_questions(
                result, self.prior, self.evidence.catalog_answers
            )
        if self.step in {DataDesignStep.SOURCES, DataDesignStep.MAPPING}:
            result = _unique_questions(
                result,
                self.approved_catalog.unresolved_questions
                if self.step is DataDesignStep.MAPPING
                else [],
            )
        return result, saved if result is original else None

    def complete_routes(self, graph: DataFlowDesign, *, fresh: bool) -> DataFlowDesign:
        """Apply only verifiable route corrections before review."""
        graph = complete_required_decisions(graph)
        if fresh:
            graph = complete_router_journey(graph)
        if not self.evidence.review_messages:
            graph = complete_scenario_owners(graph, self.evidence_sources)
        return graph

    def validate_graph(self, output: DataFlowDesign, revising_flow: bool) -> None:
        """Check the graph and combine route problems before selecting views."""
        if revising_flow:
            retain_valid_views(output)
        try:
            DataDesignGenerationService._render(
                self.spec,
                output,
                self.evidence,
                self.requirement_ids,
                flow_sources=self.evidence_sources,
                mapping_inventory=self.mapping_inventory,
            )
        except DataDesignValidationError as graph_error:
            try:
                check_route_plan(output, self.scenario_ids or set())
            except RoutePlanError as routes:
                raise GraphAndRouteError(graph_error, routes) from graph_error
            except WorkflowValidationError as path_error:
                raise DataDesignValidationError(
                    f"{graph_error.detail}\n{path_error.detail}"
                ) from graph_error
            raise
        check_route_plan(output, self.scenario_ids or set())

    def selection_callback(
        self,
        provider: _DesignUsage,
        graph: DataFlowDesign,
        storage: ArtifactStorage | None,
        retrying: bool,
    ) -> Callable[[asyncio.Semaphore | None], None] | None:
        """Overlap independent checks only on fresh, unbudgeted large designs."""
        if (
            storage is None
            or retrying
            or self.request.recovery
            or self.prior is not None
            or self.evidence.review_messages
            or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 4
            or agent_run_config.AIAE_AGENT_TOKEN_LIMIT is not None
            or self.evidence.system_version_id
            in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
            or len(self.scenario_ids or ()) <= 32
            or len(self.requirement_ids) < 2
        ):
            return None
        return partial(
            self.early_checks.start,
            provider,
            replace(self.review_request, recovery=False),
            graph,
            storage,
            review_evidence=self.evidence,
            **self.review_options,
        )

    async def review(
        self,
        provider: _DesignUsage,
        output: BaseModel,
        *,
        attempt: int,
        recovery: bool,
        repair: MappingRepair | None,
        model_repair: ModelRepair | None,
        retrying_flow: bool,
        resumed: bool = False,
        validation_error: ProviderUnavailableError | None,
        progress: ProgressReporter | None,
        storage: ArtifactStorage | None,
    ) -> AIResult:
        """Review the complete candidate or a validated repair with frozen evidence."""
        options = self.review_options.copy()
        if self.step is DataDesignStep.FLOW:
            options["focus"] = load_agent_prompt(
                AgentPromptName.DATA_FLOW_REVIEWER
            ) + shared_route_focus(output)
            assert self.mapping_inventory is not None
            focus = self.mapping_inventory.review_focus(
                output, self.evidence.generated_write
            )
            if self.split_flow:
                options["write_focus"] = focus
                options["progress"] = progress
                options["retrying"] = retrying_flow
                options["early_checks"] = self.early_checks
                options["decision_messages"] = self.evidence.decision_messages
                options["review_evidence"] = self.evidence
                if (
                    self.owner_target in self.requested_paths
                    and self.evidence.prior_reviewed
                    and self.evidence.generated_write is None
                    and not self.evidence.flow_repair_messages
                ):
                    options["reviewed_parent"] = self.prior
                    options["selected_scenario"] = self.owner_target
                elif (
                    self.evidence.generated_write
                    and self.evidence.prior_reviewed
                    and not self.evidence.review_messages
                    and not self.evidence.flow_repair_messages
                ):
                    options["reviewed_parent"] = self.prior
            else:
                if focus:
                    options["focus"] += "\n\n" + focus
                options["field_index"] = flow_fields(
                    output, generated_write=self.evidence.generated_write
                )
        reviewer = review_flow if self.split_flow else review_artifact
        active_review = self.review_request
        if model_repair is not None:
            active_review, options = model_repair.review(
                self.review_request, options, output, self.original_sources
            )
        if (
            self.step is DataDesignStep.MAPPING
            and not repair
            and isinstance(self.prior, MappingFeasibilityDesign)
            and self.prior_mapping_verified
            and self.evidence.review_messages
        ):
            answered = frozenset(
                question_key(q)
                for q, a in self.evidence.catalog_answers
                if substantive_answer(a)
            )
            removed = set(self.prior.unresolved_questions) - set(
                output.unresolved_questions
            )
            if (
                all(
                    not m.revision_target and not m.revision_mode
                    for m in self.evidence.review_messages
                )
                and removed
                and all(question_key(q) in answered for q in removed)
            ):
                revision = MappingRepair(
                    self.prior,
                    frozenset(),
                    verified_ids=frozenset(self.requirement_ids),
                    resolved_questions=answered,
                    feasibility_ids=frozenset(
                        f.requirement_id
                        for f in output.feature_feasibility
                        if f not in self.prior.feature_feasibility
                    ),
                )
                active_review, options = _mapping_review(
                    self.review_request, options, revision, output
                )
            elif self.selected_mapping and local_mapping_edit(
                self.prior, output, self.owner_target
            ):
                active_review, owners, rows = self.selected_mapping
                options = _mapping_review_options(options, owners, rows)
        if self.step is DataDesignStep.MAPPING and repair:
            active_review, options = _mapping_review(
                self.review_request,
                options,
                repair,
                output,
                original=next(
                    (
                        s
                        for s in self.original_sources
                        if s.category == "requirement_baseline"
                    ),
                    None,
                ),
            )
        if (
            self.step is DataDesignStep.MODEL
            and attempt == 0
            and not recovery
            and self.evidence.prior is None
            and not self.evidence.review_messages
            and simple_design(
                self.original_sources,
                self.requirement_ids,
                candidate=output,
            )
        ) or (
            attempt == 0
            and self.step is DataDesignStep.SOURCES
            and validation_error is None
            and _simple_catalog(output, self.requirement_ids)
        ):
            options["thinking_level"] = (
                "low"
                if gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "low"
                else gemini_config.GEMINI_THINKING_LEVEL
            )
        if self.step is DataDesignStep.MAPPING and "review_rows" in options:
            if (
                not self.selected_mapping
                or active_review is not self.selected_mapping[0]
            ):
                active_review = scoped_request(
                    active_review,
                    self.approved_catalog,
                    output,
                    options["review_rows"],
                )
        elif (
            self.step is DataDesignStep.MAPPING
            and validation_error is None
            and len(output.mappings) > 24
            and len(self.requirement_ids) > 3
            and can_review_groups(
                active_review, self.approved_catalog, output, self.requirement_ids
            )
        ):
            reviewer = review_mapping
            options["catalog"] = self.approved_catalog
        if self.step is DataDesignStep.MODEL and "review_rows" not in options:
            if len(output.entities) > 4:
                reviewer = review_model
                options["mapping"] = self.approved_mapping
                options["flow"] = self.approved_flow
            else:
                active_review = pack_request_routes(active_review)
        # Pack repeated scenario labels only after selecting the review scope.
        # Flow reviewers retain the original scenario text and citation format.
        if self.step is not DataDesignStep.FLOW:
            active_review = replace(
                active_review,
                sources=tuple(
                    compact_scenario_rows(s, keep_headings=True)
                    for s in active_review.sources
                ),
            )
        if (
            reviewer in (review_model, review_mapping)
            and self.group_history is not None
        ):
            options["group_history"] = self.group_history
        pending_review = partial(
            reviewer,
            provider,
            # Each new group on the revised graph needs a first review.
            # Patches and identical requests still count as retries.
            replace(active_review, recovery=attempt > 0 and not self.split_flow),
            output,
            storage=storage,
            **options,
        )
        if (
            self.step is DataDesignStep.SOURCES
            and storage is not None
            and validation_error is None
            and can_plan_entities(output)
            and (
                all(source.origin == "application_created" for source in output.sources)
                or (
                    self.evidence.output_artifact_id is not None
                    and self.evidence.prior is None
                    and not self.evidence.review_messages
                    and not self.evidence.decision_messages
                    and not output.unresolved_questions
                    and provider.concurrency_limit >= 2
                    and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
                    and self.evidence.system_version_id
                    not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
                )
            )
            and any(
                s.category == "requirement_baseline"
                for s in self.review_request.sources
            )
        ):
            # A catalog repair can escalate reasoning for its own edit.
            # Plan under the frozen inputs and normal mapping settings
            # so the revised catalog can patch the original plan.
            plan_task = asyncio.create_task(
                prepare_plan(
                    provider,
                    self.review_request,
                    output,
                    self.requirement_ids,
                    storage,
                ),
                name="prepare_entity_plan",
            )
            try:
                review_result = await pending_review()
            except BaseException:
                plan_task.cancel()
                await asyncio.gather(plan_task, return_exceptions=True)
                raise
            # Keep background task owned by worker PendingPreparations when present.
            if not defer_preparation(plan_task):
                await plan_task
        elif (
            self.step is DataDesignStep.SOURCES
            and attempt == 0
            and not recovery
            and not resumed
            and validation_error is None
            and self.evidence.output_artifact_id is not None
            and self.evidence.prior is None
            and not self.evidence.review_messages
            and not output.unresolved_questions
            and _simple_catalog(output, self.requirement_ids)
            and compact_mapping_eligible(output)
            and pending_preparations.get() is not None
            and provider.concurrency_limit >= 4
            and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
            and self.evidence.system_version_id
            not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        ):
            review_result = await _review_with_mapping(
                pending_review(), provider, self, output
            )
        elif (
            self.split_flow
            and storage is not None
            and not resumed
            # An in-run repair may finish a new graph. A resumed recovery or
            # a user revision has a different drafting contract.
            and not self.request.recovery
            and (not recovery or attempt > 0)
            and validation_error is None
            and self.evidence.output_artifact_id is not None
            and self.evidence.prior is None
            and not self.evidence.review_messages
            and not output.unresolved_questions
            and provider.concurrency_limit >= 4
            and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
            and self.evidence.system_version_id
            not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        ):
            review_result = await _review_with_model(
                pending_review, provider, self, output, storage
            )
        else:
            review_result = await pending_review()
        if reviewer not in (review_mapping, review_model, review_flow):
            record_review(
                self.group_history,
                active_review,
                review_result,
                set(options.get("required_coverage_ids") or ()),
            )
        return review_result


def _design_request(
    spec: DataDesignSpec,
    evidence: DataDesignEvidence,
    raw_sources: tuple[AISource, ...],
    source_inventory: AISource | None,
) -> AIRequest:
    """Build the stage request with the governed inputs and review context."""
    request = AIRequest(
        system_instruction=load_agent_prompt(spec.prompt),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "data_design/generation_messages",
                    "create_the_governed",
                    progress_name=spec.progress_name,
                    optional_detail=(
                        render_prompt(
                            "data_design/generation_messages",
                            "optional_detail_when",
                        )
                        if source_inventory is not None
                        else ""
                    ),
                ),
            ),
            *evidence.generation_messages,
        ),
        sources=(
            *(item.source for item in evidence.inputs),
            *((evidence.prior.source,) if evidence.prior is not None else ()),
            *raw_sources,
            *((source_inventory,) if source_inventory is not None else ()),
        ),
        response_schema=spec.schema,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=spec.prompt_version,
        thinking_level=(
            gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
            if spec.step is DataDesignStep.FLOW
            else gemini_config.GEMINI_DESIGN_THINKING_LEVEL
            if spec.step is DataDesignStep.MAPPING
            else gemini_config.GEMINI_THINKING_LEVEL
        ),
    )
    return bind_evidence_selection(
        request,
        request.sources,
        decisions=evidence.decision_messages,
        version=evidence.system_version_id,
    )


def _mapping_key(
    provider: AIProvider, inputs: _DesignInputs, request: AIRequest
) -> str:
    """Bind the draft to complete source bytes before the catalog is published."""
    raw = inputs.evidence.raw_context
    return request_digest(
        replace(request, evidence_selection=None),
        provider,
        version=str(inputs.evidence.system_version_id),
        requirements=sorted(inputs.requirement_ids),
        approved_sources=[source_identity(s) for s in inputs.original_sources],
        original_uploads=[source_identity(s) for s in raw.sources] if raw else [],
        inputs=[
            (str(item.object_id), item.checksum_sha256)
            for item in inputs.evidence.inputs
            if item.source.category != "data_source_catalog"
        ],
    )


async def _review_with_mapping(
    review: Awaitable[AIResult],
    provider: _DesignUsage,
    inputs: _DesignInputs,
    output: DataSourceCatalog,
) -> AIResult:
    """Start only the compact writer. The worker owns it until the mapping node."""
    pending = pending_preparations.get()
    evidence = inputs.evidence
    if not pending or pending.mapping is not None or not evidence.output_artifact_id:
        return await review
    catalog = AISource(
        evidence.output_artifact_id,
        inputs.spec.filename,
        inputs.spec.kind,
        "application/json",
        output.model_dump_json(),
    )
    raw = inputs.original_sources[len(evidence.inputs) :]
    request = _design_request(MAPPING_SPEC, evidence, raw, None)
    approved = (catalog, *request.sources)
    request = bind_evidence_selection(
        replace(request, sources=approved, evidence_selection=None),
        approved,
        decisions=evidence.decision_messages,
        version=evidence.system_version_id,
    )
    mapping = _DesignInputs(
        request, MAPPING_SPEC, evidence, inputs.requirement_ids, None
    )
    initial = mapping.initial_request()
    key = _mapping_key(provider, mapping, initial)

    async def draft() -> AIResult:
        """Generate privately. Mapping owns usage, rendering and independent checks."""
        with preparation_scope.set("prepare_data_mapping"):
            return await generate_mapping(
                provider.provider,
                initial,
                mapping.requirement_ids,
                None,
                lambda candidate: DataDesignGenerationService._render(
                    MAPPING_SPEC, candidate, evidence, mapping.requirement_ids
                ),
                mapping.evidence_sources,
                initial_draft=True,
            )

    task = asyncio.create_task(draft(), name="prepare_data_mapping")
    try:
        result = await review
    except BaseException:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        raise
    pending.mapping = key, task
    return result


async def _take_mapping(
    provider: _DesignUsage,
    inputs: _DesignInputs,
    request: AIRequest,
    resume: AIResult | None,
    revision_base: BaseModel | None,
) -> AIResult | None:
    """Only an exact first draft can replace the normal compact writer."""
    pending = pending_preparations.get()
    if inputs.step is not DataDesignStep.MAPPING or not pending or not pending.mapping:
        return resume
    key, task = pending.mapping
    pending.mapping = None
    evidence = inputs.evidence
    if (
        resume is not None
        or revision_base is not None
        or evidence.prior is not None
        or evidence.previous_mapping is not None
        or evidence.review_messages
        or request.recovery
        or request.revision_binding
        or key != _mapping_key(provider, inputs, request)
    ):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return resume
    (draft,) = await asyncio.gather(task, return_exceptions=True)
    if isinstance(draft, BaseException):
        logger.warning("Mapping preparation deferred: %s", type(draft).__name__)
        return None
    from core.v1.services.telemetry.observations import record_preparation_reuse

    provider.record(draft)
    record_preparation_reuse("data_mapping")
    return draft


def _model_key(provider: AIProvider, inputs: _DesignInputs, request: AIRequest) -> str:
    """Bind a provisional model to the complete evidence and exact draft prompt."""
    # Publication creates an object identity for the provisional flow. Match its
    # pre- and post-approval drafts by the full versioned input bytes instead.
    # The foreground ER stage still validates and reviews this private candidate.
    draft = model_draft_request(request, inputs.approved_mapping)
    digest = request_digest(
        replace(draft, evidence_selection=None),
        provider,
        version=str(inputs.evidence.system_version_id),
        requirements=sorted(inputs.requirement_ids),
        approved_sources=[source_identity(s) for s in inputs.original_sources],
    )
    return f"data-design/model-preparation/{digest}.json"


async def _prepare_model(
    provider: _DesignUsage,
    inputs: _DesignInputs,
    output: DataFlowDesign,
    storage: ArtifactStorage,
) -> tuple[str, EntityRelationshipDesign] | None:
    """Prepare one private ER candidate. The model stage owns all validation."""
    evidence = inputs.evidence
    flow_id = evidence.output_artifact_id
    assert flow_id is not None
    flow = AISource(
        flow_id,
        inputs.spec.filename,
        inputs.spec.kind,
        "application/json",
        output.model_dump_json(),
    )
    by_kind = {item.source.category: item.source for item in evidence.inputs}
    by_kind[flow.category] = flow
    approved = tuple(by_kind[kind] for kind in MODEL_SPEC.input_kinds)
    raw = inputs.original_sources[len(evidence.inputs) :]
    request = _design_request(MODEL_SPEC, evidence, raw, None)
    request = bind_evidence_selection(
        replace(request, sources=(*approved, *raw), evidence_selection=None),
        (*approved, *raw),
        decisions=evidence.decision_messages,
        version=evidence.system_version_id,
    )
    model = _DesignInputs(request, MODEL_SPEC, evidence, inputs.requirement_ids, None)
    initial = model.initial_request()
    key = _model_key(provider, model, initial)
    # A resumed flow review can reach preparation again with the identical
    # graph. Keep the provisional draft. The ER stage still validates it.
    if await read_draft(storage, key, initial) is not None:
        return
    with preparation_scope.set("prepare_data_model"):
        result = await generate_design(provider, initial, model.approved_mapping)
    # Expand aliases while their originating prompt is still available.
    result = model.bind_model(result, initial, checkpoint=False)
    return key, result.output


async def _review_with_model(
    review: Callable[..., Awaitable[AIResult]],
    provider: _DesignUsage,
    inputs: _DesignInputs,
    output: DataFlowDesign,
    storage: ArtifactStorage,
) -> AIResult:
    """Keep the result private until all mandatory flow reviews succeed."""
    task = None
    outcome = None
    accepted = False

    async def prepare_and_save() -> tuple[str, EntityRelationshipDesign] | None:
        """Persist the prepared ER draft only after its flow review passes."""
        prepared = await _prepare_model(provider, inputs, output, storage)
        if accepted and isinstance(prepared, tuple):
            with suppress(DomainError, OSError):
                await save_draft(storage, *prepared)
        return prepared

    def start() -> None:
        """Launch a single private ER draft after reserving the review slots."""
        nonlocal task
        task = asyncio.create_task(prepare_and_save(), name="prepare_data_model")

    failed = False
    try:
        result = await review(on_spare_slot=start)
        accepted = True
    except BaseException:
        failed = True
        raise
    finally:
        if task is not None:
            if failed or task.done() or not defer_preparation(task):
                if not task.done():
                    task.cancel()
                (outcome,) = await asyncio.gather(task, return_exceptions=True)
            else:
                outcome = None
    if isinstance(outcome, Exception):
        logger.warning("ER preparation deferred: %s", type(outcome).__name__)
    elif not failed and isinstance(outcome, tuple):
        with suppress(DomainError, OSError):
            await save_draft(storage, *outcome)
    return result


class DataDesignGenerationService:
    """Coordinate generation for one selected Data Design workflow step."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        step: DataDesignStep,
        *,
        progress: ProgressReporter | None = None,
        source_artifact_ids: list[UUID] | None = None,
        mapping_blocker: str | None = None,
        generated_write_reference: dict | None = None,
        failed_model_diagnosis: str | None = None,
        blocked_model_reference: str | None = None,
        review_origin: UUID | None = None,
    ) -> DataDesignArtifactResponse:
        """Generate, validate and persist one stage from exact approved evidence."""
        spec = SPECS[step]
        stage = _progress_stage(step)
        report_progress(
            progress,
            stage=stage,
            step="preparing_sources",
            message=f"Preparing approved information for {spec.progress_name}",
        )
        evidence = await DataDesignEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            step=step,
            input_kinds=spec.input_kinds,
            output_kind=spec.kind,
            progress=progress,
            source_artifact_ids=source_artifact_ids,
            check_reviewed_parent=bool(
                step is DataDesignStep.FLOW
                and mapping_blocker
                and generated_write_reference
            ),
        )
        claim = session.info.get("agent_run_claim")
        if step in {DataDesignStep.SOURCES, DataDesignStep.FLOW}:
            # Reserve the identity that a private downstream draft may cite.
            evidence = replace(evidence, output_artifact_id=uuid4())
        if (
            claim
            and claim[2] > 1
            and step
            in {DataDesignStep.SOURCES, DataDesignStep.MAPPING, DataDesignStep.FLOW}
            and not mapping_blocker
        ):
            saved = await DataDesignPersistence.recover_saved(
                session, system_id, conversation_id, evidence, spec, correlation_id
            )
            if saved is not None:
                return saved
        key_contract = None
        if step is DataDesignStep.FLOW and mapping_blocker:
            key_contract = await verified_write_contract(
                evidence, storage, generated_write_reference
            )
            generated_write = key_contract.change if key_contract else None
            evidence = replace(
                evidence,
                generated_write=generated_write,
                prior_reviewed=evidence.prior_reviewed and generated_write is not None,
            )
            if generated_write is None:
                evidence = replace(
                    evidence,
                    review_messages=(
                        *evidence.review_messages,
                        AIMessage(
                            "user",
                            render_prompt(
                                "data_design/generation_messages",
                                "repair_flow_writes",
                                blocker=mapping_blocker,
                            ),
                        ),
                    ),
                )
        if step is DataDesignStep.MAPPING and mapping_blocker:
            evidence = replace(
                evidence,
                review_messages=(
                    *evidence.review_messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "data_design/generation_messages",
                            "verified_mapping_blocker",
                            blocker=mapping_blocker,
                        ),
                    ),
                ),
            )
        raw_context = (
            await prepare_workbooks(evidence.raw_context, session, storage, provider)
            if evidence.raw_context is not None
            else None
        )
        tabular_profiles = (
            tuple(
                source
                for source in raw_context.sources
                if source.category == "tabular_profile"
            )
            if raw_context
            else ()
        )
        source_inventory = None
        if raw_context is not None:
            if step is DataDesignStep.SOURCES:
                raw_context = await DataDesignSourceInventory.prepare_single_pdf(
                    raw_context, provider, storage
                )
            if step is DataDesignStep.SOURCES and (
                any(
                    isinstance(item.content, bytes)
                    or LargeSourceEvidence._bytes(item.content)
                    > gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                    for item in raw_context.sources
                )
            ):
                source_inventory = await DataDesignSourceInventory.build(
                    raw_context,
                    provider,
                    storage,
                    progress=progress,
                    stage=stage,
                )
                raw_context = None
            else:
                raw_context = await LargeSourceEvidence.prepare(
                    raw_context,
                    provider,
                    storage,
                    purpose="data_design",
                    preserve_workflow=step is DataDesignStep.FLOW,
                    progress=progress,
                    progress_stage=stage,
                )
        source_ids = (
            [str(item.artifact_id) for item in evidence.raw_context.object_identities]
            if evidence.raw_context is not None
            else []
        )
        evidence_ids = [str(item.artifact_id) for item in evidence.inputs]
        source_selection = (
            ExecutionService.encode_source_selection(evidence.source_artifact_ids)
            if step is DataDesignStep.SOURCES
            and evidence.source_artifact_ids is not None
            else ",".join([*evidence_ids, *source_ids])
        )
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=source_selection,
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=spec.prompt_version,
            correlation_id=correlation_id,
        )
        requirement_ids: set[str] = set()
        scenario_ids: set[str] = set()
        requirements = next(
            item
            for item in evidence.inputs
            if item.source.category == "requirement_baseline"
        )
        items = approved_requirement_items(
            evidence.system_version_id, requirements.artifact_id
        )
        if step is DataDesignStep.FLOW:
            rows = await session.execute(
                items.with_only_columns(WorkItem.item_key, WorkItem.acceptance_criteria)
            )
            for key, criteria in rows:
                requirement_ids.add(key)
                scenario_ids.update(scenario_heading_ids(criteria or "", key))
        else:
            requirement_ids.update(
                await session.scalars(items.with_only_columns(WorkItem.item_key))
            )
        raw_sources = raw_context.sources if raw_context else ()
        approved_write = None
        if step is DataDesignStep.MODEL or (
            step is DataDesignStep.FLOW and evidence.prior and not mapping_blocker
        ):

            def historical_checkpoint(
                original: DataDesignEvidence, origin: UUID
            ) -> str:
                """Resolve the checkpoint against its original evidence."""
                request = _design_request(MODEL_SPEC, original, raw_sources, None)
                return _review_checkpoint_key(
                    provider,
                    request,
                    original,
                    requirement_ids,
                    set(),
                    origin,
                    DataDesignStep.MODEL,
                )

            historical_write = await recover_generated_write(
                session,
                system_id,
                conversation_id,
                evidence,
                storage,
                historical_checkpoint,
                failed_model_diagnosis=failed_model_diagnosis,
            )
            if step is DataDesignStep.MODEL:
                approved_write = historical_write
            elif historical_write is not None:
                key_contract = historical_write
                evidence = replace(evidence, generated_write=key_contract.change)
        await session.commit()
        request = _design_request(spec, evidence, raw_sources, source_inventory)
        allow_question_draft = False
        if step is DataDesignStep.MODEL:
            system = await session.get(System, system_id)
            allow_question_draft = bool(
                system and system.requires_human_review(spec.gate_key)
            )
            await session.commit()
        review_checkpoint = _review_checkpoint_key(
            provider,
            request,
            evidence,
            requirement_ids,
            scenario_ids,
            review_origin or correlation_id,
            step,
        )
        flow_recovery = (
            _FlowReviewRecovery(recovered=bool(claim and claim[2] > 1))
            if step is DataDesignStep.FLOW
            else None
        )
        group_history = []
        try:
            candidate = await rename_candidate(
                session, system_id, conversation_id, correlation_id, spec, evidence
            )
            if candidate is not None:
                rendered = DataDesignGenerationService._render(
                    spec,
                    candidate,
                    evidence,
                    requirement_ids,
                    scenario_ids=scenario_ids,
                    flow_sources=tuple(item.source for item in evidence.inputs)
                    + raw_sources,
                )
                result = AIResult(
                    output=candidate,
                    provider="aiae",
                    model="field-rename",
                    input_token_count=0,
                    output_token_count=0,
                    latency_ms=0,
                    response_hash=hashlib.sha256(
                        rendered.structured_json.encode()
                    ).hexdigest(),
                )
            else:
                result, rendered = await DataDesignGenerationService._draft(
                    provider,
                    request,
                    evidence,
                    spec,
                    requirement_ids,
                    tabular_profiles,
                    source_inventory,
                    progress,
                    scenario_ids=scenario_ids,
                    storage=storage,
                    allow_question_draft=allow_question_draft,
                    approved_write=approved_write,
                    flow_recovery=flow_recovery,
                    review_checkpoint=review_checkpoint,
                    group_history=group_history,
                    blocked_checkpoint=blocked_model_key(
                        request,
                        str(evidence.system_version_id),
                        blocked_model_reference,
                    )
                    if blocked_model_reference and step is DataDesignStep.MODEL
                    else None,
                )
        except BaseException as exc:
            if isinstance(exc, MappingRevisionRequired):
                exc.draft_reference = model_reference(
                    request, str(evidence.system_version_id), review_checkpoint
                )
            if isinstance(exc, WorkflowValidationError):
                logger.warning(
                    "Data Flow validation stopped: correlation_id=%s %s",
                    correlation_id,
                    exc.message,
                )
            recovered = flow_recovery.recover(exc) if flow_recovery else None
            if recovered is None:
                await fail_provider(session, handle, exc)
            result, rendered = recovered
        try:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message=f"Saving {spec.progress_name}",
            )
            staged = await GeneratedArtifactService.stage_json(
                storage,
                rendered.structured_json,
                session=session,
                handle=handle,
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        try:
            response = await DataDesignPersistence.persist(
                session,
                principal,
                system_id,
                conversation_id,
                evidence,
                staged,
                storage,
                handle,
                spec,
                correlation_id,
                result,
                key_contract=key_contract,
                group_history=group_history,
            )
        except SaveInterrupted:
            await fail_staging(session, handle)
            raise
        if rendered.mapping_review_binding:
            await record_mapping_review(
                storage,
                response.artifact_id,
                rendered.mapping_review_binding,
                staged.stored_object.checksum_sha256,
            )
        with suppress(DomainError, OSError):
            await storage.delete(review_checkpoint)
        report_progress(
            progress,
            stage=stage,
            step="sources_reviewed" if step is DataDesignStep.SOURCES else "completed",
            status="completed",
            severity="success",
            message=(
                FLOW_REVIEW_PENDING
                if isinstance(result, ReviewDraft)
                else MODEL_QUESTIONS_PENDING
                if isinstance(result, QuestionDraft)
                else "Data sources reviewed; assessing field mapping and feasibility"
                if step is DataDesignStep.SOURCES
                else f"{spec.progress_name.capitalize()} is ready for review"
            ),
        )
        return response

    @staticmethod
    async def _draft(
        provider: AIProvider,
        request: AIRequest,
        evidence: DataDesignEvidence,
        spec: DataDesignSpec,
        requirement_ids: set[str],
        tabular_profiles: tuple[AISource, ...],
        source_inventory: AISource | None,
        progress: ProgressReporter | None,
        *,
        scenario_ids: set[str] | None = None,
        storage: ArtifactStorage | None = None,
        correlation_id: UUID | None = None,
        review_checkpoint: str | None = None,
        group_history: list[dict] | None = None,
        blocked_checkpoint: BlockedModel | None = None,
        allow_question_draft: bool = False,
        approved_write: VerifiedERWrite | None = None,
        flow_recovery: _FlowReviewRecovery | None = None,
    ) -> tuple[AIResult, RenderedDataDesign]:
        """Draft, check, review and refine a candidate before artifact staging."""
        step = spec.step
        stage = _progress_stage(step)
        report_progress(
            progress,
            stage=stage,
            step="drafting",
            message=f"Creating {spec.progress_name}",
        )
        reviewed_sources = (
            qualify_catalog_evidence(
                reconcile_database_references(
                    DataSourceInventoryDraft.model_validate_json(
                        source_inventory.content
                    ).sources
                ),
                tabular_profiles,
            )
            if source_inventory is not None
            else []
        )
        inputs = _DesignInputs(request, spec, evidence, requirement_ids, scenario_ids)
        inputs.group_history = group_history
        request = inputs.request
        split_flow = inputs.split_flow
        prior = inputs.prior
        result = None
        if review_checkpoint is None and correlation_id is not None:
            review_checkpoint = _review_checkpoint_key(
                provider,
                request,
                evidence,
                requirement_ids,
                scenario_ids or set(),
                correlation_id,
                step,
            )
        resume, saved, route_corrections = await _resume_draft(
            storage, review_checkpoint, spec, split_flow
        )
        await inputs.prepare_mapping_binding(provider, storage)
        provider = _DesignUsage(provider)
        request = inputs.initial_request()
        model_repair = None
        decision_error = None
        model_scope = None
        prior_conflicts: dict[str, str] = {}
        repair = None
        request, revision_base, resume, saved, flow_budget = await inputs.start_draft(
            provider, request, storage, blocked_checkpoint, resume, saved, progress
        )
        revision_feedback = ""
        retried_patch = False
        rejected = set()
        rejected_views: dict[str, str] = {}
        path_ids = inputs.requested_paths if revision_base is not None else frozenset()
        mixed_repair = bool(path_ids)
        view_request = None
        catalog_repair = None
        catalog_feedback = ""
        inventory = None
        # Reserve the final slot for a targeted repair, never a sixth full draft.
        # A pre-review route correction still belongs to this first graph.
        # It can overlap the independent graph checks with view selection.
        overlap_checks = False
        resume = await _take_mapping(provider, inputs, request, resume, revision_base)
        auto_recheck_limit = (
            gemini_config.GEMINI_FLOW_AUTO_RECHECK_PASSES
            if split_flow and flow_recovery is not None
            else 0
        )
        attempt_limit = _MAX_ATTEMPTS
        for attempt in range(_MAX_ATTEMPTS + auto_recheck_limit + 1):
            resumed = resume is not None
            repairing_catalog = catalog_repair is not None
            revising_flow = split_flow and revision_base is not None
            auto_recheck = False
            result = None
            integrity_detail = None
            try:
                if resume is not None:
                    result = resume
                elif catalog_repair is not None:
                    result = await _repair_catalog(
                        provider, request, evidence, catalog_repair, catalog_feedback
                    )
                elif revision_base is not None:
                    patch_request, view_request = view_request or request, None
                    result = await _revise_design(
                        provider,
                        patch_request,
                        revision_base,
                        split_flow,
                        model_scope,
                        flow_budget.read_only,
                        path_ids,
                        mixed_repair,
                        review_targets=frozenset(route_corrections),
                    )
                    revision_base = None
                    path_ids = frozenset()
                    flow_budget.read_only.clear()
                elif step is DataDesignStep.MAPPING:
                    result = await generate_mapping(
                        provider,
                        request,
                        requirement_ids,
                        progress,
                        lambda output: DataDesignGenerationService._render(
                            spec, output, evidence, requirement_ids
                        ),
                        inputs.evidence_sources,
                        initial_draft=(
                            attempt == 0
                            and evidence.prior is None
                            and evidence.previous_mapping is None
                            and not evidence.review_messages
                        ),
                        repair=repair,
                        storage=storage,
                        checkpoint_scope=review_checkpoint,
                        group_history=group_history,
                    )
                elif (
                    split_flow
                    and len(scenario_ids or ())
                    > gemini_config.GEMINI_FLOW_SPLIT_SCENARIOS
                    and len(requirement_ids) > 1
                ):
                    result = await draft_sections(
                        provider,
                        request,
                        scenario_ids,
                        storage,
                        review_checkpoint,
                        originals=inputs.original_sources,
                        group_history=group_history,
                        approved_sources=inputs.evidence_sources,
                        inventory=inputs.mapping_inventory,
                    )
                    overlap_checks = attempt == 0
                elif split_flow:
                    result = await draft_graph(
                        provider, request, storage, review_checkpoint
                    )
                else:
                    retry, decision_error = decision_error, None
                    result = await inputs.generate(provider, request, attempt, retry)
                resume = None
                result = inputs.bind_model(
                    result,
                    request,
                    checkpoint=saved is not None,
                    approved_write=approved_write,
                )
                if step is DataDesignStep.SOURCES:
                    result = _prepare_catalog(
                        restore_catalog_references(result, request),
                        requirement_ids,
                        reviewed_sources,
                        tabular_profiles,
                        inputs.evidence_sources,
                    )
                    result = await repair_authorities(
                        provider,
                        replace(request, messages=evidence.generation_messages),
                        result,
                        inputs.evidence_sources,
                    )
                result, saved = inputs.reconcile_questions(result, saved)
                if source_inventory is not None:
                    validate_catalog_inventory(
                        DataSourceCatalog.model_validate(result.output),
                        reviewed_sources,
                        workbook_profiles_checked=bool(tabular_profiles),
                    )
                if (
                    step is DataDesignStep.SOURCES
                    and not repairing_catalog
                    and evidence.prior is None
                ):
                    validate_catalog_preflight(result.output, inputs.evidence_sources)
                report_progress(
                    progress,
                    stage=stage,
                    step="checking",
                    message=f"Checking {spec.progress_name} and traceability",
                )
                validation_error = None
                rendered = None
                try:
                    if step is DataDesignStep.MODEL:
                        flow = (
                            inputs.approved_flow
                            or DataFlowDesign.model_validate_json(
                                next(
                                    item.source.content
                                    for item in evidence.inputs
                                    if item.source.category == "data_flow_design"
                                )
                            )
                        )
                        inputs.approved_flow = flow
                        updated, gaps, questions = prepare_model_review(
                            result.output, inputs.approved_mapping, flow
                        )
                        if updated is not result.output:
                            saved = None
                            result = replace(
                                result,
                                output=updated,
                                response_hash=hashlib.sha256(
                                    updated.model_dump_json().encode()
                                ).hexdigest(),
                            )
                    if split_flow:
                        completed = inputs.complete_routes(
                            result.output,
                            fresh=attempt == 0 and prior is None and not saved,
                        )
                        if completed is not result.output:
                            saved = None
                            result = replace(
                                result,
                                output=completed,
                                response_hash=hashlib.sha256(
                                    completed.model_dump_json().encode()
                                ).hexdigest(),
                            )
                    if step is DataDesignStep.FLOW and not saved:
                        # Only the diagram shape changes. Preserve the model's
                        # choices and run every branch through normal validation.
                        corrected = [
                            s.model_copy(update={"kind": "decision"})
                            if s.kind == "action" and len(s.transitions) > 1
                            else s
                            for s in result.output.steps
                        ]
                        output = result.output.business_flow()
                        if corrected != output.steps or output is not result.output:
                            output = output.model_copy(update={"steps": corrected})
                            result = replace(
                                result,
                                output=output,
                                response_hash=hashlib.sha256(
                                    output.model_dump_json().encode()
                                ).hexdigest(),
                            )
                    if step is DataDesignStep.SOURCES:
                        DataDesignRenderer.source_profiles(
                            result.output, tabular_profiles
                        )
                    if step is not DataDesignStep.FLOW:
                        DataDesignRenderer.reference_ids(
                            result.output, inputs.evidence_sources
                        )
                    if split_flow and not saved:
                        inputs.validate_graph(result.output, revising_flow)
                        if revising_flow and storage is not None and review_checkpoint:
                            # An interrupted selector should resume the corrected
                            # graph, without treating it as ready for approval.
                            graph_state = json_safe_asdict(
                                replace(
                                    result, output=result.output.model_dump(mode="json")
                                )
                            )
                            graph_state["pending_views"] = route_corrections
                            await save_json(storage, review_checkpoint, graph_state)
                        result = await select_views(
                            provider,
                            inputs.review_request,
                            result,
                            progress,
                            storage,
                            review_checkpoint,
                            rejected_views,
                            route_corrections,
                            on_selection=inputs.selection_callback(
                                provider,
                                result.output,
                                storage,
                                retrying=not overlap_checks,
                            ),
                        )
                    if (
                        inputs.previous_flow is not None
                        and isinstance(result.output, DataFlowDesign)
                        and inputs.previous_flow
                        == _visible_flow(result.output, inputs.requested_paths)
                    ):
                        raise DataDesignValidationError(
                            "The diagram still matches the previous version. Apply "
                            "the requested change while preserving approved paths.",
                            message="The revision produced the same diagram. "
                            "Specify which steps, paths, or labels need to change.",
                        )
                    if (
                        inputs.previous_model is not None
                        and isinstance(result.output, EntityRelationshipDesign)
                        and inputs.previous_model
                        == result.output.model_dump(
                            mode="json",
                            include={"entities", "relationships", "recovery_records"},
                        )
                    ):
                        raise DataDesignValidationError(
                            "The ER diagram still matches the previous version. Apply "
                            "the requested entity, field, or relationship change.",
                            message="The revision produced the same ER diagram. "
                            "Update Field Mapping first to add or split tables.",
                        )
                    rendered = DataDesignGenerationService._render(
                        spec,
                        result.output,
                        evidence,
                        requirement_ids,
                        mapping_inventory=inputs.mapping_inventory,
                        flow_sources=inputs.evidence_sources
                        if not split_flow or saved
                        else None,
                        scenario_ids=scenario_ids
                        if step is DataDesignStep.FLOW
                        else None,
                    )
                    if step is DataDesignStep.FLOW and (not split_flow or saved):
                        check_route_plan(result.output, scenario_ids or set())
                except ProviderUnavailableError as exc:
                    if (
                        step is DataDesignStep.MODEL
                        and isinstance(exc, ModelValidationError)
                        and storage is not None
                        and review_checkpoint
                        and not saved
                    ):
                        # A typed draft can be repaired after interruption. The
                        # resume path always runs rendering and review again.
                        await save_json(
                            storage,
                            review_checkpoint,
                            json_safe_asdict(
                                replace(
                                    result, output=result.output.model_dump(mode="json")
                                )
                            ),
                        )
                    if (
                        step is not DataDesignStep.SOURCES
                        or exc.error_code != "provider_invalid_response"
                    ):
                        raise
                    validation_error = exc
                if (
                    storage is not None
                    and review_checkpoint is not None
                    and rendered is not None
                    and saved is None
                ):
                    saved = json_safe_asdict(
                        replace(result, output=result.output.model_dump(mode="json"))
                    )
                    await save_json(storage, review_checkpoint, saved)
                if (
                    allow_question_draft
                    and step is DataDesignStep.MODEL
                    and rendered is not None
                    and (prior is None or questions)
                    and not result.output.mapping_blockers
                    and result.output.unresolved_questions
                    and not needs_deletion_question_review(
                        result.output.unresolved_questions, questions, flow
                    )
                    and (
                        questions
                        or len(result.output.unresolved_questions) > 1
                        or sum(len(e.fields) for e in result.output.entities) > 32
                    )
                    and not {
                        question_key(q) for q in result.output.unresolved_questions
                    }.intersection(
                        question_key(text) for text, _ in evidence.catalog_answers
                    )
                ):
                    pending = provider.total(result)
                    return QuestionDraft(
                        **{
                            name: getattr(pending, name)
                            for name in AIResult.__dataclass_fields__
                        }
                    ), rendered
                if step is DataDesignStep.MODEL and not result.output.mapping_blockers:
                    if gaps:
                        error = FlowRevisionRequired.from_gaps(gaps)
                        if (
                            rendered is not None
                            and saved is not None
                            and review_checkpoint
                            and len(gaps) == 1
                            and gaps[0].generated_write
                        ):
                            # A resumed ER checkpoint can acquire restored bindings.
                            # Pin the validated version so the receiving worker can
                            # verify its digest even after another interruption.
                            current_output = result.output.model_dump(mode="json")
                            if saved.get("output") != current_output:
                                await save_json(
                                    storage,
                                    review_checkpoint,
                                    {
                                        **saved,
                                        "output": current_output,
                                        "response_hash": result.response_hash,
                                    },
                                )
                            error.generated_write_reference = bind_generated_write(
                                evidence,
                                result.output,
                                review_checkpoint,
                                gaps[0].generated_write,
                            )
                        raise error
                    if questions:
                        raise ModelValidationError(
                            "Resolve the required deletion rules before final review. "
                            + " ".join(questions),
                            {
                                r.from_entity_id
                                for r in result.output.relationships
                                if r.on_delete in {None, "cascade"}
                            },
                        )
                if (
                    step is DataDesignStep.FLOW
                    and evidence.prior_reviewed
                    and evidence.generated_write is None
                    and inputs.previous_flow is not None
                    and not inputs.owner_target
                    and isinstance(prior, DataFlowDesign)
                    and not {
                        question_key(q) for q in prior.unresolved_questions
                    }.intersection(
                        question_key(text) for text, _ in evidence.catalog_answers
                    )
                    and _only_view_titles_changed(prior, result.output)
                    and rendered is not None
                ):
                    return provider.total(result), rendered
                try:
                    before_review = provider.calls
                    overlap_checks = False
                    repair_to_review, model_repair = model_repair, None
                    review_result = await inputs.review(
                        provider,
                        result.output,
                        attempt=attempt,
                        recovery=request.recovery,
                        repair=repair,
                        model_repair=repair_to_review,
                        retrying_flow=flow_budget.previous_count is not None,
                        resumed=resumed,
                        validation_error=validation_error,
                        progress=progress,
                        storage=storage,
                    )
                except ProviderUnavailableError as exc:
                    if (
                        flow_recovery
                        and rendered is not None
                        and validation_error is None
                    ):
                        flow_recovery.retain(provider, result, rendered, exc)
                    if validation_error is not None:
                        integrity_detail = getattr(
                            validation_error, "detail", validation_error.message
                        )
                    raise
                if validation_error is not None:
                    raise validation_error
                if rendered is None:
                    raise RuntimeError(
                        "Data Design review produced no renderable output"
                    )
                if (
                    isinstance(result.output, EntityRelationshipDesign)
                    and result.output.mapping_blockers
                ):
                    details = "\n".join(
                        f"{item.flow_step_id}: {item.reason}"
                        for item in result.output.mapping_blockers
                    )
                    raise MappingRevisionRequired(
                        "Update and approve Field Mapping before generating the ER "
                        f"diagram.\n{details}"
                    )
                # A reviewer may supply its own aggregate without a provider call.
                if provider.calls == before_review and not inputs.early_checks.tasks:
                    provider.record(review_result)
                if inputs.mapping_review_binding:
                    rendered = replace(
                        rendered, mapping_review_binding=inputs.mapping_review_binding
                    )
                return provider.total(result), rendered
            except ProviderUnavailableError as exc:
                if isinstance(exc, MappingValidationError) and exc.rules:
                    from core.v1.services.telemetry.observations import (
                        record_mapping_validation,
                    )

                    record_mapping_validation(exc.rules)
                if result is not None and exc.error_code == "provider_invalid_response":
                    exc.rejected_candidate_hash = hashlib.sha256(
                        result.output.model_dump_json().encode()
                    ).hexdigest()
                if (
                    exc.error_code != "provider_invalid_response"
                    or exc.retry_stopped
                    or isinstance(exc, InvalidReviewResponseError)
                    or (
                        flow_recovery.attempt_exhausted(
                            attempt,
                            attempt_limit,
                            exc,
                            split_flow=split_flow,
                            result=result,
                        )
                        if flow_recovery is not None
                        else attempt >= attempt_limit
                    )
                ):
                    raise
                # A failed scoped edit may return no merged result. Keep the
                # last inventory and defect for a named edit in that case.
                if result is not None and isinstance(
                    result.output, (DataSourceCatalog, MappingFeasibilityDesign)
                ):
                    inventory = result.output
                if step is DataDesignStep.SOURCES and not repairing_catalog:
                    catalog_repair = _catalog_patch(
                        exc,
                        result.output if result else None,
                        integrity_detail,
                        inputs.evidence_sources,
                    )
                    if catalog_repair is not None:
                        catalog_feedback = (
                            exc.repair_detail
                            if isinstance(exc, QualityReviewError)
                            else exc.detail
                        )
                        if integrity_detail:
                            catalog_feedback = (
                                f"Integrity: {integrity_detail}\n"
                                f"Quality: {catalog_feedback}"
                            )
                        saved = None
                        continue
                scoped_repair = None
                if (
                    split_flow
                    and result is not None
                    and isinstance(exc, QualityReviewError)
                ):
                    # A rejected global check must run again on the new graph.
                    # Start state and permission checks while selecting views.
                    # A local path failure may defer these checks entirely.
                    overlap_checks = not resumed and not isinstance(
                        exc, ScenarioReviewError
                    )
                    scoped_repair = flow_budget.plan(
                        result.output,
                        inputs.generation_sources,
                        exc,
                        inputs.original_sources,
                    )
                if flow_recovery is not None:
                    auto_recheck, attempt_limit = flow_recovery.resolve_auto_recheck(
                        attempt,
                        attempt_limit,
                        flow_budget,
                        scoped_repair,
                        exc,
                        split_flow=split_flow,
                        result=result,
                    )
                if step is DataDesignStep.MODEL and isinstance(
                    exc, ModelValidationError
                ):
                    logger.info(
                        "ER validation failed at attempt %d for entities %s, fields %s",
                        attempt + 1,
                        sorted(exc.entities),
                        sorted(set(re.findall(r"\bENT-\d{3}\.\w+\b", exc.detail))),
                    )
                    if attempt == 0 and isinstance(exc, LocalDecisionError):
                        decision_error = exc
                        continue
                if (
                    attempt >= _MAX_ATTEMPTS - 1
                    and not auto_recheck
                    and not (
                        revising_flow
                        and result is not None
                        and (
                            isinstance(exc, DataDesignValidationError)
                            or (scoped_repair and flow_budget.allow_last)
                        )
                    )
                ):
                    raise
                catalog_repair = None
                # Keep the reviewed draft durable until its replacement passes
                # structural validation. An interruption can resume its review.
                saved = None
                correction = _repair_feedback(
                    exc,
                    integrity_detail=integrity_detail,
                    split_flow=split_flow,
                )
                candidate = result.output if result is not None else revision_base
                if revision_base is not None:
                    # No merged candidate exists. Preserve the original defect
                    # and draft for a second, constrained edit.
                    if not retried_patch and attempt < _MAX_ATTEMPTS - 2:
                        retried_patch = True
                        request = replace(
                            request,
                            messages=(
                                *request.messages,
                                AIMessage(role="user", text=correction or exc.message),
                            ),
                        )
                        continue
                    if (
                        prior is not None
                        or step is not DataDesignStep.FLOW
                        or split_flow
                    ):
                        # Keep the last validated checkpoint on repeated invalid edits.
                        raise
                    correction = revision_feedback + correction
                    revision_base = None
                correction += _catalog_conflict_feedback(step, exc, prior_conflicts)
                stalled = _check_repeated_defects(
                    step,
                    result,
                    exc,
                    route_corrections,
                    rejected,
                    correction,
                    split_flow,
                )
                repair = (
                    None
                    if stalled
                    else _mapping_repair(
                        inputs.approved_catalog,
                        result,
                        exc,
                        requirement_ids,
                        attempt,
                        repair,
                        inputs.review_request.sources,
                    )
                )
                if inventory is not None and result is None:
                    correction = (
                        (catalog_feedback if repairing_catalog else revision_feedback)
                        + "\n"
                        + correction
                    )
                    candidate = inventory
                elif (
                    prior is not None and repair is None and (result is None or stalled)
                ):
                    raise
                if inventory is not None:
                    revision_feedback = correction
                if repair is None and _can_revise(candidate, prior, exc, stalled):
                    revision_base = candidate
                    revision_feedback = correction
                    retried_patch = False
                sources = inputs.generation_sources
                messages = (
                    evidence.generation_messages
                    if inventory is not None
                    else inputs.generation_messages
                )
                if repair:
                    # Retain recorded answers and the current finding, without
                    # the initial request for a full replacement or old drafts.
                    sources = repair.patch_sources(sources)
                    messages = evidence.generation_messages
                elif isinstance(revision_base, MappingFeasibilityDesign):
                    sources = compact_flow_sources(sources, index_citations=True)
                local_model_fix = False
                model_scope = None
                if step is DataDesignStep.MODEL and revision_base is not None:
                    model_repair = ModelRepair.from_failure(
                        revision_base, exc, requirement_ids
                    )
                    sources = patch_sources(inputs.generation_sources, exc)
                    if (
                        isinstance(exc, ModelValidationError)
                        and inputs.approved_mapping is not None
                        and attempt == 0
                    ):
                        scoped_model = structural_sources(
                            exc,
                            revision_base,
                            inputs.original_sources,
                            requirement_ids,
                            inputs.approved_mapping,
                        )
                        if scoped_model:
                            sources = scoped_model
                            model_scope = exc.entities
                            candidate = model_patch_view(revision_base, model_scope)
                    messages = evidence.generation_messages
                    local_model_fix = (
                        (
                            model_scope is not None
                            and len(model_scope) == 1
                            and not candidate.relationships
                            and len(candidate.entities[0].fields) <= 12
                        )
                        or (
                            model_repair is not None
                            or isinstance(exc, DataDesignValidationError)
                        )
                        and simple_design(
                            inputs.original_sources,
                            requirement_ids,
                            candidate=revision_base,
                        )
                    )
                    report_progress(
                        progress,
                        stage=stage,
                        step="repairing_model",
                        message="Correcting the affected ER fields and relationships",
                    )
                if split_flow and revision_base is not None:
                    path_ids = required_route_ids(revision_base, exc)
                    mixed_repair = isinstance(
                        exc, (QualityReviewError, GraphAndRouteError)
                    ) and not isinstance(exc, ScenarioReviewError)
                    if not path_ids and isinstance(exc, QualityReviewError):
                        view_request = _view_addition_request(
                            request, revision_base, exc
                        )
                    report_progress(
                        progress,
                        stage=stage,
                        step="repairing_flow",
                        message=(
                            "Automatically resolving review findings before approval"
                            if auto_recheck
                            else "Correcting workflow paths flagged during validation"
                        ),
                    )
                    # The first generation message requests a complete artifact.
                    # Carry only approved decisions and feedback into a patch.
                    messages = evidence.generation_messages
                    candidate, sources = (
                        scoped_repair
                        or flow_budget.validation_context(
                            revision_base, inputs.generation_sources, exc
                        )
                    )
                    sources = tuple(
                        compact_review_mapping(
                            compact_scenario_rows(s, keep_headings=True)
                        )
                        for s in flow_prompt_sources(sources)
                    )
                if model_scope:
                    instruction = render_prompt(
                        "data_design/generation_messages",
                        "repair_model_contract",
                        correction=correction,
                        entities=", ".join(sorted(model_scope)),
                    )
                elif revision_base is not None:
                    instruction = _revision_instruction(
                        revision_base, split_flow, correction
                    )
                else:
                    instruction = render_prompt(
                        "data_design/generation_messages",
                        "repair_mapping_items"
                        if repair is not None
                        else "replace_invalid_candidate",
                        correction=correction,
                    )
                local_mapping_fix = _local_mapping_fix(
                    repair, exc, inputs.simple_mapping
                )
                request = replace(
                    request,
                    revision_binding=inputs.request.revision_binding,
                    sources=sources,
                    recovery=request.recovery
                    or step in {DataDesignStep.SOURCES, DataDesignStep.MAPPING},
                    thinking_level=_repair_thinking_level(
                        step,
                        attempt,
                        exc,
                        local_mapping_fix=local_mapping_fix,
                        local_model_fix=local_model_fix,
                    ),
                    messages=(
                        *messages,
                        *(
                            [
                                AIMessage(
                                    role="assistant",
                                    text=_edit_context(
                                        candidate,
                                        flow_budget.read_only,
                                        route_plan=isinstance(exc, RoutePlanError),
                                    ),
                                )
                            ]
                            if candidate is not None and repair is None
                            else []
                        ),
                        AIMessage(role="user", text=instruction),
                    ),
                )
            finally:
                await inputs.early_checks.close()
        raise AssertionError("Unreachable Data Design generation attempt")

    @staticmethod
    def _render(
        spec: DataDesignSpec,
        output: BaseModel,
        evidence: DataDesignEvidence,
        requirement_ids: set[str],
        *,
        scenario_ids: set[str] | None = None,
        flow_sources: tuple[AISource, ...] | None = None,
        mapping_inventory: MappingInventory | None = None,
    ) -> RenderedDataDesign:
        """Select the integrity checks for the active Data Design step."""
        if spec.step is DataDesignStep.SOURCES:
            return DataDesignRenderer.sources(output, requirement_ids)
        if spec.step is DataDesignStep.FLOW:
            inventory = mapping_inventory or MappingInventory.from_sources(
                tuple(item.source for item in evidence.inputs)
            )
            if inventory is None:
                raise DataDesignValidationError("Missing approved catalog or mapping.")
            rendered = DataDesignRenderer.flow(
                output,
                requirement_ids,
                inventory.data_ids,
                scenario_ids=scenario_ids,
                sources=flow_sources,
                missing_roles=inventory.missing_roles(output),
            )
            inventory.check_required(output, evidence.generated_write)
            return rendered
        categories = {
            DataDesignStep.MAPPING: {"data_source_catalog"},
            DataDesignStep.MODEL: {"data_mapping_feasibility"},
        }[spec.step]
        blockers = (
            output.mapping_blockers
            if isinstance(output, EntityRelationshipDesign)
            else []
        )
        has_writes = isinstance(output, EntityRelationshipDesign) and any(
            f.generated_by for entity in output.entities for f in entity.fields
        )
        if has_writes:
            categories.update({"data_source_catalog", "data_flow_design"})
        if blockers:
            categories.add("data_flow_design")
        inputs = {
            item.source.category: json.loads(item.source.content)
            for item in evidence.inputs
            if isinstance(item.source.content, str)
            and item.source.category in categories
        }
        if spec.step is DataDesignStep.MAPPING:
            catalog_sources = inputs["data_source_catalog"]["sources"]
            source_fields = {
                item["source_id"]: {field["name"] for field in item["fields"]}
                for item in catalog_sources
            }
            ready_sources = {
                item["source_id"]
                for item in catalog_sources
                if (
                    item["existence"] == "verified"
                    and item["access"] == "available"
                    and item["sample_data"] in {"available", "not_applicable"}
                )
                or (
                    item.get("origin") == "application_created"
                    and item.get("creation_authority")
                )
            }
            unknown_fields = _unresolved_contract_fields(
                inputs["data_source_catalog"], output, evidence
            )
            return DataDesignRenderer.mapping(
                output,
                source_fields,
                requirement_ids,
                ready_sources,
                unknown_fields,
                {
                    (src["source_id"], f["name"]): f["data_type"]
                    for src in catalog_sources
                    for f in src["fields"]
                },
            )
        mapping = inputs["data_mapping_feasibility"]
        if has_writes:
            DataDesignRenderer.check_application_writes(
                output,
                inputs["data_source_catalog"],
                mapping,
                inputs["data_flow_design"],
            )
        if blockers:
            flow_steps = {
                item["step_id"] for item in inputs["data_flow_design"]["steps"]
            }
            for blocker in blockers:
                if blocker.flow_step_id not in flow_steps:
                    raise DataDesignValidationError(
                        "Each mapping blocker needs an approved flow step ID. "
                        f"Check {blocker.flow_step_id}."
                    )
        if not blockers:
            DataDesignRenderer.check_field_contract(output, mapping["target_entities"])
        return DataDesignRenderer.model(
            output,
            {item["entity_id"] for item in mapping["target_entities"]},
            {
                item["mapping_id"]: (item["target_entity_id"], item["target_field"])
                for item in mapping["mappings"]
            },
            {
                item["entity_id"]: {field["name"] for field in item["fields"]}
                for item in mapping["target_entities"]
            },
            state_roles={
                item["entity_id"]: item["state_role"]
                for item in mapping["target_entities"]
                if item.get("state_role")
            },
        )


__all__ = ["DataDesignGenerationService"]
