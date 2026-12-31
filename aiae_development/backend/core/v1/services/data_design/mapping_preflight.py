"""Check generated grouping keys and narrow evidence for validated field routes.

Confirms intake rules, persisted record identities, and matching exports
before batch drafting.
"""

import re
from dataclasses import replace
from typing import TYPE_CHECKING

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.schemas import DataSourceCatalog, TargetField
from core.v1.services.requirements.baseline_contract import (
    pack_review_scenarios,
    scenario_conditions,
    scenario_heading_ids,
    scope_scenarios,
)

if TYPE_CHECKING:
    from core.v1.services.data_design.mapping_batches import MappingPlan


def _batch_record(text: str) -> tuple[str, set[str]] | None:
    """Require an intake rule, a persisted record identity and a matching export."""
    details = {}
    for block in re.split(r"(?m)(?=^## REQ-\d+ · )", text):
        owner = re.match(r"## (REQ-\d+) · ", block)
        if not owner:
            continue
        if owner[1] in details:
            return None
        details[owner[1]] = re.findall(
            r"(?m)^- \*\*\w[\w ]* \(specified\):\*\* (.+)$", block
        )
    records = [
        (key, row)
        for rules in details.values()
        if any(re.search(r"\bCSV batch\b", row, re.I) for row in rules)
        for row in rules
        if re.match(r"(?:persist|store)\b", row, re.I)
        for key in set(re.findall(r"\b[a-z][a-z0-9]*_id\b", row))
        if re.search(rf"\bone\b.*\bper {key}\b", row, re.I)
    ]
    if len(records) != 1:
        return None
    key, rule = records[0]
    record = key.removesuffix("_id")
    reporting = {
        owner
        for owner, rules in details.items()
        if any(
            re.search(r"(?:^|\. )filter\b.*\bby the same batch\b", row, re.I)
            for row in rules
        )
    }
    if any(
        case.partition("-SC-")[0] in reporting
        and "batch" in action.casefold()
        and "export" in action.casefold()
        and re.search(rf"\b{record} IDs\b", outcome, re.I)
        for case, _, action, outcome in scenario_conditions(text)
    ):
        # A record's persistence rule identifies its other stored values.
        # These bind the record even when several tables carry its ID.
        return key, set(re.findall(r"\b[a-z][a-z0-9]*_\w+\b", rule))
    return None


def repair_grouping_keys(
    plan: MappingPlan, catalog: DataSourceCatalog, sources: tuple[AISource, ...]
) -> MappingPlan:
    """Keep batch membership on the sole persisted record when no source supplies it."""
    from core.v1.services.data_design.mapping_batches import EntityMappingPlan

    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if (
        not isinstance(plan, EntityMappingPlan)
        or len(baselines) != 1
        or not isinstance(baselines[0].content, str)
    ):
        return plan
    text = baselines[0].content
    if (
        not text.startswith("# Requirement Story Baseline\n")
        or "decision_required" in text
        or re.search(r"\bbatch[_ -](?:id|key|identifier)\b", text, re.I)
        or any(
            "batch" in f.name.casefold() for src in catalog.sources for f in src.fields
        )
        or any(
            "batch" in f.name.casefold()
            for entity in plan.target_entities
            for f in entity.fields
        )
    ):
        return plan
    binding = _batch_record(text)
    if not binding:
        return plan
    key, required_fields = binding
    stores = [
        src
        for src in catalog.sources
        if src.origin == "application_created"
        and src.creation_authority
        and required_fields <= {field.name for field in src.fields}
    ]
    if len(stores) != 1:
        return plan
    # A foreign key in another entity is insufficient. Follow the approved
    # store's actual route to its unique owning record.
    destinations = {
        route.target_entity_id
        for route in plan.routes
        if route.source_id == stores[0].source_id
        and route.source_field == route.target_field == key
    }
    if len(destinations) != 1:
        return plan
    record = next(
        (e for e in plan.target_entities if e.entity_id in destinations), None
    )
    if record is None or not any(f.name == key and f.required for f in record.fields):
        return plan
    field = TargetField(
        name="batch_id",
        data_type="string",
        required=True,
        business_meaning=(
            "Application-created intake batch identifier, stored with each record "
            "for consistent filtering of summary counts, detail lists and exports."
        ),
    )
    return plan.model_copy(
        update={
            "target_entities": [
                entity.model_copy(update={"fields": [*entity.fields, field]})
                if entity is record
                else entity
                for entity in plan.target_entities
            ]
        }
    )


def mapping_writer_sources(
    sources: tuple[AISource, ...], original: AISource | None, owners: set[str]
) -> tuple[AISource, ...]:
    """Project only the approved scenarios used by the frozen route assignments."""
    if original is None or not isinstance(original.content, str) or not owners:
        return sources
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if len(baselines) != 1 or baselines[0].artifact_id != original.artifact_id:
        return sources
    baseline = baselines[0]
    if baseline.content != pack_review_scenarios(original).content:
        return sources
    required = set(re.findall(r"(?m)^## (REQ-\d+) · ", original.content))
    if not owners < required or "decision_required" in original.content:
        return sources
    cases = [scenario_heading_ids(original.content, key) for key in owners]
    if not all(cases):
        return sources
    assigned = {case for rows in cases for case in rows}
    (scoped,) = scope_scenarios((original,), owners, assigned=assigned)
    packed = pack_review_scenarios(scoped)
    if len(packed.content) >= len(baseline.content):
        return sources
    return tuple(
        replace(packed, cacheable=False, evidence_index=None) if s is baseline else s
        for s in sources
    )
