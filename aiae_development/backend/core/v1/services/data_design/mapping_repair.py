"""Scope repairs to the reviewed mapping rows.

Preserve approved bindings and fall back to full checks when the scope is unclear.
"""

import re
from dataclasses import dataclass, replace

from pydantic import Field

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.decision_evidence import question_key
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.quality_review import COVERAGE_ID
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.prompt_scope import scope_context
from core.v1.services.data_design.rendering import (
    DataDesignValidationError,
    MappingValidationError,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    FeatureFeasibility,
    FieldMapping,
    MappingFeasibilityDesign,
    TargetEntity,
    TargetField,
    UnmappedSourceField,
)
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    pack_review_scenarios,
    scenario_heading_ids,
    scope_scenarios,
)

FieldKey = tuple[str, str]


def _binding_inputs(
    draft: MappingFeasibilityDesign, finding: ReviewFinding
) -> set[FieldKey]:
    """Resolve absent bindings only from exact, known source field references."""
    known = {
        (r.source_id, r.source_field) for r in (*draft.mappings, *draft.unmapped_fields)
    }
    correction = finding.correction
    if not re.search(r"\bSRC-\d+\b", correction):
        # Synthesized coverage findings carry the actual locations in the issue.
        # A qualified input must stay scoped even when the reviewer also
        # supplied a separate, detailed finding for the same missing binding.
        correction = finding.issue
        if not re.search(r"\bSRC-\d+\.\w", correction):
            sources = set(re.findall(r"\bSRC-\d+\b", correction))
            if sources and sources <= {source for source, _ in known}:
                return {key for key in known if key[0] in sources}
            return set()
    refs = re.findall(r"\b(SRC-\d{3})\.([\w.-]+)", correction)
    keys = {(source, name.rstrip(".")) for source, name in refs}
    if len(refs) != len(re.findall(r"\bSRC-\d+\b", correction)) or not keys <= known:
        return set()
    return keys


def _named_edits(entity: TargetEntity, correction: str) -> set[tuple[str, str | None]]:
    """Include siblings named alongside the indexed field of the same entity."""
    names = set(re.findall(rf"\b{re.escape(entity.entity_id)}\.([\w]+)", correction))
    edits: set[tuple[str, str | None]] = {
        (entity.entity_id, f.name) for f in entity.fields if f.name in names
    }
    if re.search(
        r"\badd (?:a |an )?[^.;\n]{1,100}\b(?:field|state)\b", correction, re.I
    ):
        edits.add((entity.entity_id, None))
    return edits


def _cited_siblings(correction: str, index: int, field: int) -> set[int]:
    """Group a list of field pointers only when it includes the primary edit."""
    pattern = rf"/target_entities/{index}/fields/([0-9]{{1,6}})(?=[\s,;).]|$)"
    for clause in re.split(r"[.;\n]", correction.replace(r"\/", "/")):
        positions = {int(pos) for pos in re.findall(pattern, clause)}
        if field in positions:
            return positions
    return {field}


def mapping_scope(
    sources: tuple[AISource, ...],
    owners: set[str],
    required: set[str],
    *,
    propagate: bool = True,
) -> tuple[set[str], tuple[AISource, ...]]:
    """Keep complete stories and shared rules. Recheck dependent stories too."""
    if not owners or not owners < required:
        return required, sources
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if len(baselines) != 1 or not isinstance(baselines[0].content, str):
        return required, sources
    baseline = baselines[0]
    sections = re.split(r"(?m)(?=^## )", baseline.content)
    keys = [
        match[1] if (match := re.match(r"## (REQ-\d+)\b", part)) else None
        for part in sections
    ]
    if sorted(k for k in keys if k) != sorted(required):
        return required, sources
    # A change propagates to consumers. Their prerequisites remain evidence,
    # but need another verdict only if their own fields also changed.
    consumers = {key: set() for key in required}
    prerequisites = {key: set() for key in required}
    for key, part in zip(keys, sections, strict=True):
        if key:
            for other in set(re.findall(r"\bREQ-\d+\b", part)) - {key}:
                if other not in required:
                    return required, sources
                consumers[other].add(key)
                prerequisites[key].add(other)

    def reachable(start: set[str], links: dict[str, set[str]]) -> set[str]:
        """Collect all nodes reachable from the starting set."""
        found = set(start)
        pending = list(start)
        while pending:
            linked = links[pending.pop()] - found
            pending.extend(linked)
            found.update(linked)
        return found

    affected = reachable(owners, consumers) if propagate else owners
    keep = reachable(affected, prerequisites)
    if keep == required:
        return affected, sources
    content = "".join(
        part for key, part in zip(keys, sections, strict=True) if not key or key in keep
    )
    return affected, tuple(
        replace(s, content=content, cacheable=False) if s is baseline else s
        for s in sources
    )


def mapping_review_rows(
    output: MappingFeasibilityDesign, owners: set[str]
) -> dict[str, set[int]]:
    """Include every binding cited by a reviewed requirement or feasibility verdict."""
    needed = {
        key
        for f in output.feature_feasibility
        if f.requirement_id in owners
        for key in f.mapping_ids
    }
    return {
        "mappings": {
            i
            for i, row in enumerate(output.mappings)
            if owners.intersection(row.requirement_ids)
            or row.mapping_id in needed
            or not row.requirement_ids
        },
        "feature_feasibility": {
            i
            for i, row in enumerate(output.feature_feasibility)
            if row.requirement_id in owners
        },
    }


def mapping_group_sources(
    sources: tuple[AISource, ...],
    owners: set[str],
    required: set[str],
    catalog: DataSourceCatalog,
    *,
    original: AISource | None = None,
) -> tuple[AISource, ...]:
    """Keep prerequisite stories and source-specific authority in a local request."""
    affected, scoped = mapping_scope(sources, owners, required, propagate=False)
    if affected == required or catalog.unresolved_questions:
        return scoped
    baseline = next(s for s in scoped if s.category == "requirement_baseline")
    # A prerequisite can carry a shared constraint even when no binding in
    # the batch cites it directly. Use the actual retained story headings.
    retained = set(re.findall(r"(?m)^## (REQ-\d+)\b", baseline.content))
    if original is not None and owners < retained:
        _, (raw,) = mapping_scope((original,), owners, required, propagate=False)
        local = _binding_baseline(baseline, raw, owners)
        scoped = tuple(local if s is baseline else s for s in scoped)
    references = {
        source.creation_authority
        for source in catalog.sources
        if source.creation_authority
    }
    return scope_context(scoped, owners=retained, references=references)


def _binding_baseline(baseline: AISource, raw: AISource, owners: set[str]) -> AISource:
    """Keep all outcomes and rules. Abbreviate only unrelated prerequisite setup."""
    if (
        raw.artifact_id != baseline.artifact_id
        or not isinstance(raw.content, str)
        or "decision_required" in raw.content
        or compact_scenario_rows(raw, keep_headings=True).content
        != compact_scenario_rows(baseline, keep_headings=True).content
    ):
        return baseline
    assigned = {
        key for owner in owners for key in scenario_heading_ids(raw.content, owner)
    }
    if not assigned:
        return baseline
    (reduced,) = scope_scenarios((raw,), owners, assigned=assigned)
    packed = pack_review_scenarios(reduced)
    if len(packed.content) >= len(baseline.content):
        return baseline
    return replace(
        baseline, content=packed.content, cacheable=False, evidence_index=None
    )


def _resolve_row(
    draft: MappingFeasibilityDesign, path: str
) -> tuple[str, FieldMapping | UnmappedSourceField | FeatureFeasibility | str] | None:
    """Resolve only real rows, attributes and nested list indices in this draft."""
    match = re.fullmatch(
        r"(mappings|unmapped_fields|feature_feasibility|unresolved_questions)"
        r"(?:\[([0-9]{1,6})\]|/([0-9]{1,6}))"
        r"(?:[./]([a-z_]+)(?:\[([0-9]{1,6})\]|/([0-9]{1,6}))?)?"
        r"(?: \((MAP-[0-9]{3})\))?",
        path,
    )
    if not match:
        return None
    section, indexed, pointed, attribute, subscript, pointer, mapping_id = (
        match.groups()
    )
    rows = getattr(draft, section)
    index = int(indexed or pointed)
    if index >= len(rows):
        return None
    row = rows[index]
    if mapping_id and mapping_id != getattr(row, "mapping_id", None):
        return None
    if attribute and attribute not in getattr(type(row), "model_fields", {}):
        return None
    if nested := subscript or pointer:
        values = getattr(row, attribute)
        if not isinstance(values, list) or int(nested) >= len(values):
            return None
    return section, row


def _shared_assessment_edit(
    draft: MappingFeasibilityDesign, review: ArtifactQualityReview
) -> ReviewFinding | None:
    """Route a duplicated shared conflict to its explicit assessment edit.

    A failed coverage check can synthesize an extra finding at "ref".
    Never infer an owner from that handle. Both findings remain in repair
    feedback and the shared contract must pass again after the edit.
    """
    failed = [r for r in review.coverage if r.status != "covered"]
    if (
        len(review.findings) != 2
        or len(failed) != 1
        or any(c.status != "consistent" for c in review.decision_checks)
    ):
        return None
    row = failed[0]
    edit, summary = sorted(review.findings, key=lambda f: f.item_key is None)
    if (
        row.status != "conflict"
        or row.candidate_location != "ref"
        or summary.item_key is not None
        or summary.location != row.candidate_location
        or summary.evidence != row.evidence
        or summary.issue != row.explanation
        or summary.correction != row.coverage_correction
    ):
        return None
    target = _resolve_row(draft, edit.location.removeprefix("/"))
    if (
        not target
        or not isinstance(target[1], FeatureFeasibility)
        or target[1].requirement_id != edit.item_key
    ):
        return None
    pattern = r"\b(?:REQ-\d{3,}|ENT-\d{3,}\.\w+)\b"
    anchors = set(re.findall(pattern, edit.issue))
    required = {r.requirement_id for r in draft.feature_feasibility}
    fields = {
        f"{e.entity_id}.{f.name}" for e in draft.target_entities for f in e.fields
    }
    if (
        edit.item_key not in anchors
        or not anchors.intersection(fields)
        or not anchors <= required | fields
        or anchors != set(re.findall(pattern, summary.issue))
        or not set(re.findall(pattern, row.evidence)) <= anchors
        or re.search(r"\bMAP-\d+\b", edit.correction)
    ):
        return None
    return edit


class TargetFieldEdit(StructuredOutput):
    """Add a field or replace its definition without changing its name."""

    entity_id: str
    field: TargetField


class MappingSourceField(StructuredOutput):
    """Identify an existing catalog field that needs its binding reconsidered."""

    source_id: str
    source_field: str


class TargetFieldsPatch(StructuredOutput):
    """Return the target definitions and any additional dependent source fields."""

    edits: list[TargetFieldEdit] = Field(min_length=1)
    source_fields: list[MappingSourceField]


def _verified_addition(
    draft: MappingFeasibilityDesign, review: ArtifactQualityReview
) -> FieldKey | None:
    """Bind a generated field to one missing verdict and exact prior owner proofs."""
    if (
        len(review.findings) != 1
        or draft.unmapped_fields
        or any(check.status != "consistent" for check in review.decision_checks)
        or any(
            not _resolve_row(draft, check.candidate_location.removeprefix("/"))
            for check in review.decision_checks
        )
    ):
        return None
    finding = review.findings[0]
    path = re.fullmatch(r"/target_entities/(\d{1,6})/fields", finding.location)
    name = re.match(
        r"Add an? application[- ]created ([a-z][a-z0-9_]*)\b", finding.correction, re.I
    )
    if (
        not path
        or not name
        or finding.confidence != "high"
        or finding.severity == "blocker"
        or int(path[1]) >= len(draft.target_entities)
        or len(review.coverage) != len(draft.feature_feasibility)
    ):
        return None
    entity = draft.target_entities[int(path[1])]
    if (
        set(re.findall(r"\bENT-\d+\b", finding.correction)) != {entity.entity_id}
        or any(name[1] == f.name for e in draft.target_entities for f in e.fields)
        or not any(m.target_entity_id == entity.entity_id for m in draft.mappings)
        or any(not row.requirement_ids for row in draft.mappings)
    ):
        return None
    proofs = {}
    for check in review.coverage:
        owner = COVERAGE_ID.match(check.evidence)
        if not owner or owner[1] in proofs:
            return None
        proofs[owner[1]] = check
    for index, row in enumerate(draft.feature_feasibility):
        check = proofs.get(row.requirement_id)
        if not check:
            return None
        if row.requirement_id == finding.item_key:
            if (
                check.status != "missing"
                or check.candidate_location != finding.location
            ):
                return None
        elif (
            check.status != "covered"
            or check.candidate_location
            != f"/feature_feasibility/{index}/feasible_scope"
            or check.candidate_quote != row.feasible_scope
        ):
            return None
    if set(proofs) != {row.requirement_id for row in draft.feature_feasibility}:
        return None
    return entity.entity_id, name[1]


@dataclass(frozen=True)
class MappingRepair:
    """Revisit all bindings of a cited input, including one-to-many mappings."""

    draft: MappingFeasibilityDesign
    fields: frozenset[FieldKey]
    target_fields: frozenset[tuple[str, str | None]] = frozenset()
    feasibility_ids: frozenset[str] = frozenset()
    whole_assessment: bool = False
    verified_ids: frozenset[str] = frozenset()
    resolved_questions: frozenset[str] = frozenset()
    supplemental_ids: frozenset[str] | None = None
    recheck_shared: bool = False
    application_field: FieldKey | None = None
    decision_locations: tuple[str, ...] = ()

    @property
    def simple_target_addition(self) -> bool:
        """Allow low reasoning only for a single named, verified field addition."""
        return bool(
            self.application_field
            and not self.fields
            and not self.whole_assessment
            and not self.recheck_shared
            and self.target_fields == {(self.application_field[0], None)}
        )

    def patch_sources(self, sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
        """Trim supplemental originals only on explicit, valid reviewer selections."""
        return repair_sources(sources, self.supplemental_ids)

    def can_slice_assessment(
        self, catalog: DataSourceCatalog, owners: set[str], required: set[str]
    ) -> bool:
        """Limit a feasibility retry to complete, authorized binding evidence."""
        return (
            bool(self.feasibility_ids)
            and owners < required
            and not (self.fields or self.target_fields or self.whole_assessment)
            and not (self.recheck_shared or self.verified_ids)
            and not (self.draft.unmapped_fields or self.draft.unresolved_questions)
            and not (catalog.unresolved_questions or catalog.non_data_requirements)
            and all(
                source.origin == "application_created"
                and source.creation_authority
                and not source.gaps
                and all(field.availability != "unknown" for field in source.fields)
                for source in catalog.sources
            )
            and all(
                row.status == "confirmed" and row.requirement_ids
                for row in self.draft.mappings
            )
            and owners
            <= {key for row in self.draft.mappings for key in row.requirement_ids}
        )

    def target_sources(
        self,
        sources: tuple[AISource, ...],
        required: set[str],
        messages: tuple[AIMessage, ...],
    ) -> tuple[AISource, ...]:
        """Select stories for a target definition edit only, never for review."""
        if (
            self.whole_assessment
            or self.recheck_shared
            or not self.verified_ids
            or not self.feasibility_ids
            or self.draft.unmapped_fields
        ):
            return sources
        targets = {key for key, _ in self.target_fields}
        owners = (required - self.verified_ids) | self.feasibility_ids
        # A missing field may have consumers named only in the review feedback.
        for message in messages:
            owners.update(re.findall(r"\bREQ-\d+\b", message.text))
        bindings = set()
        for row in self.draft.mappings:
            if (
                row.target_entity_id in targets
                or (row.source_id, row.source_field) in self.fields
            ):
                if not row.requirement_ids:
                    return sources
                bindings.add(row.mapping_id)
                owners.update(row.requirement_ids)
        owners.update(
            row.requirement_id
            for row in self.draft.feature_feasibility
            if bindings.intersection(row.mapping_ids)
        )
        # Keep every prerequisite, the full catalog and explicit decisions.
        # The assessment independently follows changes to downstream consumers.
        return mapping_scope(sources, owners, required, propagate=False)[1]

    @classmethod
    def from_validation(
        cls,
        draft: MappingFeasibilityDesign,
        issue: MappingValidationError,
        catalog: DataSourceCatalog,
        required: set[str],
    ) -> MappingRepair | None:
        """Keep valid rows, but never reuse a verdict before independent review."""
        known = {(s.source_id, f.name) for s in catalog.sources for f in s.fields}
        if not (issue.fields or issue.requirements) or not issue.fields <= known:
            return None
        previous = [row.requirement_id for row in draft.feature_feasibility]
        # A field error may precede the first assessment integrity check.
        incomplete = set(previous) != required or len(previous) != len(required)
        return cls(
            draft,
            issue.fields,
            feasibility_ids=issue.requirements,
            whole_assessment=(incomplete and bool(issue.fields))
            or bool(set(previous) - required),
        )

    @classmethod
    def from_review(
        cls, draft: MappingFeasibilityDesign, review: ArtifactQualityReview
    ) -> MappingRepair | None:
        """Only retain explicit prior passes, never inferred or disputed verdicts."""
        # The validator synthesizes findings for failed coverage. Recover their
        # owner only from an exact match on both evidence and candidate location.
        failed = {
            (row.candidate_location, row.evidence): owner[1]
            for row in review.coverage
            if row.status != "covered" and (owner := COVERAGE_ID.match(row.evidence))
        }
        findings = [
            finding.model_copy(update={"item_key": owner})
            if finding.item_key is None
            and (owner := failed.get((finding.location, finding.evidence)))
            else finding
            for finding in review.findings
        ]
        repair = cls.from_findings(draft, findings)
        shared_edit = None if repair else _shared_assessment_edit(draft, review)
        if shared_edit:
            repair = cls.from_findings(draft, [shared_edit])
        if not repair or repair.whole_assessment:
            return repair
        if any(c.status != "consistent" for c in review.decision_checks):
            return replace(repair, whole_assessment=True)
        known = {row.requirement_id for row in draft.feature_feasibility}
        affected = set(repair.feasibility_ids)
        verified = set()
        for row in review.coverage:
            if shared_edit and row.status != "covered":
                continue  # Paired with the explicit assessment correction above.
            owner = COVERAGE_ID.match(row.evidence)
            if owner and owner[1] in known:
                if row.status == "covered":
                    verified.add(owner[1])
                else:
                    affected.add(owner[1])
            elif row.status != "covered":
                return replace(repair, whole_assessment=True)
        return replace(
            repair,
            feasibility_ids=frozenset(affected),
            verified_ids=frozenset(verified),
            recheck_shared=shared_edit is not None,
            application_field=_verified_addition(draft, review),
            decision_locations=tuple(
                c.candidate_location for c in review.decision_checks
            ),
            supplemental_ids=(
                frozenset(
                    ref for f in review.findings for ref in f.repair_source_ids or ()
                )
                if all(f.repair_source_ids is not None for f in review.findings)
                else None
            ),
        )

    def reusable_assessments(
        self,
        owners: set[str],
        mappings: list[FieldMapping],
        excluded: list[UnmappedSourceField],
    ) -> dict[str, FeatureFeasibility]:
        """Allow explicit reconfirmation only for previously verified stable inputs."""
        if self.whole_assessment or excluded != self.draft.unmapped_fields:
            return {}
        eligible = (self.verified_ids & owners) - self.feasibility_ids
        old = {row.mapping_id: row for row in self.draft.mappings}
        new = {row.mapping_id: row for row in mappings}
        for key in old.keys() | new.keys():
            if old.get(key) != new.get(key):
                for index in (old, new):
                    if key in index:
                        eligible = eligible.difference(index[key].requirement_ids)
        return {
            row.requirement_id: row
            for row in self.draft.feature_feasibility
            if row.requirement_id in eligible
        }

    def affected_requirements(
        self,
        entities: list[TargetEntity],
        mappings: list[FieldMapping],
        excluded: list[UnmappedSourceField],
        *,
        sources: tuple[AISource, ...] = (),
    ) -> set[str]:
        """Follow changed input and destination bindings on both sides of the patch."""
        all_ids = {f.requirement_id for f in self.draft.feature_feasibility}
        if self.whole_assessment or excluded != self.draft.unmapped_fields:
            return all_ids
        old = {r.mapping_id: r for r in self.draft.mappings}
        new = {r.mapping_id: r for r in mappings}
        changed = {k for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
        prior = {
            (e.entity_id, f.name): f
            for e in self.draft.target_entities
            for f in e.fields
        }
        targets = {
            (e.entity_id, f.name)
            for e in entities
            for f in e.fields
            if prior.get((e.entity_id, f.name)) != f
        }
        unbound = targets - {(r.target_entity_id, r.target_field) for r in mappings}
        if unbound:
            if not self.simple_target_addition or unbound != {self.application_field}:
                return all_ids
            return self._addition_owners(entities, mappings, sources, all_ids)
        rows = [*old.values(), *new.values()]
        inputs = {
            (r.source_id, r.source_field) for r in rows if r.mapping_id in changed
        }
        targets.update(
            (r.target_entity_id, r.target_field)
            for r in rows
            if r.mapping_id in changed
        )
        affected = set(self.feasibility_ids)
        for row in rows:
            if (row.source_id, row.source_field) in inputs or (
                row.target_entity_id,
                row.target_field,
            ) in targets:
                if not row.requirement_ids:
                    return all_ids
                affected.update(row.requirement_ids)
        affected.update(
            f.requirement_id
            for f in self.draft.feature_feasibility
            if changed.intersection(f.mapping_ids)
        )
        return affected or all_ids

    def _addition_owners(
        self,
        entities: list[TargetEntity],
        mappings: list[FieldMapping],
        sources: tuple[AISource, ...],
        all_ids: set[str],
    ) -> set[str]:
        """Accept only an append with no changes to prior fields, bindings or policy."""
        if (
            not self.application_field
            or mappings != self.draft.mappings
            or self.verified_ids | self.feasibility_ids != all_ids
            or len(self.feasibility_ids) != 1
        ):
            return all_ids
        entity_id, name = self.application_field
        expected = self.draft.target_entities.copy()
        index = next(
            (i for i, e in enumerate(expected) if e.entity_id == entity_id), None
        )
        if index is None or index >= len(entities) or not entities[index].fields:
            return all_ids
        field = entities[index].fields[-1]
        if field.name != name or not re.search(
            r"\bapplication[- ]created\b", field.business_meaning, re.I
        ):
            return all_ids
        expected[index] = expected[index].model_copy(
            update={"fields": [*expected[index].fields, field]}
        )
        if expected != entities:
            return all_ids
        baselines = [s for s in sources if s.category == "requirement_baseline"]
        if len(baselines) != 1 or not isinstance(baselines[0].content, str):
            return all_ids
        if any(
            name in s.content
            for s in sources
            if s.category == "data_source_catalog" and isinstance(s.content, str)
        ):
            return all_ids
        # An app-generated value has no source mapping. Check direct references
        # in stories and assessments as well as the original finding's owner.
        match = re.compile(rf"\b{re.escape(name)}\b", re.I)
        owners = set(self.feasibility_ids)
        for row in self.draft.feature_feasibility:
            if match.search(row.model_dump_json()):
                owners.add(row.requirement_id)
        for part in re.split(r"(?m)(?=^## )", baselines[0].content):
            if match.search(part):
                heading = re.match(r"## (REQ-\d+)\b", part)
                if not heading or heading[1] not in all_ids:
                    return all_ids
                owners.add(heading[1])
        if match.search(self.draft.design_rationale) or any(
            match.search(m.model_dump_json()) for m in mappings
        ):
            return all_ids
        return owners

    def review_scope(
        self,
        current: MappingFeasibilityDesign,
        sources: tuple[AISource, ...],
        *,
        original: AISource | None = None,
    ) -> tuple[set[str], tuple[AISource, ...], dict[str, set[int]]] | None:
        """Project only local changes. A global decision invalidates the shortcut."""
        questions = self.draft.unresolved_questions
        if current.unresolved_questions != questions:
            remaining = [
                q for q in questions if question_key(q) not in self.resolved_questions
            ]
            if current.unresolved_questions != remaining:
                return None
        if (
            self.recheck_shared
            or not self.verified_ids
            or current.design_rationale != self.draft.design_rationale
            or current.target_entities != self.draft.target_entities
            and not self.target_fields
        ):
            return None
        owners = self.affected_requirements(
            current.target_entities,
            current.mappings,
            current.unmapped_fields,
            sources=sources,
        )
        prior = {r.requirement_id: r for r in self.draft.feature_feasibility}
        owners.update(
            r.requirement_id
            for r in current.feature_feasibility
            if prior.get(r.requirement_id) != r
            or r.requirement_id not in self.verified_ids
        )
        changed = {
            row.mapping_id for row in current.mappings if row not in self.draft.mappings
        }
        owners.update(
            f.requirement_id
            for f in current.feature_feasibility
            if changed.intersection(f.mapping_ids)
        )
        # A local transformation with unchanged bindings has explicit consumers.
        # Story prerequisites remain evidence, even when their verdicts are reused.
        local = bool(self.resolved_questions and changed) and [
            m.model_dump(
                exclude={"transformation", "null_handling", "source_references"}
            )
            for m in self.draft.mappings
        ] == [
            m.model_dump(
                exclude={"transformation", "null_handling", "source_references"}
            )
            for m in current.mappings
        ]
        owners, sources = mapping_scope(
            sources, owners, set(prior), propagate=not local
        )
        if owners >= prior.keys():
            return None
        rows = mapping_review_rows(current, owners)
        if (
            self.application_field
            and current.target_entities != self.draft.target_entities
        ):
            # Include evidence for still-open decisions even when their owner
            # is outside the requested feasibility verdicts.
            for path in self.decision_locations:
                parts = path.strip("/").split("/")
                if parts[0] in rows and parts[1].isdigit():
                    rows[parts[0]].add(int(parts[1]))
            targets = {current.mappings[i].target_entity_id for i in rows["mappings"]}
            targets.add(self.application_field[0])
            rows["target_entities"] = {
                i
                for i, entity in enumerate(current.target_entities)
                if entity.entity_id in targets
            }
            if original is not None:
                _, (raw,) = mapping_scope(
                    (original,), owners, set(prior), propagate=False
                )
                # Keep complete scenarios for prerequisites that describe the
                # field's business concept as well as its exact identifier.
                concept = self.application_field[1].removesuffix("_id")
                mentioned = (
                    {
                        match[1]
                        for part in re.split(r"(?m)(?=^## )", raw.content)
                        if (match := re.match(r"## (REQ-\d+)\b", part))
                        and re.search(rf"\b{re.escape(concept)}(?:s)?\b", part, re.I)
                    }
                    if isinstance(raw.content, str)
                    else set()
                )
                sources = tuple(
                    _binding_baseline(s, raw, owners | mentioned)
                    if s.category == "requirement_baseline"
                    else s
                    for s in sources
                )
        return owners, sources, rows

    @classmethod
    def from_findings(
        cls, draft: MappingFeasibilityDesign, findings: list[ReviewFinding]
    ) -> MappingRepair | None:
        """Fall back to full planning on stale, inconsistent or broad locations."""
        if not findings:
            return None
        by_id = {m.mapping_id: m for m in draft.mappings}
        requirements = {row.requirement_id for row in draft.feature_feasibility}
        fields = set()
        target_fields = set()
        feasibility_ids = set()
        whole_assessment = False
        for finding in findings:
            # A missing binding may not yet name the requirement that needs it.
            if finding.item_key in requirements:
                feasibility_ids.add(finding.item_key)
            else:
                whole_assessment = True
            location = finding.location.replace(r"\/", "/").removeprefix("$.")
            # Some reviewers wrap a JSON path in a placeholder URI. Never
            # dereference it. Require the exact row and its independent owner.
            if location.startswith("https://example.invalid/feature_feasibility/"):
                local = location.removeprefix("https://example.invalid/")
                addressed = _resolve_row(draft, local)
                if not addressed or addressed[1].requirement_id != finding.item_key:
                    return None
                location = local
            path = location.removeprefix("#").removeprefix("/")
            if path == "mappings":
                inputs = _binding_inputs(draft, finding)
                owners = set(re.findall(r"\bREQ-\d{3,}\b", finding.correction))
                if not inputs or not owners <= requirements:
                    return None
                fields.update(inputs)
                feasibility_ids.update(owners)
                continue
            target = re.fullmatch(
                r"target_entities(?:\[([0-9]{1,6})\]|/([0-9]{1,6}))[./]fields"
                r"(?:(?:\[([0-9]{1,6})\]|/([0-9]{1,6}))(?:[./]([a-z_]+))?)?",
                path,
            )
            if target is not None:
                entity_index, entity_pointer, field_index, field_pointer, attribute = (
                    target.groups()
                )
                index = int(entity_index or entity_pointer)
                if index >= len(draft.target_entities):
                    return None
                entity = draft.target_entities[index]
                field_position = field_index or field_pointer
                if field_position is None:
                    target_fields.add((entity.entity_id, None))
                    continue
                positions = _cited_siblings(
                    finding.correction, index, int(field_position)
                )
                if max(positions) >= len(entity.fields) or (
                    attribute and attribute not in TargetField.model_fields
                ):
                    return None
                target_fields.update(
                    (entity.entity_id, entity.fields[pos].name) for pos in positions
                )
                target_fields.update(_named_edits(entity, finding.correction))
                continue
            if re.fullmatch(
                r"(?:mappings\s*->\s*)?MAP-\d{3}(?: and MAP-\d{3})*", location
            ):
                for identifier in re.findall(r"MAP-\d{3}", location):
                    row = by_id.get(identifier)
                    if row is None:
                        return None
                    fields.add((row.source_id, row.source_field))
                continue
            # A single row pointer may describe a shared default and several
            # consumers. Include all explicitly named existing bindings.
            for mid in re.findall(r"\bMAP-\d{3}\b", finding.correction):
                if mid in by_id:
                    binding = by_id[mid]
                    fields.add((binding.source_id, binding.source_field))
            resolved = _resolve_row(draft, path)
            if resolved is None:
                return None
            section, row = resolved
            if section in {"mappings", "unmapped_fields"}:
                fields.add((row.source_id, row.source_field))
            elif section == "feature_feasibility":
                feasibility_ids.add(row.requirement_id)
            else:
                whole_assessment = True
        return cls(
            draft,
            frozenset(fields),
            frozenset(target_fields),
            frozenset(feasibility_ids),
            whole_assessment,
        )

    def apply_target_patch(
        self, patch: TargetFieldsPatch, catalog: DataSourceCatalog
    ) -> tuple[list[TargetEntity], frozenset[FieldKey], frozenset[FieldKey]]:
        """Apply only cited field changes and identify bindings that need review."""
        if self.simple_target_addition and (
            len(patch.edits) != 1
            or (patch.edits[0].entity_id, patch.edits[0].field.name)
            != self.application_field
        ):
            raise DataDesignValidationError(
                "Add exactly the named application-created field."
            )
        original = {
            (entity.entity_id, field.name): field
            for entity in self.draft.target_entities
            for field in entity.fields
        }
        edits: dict[FieldKey, TargetField] = {}
        for edit in patch.edits:
            key = (edit.entity_id, edit.field.name)
            current = original.get(key)
            allowed = (
                (key in self.target_fields)
                if current is not None
                else ((edit.entity_id, None) in self.target_fields)
            )
            if not allowed or key in edits or current == edit.field:
                raise DataDesignValidationError(
                    "Each patch must change a cited field or add a missing field "
                    "to a cited field list. Preserve all other definitions."
                )
            edits[key] = edit.field
        if {entity_id for entity_id, _ in edits} != {
            entity_id for entity_id, _ in self.target_fields
        } or any(
            (entity_id, name) not in edits
            for entity_id, name in self.target_fields
            if name is not None
        ):
            raise DataDesignValidationError("Address each cited target field location.")

        known_inputs = {
            (source.source_id, field.name)
            for source in catalog.sources
            for field in source.fields
        }
        inputs = {(row.source_id, row.source_field) for row in patch.source_fields}
        if unknown := inputs - known_inputs:
            raise DataDesignValidationError(
                "Use only source fields in the catalog. "
                f"Unknown fields: {sorted(unknown)}"
            )
        inputs.update(
            (row.source_id, row.source_field)
            for row in self.draft.mappings
            if (row.target_entity_id, row.target_field) in edits
        )
        entities = []
        for entity in self.draft.target_entities:
            fields = {field.name: field for field in entity.fields}
            fields.update(
                (name, field)
                for (entity_id, name), field in edits.items()
                if entity_id == entity.entity_id
            )
            entities.append(entity.model_copy(update={"fields": list(fields.values())}))
        return entities, self.fields | inputs, frozenset(edits)

    def catalog_slice(self, catalog: DataSourceCatalog) -> DataSourceCatalog:
        """Supply only the input fields being replaced, with original provenance."""
        return slice_fields(catalog, self.fields)


def slice_fields(
    catalog: DataSourceCatalog, fields: frozenset[FieldKey]
) -> DataSourceCatalog:
    """Retain the selected fields and their original source metadata."""
    sources = []
    for source in catalog.sources:
        selected = [f for f in source.fields if (source.source_id, f.name) in fields]
        if selected:
            sources.append(source.model_copy(update={"fields": selected}))
    return catalog.model_copy(update={"sources": sources})
