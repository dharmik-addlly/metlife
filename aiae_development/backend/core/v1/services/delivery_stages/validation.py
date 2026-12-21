"""Validate graph references and ER constraints without choosing business content.

Validation checks diagram references, table schemas, key uniqueness and foreign-
key integrity. It does not invent domain rules or turn absent evidence into
successful checks.
"""

import json
import operator
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.architecture_profile import (
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    CaseFixture,
    FixtureCount,
    FixtureFilter,
    FixtureValue,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.prototype.validation import invalid


def validate_architecture(
    output: ArchitectureDesign,
    requirement_ids: set[str],
    artifacts: Mapping[str, str] | None = None,
    *,
    require_deployment: bool = False,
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
    stack_keys = set()
    for item in output.technology_stack:
        key = (item.layer, item.name.strip().casefold())
        if key in stack_keys or not set(item.component_ids) <= all_ids:
            invalid(
                "List each technology once per layer and "
                "link it to existing components."
            )
        stack_keys.add(key)
    coverage = [r.requirement_id for r in output.coverage]
    if len(set(coverage)) != len(coverage) or set(coverage) != requirement_ids:
        invalid("Account for every approved requirement exactly once.")
    for row in output.coverage:
        if row.representation == "design_note":
            if row.node_ids or not row.rationale.strip():
                invalid(f"{row.requirement_id} needs a design note without node IDs.")
        elif not row.node_ids or not set(row.node_ids) <= all_ids:
            invalid(f"{row.requirement_id} must reference real architecture nodes.")
    if require_deployment:
        _validate_deployment(output, artifact_text)


def _validate_deployment(
    output: ArchitectureDesign, artifacts: Mapping[str, str]
) -> None:
    """Check the workspace's proposed deployment or the source of an override."""
    if output.deployment_override is not None:
        _validate_architecture_evidence(
            "Deployment override", [output.deployment_override], set(), artifacts
        )
        return

    infrastructure = next(
        view for view in output.views if view.kind == "infrastructure"
    )
    stack = {
        item.name.casefold(): item
        for item in output.technology_stack
        if item.layer == "azure"
    }
    _, _, services = workspace_architecture_policy().partition(
        "\n### Default Azure services\n"
    )
    baseline = services.partition("\n### ")[0].strip()
    if not baseline:
        raise RuntimeError(
            "The architecture prompt is missing its default Azure services."
        )
    missing = []
    for entry in baseline.splitlines():
        name = entry.removeprefix("- ")
        item = stack.get(name.casefold())
        nodes = [
            node
            for node in infrastructure.nodes
            if node.label.casefold() == name.casefold()
        ]
        if item is None or len(nodes) != 1:
            missing.append(name)
            continue
        resource_id = nodes[0].node_id
        consumers = set(item.component_ids) - {resource_id}
        neighbors = {
            edge.target if edge.source == resource_id else edge.source
            for edge in infrastructure.edges
            if resource_id in (edge.source, edge.target)
        }
        if (
            resource_id not in item.component_ids
            or not consumers
            or not consumers <= neighbors
        ):
            missing.append(name)
    if missing:
        invalid(
            "Complete the proposed Azure deployment in the infrastructure view and "
            "Azure technology inventory. Add a single node for each listed service and "
            "map it and its directly connected consumers in component_ids. Missing or "
            f"unmapped services: {', '.join(missing)}. Use a deployment override only "
            "when an exact quote from approved project evidence establishes it."
        )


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


def _matches_count_filter(cell: FixtureValue, condition: FixtureFilter) -> bool:
    """Evaluate one count predicate against a typed fixture cell."""
    value = condition.value
    if condition.operator in {"eq", "ne"}:
        equal = isinstance(cell, bool) == isinstance(value, bool) and cell == value
        return equal if condition.operator == "eq" else not equal
    if cell is None:
        return False
    compare = {
        "lt": operator.lt,
        "le": operator.le,
        "gt": operator.gt,
        "ge": operator.ge,
    }[condition.operator]
    if type(cell) in (int, float) and type(value) in (int, float):
        return compare(cell, value)
    if isinstance(cell, str) and isinstance(value, str):
        # Accept explicit ISO dates/timestamps, including unequal UTC offsets.
        return compare(datetime.fromisoformat(cell), datetime.fromisoformat(value))
    raise ValueError("Ordered filters require numbers or ISO dates of the same kind.")


def _fixture_count_error(
    test_id: str,
    check: FixtureCount,
    table: SyntheticTable | None,
    case_text: str | None,
    selected_rows: set[int] | None,
) -> str | None:
    """Check the quoted prerequisite against the matching rows in its entity."""
    label = f"{test_id} {check.entity_id} count for {check.evidence_quote!r}"
    if case_text is not None and check.evidence_quote not in case_text:
        source = _PRECONDITIONS.search(case_text)
        approved = (
            [
                line.strip().removeprefix("- ")
                for line in source[1].splitlines()
                if line.strip()
            ]
            if source
            else []
        )
        return (
            f"{label}: quote an exact prerequisite from this case. "
            f"Approved text: {approved[:5]}."
        )
    if table is None:
        return f"{label}: unknown entity."
    if unknown := sorted({f.column for f in check.filters} - set(table.columns)):
        return (
            f"{label}: unknown filter columns {unknown}. "
            f"Use approved column names for {check.entity_id}: {table.columns}."
        )
    # Select the population before interpreting dates or numbers inside it.
    # Other cases can intentionally seed malformed values for negative tests.
    ordered = sorted(check.filters, key=lambda f: f.operator not in {"eq", "ne"})
    predicates = [(table.columns.index(f.column), f) for f in ordered]
    try:
        matches = [
            index
            for index, row in enumerate(table.rows, 1)
            if (selected_rows is None or index in selected_rows)
            and all(_matches_count_filter(row[col], f) for col, f in predicates)
        ]
    except TypeError, ValueError:
        return f"{label}: use comparable numbers or timezone-consistent ISO dates."
    if len(matches) != check.expected:
        seed = "shared" if selected_rows is None else "isolated"
        if not check.filters:
            guidance = (
                "Correct the full population loaded for this case. Do not filter "
                "it to the records visible to one actor."
            )
        elif selected_rows is None:
            guidance = (
                "Use a dedicated scope or, if the case permits independent setup, "
                "an isolated seed with the intended rows and related records."
            )
        else:
            guidance = "Correct this case's selected rows and retain related records."
            if len(matches) < check.expected and len(ordered) == 1:
                condition = ordered[0]
                if condition.operator == "eq":
                    column = table.columns.index(condition.column)
                    available = sum(
                        column < len(row)
                        and _matches_count_filter(row[column], condition)
                        for row in table.rows
                    )
                    if available < check.expected:
                        guidance = (
                            f"{check.entity_id} has only {available} matching rows. "
                            f"Append {check.expected - available} matching rows for "
                            "this case and preserve existing rows."
                        )
        return (
            f"{label}: expected {check.expected}, found {len(matches)} in the {seed} "
            f"seed (first matching dataset row numbers: {matches[:8]}). {guidance} "
            "If the prerequisite does not specify an exact count, remove the "
            "unsupported count check and retain the fixture data it actually requires."
        )
    return None


_PRECONDITIONS = re.compile(r"(?ms)^- \*\*Preconditions:\*\*(.*?)(?=^- \*\*|\Z)")
_EMPTY_DATABASE = re.compile(
    r"\b(?:database|data store|datastore)\s+(?:is|starts|must be)\s+"
    r"(?:freshly initialized and )?(?:empty|unpopulated)\b",
    re.IGNORECASE,
)
_MOCK_SETUP = re.compile(
    r"(?mi)^-\s*(mock [^\r\n]+?)\s+is\s+(?:available and\s+)?configured to ([^\r\n]+)"
)
_MOCK_OUTCOME = re.compile(r"\b(?:success|succeed|failure|fail)\b", re.IGNORECASE)
_QUANTITY = r"\d+ [^\W\d_]+(?:[ -][^\W\d_]+)*"
_BREAKDOWN = re.compile(
    rf"\b({_QUANTITY}),? (?:comprising|consisting of|including|made up of) "
    r"([^.;\n]+)",
    re.IGNORECASE,
)
_DATABASE_TOTAL = re.compile(
    r"a total of (\d+) ([\w -]+?) exists? "
    r"(?:across all users )?in the (?:application )?database\.?",
    re.IGNORECASE,
)


def approved_fixture_totals(
    tests: Mapping[str, str], entity_names: Mapping[str, str]
) -> dict[str, list[FixtureCount]]:
    """Bind explicit database-wide totals to an unambiguous approved entity."""
    totals: dict[str, list[FixtureCount]] = {}
    for test_id, text in tests.items():
        if not (section := _PRECONDITIONS.search(text)):
            continue
        for line in section[1].splitlines():
            quote = line.strip().removeprefix("- ")
            if not (match := _DATABASE_TOTAL.fullmatch(quote)):
                continue
            amount, noun = match.groups()
            entities = [
                identity
                for identity, name in entity_names.items()
                if noun.casefold() in {name.casefold(), name.casefold() + "s"}
            ]
            if len(entities) == 1:
                totals.setdefault(test_id, []).append(
                    FixtureCount(
                        evidence_quote=quote,
                        entity_id=entities[0],
                        expected=int(amount),
                        filters=[],
                    )
                )
    return totals


def _quotes_quantity(check: FixtureCount, phrase: str) -> bool:
    """Check that the evidence includes the stated quantity and its label."""
    return check.expected == int(phrase.split()[0]) and bool(
        re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", check.evidence_quote)
    )


def _uncovered_parts(
    parts: list[str],
    parent: FixtureCount,
    checks: list[FixtureCount],
) -> list[str]:
    """Find categories without a distinct count check inside the parent population."""
    scope = {f.model_dump_json() for f in parent.filters}
    candidates = [
        {
            predicates
            for c in checks
            if c.entity_id == parent.entity_id and _quotes_quantity(c, part)
            if scope < (predicates := frozenset(f.model_dump_json() for f in c.filters))
        }
        for part in parts
    ]
    # Several checks may quote the same sentence and have the same count.
    # Find a distinct predicate set per part regardless of the model's ordering.
    assigned: dict[frozenset[str], int] = {}

    def match(index: int, visited: set[frozenset[str]]) -> bool:
        """Assign a predicate set, reassigning earlier matches if needed."""
        for predicates in candidates[index] - visited:
            visited.add(predicates)
            if predicates not in assigned or match(assigned[predicates], visited):
                assigned[predicates] = index
                return True
        return False

    return [part for index, part in enumerate(parts) if not match(index, set())]


def _compact_categories(
    parts: list[str], table: SyntheticTable
) -> tuple[str, dict[str, str]] | None:
    """Find one column and resolve labels to its exact stored values."""
    labels = {part.split(" ", 1)[1].casefold() for part in parts}
    if len(labels) != len(parts):
        return None
    matches = []
    for index, name in enumerate(table.columns):
        values = {
            row[index]
            for row in table.rows
            if index < len(row)
            and isinstance(row[index], str)
            and row[index].casefold() in labels
        }
        by_label = {value.casefold(): value for value in values}
        if labels == by_label.keys() and len(values) == len(labels):
            matches.append((name, by_label))
    return matches[0] if len(matches) == 1 else None


def _breakdown_errors(
    item: CaseFixture,
    case_text: str,
    tables: Mapping[str, SyntheticTable],
    selected_by_entity: Mapping[str, set[int]] | None,
) -> list[str]:
    """Require separate, scoped checks for explicit total-and-category seed counts."""
    preconditions = _PRECONDITIONS.search(case_text)
    if not preconditions or not item.rows:
        return []
    errors = []
    for match in _BREAKDOWN.finditer(preconditions[1]):
        total, enumeration = match.groups()
        parts = re.split(r",\s*(?:and\s+)?|\s+and\s+(?=\d)", enumeration)
        if len(parts) < 2 or not all(re.fullmatch(_QUANTITY, p) for p in parts):
            continue
        if sum(int(p.split()[0]) for p in parts) != int(total.split()[0]):
            continue
        unit = total.split()[-1].casefold().removesuffix("s")
        repeats_unit = all(
            re.search(rf"\b{re.escape(unit)}s?\b", p, re.I) for p in parts
        )
        parents = [c for c in item.count_checks if _quotes_quantity(c, total)]
        if not parents:
            # A standalone numeric prerequisite declares its own total. In prose
            # a quantity can instead be an example, capacity or optional limit.
            # For prose, enforce subtotals once an exact total is claimed.
            line_prefix = preconditions[1][: match.start()].rsplit("\n", 1)[-1]
            if repeats_unit and line_prefix.strip() in {"", "-", "*"}:
                errors.append(
                    f"{item.test_id}: add a scoped count check for {total!r}."
                )
            continue
        candidates = []
        for parent in parents:
            table = tables.get(parent.entity_id)
            category = (
                _compact_categories(parts, table)
                if not repeats_unit and table
                else None
            )
            if category and table is not None:
                column, values = category
                issues = []
                for part in parts:
                    amount, label = part.split(" ", 1)
                    subtotal = FixtureCount(
                        entity_id=parent.entity_id,
                        evidence_quote=part,
                        expected=int(amount),
                        filters=[
                            *parent.filters,
                            FixtureFilter(
                                column=column,
                                operator="eq",
                                value=values[label.casefold()],
                            ),
                        ],
                    )
                    if issue := _fixture_count_error(
                        item.test_id,
                        subtotal,
                        table,
                        case_text,
                        selected_by_entity.get(parent.entity_id, set())
                        if selected_by_entity is not None
                        else None,
                    ):
                        issues.append(issue)
                candidates.append(issues)
            elif repeats_unit:
                missing = _uncovered_parts(parts, parent, item.count_checks)
                candidates.append(
                    [
                        f"{item.test_id}: add separate count checks within the scope "
                        f"of {total!r} for: {', '.join(missing)}."
                    ]
                    if missing
                    else []
                )
        if candidates:
            errors.extend(min(candidates, key=len))
    return errors


def validate_fixture_coverage(
    output: SyntheticDataset,
    tests: set[str] | Mapping[str, str],
    *,
    approved_totals: Mapping[str, Sequence[FixtureCount]] | None = None,
) -> None:
    """Bind each generated disposition to the approved cases and actual rows."""
    tables = {table.entity_id: table for table in output.tables}
    errors = []
    seen = set()
    mock_setups = defaultdict(lambda: defaultdict(list))
    if output.origin != "generated" or output.source_sha256 is not None:
        invalid("Generated fixtures must not claim an upload or upload checksum.")
    for item in output.scenario_coverage:
        if not isinstance(item, CaseFixture):
            errors.append("Use test_id, rows and execution_input in scenario_coverage.")
            continue
        if item.test_id in seen or item.test_id not in tests:
            errors.append(
                f"Use one fixture entry per supplied case, not {item.test_id}."
            )
            continue
        seen.add(item.test_id)
        has_execution_input = item.execution_input is not None
        case_text = tests[item.test_id] if isinstance(tests, Mapping) else None
        prerequisites = _PRECONDITIONS.search(case_text or "")
        if (
            prerequisites
            and _EMPTY_DATABASE.search(prerequisites[1])
            and item.disposition != "blocked"
            and (
                item.disposition != "fixture"
                or item.seed_mode != "isolated"
                or item.rows
            )
        ):
            errors.append(
                f"{item.test_id} requires an empty isolated seed. Use fixture with "
                "seed_mode=isolated, rows=[], and the approved runtime setup."
            )
        global_counts = (approved_totals or {}).get(item.test_id, ())
        if item.disposition != "fixture":
            if (
                item.rows
                or item.count_checks
                or has_execution_input
                or not (item.reason or "").strip()
            ):
                errors.append(
                    f"{item.test_id} needs only a reason for {item.disposition}. "
                    "If setup is needed, use fixture and describe the execution input."
                )
            if global_counts and item.disposition == "no_data":
                errors.append(
                    f"{item.test_id} has an approved stored dataset prerequisite, "
                    "not no-data."
                )
            continue
        if not item.has_setup:
            errors.append(
                f"{item.test_id} needs a stored row or a concrete execution input."
            )
        rows = {(row.entity_id, row.row) for row in item.rows}
        if prerequisites:
            mocks = _MOCK_SETUP.findall(prerequisites[1])
            if len(mocks) == 1:
                service, configured = mocks[0]
                profile = tuple(
                    "success" if outcome.casefold().startswith("succ") else "failure"
                    for outcome in _MOCK_OUTCOME.findall(configured)
                )
                if profile:
                    setup = (
                        service.casefold(),
                        item.seed_mode,
                        frozenset(rows),
                        (item.execution_input or "").strip(),
                    )
                    mock_setups[setup][profile].append(item.test_id)
        if len(rows) != len(item.rows):
            errors.append(f"{item.test_id} cites the same fixture row more than once.")
        for entity, row in rows:
            if entity not in tables or row > len(tables[entity].rows):
                errors.append(
                    f"{item.test_id} cites unavailable fixture row {entity} #{row}."
                )

        selected_by_entity: dict[str, set[int]] = {}
        if item.seed_mode == "isolated":
            for entity, row in rows:
                selected_by_entity.setdefault(entity, set()).add(row)
        if case_text:
            errors.extend(
                _breakdown_errors(
                    item,
                    case_text,
                    tables,
                    selected_by_entity if item.seed_mode == "isolated" else None,
                )
            )
        seen_checks = set()
        for check in (*global_counts, *item.count_checks):
            if (key := check.model_dump_json()) in seen_checks:
                continue
            seen_checks.add(key)
            error = _fixture_count_error(
                item.test_id,
                check,
                tables.get(check.entity_id),
                case_text,
                selected_by_entity.get(check.entity_id, set())
                if item.seed_mode == "isolated"
                else None,
            )
            if error:
                errors.append(error)
    if missing := sorted(set(tests) - seen):
        errors.append("Missing fixture dispositions for " + ", ".join(missing) + ".")
    for profiles in mock_setups.values():
        if len(profiles) > 1:
            case_ids = sorted(
                test_id for group in profiles.values() for test_id in group
            )
            errors.append(
                f"{', '.join(case_ids)} require different mock outcomes but share the "
                "same seed and runtime setup. Supply each case's approved "
                "response sequence."
            )
    if errors:
        invalid("\n".join(dict.fromkeys(errors)))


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
    # Each isolated case is a separate database snapshot. Check non-primary
    # uniqueness on each snapshot below.
    isolated_catalog = bool(output.scenario_coverage) and all(
        isinstance(case, CaseFixture) and case.seed_mode == "isolated"
        for case in output.scenario_coverage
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
            if (f.unique and not isolated_catalog)
            or (f.primary_key and len(primary) == 1)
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
    for case in output.scenario_coverage:
        if not isinstance(case, CaseFixture) or case.seed_mode != "isolated":
            continue
        selected = {(row.entity_id, row.row) for row in case.rows}
        if any(
            entity not in tables or index > len(tables[entity].rows)
            for entity, index in selected
        ):
            errors.append(
                {
                    "test_id": case.test_id,
                    "message": "Isolated setup cites an unavailable row.",
                }
            )
            continue
        fixture = output.model_copy(
            update={
                "scenario_coverage": [],
                "tables": [
                    table.model_copy(
                        update={
                            "rows": [
                                row
                                for index, row in enumerate(table.rows, 1)
                                if (table.entity_id, index) in selected
                            ]
                        }
                    )
                    for table in output.tables
                ],
            }
        )
        report = validate_dataset(fixture, model)
        checks += report["checks"]
        errors.extend({**error, "test_id": case.test_id} for error in report["errors"])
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
