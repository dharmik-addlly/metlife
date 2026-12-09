"""Validate graph references and ER constraints without choosing business content.

Validation checks diagram references, table schemas, key uniqueness and foreign-
key integrity. It does not invent domain rules or turn absent evidence into
successful checks.
"""

import json
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    CaseFixture,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.prototype.validation import invalid


def validate_architecture(
    output: ArchitectureDesign,
    requirement_ids: set[str],
    artifacts: Mapping[str, str] | None = None,
) -> None:
    """Validate generated graphs and their references to approved inputs."""
    artifact_text = {
        identity: " ".join(text.split()) for identity, text in (artifacts or {}).items()
    }
    if {v.kind for v in output.views} != {"infrastructure", "ai"}:
        invalid("Supply infrastructure and AI views exactly once.")
    all_ids = set()
    for view in output.views:
        if view.not_applicable is not None:
            if view.kind != "ai" or (
                view.nodes or view.edges or view.controls or view.assumptions
            ):
                invalid("Only an empty AI view can be marked not applicable.")
            _validate_architecture_evidence(
                "No runtime AI",
                view.not_applicable.evidence,
                requirement_ids,
                artifact_text,
            )
            continue
        ids = {n.node_id for n in view.nodes}
        if not ids:
            invalid("A diagram needs components or an explicit no-AI explanation.")
        if len(ids) != len(view.nodes):
            invalid("Architecture node IDs must be unique within a view.")
        if ids & all_ids:
            invalid("Architecture node IDs must be unique across both views.")
        if any(
            not value.strip()
            for node in view.nodes
            for value in (
                node.node_id,
                node.label,
                node.responsibility,
                node.technology,
            )
        ):
            invalid("Architecture nodes need meaningful IDs and descriptions.")
        for node in view.nodes:
            label = f"Architecture node {node.node_id}"
            _validate_architecture_evidence(
                label, node.evidence, requirement_ids, artifact_text
            )
            if node.status is None:
                invalid(f"{label} needs an approved, proposed or unresolved status.")
        edge_keys = [
            (edge.source, edge.target, edge.label, edge.protocol) for edge in view.edges
        ]
        if len(edge_keys) != len(set(edge_keys)):
            invalid("Remove duplicate architecture connections.")
        for edge in view.edges:
            if edge.source not in ids or edge.target not in ids:
                invalid("Architecture connections must reference existing nodes.")
            if not edge.label.strip() or not edge.protocol.strip():
                invalid("Architecture connections need a label and protocol.")
            label = f"Architecture connection {edge.source} to {edge.target}"
            _validate_architecture_evidence(
                label, edge.evidence, requirement_ids, artifact_text
            )
            if edge.status is None:
                invalid(f"{label} needs an approved, proposed or unresolved status.")
        connected = set()
        pending = [next(iter(ids))]
        while pending:
            node = pending.pop()
            if node in connected:
                continue
            connected.add(node)
            pending.extend(
                e.target if e.source == node else e.source
                for e in view.edges
                if node in (e.source, e.target)
            )
        if connected != ids:
            invalid("Every node must connect to the architecture view's main graph.")
        all_ids |= ids
    coverage = [r.requirement_id for r in output.coverage]
    if len(set(coverage)) != len(coverage) or set(coverage) != requirement_ids:
        invalid("Account for every approved requirement exactly once.")
    for row in output.coverage:
        if row.representation == "design_note":
            if row.node_ids or not row.rationale.strip():
                invalid(f"{row.requirement_id} needs a design note without node IDs.")
        elif not row.node_ids or not set(row.node_ids) <= all_ids:
            invalid(f"{row.requirement_id} must reference real architecture nodes.")


def _validate_architecture_evidence(
    label: str,
    evidence: Sequence[str | ArchitectureEvidence],
    requirement_ids: set[str],
    artifacts: Mapping[str, str],
) -> None:
    """Check exact IDs and artifact quotes before semantic review."""
    if not evidence:
        invalid(f"{label} needs at least one approved evidence reference.")
    for item in evidence:
        reference_id = item if isinstance(item, str) else item.reference_id
        if reference_id in requirement_ids:
            if isinstance(item, ArchitectureEvidence) and item.quote is not None:
                invalid(f"{label} must omit the quote when citing {reference_id}.")
            continue
        if reference_id not in artifacts:
            invalid(f"{label} cites unapproved evidence {reference_id!r}.")
        quote = (
            " ".join(item.quote.split())
            if isinstance(item, ArchitectureEvidence) and item.quote
            else ""
        )
        if not quote or quote not in artifacts[reference_id]:
            invalid(f"{label} needs an exact quote from artifact {reference_id}.")


def validate_fixture_coverage(output: SyntheticDataset, tests: set[str]) -> None:
    """Bind each generated disposition to the approved cases and actual rows."""
    tables = {table.entity_id: len(table.rows) for table in output.tables}
    seen = set()
    if output.origin != "generated" or output.source_sha256 is not None:
        invalid("Generated fixtures must not claim an upload or upload checksum.")
    for item in output.scenario_coverage:
        if not isinstance(item, CaseFixture):
            invalid("Use test_id, rows and execution_input in scenario_coverage.")
        if item.test_id in seen or item.test_id not in tests:
            invalid(f"Use one fixture entry per supplied case, not {item.test_id}.")
        seen.add(item.test_id)
        has_execution_input = item.execution_input is not None
        if item.disposition != "fixture":
            if item.rows or has_execution_input or not (item.reason or "").strip():
                invalid(f"{item.test_id} needs only a reason for {item.disposition}.")
            continue
        if not item.rows and not has_execution_input:
            invalid(f"{item.test_id} needs a stored row or a concrete execution input.")
        rows = {(row.entity_id, row.row) for row in item.rows}
        if len(rows) != len(item.rows):
            invalid(f"{item.test_id} cites the same fixture row more than once.")
        for entity, row in rows:
            if row > tables.get(entity, 0):
                invalid(
                    f"{item.test_id} cites unavailable fixture row {entity} #{row}."
                )

    if missing := sorted(tests - seen):
        invalid("Missing fixture dispositions for " + ", ".join(missing) + ".")


def validate_dataset(output: SyntheticDataset, model: EntityRelationshipDesign) -> dict:
    """Measure all table/row constraints; failures remain inspectable and cannot
    pass.
    """
    errors, checks = [], 1
    entities = {e.entity_id: e for e in model.entities}
    tables = {t.entity_id: t for t in output.tables}
    if len(tables) != len(output.tables) or set(tables) != set(entities):
        errors.append(
            {
                "table": None,
                "row": None,
                "field": None,
                "message": "Include every ER entity exactly once; no extra tables.",
            }
        )
    values = {}
    for key, table in tables.items():
        if key not in entities:
            continue
        fields = {f.name: f for f in entities[key].fields}
        checks += 1
        if len(table.columns) != len(set(table.columns)) or set(table.columns) != set(
            fields
        ):
            errors.append(
                {
                    "table": key,
                    "row": None,
                    "field": None,
                    "message": "Columns must match the approved ER fields exactly.",
                }
            )
            continue
        primary = [n for n, f in fields.items() if f.primary_key]
        primary_values = set()
        unique = {
            n: set()
            for n, f in fields.items()
            if f.unique or (f.primary_key and len(primary) == 1)
        }
        for index, row in enumerate(table.rows, 1):
            checks += 1
            if len(row) != len(table.columns):
                errors.append(
                    {
                        "table": key,
                        "row": index,
                        "field": None,
                        "message": "Row width differs from its columns.",
                    }
                )
                continue
            record = dict(zip(table.columns, row, strict=True))
            if len(primary) > 1:
                checks += 1
                token = json.dumps([record[n] for n in primary], allow_nan=True)
                if token in primary_values:
                    errors.append(
                        {
                            "table": key,
                            "row": index,
                            "field": None,
                            "message": "Duplicate composite primary key.",
                        }
                    )
                primary_values.add(token)
            for name, value in zip(table.columns, row, strict=True):
                checks += 1
                field = fields[name]
                problem = None
                if value is None:
                    if field.required or field.primary_key:
                        problem = "A required value is missing."
                elif not valid_type(value, field.data_type):
                    problem = "Value does not match ER type " + field.data_type
                if value is not None:
                    token = json.dumps(value, sort_keys=True, allow_nan=True)
                    values.setdefault((key, name), set()).add(token)
                    if name in unique:
                        if token in unique[name]:
                            problem = "Duplicate primary/unique key."
                        unique[name].add(token)
                if problem:
                    errors.append(
                        {"table": key, "row": index, "field": name, "message": problem}
                    )
    checks += _validate_relationships(model, tables, values, errors)
    return {
        "ok": not errors,
        "checks": checks,
        "errors": errors,
        "tables": len(tables),
        "records": sum(len(t.rows) for t in output.tables),
        "constraint_pass_rate": max(0, checks - len(errors)) / checks
        if checks
        else None,
    }


def _validate_relationships(
    model: EntityRelationshipDesign,
    tables: Mapping[str, SyntheticTable],
    values: Mapping[tuple[str, str], set[str]],
    errors: list[dict],
) -> int:
    """Enforce the known participation requirements in each direction."""
    checks = 0
    for relation in model.relationships:
        if relation.status == "proposed" or relation.cardinality == "unknown":
            continue
        if relation.cardinality == "many_to_many":
            checks += 1
            errors.append(
                {
                    "table": relation.to_entity_id,
                    "row": None,
                    "field": relation.to_field,
                    "message": "A logical many-to-many edge is not a foreign key. "
                    "Approve an explicit junction entity and its key relationships "
                    "before validating executable table data.",
                }
            )
            continue
        child = tables.get(relation.to_entity_id)
        parent_required = (
            relation.from_minimum == 1
            if relation.from_minimum is not None
            else relation.required is True
        )
        seen_references = set()
        if child and relation.to_field in child.columns:
            position = child.columns.index(relation.to_field)
            for index, row in enumerate(child.rows, 1):
                if position >= len(row):
                    continue
                value = row[position]
                checks += 1
                token = json.dumps(value, sort_keys=True)
                if (
                    value is None
                    and parent_required
                    or (
                        value is not None
                        and relation.cardinality == "one_to_one"
                        and token in seen_references
                    )
                ):
                    errors.append(
                        {
                            "table": child.entity_id,
                            "row": index,
                            "field": relation.to_field,
                            "message": "Relationship requires a non-null reference."
                            if value is None
                            else "One-to-one reference must be unique.",
                        }
                    )
                seen_references.add(token)
        # ER one-to-many edges run from the parent key to the child reference.
        source = values.get((relation.to_entity_id, relation.to_field), set())
        target = values.get((relation.from_entity_id, relation.from_field), set())
        checks += len(source)
        for missing in sorted(source - target):
            errors.append(
                {
                    "table": relation.to_entity_id,
                    "row": None,
                    "field": relation.to_field,
                    "message": "Foreign key has no referenced parent value: " + missing,
                }
            )

        if relation.to_minimum == 1:
            checks += len(target)
            for missing in sorted(target - source):
                errors.append(
                    {
                        "table": relation.from_entity_id,
                        "row": None,
                        "field": relation.from_field,
                        "message": "Parent value requires a related record: " + missing,
                    }
                )
    return checks


def valid_type(value: object, declaration: str) -> bool:
    """Interpret standard storage types; unknown domain types remain explicit
    failures.
    """
    kind = re.split(r"[\s(]", declaration.strip().lower())[0]
    if kind in {"int", "integer", "bigint", "smallint", "serial", "bigserial"}:
        return type(value) is int
    if kind in {"numeric", "decimal", "float", "double", "real", "number"}:
        try:
            if type(value) not in {int, float} or not Decimal(str(value)).is_finite():
                return False
            precision = (
                re.search(r"\((\d+)(?:\s*,\s*(\d+))?\)", declaration)
                if kind in {"numeric", "decimal"}
                else None
            )
            if precision:
                number = Decimal(str(value)).normalize()
                scale = int(precision[2] or 0)
                return (
                    max(0, -number.as_tuple().exponent) <= scale
                    and max(0, number.adjusted() + 1) <= int(precision[1]) - scale
                )
            return True
        except InvalidOperation:
            return False
    if kind in {"boolean", "bool"}:
        return type(value) is bool
    if not isinstance(value, str):
        return False
    try:
        if kind == "uuid":
            UUID(value)
        elif kind == "date":
            date.fromisoformat(value)
        elif kind in {"datetime", "timestamp", "timestamptz"}:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if kind == "timestamptz" and parsed.utcoffset() is None:
                return False
        elif kind in {"json", "jsonb"}:
            json.loads(value)
        elif kind in {"object", "array"}:
            parsed = json.loads(value)
            if not isinstance(parsed, dict if kind == "object" else list):
                return False
        elif kind not in {
            "text",
            "string",
            "str",
            "varchar",
            "nvarchar",
            "char",
            "email",
        }:
            return False
        length = re.search(r"\((\d+)\)", declaration)
        return not length or len(value) <= int(length[1])
    except ValueError, TypeError:
        return False
