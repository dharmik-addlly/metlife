"""Identify approved catalog fields and shared mapping instructions within a project.

The host produces the index without asking the writer to invent identifiers. Input
and output semantics remain bound to each mapping, including on older artifacts.
"""

import hashlib
import json
from collections import defaultdict

from pydantic import BaseModel

from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
)


class TransformationDefinition(BaseModel):
    """Preserve the exact instructions shared by the listed mapping bindings."""

    transformation: str
    null_handling: str


class MappingReference(BaseModel):
    """Connect a reviewed mapping to its source field and transformation."""

    source_field_id: str
    transformation_id: str


class FieldReferenceIndex(BaseModel):
    """Link project-scoped fields, transformation definitions and their uses."""

    version: int = 1
    fields: dict[str, dict[str, str]]
    transformations: dict[str, TransformationDefinition]
    mappings: dict[str, MappingReference]
    unresolved_contracts: list[str]


def _identity(prefix: str, value: tuple) -> str:
    """Use a versioned, unambiguous encoding of the exact approved values."""
    data = json.dumps((prefix, 1, value), ensure_ascii=False, separators=(",", ":"))
    return prefix + "-" + hashlib.sha256(data.encode()).hexdigest()


def source_field_id(source_id: str, field_name: str) -> str:
    """Identify the exact field name within the governed source identity."""
    return _identity("FLD", (source_id, field_name))


def _source_contracts(catalog: DataSourceCatalog | None) -> dict[tuple, list[tuple]]:
    """Index approved input types and meanings without equating similar field names."""
    contracts = defaultdict(list)
    if catalog:
        for source in catalog.sources:
            for field in source.fields:
                contracts[source.source_id, field.name].append(
                    (field.data_type, field.business_meaning, field.availability)
                )
    return contracts


def field_references(
    value: DataSourceCatalog | MappingFeasibilityDesign,
    catalog: DataSourceCatalog | None = None,
) -> FieldReferenceIndex:
    """Bind each mapping to a unique field and an exact transformation contract."""
    index = FieldReferenceIndex(
        fields={}, mappings={}, transformations={}, unresolved_contracts=[]
    )
    if isinstance(value, DataSourceCatalog):
        for source in value.sources:
            index.fields[source.source_id] = {
                field.name: source_field_id(source.source_id, field.name)
                for field in source.fields
            }
        return index
    inputs = _source_contracts(catalog)
    targets = defaultdict(list)
    for entity in value.target_entities:
        for target in entity.fields:
            targets[entity.entity_id, target.name].append(
                (target.data_type, target.business_meaning, target.required)
            )
    for field in (*value.mappings, *value.unmapped_fields):
        fields = index.fields.setdefault(field.source_id, {})
        fields[field.source_field] = source_field_id(
            field.source_id, field.source_field
        )
    for row in value.mappings:
        field_id = index.fields[row.source_id][row.source_field]
        source = inputs.get((row.source_id, row.source_field), [])
        target = targets.get((row.target_entity_id, row.target_field), [])
        # A missing or disputed definition cannot establish a shared transformation.
        # Keep the exact binding independent until its approved definitions exist.
        local = None if len(source) == len(target) == 1 else row.mapping_id
        if local is not None:
            index.unresolved_contracts.append(row.mapping_id)
        transform_id = _identity(
            "TRF",
            (field_id, source, target, row.transformation, row.null_handling, local),
        )
        index.transformations[transform_id] = TransformationDefinition(
            transformation=row.transformation, null_handling=row.null_handling
        )
        index.mappings[row.mapping_id] = MappingReference(
            source_field_id=field_id, transformation_id=transform_id
        )
    index.unresolved_contracts.sort()
    return index
