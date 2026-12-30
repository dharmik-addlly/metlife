"""Select catalog and Context evidence for a bounded Flow writer or repair.

Only prompt copies are changed. The full source inventory remains available to
the graph planner, independent reviewers and final validation.
"""

import json
import re
from collections import Counter
from dataclasses import replace

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    flow_mapping_evidence,
    flow_prompt_sources,
    packed_evidence,
)
from core.v1.services.data_design.prompt_scope import (
    design_writer_context,
    scope_context,
)
from core.v1.services.data_design.schemas import (
    DataSourceCatalog,
    MappingFeasibilityDesign,
    ScenarioRun,
    SourceField,
    TargetField,
)


def _check_run(run: dict, steps: set[str]) -> None:
    """A compact path may carry more than one independent execution."""
    item = ScenarioRun.model_validate(run)
    if (
        not {item.trigger_step_id, *item.required_step_ids, *item.result_step_ids}
        <= steps
    ):
        raise ValueError("Unknown scenario step")


def _excluded_scenario_ids(exclusions: list | dict) -> set[str]:
    """Read the scenario IDs from either records or a packed evidence table."""
    if isinstance(exclusions, dict):
        columns, rows = exclusions["columns"], exclusions["rows"]
        if (
            set(exclusions) != {"columns", "rows"}
            or not isinstance(columns, list)
            or "scenario_id" not in columns
            or len(set(columns)) != len(columns)
            or not isinstance(rows, list)
            or any(
                not isinstance(row, list) or len(row) != len(columns) for row in rows
            )
        ):
            raise ValueError("Invalid non-flow scenario table")
        index = columns.index("scenario_id")
        ids = [row[index] for row in rows]
    else:
        ids = [row["scenario_id"] for row in exclusions]
    if any(not isinstance(key, str) or not key.strip() for key in ids):
        raise ValueError("Invalid non-flow scenario ID")
    if len(ids) != len(set(ids)):
        raise ValueError("Ambiguous non-flow scenario ID")
    return set(ids)


def approved_paths(source: AISource, *, require_outcomes: bool = False) -> set[str]:
    """Only use a graph with a unique, explicit scenario-to-path inventory."""
    graph = json.loads(source.content)["evidence"]
    columns = graph["steps"]["columns"]
    if not {"step_id", "actor", "transitions", "requirement_ids"} <= set(columns):
        raise ValueError("Incomplete flow graph")
    table = graph["scenario_paths"]
    index = table["columns"].index("scenario_id")
    paths = {row[index] for row in table["rows"]}
    if (
        not paths
        or len(paths) != len(table["rows"])
        or paths.intersection(
            _excluded_scenario_ids(graph.get("non_flow_scenarios", []))
        )
    ):
        raise ValueError("Ambiguous scenario paths")
    if require_outcomes:
        step_index = columns.index("step_id")
        steps = {row[step_index] for row in graph["steps"]["rows"]}
        if len(steps) != len(graph["steps"]["rows"]):
            raise ValueError("Ambiguous flow steps")
        results = table["columns"].index("result_step_ids")
        if any(
            not isinstance(row[results], list)
            or not row[results]
            or not set(row[results]) <= steps
            for row in table["rows"]
        ):
            raise ValueError("Missing flow results")
        if "trigger_step_id" in table["columns"]:
            for row in table["rows"]:
                path = dict(zip(table["columns"], row, strict=True))
                path.pop("scenario_id")
                runs = path.pop("additional_runs", [])
                _check_run(path, steps)
                if isinstance(runs, dict):
                    runs = [
                        dict(zip(runs["columns"], values, strict=True))
                        for values in runs["rows"]
                    ]
                for run in runs:
                    _check_run(run, steps)
    return paths


def _route_rows(table: dict | list) -> list[dict]:
    """Read either representation produced by pack_rows without losing fields."""
    if isinstance(table, list) and all(isinstance(row, dict) for row in table):
        return table
    columns = table["columns"]
    if (
        set(table) != {"columns", "rows"}
        or not isinstance(columns, list)
        or len(columns) != len(set(columns))
        or not isinstance(table["rows"], list)
        or not table["rows"]
        or any(not isinstance(row, list) for row in table["rows"])
    ):
        raise ValueError("Unrecognized scenario table")
    return [dict(zip(columns, row, strict=True)) for row in table["rows"]]


def _route_index(graph: dict) -> dict:
    """Encode complete primary and alternate runs, including ordered landmarks."""
    step_rows = _route_rows(graph["steps"])
    steps = {row["step_id"] for row in step_rows}
    if len(steps) != len(step_rows):
        raise ValueError("Ambiguous step ID")
    assigned = _excluded_scenario_ids(graph.get("non_flow_scenarios", []))
    routes = {}
    scenarios = []

    def number(step_id: str) -> int:
        """Verify membership and convert a stable step ID into its numeric suffix."""
        if step_id not in steps or not re.fullmatch(r"STEP-[0-9]{3}", step_id):
            raise ValueError("Unrecognized step ID")
        return int(step_id[5:])

    def index(run: dict) -> int:
        """Validate a route and assign its reusable numeric position."""
        if (
            run.keys() - {"trigger_step_id", "required_step_ids", "result_step_ids"}
            or not isinstance(run["result_step_ids"], list)
            or not run["result_step_ids"]
            or not isinstance(run.get("required_step_ids", []), list)
        ):
            raise ValueError("Unrecognized route fields")
        required = (
            tuple(map(number, run["required_step_ids"]))
            if "required_step_ids" in run
            else None
        )
        key = (
            number(run["trigger_step_id"]),
            required,
            tuple(map(number, run["result_step_ids"])),
        )
        return routes.setdefault(key, len(routes))

    for case in _route_rows(graph["scenario_paths"]):
        primary = case.copy()
        scenario_id = primary.pop("scenario_id")
        if (
            not isinstance(scenario_id, str)
            or not scenario_id.strip()
            or scenario_id in assigned
        ):
            raise ValueError("Invalid or ambiguous scenario ID")
        assigned.add(scenario_id)
        primary.pop("additional_runs", None)
        row = [scenario_id, index(primary)]
        if "additional_runs" in case:
            row.append([index(run) for run in _route_rows(case["additional_runs"])])
        scenarios.append(row)
    return {
        "format": (
            "Scenario rows contain scenario_id, primary route index and optional "
            "ordered alternate indices. Routes are zero-indexed [trigger, required, "
            "results]. Each step number expands to STEP- plus three digits. "
            "Null means required_step_ids was omitted."
        ),
        "routes": list(routes),
        "scenarios": scenarios,
    }


def pack_scenario_routes(flow: AISource) -> AISource:
    """Compress only known model-bound Flow tables when the source gets smaller."""
    if (
        flow.category != "data_flow_design"
        or flow.media_type != "application/json"
        or not isinstance(flow.content, str)
    ):
        return flow
    try:
        body = json.loads(flow.content)
        graph = body["evidence"]
        original = graph["scenario_paths"]
        compact = _route_index(graph)
        # Whitespace elsewhere must not mask a larger route representation.
        if len(json.dumps(compact, separators=(",", ":"))) >= len(
            json.dumps(original, separators=(",", ":"))
        ):
            return flow
        graph["scenario_paths"] = compact
        content = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        if len(content.encode()) >= len(flow.content.encode()):
            return flow
    except KeyError, TypeError, ValueError, AttributeError, RecursionError:
        return flow
    return replace(flow, content=content, evidence_index=None)


def pack_request_routes(request: AIRequest) -> AIRequest:
    """Version the provider request only when it has one compressible approved Flow."""
    flows = [
        source for source in request.sources if source.category == "data_flow_design"
    ]
    if len(flows) != 1:
        return request
    flow = flows[0]
    packed = pack_scenario_routes(flow)
    if packed is flow:
        return request
    return replace(
        request,
        sources=tuple(
            packed if source is flow else source for source in request.sources
        ),
        prompt_version=request.prompt_version + "-routes-v1",
    )


def scoped_path_baseline(
    source: AISource, required: set[str], paths: set[str]
) -> AISource:
    """Preserve all rules, exclusions and scenarios outside the approved graph."""
    if not isinstance(source.content, str):
        raise ValueError("Unknown baseline")
    sections = re.findall(r"(?m)^## (REQ-\d+)\b", source.content)
    cases = FLOW_SCENARIO_SECTIONS.findall(source.content)
    if (
        set(sections) != required
        or len(sections) != len(required)
        or len(cases) != len(set(cases))
        or not paths <= set(cases)
        or "decision_required" in source.content
    ):
        raise ValueError("Unknown scenario path")
    # A graph ID proves routing. The approved scenario can still contain
    # conditions absent from every step. Encode only exact repetition.
    references = Counter(re.findall(r"\bREQ-\d+-SC-\d+\b", source.content))
    by_body: dict[str, str] = {}

    def compact(match: re.Match[str]) -> str:
        """Keep inherited scenario evidence with the approved requirement text."""
        key = match[1]
        if key not in paths or references[key] != 1:
            return match[0]
        heading, separator, body = match[0].partition("\n")
        if not separator or not body.strip():
            return match[0]
        owner = by_body.setdefault(body, key)
        if owner != key:
            return f"{heading}\nSame scenario details as {owner}.\n"
        # Some imported worksheets repeat the same block many times.
        # Retain its literal text and exact multiplicity.
        unit = body.rstrip("\n")
        if len(unit) >= 4096:
            period = (unit + unit).find(unit, 1, -1)
            if period > 0:
                count = len(unit) // period
                return f"{heading}\nRepeated {count} times: {unit[:period]}\n"
        return match[0]

    projected = FLOW_SCENARIO_SECTIONS.sub(compact, source.content)
    if len(projected) >= len(source.content):
        return source
    return replace(source, content=projected, cacheable=False, evidence_index=None)


def _catalog_slice(
    sources: tuple[AISource, ...],
    originals: tuple[AISource, ...],
    dependencies: set[str],
) -> tuple[AISource, ...]:
    """Keep every source referenced by the selected mapping, including shared inputs."""
    kind = "data_source_catalog"
    raw = [s for s in originals if s.category == kind]
    mappings = [s for s in originals if s.category == "data_mapping_feasibility"]
    catalog = [s for s in sources if s.category == kind]
    if (
        len(raw) != 1
        or len(mappings) != 1
        or len(catalog) != 1
        or raw[0].artifact_id != catalog[0].artifact_id
        or not isinstance(raw[0].content, str)
        or not isinstance(mappings[0].content, str)
        or not isinstance(catalog[0].content, str)
    ):
        return sources
    try:
        design = DataSourceCatalog.model_validate_json(raw[0].content)
        mapping = MappingFeasibilityDesign.model_validate_json(mappings[0].content)
    except ValidationError:
        return sources
    known = {s.source_id for s in design.sources}
    bound = {row.source_id for row in mapping.mappings}
    if len(known) != len(design.sources) or not bound <= known:
        return sources
    text = "\n".join(
        s.content for s in sources if s.category != kind and isinstance(s.content, str)
    )
    needed = set(re.findall(r"\bSRC-\d+\b", text)) | {
        key for key in dependencies if key.startswith("SRC-")
    }
    if not needed or not needed <= known:
        return sources
    needed.update(known - bound)
    needed.update(row.source_id for row in mapping.unmapped_fields)
    if not needed <= known:
        return sources
    # A question without an explicit source or an exact source name is shared.
    for question in design.unresolved_questions:
        cited = set(re.findall(r"\bSRC-\d+\b", question))
        cited.update(
            s.source_id
            for s in design.sources
            if s.name.casefold() in question.casefold()
        )
        if not cited or not cited <= known:
            return sources
        needed.update(cited)
    local_text = "\n".join(
        s.content
        for s in sources
        if s.category not in {kind, "context_package", "data_mapping_feasibility"}
        and isinstance(s.content, str)
    )
    for item in design.sources:
        if (
            item.gaps
            or item.name in local_text
            or (item.object_name and item.object_name in local_text)
        ):
            needed.add(item.source_id)
    # Keep transitive references in source descriptions and cross-source rules.
    pending = list(needed)
    by_id = {s.source_id: s for s in design.sources}
    while pending:
        linked = set(re.findall(r"\bSRC-\d+\b", by_id[pending.pop()].model_dump_json()))
        if not linked <= known:
            return sources
        pending.extend(linked - needed)
        needed.update(linked)
    if needed == known:
        return sources
    data = design.model_dump(mode="json")
    # Keep the catalog's ownership, availability and authority for every store.
    # Only the unrelated field dictionaries are omitted from this local request.
    for row in data["sources"]:
        if row["source_id"] not in needed:
            row["fields"] = "Outside this section. Use only the supplied mappings."
    sliced = replace(catalog[0], content=packed_evidence(data), cacheable=False)
    (sliced,) = flow_prompt_sources((sliced,))
    if len(sliced.content) >= len(catalog[0].content):
        return sources
    return tuple(sliced if s is catalog[0] else s for s in sources)


def flow_section_evidence(
    sources: tuple[AISource, ...],
    originals: tuple[AISource, ...],
    dependencies: set[str],
    *,
    references: set[str],
) -> tuple[AISource, ...]:
    """Scope only a known local dependency set. Global reviews use all evidence."""
    scoped = flow_mapping_evidence(sources, originals, dependencies)
    scoped = scope_context(
        scoped,
        owners={key for key in dependencies if key.startswith("REQ-")},
        references=references,
    )
    if scoped == sources:
        return sources
    return _catalog_slice(scoped, originals, dependencies)


def _share_field_metadata(source: AISource) -> AISource:
    """Share only identical attributes inside each packed store or entity."""
    if source.category == "data_source_catalog":
        key, schema = "sources", SourceField
    elif source.category == "data_mapping_feasibility":
        key, schema = "target_entities", TargetField
    else:
        return source
    if not isinstance(source.content, str):
        return source
    try:
        data = json.loads(source.content)
        table = data["evidence"][key]
        field_index = table["columns"].index("fields")
        for record in table["rows"]:
            fields = record[field_index]
            if not isinstance(fields, dict) or set(fields) != {"columns", "rows"}:
                continue
            columns, rows = fields["columns"], fields["rows"]
            if columns != list(schema.model_fields) or len(rows) < 2:
                continue
            values = [dict(zip(columns, row, strict=True)) for row in rows]
            for value in values:
                schema.model_validate(value, strict=True)
            shared = {
                name: values[0][name]
                for name in columns
                if name not in {"name", "business_meaning"}
                and all(v[name] == values[0][name] for v in values[1:])
            }
            if not shared:
                continue
            kept = [name for name in columns if name not in shared]
            projected = [[v[name] for name in kept] for v in values]
            if [
                shared | dict(zip(kept, row, strict=True)) for row in projected
            ] != values:
                return source
            record[field_index] = {"shared": shared, "columns": kept, "rows": projected}
        data["format"] += " Shared values in a fields table apply to every row."
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    except KeyError, ValueError, TypeError, IndexError, AttributeError, RecursionError:
        return source
    if len(text.encode()) >= len(source.content.encode()):
        return source
    return replace(source, content=text, cacheable=False, evidence_index=None)


def compact_section_evidence(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Group repeated labels on section copies after dependency selection."""
    grouped = design_writer_context(sources, sources, stage="flow")
    return tuple(map(_share_field_metadata, grouped))
