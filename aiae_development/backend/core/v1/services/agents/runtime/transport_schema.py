"""Reduce provider grammar complexity without relaxing local output validation.

Deeply nested bounded collections can make the grammar too complex. Keep
explicitly selected top-level bounds and describe every limit. The original
Pydantic model still validates every returned value.
"""

from copy import deepcopy
from functools import lru_cache

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.structured_response import length_hint


@lru_cache(maxsize=128)
def _transport_schema(schema: type[BaseModel]) -> tuple[dict, bool]:
    """Compile only the static grammar. Request bindings belong to a private copy."""
    changed = False

    def visit(value: object) -> object:
        """Remove only transport upper bounds, retaining all other schema nodes."""
        nonlocal changed
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                if key in {"maxItems", "maxLength"}:
                    changed = True
                elif key in {
                    "properties",
                    "$defs",
                    "patternProperties",
                    "dependentSchemas",
                }:
                    result[key] = {name: visit(node) for name, node in child.items()}
                elif key in {"enum", "const", "default", "examples"}:
                    result[key] = child
                else:
                    result[key] = visit(child)
            for key, unit in (("maxItems", "item"), ("maxLength", "character")):
                if type(bound := value.get(key)) is int:
                    hint = length_hint(bound, unit).capitalize() + "."
                    description = result.get("description", "")
                    result["description"] = f"{description} {hint}".strip()
            return result
        if isinstance(value, list):
            return [visit(child) for child in value]
        return value

    local = schema.model_json_schema()
    wire = visit(local)
    # Opt in only shallow fields. Derive each bound from the actual contract.
    for name in getattr(schema, "provider_bounds", ()):
        field = local["properties"][name]
        for key in ("maxLength", "maxItems"):
            if key in field:
                wire["properties"][name][key] = field[key]
    return wire, changed


def compact_schema(
    schema: type[BaseModel],
    *,
    coverage_location: str | None = None,
    coverage_subject_ids: tuple[str, ...] = (),
    candidate_reference_ids: tuple[str, ...] = (),
    candidate_reference_pattern: str | None = None,
    fixture_review: bool = False,
    revision_binding: tuple[str, str] | None = None,
    flow_source_ids: tuple[str, ...] = (),
) -> dict | None:
    """Adapt the transport grammar without changing the local validation model."""
    template, changed = _transport_schema(schema)
    if not (
        changed
        or flow_source_ids
        or revision_binding
        or coverage_subject_ids
        or candidate_reference_ids
        or candidate_reference_pattern
        or coverage_location is not None
        or fixture_review
    ):
        return None
    result = deepcopy(template)
    if flow_source_ids and isinstance(result, dict):
        # A one-character transcription error otherwise invalidates the
        # merged graph. Only constrain new citations. Keep locator checks
        # and the final identity check against the original evidence.
        source_ids = list(dict.fromkeys(flow_source_ids))
        indexed = result.get("$defs", {}).get("IndexedCitation")
        if indexed is not None:
            indexed["properties"]["source"]["maximum"] = len(source_ids)
            changed = True
        citation = result.get("$defs", {}).get("DataFlowCitation")
        if citation is not None:
            field = citation["properties"]["artifact_id"]
            field["enum"] = source_ids
            changed = True
    if revision_binding is not None and isinstance(result, dict):
        # Constrain only the base identity. The patch still has to pass local
        # validation against the actual candidate, including stale edit checks.
        field, digest = revision_binding
        node = result.get("properties", {}).get(field)
        if node and node.get("type") == "string":
            node["enum"] = [digest]
            changed = True
    if coverage_subject_ids and isinstance(result, dict):
        # Only constrain the named verdict. Findings and citations still
        # need to describe cross-item defects, including unassigned gaps.
        verdict = result.get("$defs", {}).get("SubjectVerdict")
        if verdict is not None:
            verdict["properties"]["evidence"]["enum"] = list(coverage_subject_ids)
            changed = True
    if (candidate_reference_ids or candidate_reference_pattern) and isinstance(
        result, dict
    ):
        constraint = (
            {"enum": list(dict.fromkeys(candidate_reference_ids))}
            if candidate_reference_ids
            else {"pattern": candidate_reference_pattern}
        )
        match = result.get("$defs", {}).get("StatementMatch")
        if match is not None:
            # Only positive matches choose evidence. Gaps can name absent fields.
            match["properties"]["ref"].update(constraint)
            changed = True
        for name in ("CoverageCheck", "CoverageCorrection"):
            row = result.get("$defs", {}).get(name)
            if row is None:
                continue
            ref_prop = row["properties"].get("candidate_reference")
            if ref_prop and isinstance(ref_prop.get("anyOf"), list):
                ref_prop["anyOf"] = [
                    {"type": "string", **constraint},
                    {"type": "null"},
                ]
                changed = True
    if (coverage_location is not None or fixture_review) and isinstance(result, dict):
        # Constrain only coverage rows. Findings and decision checks still
        # need locations precise enough for the next edit.
        for name in ("CoverageCheck", "CoverageCorrection"):
            row = result.get("$defs", {}).get(name)
            if row is not None:
                location = row["properties"]["candidate_location"]
                if coverage_location is not None:
                    location["enum"] = [coverage_location]
                else:
                    # Require a field key or pointer in the mandatory slot. The
                    # host still verifies the draft, case ownership and quote.
                    location["pattern"] = r"^(R[0-9a-f]{10}-[1-9][0-9]*|/.+)$"
                changed = True
    return result if changed else None


def request_schema(request: AIRequest) -> dict | None:
    """Use the same response grammar for request admission and provider dispatch."""
    return compact_schema(
        request.response_schema,
        coverage_location=request.coverage_location,
        coverage_subject_ids=request.coverage_subject_ids,
        candidate_reference_ids=request.candidate_reference_ids,
        candidate_reference_pattern=request.candidate_reference_pattern,
        fixture_review=bool(request.fixture_case_ids),
        revision_binding=request.revision_binding,
        flow_source_ids=tuple(
            str(source.artifact_id)
            for source in request.sources
            if source.category != "data_flow_design"
        )
        if request.response_schema.__name__
        in {"FlowPart", "CompactFlowPart", "FlowGraph", "DataFlowDesign"}
        else (),
    )
