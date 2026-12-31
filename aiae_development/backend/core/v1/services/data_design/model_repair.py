"""Keep local ER corrections separate from changes to the shared data contract.

Restore exact approved field bindings and scope repair evidence to affected entities.
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from uuid import UUID

from pydantic import ValidationError

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.evidence_scope import (
    bind_evidence_selection,
    repair_sources,
)
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
)
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    packed_evidence,
    scope_flow_baseline,
)
from core.v1.services.data_design.mapping_repair import mapping_scope
from core.v1.services.data_design.prompt_scope import scope_context
from core.v1.services.data_design.rendering import (
    DataDesignValidationError,
    FieldContractError,
    ModelValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    DataModelRevision,
    DataSourceCatalog,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)

_TEMP_REFERENCE = re.compile(r"\[(?:ref|cite)-(?:\d+|N)\]")


def _model_citation_key(
    request: AIRequest, originals: tuple[AISource, ...]
) -> dict[str, str]:
    """A label is local to its document. Never choose between conflicting keys."""
    targets = defaultdict(set)
    for source in request.sources:
        text = source.content
        if not isinstance(text, str):
            continue
        if source.category in {"data_source_catalog", "data_mapping_feasibility"}:
            if '"citation_key"' not in text:
                continue
            try:
                data = json.loads(text)
            except ValueError, RecursionError:
                continue
            if not isinstance(data, dict) or not isinstance(
                data.get("citation_key"), dict
            ):
                continue
            for label, ref in data["citation_key"].items():
                if (
                    re.fullmatch(r"\[ref-\d+\]", label)
                    and isinstance(ref, str)
                    and ref.strip()
                    and not _TEMP_REFERENCE.search(ref)
                ):
                    targets[label].add(ref)
        elif source.category in {"context_package", "requirement_baseline"}:
            for label, ref in re.findall(
                r"^(\[cite-\d+\]) = (\[[^\[\]\n]+ \| [0-9a-f-]{36}\])$", text, re.M
            ):
                targets[label].add(ref)
    # A marker in a prior draft, decision or original upload was not created
    # by this prompt. Never reinterpret that text through a newer register.
    for text in [*(s.content for s in originals), *(m.text for m in request.messages)]:
        if isinstance(text, str):
            for label in _TEMP_REFERENCE.findall(text):
                targets.pop(label, None)
    return {
        key: next(iter(values)) for key, values in targets.items() if len(values) == 1
    }


def restore_model_references(
    draft: EntityRelationshipDesign,
    request: AIRequest | None,
    originals: tuple[AISource, ...],
) -> EntityRelationshipDesign:
    """Expand complete ER citations on a private copy before validation or storage."""

    def references(model: EntityRelationshipDesign) -> Iterator[tuple[str, list[str]]]:
        """Locate each citation list by its stable field or relationship name."""
        for entity in model.entities:
            for field in entity.fields:
                yield f"{entity.entity_id}.{field.name}", field.source_references
        for link in model.relationships:
            yield link.relationship_id, link.source_references

    if not any(
        _TEMP_REFERENCE.search(ref) for _, refs in references(draft) for ref in refs
    ):
        return draft
    labels = _model_citation_key(request, originals) if request else {}
    bound = draft.model_copy(deep=True)
    missing = []
    for location, refs in references(bound):
        refs[:] = [labels.get(ref.strip(), ref) for ref in refs]
        if any(_TEMP_REFERENCE.search(ref) for ref in refs):
            missing.append(location)
    if missing:
        raise DataDesignValidationError(
            "Replace ambiguous or unknown temporary citations with original "
            "source references for " + ", ".join(missing) + "."
        )
    return bound


def model_edit_context(draft: EntityRelationshipDesign) -> str:
    """Share repeated field names only on the editable prompt copy."""
    original = draft.model_dump_json()
    packed = packed_evidence(draft.model_dump(mode="json"))
    return packed if len(packed.encode()) < len(original.encode()) else original


def _stable_model_request(request: AIRequest) -> AIRequest:
    """Exclude the changing mapping and flow only from a working copy's identity."""
    stable = tuple(
        s
        for s in request.sources
        if s.category not in {"data_mapping_feasibility", "data_flow_design"}
    )
    selection = request.evidence_selection
    if selection is not None:
        # Only normalize a complete stage inventory. Keep custom authorities,
        # hidden inputs and decision subsets bound to their exact receipt.
        def bind(sources: tuple[AISource, ...]) -> AIRequest:
            """Repeat the initial generation binding before any prompt projection."""
            return bind_evidence_selection(
                replace(request, sources=sources, evidence_selection=None),
                sources,
                decisions=request.messages[1:],
                version=UUID(selection.version),
            )

        if bind(request.sources).evidence_selection == selection:
            projected = bind(stable)
            if projected.evidence_selection is not None:
                return projected
    return replace(request, sources=stable)


def blocked_model_reference(
    request: AIRequest,
    version: str,
    checkpoint: str,
    *,
    original_flow: str | None = None,
) -> str:
    """Allow a working copy across mapping corrections and flow citation updates."""
    documents = [s for s in request.sources if s.category == "data_flow_design"]
    if original_flow is None:
        original_flow = str(documents[0].artifact_id) if len(documents) == 1 else ""
    flows = [
        DataFlowDesign.model_validate_json(s.content).model_dump(
            mode="json", exclude={"steps": {"__all__": {"evidence"}}}
        )
        for s in documents
    ]
    digest = request_digest(
        _stable_model_request(request),
        None,
        version=version,
        flows=flows,
        original_flow=original_flow,
        key=checkpoint,
    )
    return f"{digest}:{original_flow}:{checkpoint}"


@dataclass(frozen=True, slots=True)
class BlockedModel:
    """Identify the working draft and the unchanged workflow it originally cited."""

    key: str
    original_flow: str

    def refresh_flow(
        self, draft: EntityRelationshipDesign, sources: tuple[AISource, ...]
    ) -> EntityRelationshipDesign:
        """Refresh only whole-flow references after verifying identical operations."""
        current = [
            str(s.artifact_id) for s in sources if s.category == "data_flow_design"
        ]
        if len(current) != 1 or current[0] == self.original_flow:
            return draft
        updated = draft.model_copy(deep=True)
        fields = [f for e in updated.entities for f in e.fields]
        for item in [*fields, *updated.relationships]:
            item.source_references = [
                current[0] if ref == self.original_flow else ref
                for ref in item.source_references
            ]
        return updated


def blocked_model_key(
    request: AIRequest, version: str, reference: str
) -> BlockedModel | None:
    """A different baseline, decision, route, version or prompt needs a new draft."""
    original, _, key = reference.partition(":")[2].partition(":")
    if not re.fullmatch(r"[0-9a-f-]{36}", original) or not re.fullmatch(
        r"data-design/review/[0-9a-f-]{36}/model/[0-9a-f]{64}\.json", key
    ):
        return None
    if (
        blocked_model_reference(request, version, key, original_flow=original)
        != reference
    ):
        return None
    return BlockedModel(key, original)


def restore_bindings(
    draft: EntityRelationshipDesign,
    mapping: MappingFeasibilityDesign,
    *,
    mapping_id: str | None = None,
) -> EntityRelationshipDesign:
    """Restore copied contract values only on exact approved entity/field pairs."""
    if draft.mapping_blockers:
        return draft
    approved = {
        (e.entity_id, f.name): (f, f"/target_entities/{i}/fields/{j}")
        for i, e in enumerate(mapping.target_entities)
        for j, f in enumerate(e.fields)
    }
    bindings = defaultdict(list)
    for row in mapping.mappings:
        bindings[row.target_entity_id, row.target_field].append(row.mapping_id)
    edits = {}
    for entity in draft.entities:
        for field in entity.fields:
            key = entity.entity_id, field.name
            if (
                key not in approved
                or field.generated_by
                or field.evidence_status != "approved"
            ):
                continue
            target, path = approved[key]
            if set(field.mapping_ids) - set(bindings[key]):
                continue  # Conflicting claims need independent correction.
            refs = field.source_references
            if (
                mapping_id
                and not refs
                and not bindings[key]
                and field.rationale == target.business_meaning
            ):
                refs = [f"{mapping_id}#{path}"]
            corrected = field.model_copy(
                update={
                    "source_references": refs,
                    "required": target.required,
                    "data_type": target.data_type,
                    "mapping_ids": bindings[key],
                }
            )
            if corrected != field:
                edits[key] = corrected
    if not edits:
        return draft
    entities = [
        e.model_copy(
            update={"fields": [edits.get((e.entity_id, f.name), f) for f in e.fields]}
        )
        for e in draft.entities
    ]
    return draft.model_copy(update={"entities": entities})


def structural_sources(
    issue: ModelValidationError,
    draft: EntityRelationshipDesign,
    originals: tuple[AISource, ...],
    required: set[str],
    mapping: MappingFeasibilityDesign,
) -> tuple[AISource, ...] | None:
    """Supply the approved contracts and flow operations for the rejected tables."""
    entities = issue.entities
    if (
        isinstance(issue, FieldContractError)
        or not entities
        or draft.mapping_blockers
        or any(record.entity_id in entities for record in draft.recovery_records)
        or not entities <= {e.entity_id for e in draft.entities}
    ):
        return None
    kinds = {"data_mapping_feasibility", "data_source_catalog", "data_flow_design"}
    inputs = [s for s in originals if s.category in kinds]
    by_kind = {s.category: s for s in inputs}
    if len(inputs) != len(kinds) or by_kind.keys() != kinds:
        return None
    try:
        catalog = DataSourceCatalog.model_validate_json(
            by_kind["data_source_catalog"].content
        )
        flow = DataFlowDesign.model_validate_json(by_kind["data_flow_design"].content)
    except ValidationError:
        return None
    targets = [e for e in mapping.target_entities if e.entity_id in entities]
    rows = [m for m in mapping.mappings if m.target_entity_id in entities]
    if (
        len(targets) != len(entities)
        or any(e.state_role for e in targets)
        or {m.target_entity_id for m in rows} != entities
        or any(not m.requirement_ids for m in rows)
    ):
        return None
    stores = {m.source_id for m in rows}
    sources = [s for s in catalog.sources if s.source_id in stores]
    refs = entities | stores | {m.mapping_id for m in rows}
    steps = [s for s in flow.steps if refs.intersection(s.input_ids + s.output_ids)]
    if (
        len(sources) != len(stores)
        or not steps
        or any(not s.requirement_ids for s in steps)
    ):
        return None
    owners = {key for item in (*rows, *steps) for key in item.requirement_ids}
    if not owners <= required:
        return None
    # Keep shared rules and dependent stories. Omit unrelated feasibility reports,
    # scenario navigation and raw uploads for this structural edit only.
    _, baseline = mapping_scope(
        tuple(s for s in originals if s.category == "requirement_baseline"),
        owners,
        required,
    )
    if len(baseline) != 1:
        return None
    scoped = {
        "data_source_catalog": {"sources": sources},
        "data_mapping_feasibility": {"target_entities": targets, "mappings": rows},
        "data_flow_design": {"steps": steps},
    }
    projected = list(baseline)
    for source in inputs:
        data = {
            key: [item.model_dump(mode="json") for item in items]
            for key, items in scoped[source.category].items()
        }
        content = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        projected.append(replace(source, content=content, cacheable=False))
    return compact_flow_sources(tuple(projected), include_flow=True)


def model_revision_context(
    draft: EntityRelationshipDesign,
    sources: tuple[AISource, ...],
    messages: tuple[AIMessage, ...],
    required: set[str],
    target: str | None = None,
) -> tuple[str, tuple[AISource, ...]] | None:
    """Project explicit entity edits onto the full saved model at merge time."""
    known = {e.entity_id for e in draft.entities}
    feedback = [m.text for m in messages if not m.decision_records]
    questions = {q.strip() for q in draft.unresolved_questions}
    for message in messages:
        feedback.extend(
            f"{q} {a}" for _, q, a in message.decision_records if q.strip() in questions
        )
    requested = (
        {target} if target else set(re.findall(r"\bENT-\d{3}\b", " ".join(feedback)))
    )
    if (
        not requested
        or not requested < known
        or not target
        and any(not re.search(r"\bENT-\d{3}\b", text) for text in feedback)
    ):
        return None
    inputs = {s.category: s for s in sources}
    try:
        mapping = MappingFeasibilityDesign.model_validate_json(
            inputs["data_mapping_feasibility"].content
        ).model_dump(mode="json")
        flow = DataFlowDesign.model_validate_json(
            inputs["data_flow_design"].content
        ).model_dump(mode="json")
        catalog = DataSourceCatalog.model_validate_json(
            inputs["data_source_catalog"].content
        ).model_dump(mode="json")
    except KeyError, ValidationError:
        return None
    rows = [m for m in mapping["mappings"] if m["target_entity_id"] in requested]
    if not rows or {m["target_entity_id"] for m in rows} != requested:
        return None
    stores = {m["source_id"] for m in rows}
    references = requested | stores | {m["mapping_id"] for m in rows}
    steps = [
        step
        for step in flow["steps"]
        if references.intersection(step["input_ids"] + step["output_ids"])
    ]
    owners = {key for row in [*steps, *rows] for key in row["requirement_ids"]}
    if not owners or not owners <= required:
        return None
    _, approved = mapping_scope(sources, owners, required, propagate=False)
    approved = tuple(
        replace(s, content=scope_flow_baseline(s.content, owners), cacheable=False)
        if s.category == "requirement_baseline" and isinstance(s.content, str)
        else s
        for s in approved
    )
    sliced = {
        "data_source_catalog": {
            "sources": [s for s in catalog["sources"] if s["source_id"] in stores]
        },
        "data_mapping_feasibility": {
            "target_entities": [
                e for e in mapping["target_entities"] if e["entity_id"] in requested
            ],
            "mappings": rows,
        },
        "data_flow_design": {"steps": steps},
    }
    projected = tuple(
        sorted(
            (
                replace(
                    source,
                    content=json.dumps(
                        sliced[source.category],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                    cacheable=False,
                )
                if source.category in sliced
                else source
                for source in approved
                if source.category
                in {*sliced, "requirement_baseline", "context_package"}
            ),
            key=lambda s: not s.cacheable,
        )
    )
    if not draft.unresolved_questions and not draft.mapping_blockers:
        contexts = {
            str(s.artifact_id) for s in projected if s.category == "context_package"
        }
        projected = scope_context(
            projected,
            owners=owners,
            references={
                ref["locator"]
                for step in steps
                for ref in step["evidence"]
                if ref["artifact_id"] in contexts
            },
        )
    return model_edit_context(model_patch_view(draft, requested)), compact_flow_sources(
        projected, include_flow=True
    )


def model_patch_view(
    draft: EntityRelationshipDesign, entities: set[str]
) -> EntityRelationshipDesign:
    """Keep the named tables, their incident links and shared controls in view."""
    return draft.model_copy(
        update={
            "entities": [e for e in draft.entities if e.entity_id in entities],
            "relationships": [
                r
                for r in draft.relationships
                if r.from_entity_id in entities or r.to_entity_id in entities
            ],
        }
    )


def require_local_edit(
    revision: DataModelRevision, draft: EntityRelationshipDesign, entities: set[str]
) -> None:
    """Reject edits outside the contracts supplied for a structural patch."""
    links = {
        r.relationship_id
        for r in draft.relationships
        if {r.from_entity_id, r.to_entity_id} <= entities
    }
    if (
        revision.entities
        or revision.remove_ids
        or any(
            e.entity_id not in entities
            for e in (*revision.field_edits, *revision.rule_edits)
        )
        or any(
            r.relationship_id not in links
            or not {r.from_entity_id, r.to_entity_id} <= entities
            for r in revision.relationships
        )
        or any(
            getattr(revision, key) is not None
            and getattr(revision, key) != getattr(draft, key)
            for key in (
                "data_controls",
                "design_rationale",
                "mapping_blockers",
                "recovery_records",
                "unresolved_questions",
            )
        )
    ):
        raise DataDesignValidationError(
            "Only fields, uniqueness rules and existing links in scope may change."
        )


def patch_sources(
    sources: tuple[AISource, ...], issue: Exception
) -> tuple[AISource, ...]:
    """Only omit original uploads when every reviewer finding permits it."""
    if not isinstance(issue, QualityReviewError):
        return sources
    findings = issue.review.findings
    if (
        not findings
        or any(f.repair_source_ids is None for f in findings)
        or any(c.status != "consistent" for c in issue.review.decision_checks)
    ):
        return sources
    return repair_sources(
        sources, {ref for f in findings for ref in f.repair_source_ids or ()}
    )


@dataclass(frozen=True)
class ModelRepair:
    """Reuse passed requirements only for local, non-key field edits."""

    draft: EntityRelationshipDesign
    affected: set[str]

    @classmethod
    def from_failure(
        cls, draft: EntityRelationshipDesign, issue: Exception, required: set[str]
    ) -> ModelRepair | None:
        """Identify affected requirements when prior passes can be retained."""
        if not isinstance(issue, QualityReviewError):
            return None
        review = issue.review
        if (
            draft.mapping_blockers
            or any(c.status != "consistent" for c in review.decision_checks)
            or any(
                f.item_key not in required or f.severity == "blocker"
                for f in review.findings
            )
        ):
            return None
        affected = {f.item_key for f in review.findings}
        passed = set()
        for row in review.coverage:
            match = COVERAGE_ID.match(row.evidence)
            if not match or match[1] not in required:
                return None
            if row.status == "covered":
                passed.add(match[1])
            else:
                affected.add(match[1])
        affected.update(required - passed)
        return cls(draft, affected) if affected and affected < required else None

    def changed_entities(self, current: EntityRelationshipDesign) -> set[str]:
        """Keys, relationships and shared controls need a full pass."""
        if self.draft.model_copy(update={"entities": current.entities}) != current:
            return set()
        endpoints = {(r.from_entity_id, r.from_field) for r in current.relationships}
        endpoints.update((r.to_entity_id, r.to_field) for r in current.relationships)
        prior = {e.entity_id: e for e in self.draft.entities}
        if prior.keys() != {e.entity_id for e in current.entities}:
            return set()
        changed = set()
        for entity in current.entities:
            old = prior[entity.entity_id]
            if old.model_copy(update={"fields": entity.fields}) != entity:
                return set()
            fields = {f.name: f for f in old.fields}
            if fields.keys() - {f.name for f in entity.fields}:
                return set()
            for field in entity.fields:
                before = fields.get(field.name)
                if before == field:
                    continue
                if before and before.mapping_ids != field.mapping_ids:
                    return set()
                if (entity.entity_id, field.name) in endpoints or any(
                    f and (f.primary_key or f.unique) for f in (before, field)
                ):
                    return set()
                changed.add(entity.entity_id)
        # Shared identities and recovery invariants need the full review.
        protected = {r.entity_id for r in current.recovery_records}
        protected.update(e.entity_id for e in current.entities if e.unique_rules)
        return set() if changed & protected else changed

    def review(
        self,
        request: AIRequest,
        options: dict,
        current: EntityRelationshipDesign,
        originals: tuple[AISource, ...],
    ) -> tuple[AIRequest, dict]:
        """Trace the edited tables through both field bindings and approved flows."""
        changed = self.changed_entities(current)
        if not changed:
            return request, options
        inputs = {s.category: s.content for s in originals}
        try:
            mapping = MappingFeasibilityDesign.model_validate_json(
                inputs["data_mapping_feasibility"]
            )
            flow = DataFlowDesign.model_validate_json(inputs["data_flow_design"])
        except KeyError, ValidationError:
            return request, options
        owners = self.affected.copy()
        unbound = changed.copy()
        references = changed.copy()
        for row in mapping.mappings:
            if row.target_entity_id in changed:
                if not row.requirement_ids:
                    return request, options
                unbound.discard(row.target_entity_id)
                references.update((row.mapping_id, row.source_id))
                owners.update(row.requirement_ids)
        if unbound:
            return request, options
        writes = {
            step_id
            for entity in current.entities
            if entity.entity_id in changed
            for field in entity.fields
            if field.generated_by
            for step_id in field.generated_by.step_ids
        }
        if not writes <= {s.step_id for s in flow.steps}:
            return request, options
        for step in flow.steps:
            if step.step_id in writes or references.intersection(
                step.input_ids + step.output_ids
            ):
                if not step.requirement_ids:
                    return request, options
                owners.update(step.requirement_ids)
        required = options["required_coverage_ids"]
        owners, sources = mapping_scope(request.sources, owners, required)
        if not owners < required:
            return request, options
        rows, links = _review_rows(current, mapping, flow, changed, owners)
        if (
            len(owners) <= 3
            and not current.recovery_records
            and not current.unresolved_questions
            and not current.mapping_blockers
            and sum(len(current.entities[i].fields) for i in rows) <= 32
            and all(
                field.evidence_status in {"approved", "observed"}
                for i in rows
                for field in current.entities[i].fields
            )
        ):
            options = {**options, "thinking_level": request.thinking_level}
        return replace(request, sources=sources), {
            **options,
            "required_coverage_ids": owners,
            "review_rows": {"entities": rows, "relationships": links},
            "focus": options["focus"]
            + "\n"
            + render_prompt(
                "data_design/generation_messages",
                "model_patch_review",
                entities=", ".join(sorted(changed)),
            ),
        }


def _review_rows(
    current: EntityRelationshipDesign,
    mapping: MappingFeasibilityDesign,
    flow: DataFlowDesign,
    changed: set[str],
    owners: set[str],
) -> tuple[set[int], set[int]]:
    """Retain original array indices and direct dependencies for reviewer citations."""
    visible = changed | {r.entity_id for r in current.recovery_records}
    for step in flow.steps:
        if owners.intersection(step.requirement_ids):
            visible.update(step.input_ids + step.output_ids)
    for row in mapping.mappings:
        if (
            owners.intersection(row.requirement_ids)
            or row.mapping_id in visible
            or row.source_id in visible
        ):
            visible.add(row.target_entity_id)
    # Include both sides of every link that touches a reviewed entity.
    neighbors = set(visible)
    links = set()
    for index, link in enumerate(current.relationships):
        ends = {link.from_entity_id, link.to_entity_id}
        if ends & visible:
            neighbors.update(ends)
            links.add(index)
    rows = {i for i, e in enumerate(current.entities) if e.entity_id in neighbors}
    return rows, links
