"""Validate graph references and ER constraints without choosing business content.

Validation checks diagram references, table schemas, key uniqueness and foreign-
key integrity. It does not invent domain rules or turn absent evidence into
successful checks.
"""

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.architecture_profile import (
    default_azure_services,
)
from core.v1.services.delivery_stages.fixture_links import fixture_link_warnings
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidence,
    ArchitectureReferenceIssues,
    ArchitectureView,
    CaseFixture,
    FixtureCount,
    FixtureFilter,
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
    issues = defaultdict(list)
    references = ArchitectureReferenceIssues(edges={}, requirements=[])
    all_ids = set()
    for view in output.views:
        if view.not_applicable is not None:
            if view.kind != "ai" or (
                view.nodes or view.edges or view.controls or view.assumptions
            ):
                issues["views"].append(
                    "Only an empty AI view can be marked not applicable."
                )
            issues["ai.not_applicable"].extend(
                _architecture_evidence_issues(
                    "No runtime AI",
                    view.not_applicable.evidence,
                    requirement_ids,
                    artifact_text,
                )
            )
            continue
        ids = {n.node_id for n in view.nodes}
        if not ids:
            issues[view.kind].append(
                "A diagram needs components or an explicit no-AI explanation."
            )
            continue
        if len(ids) != len(view.nodes):
            issues[view.kind].append(
                "Architecture node IDs must be unique within a view."
            )
        if ids & all_ids:
            issues["views"].append(
                "Architecture node IDs must be unique across both views."
            )
        all_ids.update(ids)
        for index, node in enumerate(view.nodes):
            errors = issues[f"{view.kind}.nodes[{index}]"]
            label = f"Architecture node {node.node_id}"
            if not all(
                value.strip()
                for value in (
                    node.node_id,
                    node.label,
                    node.responsibility,
                    node.technology,
                )
            ):
                issues[view.kind].append(
                    f"{label} needs a meaningful ID and description."
                )
            errors.extend(
                _architecture_evidence_issues(
                    label, node.evidence, requirement_ids, artifact_text
                )
            )
            if node.status is None:
                errors.append(
                    f"{label} needs an approved, proposed or unresolved status."
                )
        _check_connections(
            view, ids, requirement_ids, artifact_text, issues, references
        )
    stack_keys = set()
    for item in output.technology_stack:
        key = (item.layer, item.name.strip().casefold())
        if key in stack_keys or not set(item.component_ids) <= all_ids:
            issues["technology_stack"].append(
                f"{item.name}: List each technology once per layer and "
                "link it to existing components."
            )
        stack_keys.add(key)
    coverage = {r.requirement_id for r in output.coverage}
    coverage_structure_only = True
    references.requirements.extend(sorted(requirement_ids - coverage))
    if len(coverage) != len(output.coverage) or coverage != requirement_ids:
        issues["coverage"].append(
            "Account for every approved requirement exactly once. "
            f"Missing {sorted(requirement_ids - coverage)}. "
            f"Unexpected {sorted(coverage - requirement_ids)}. "
            f"Expected {len(requirement_ids)} rows, received {len(output.coverage)}."
        )
    for row in output.coverage:
        if row.representation == "design_note":
            if row.node_ids or not row.rationale.strip():
                coverage_structure_only = False
                issues["coverage"].append(
                    f"{row.requirement_id} needs a design note without node IDs."
                )
        elif not row.node_ids or not set(row.node_ids) <= all_ids:
            references.requirements.append(row.requirement_id)
            issues["coverage"].append(
                f"{row.requirement_id} must reference real architecture nodes."
            )
    if require_deployment:
        issues["deployment"].extend(_deployment_issues(output, artifact_text))
    problems = {key: values for key, values in issues.items() if values}
    if problems:
        report = {"architecture_errors": problems}
        if (
            (references.edges or references.requirements)
            and coverage_structure_only
            and len(coverage) == len(output.coverage)
            and coverage <= requirement_ids
            and problems.keys() <= {"coverage", *references.edges}
        ):
            report["reference_repairs"] = references.model_dump()
        invalid(json.dumps(report, ensure_ascii=False))


def _check_connections(
    view: ArchitectureView,
    ids: set[str],
    requirement_ids: set[str],
    artifact_text: Mapping[str, str],
    issues: defaultdict[str, list[str]],
    references: ArchitectureReferenceIssues,
) -> None:
    """Report every broken connection while walking only known endpoints."""
    neighbors = defaultdict(set)
    seen = set()
    for index, edge in enumerate(view.edges):
        errors = issues[f"{view.kind}.edges[{index}]"]
        key = (edge.source, edge.target, edge.label, edge.protocol)
        if key in seen:
            issues[view.kind].append(
                f"Remove duplicate architecture connections at edge {index}."
            )
        seen.add(key)
        if edge.source not in ids or edge.target not in ids:
            references.edges.setdefault(view.kind, []).append(index)
            issues[view.kind].append(f"Edge {index} must reference existing nodes.")
        else:
            neighbors[edge.source].add(edge.target)
            neighbors[edge.target].add(edge.source)
        if not edge.label.strip() or not edge.protocol.strip():
            issues[view.kind].append(f"Edge {index} needs a label and protocol.")
        label = f"Architecture connection {edge.source} to {edge.target}"
        errors.extend(
            _architecture_evidence_issues(
                label, edge.evidence, requirement_ids, artifact_text
            )
        )
        if edge.status is None:
            errors.append(f"{label} needs an approved, proposed or unresolved status.")
    connected = set()
    pending = [view.nodes[0].node_id]
    while pending:
        node = pending.pop()
        if node not in connected:
            connected.add(node)
            pending.extend(neighbors[node] - connected)
    if connected != ids:
        issues[view.kind].append(
            f"Connect these nodes to the main graph: {sorted(ids - connected)}. "
            f"Use patches.add_edges for the {view.kind} view. "
            f"The graph has {len(view.edges)} edges and needs at least {len(ids) - 1}."
        )


def _deployment_issues(
    output: ArchitectureDesign, artifacts: Mapping[str, str]
) -> list[str]:
    """Check the workspace's proposed deployment or the source of an override."""
    if output.deployment_override is not None:
        return _architecture_evidence_issues(
            "Deployment override", [output.deployment_override], set(), artifacts
        )

    infrastructure = next(
        view for view in output.views if view.kind == "infrastructure"
    )
    stack = {
        item.name.casefold(): item
        for item in output.technology_stack
        if item.layer == "azure"
    }
    missing = []
    for name in default_azure_services():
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
        return [
            "Complete the proposed Azure deployment in the infrastructure view and "
            "Azure technology inventory. Add a single node for each listed service and "
            "map it and its directly connected consumers in component_ids. Missing or "
            f"unmapped services: {', '.join(missing)}. Use a deployment override only "
            "when an exact quote from approved project evidence establishes it."
        ]
    return []


def _architecture_evidence_issues(
    label: str,
    evidence: Sequence[str | ArchitectureEvidence],
    requirement_ids: set[str],
    artifacts: Mapping[str, str],
) -> list[str]:
    """Check exact IDs and artifact quotes before semantic review."""
    if not evidence:
        return [f"{label} needs at least one approved evidence reference."]
    issues = []
    for item in evidence:
        reference_id = item if isinstance(item, str) else item.reference_id
        if reference_id in requirement_ids:
            if isinstance(item, ArchitectureEvidence) and item.quote is not None:
                issues.append(
                    f"{label} must omit the quote when citing {reference_id}."
                )
            continue
        if reference_id not in artifacts:
            issues.append(f"{label} cites unapproved evidence {reference_id!r}.")
            continue
        quote = (
            " ".join(item.quote.split())
            if isinstance(item, ArchitectureEvidence) and item.quote
            else ""
        )
        if not quote or quote not in artifacts[reference_id]:
            issues.append(f"{label} needs an exact quote from artifact {reference_id}.")
    return issues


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
            and all(f.matches(row[col]) for col, f in predicates)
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
                        column < len(row) and condition.matches(row[column])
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


_EXISTING_RECORDS = re.compile(
    r"(?im)^\s*-\s*[^\n:]+?\b(?:exists?|are prepared(?: for [^:\n]+)?)\s*:\s*([^\n]+)"
)
_RECORD_NAME = re.compile(
    r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b|"
    r"\b[a-zA-Z][\w]*(?:[-_][\w]+)+\b|"
    r"""["\x60]([^"\x60]+)["\x60]"""
)


def _record_modifier(token: re.Match[str]) -> bool:
    """Distinguish an attribute or session state from a named record."""
    name = token[0]
    if token[1] or "@" in name:
        return False
    before = token.string[: token.start()]
    after = token.string[token.end() :]
    if re.search(r"\b(?:named|called|id)\s+$", before, re.I):
        return False
    # An omitted field in a negative input is not an existing record to seed.
    # Keep explicit names, quoted IDs and email addresses on the strict path.
    if re.search(r"\bmissing\s+(?:the\s+)?$", before, re.I) and "_" in name:
        return True
    # Field assignments (e.g. opt_out = 1, primary_category = 'TERM_LIFE'),
    # table references ("email_logs row"), and clock offsets ("at T_NOW minus")
    # describe attributes, schemas, or test clocks rather than seeded records.
    if re.match(r"\s*=", after):
        return True
    if re.match(r"\s+rows?\b", after, re.I):
        return True
    if re.search(r"\b(?:at|from|after|before)\s+$", before, re.I) and re.match(
        r"\s+(?:minus|plus|[+-])\b", after, re.I
    ):
        return True
    if re.search(
        r"\b(?:whose|with|without|has|lacks|explicit)\s+$", before, re.I
    ) and re.match(
        r"\s+(?:permission|flag|attribute|field|setting|set to)\b", after, re.I
    ):
        return True
    return bool(
        re.fullmatch(r"(?:signed|logged)-(?:in|out)", name, re.I)
        and re.match(r"\s+(?:session|account|user)\b", after, re.I)
    )


_STRUCTURED_PREREQUISITES = re.compile(
    r"(?im)^\s*-\s*\*\*Prerequisite records:\*\*\s*(\[[^\n]*\])\s*$"
)


def named_preconditions(case_text: str) -> set[str]:
    """Read structured prerequisite IDs first; fall back to prose for legacy cases."""
    structured = _STRUCTURED_PREREQUISITES.search(case_text)
    if structured:
        try:
            parsed = json.loads(structured[1])
        except ValueError:
            parsed = None
        if isinstance(parsed, list) and all(isinstance(v, str) for v in parsed):
            return {v.strip() for v in parsed if v.strip()}
    match = _PRECONDITIONS.search(case_text)
    if not match:
        return set()
    names = set()
    for listing in _EXISTING_RECORDS.findall(match[1]):
        # Parentheses describe owners and attributes, not additional column IDs.
        for token in _RECORD_NAME.finditer(listing):
            if _record_modifier(token):
                continue
            name = token[1] or token[0]
            prefix = listing[: token.start()]
            if (
                prefix.count("(") == prefix.count(")")
                or "@" in name
                or re.search(r"\bnamed\s+\w+\s+$", prefix, re.I)
                or re.search(r"\b(?:created by|assigned to|owned by)\s+$", prefix, re.I)
            ):
                names.add(name)
    return names


def shared_fixture_keys(
    cases: Mapping[str, str], dataset: SyntheticDataset, model: EntityRelationshipDesign
) -> dict[str, list[str]]:
    """Locate repeated exact catalog keys without treating mentions as requirements."""
    fields = {
        entity.entity_id: [f.name for f in entity.fields if f.primary_key]
        for entity in model.entities
    }
    keys = set()
    for table in dataset.tables:
        primary = fields[table.entity_id]
        if len(primary) == 1:
            column = table.columns.index(primary[0])
            keys.update(
                row[column] for row in table.rows if isinstance(row[column], str)
            )
    owners = defaultdict(list)
    for case_id, text in cases.items():
        if section := _PRECONDITIONS.search(text):
            names = {
                token[1] or token[0]
                for token in _RECORD_NAME.finditer(section[1])
                if not _record_modifier(token)
                and not re.match(r"\s+set to\b", section[1][token.end() :], re.I)
            }
            for name in sorted(names & keys):
                owners[name].append(case_id)
    return {name: ids for name, ids in owners.items() if len(ids) > 1}


def _missing_named_records(
    required: set[str], item: CaseFixture, tables: dict[str, SyntheticTable]
) -> set[str]:
    """Check what the case actually loads. A prose setup is not a stored record."""
    if not required:
        return set()
    records = (
        (row for table in tables.values() for row in table.rows)
        if item.seed_mode == "shared"
        else (
            tables[ref.entity_id].rows[ref.row - 1]
            for ref in item.rows
            if ref.entity_id in tables and ref.row <= len(tables[ref.entity_id].rows)
        )
    )
    stored = {value for row in records for value in row if isinstance(value, str)}
    return required - stored


def named_record_error(test_id: str, missing: set[str]) -> str:
    """Use the same repair evidence during generation, approval and Build."""
    return (
        f"{test_id} must seed named prerequisite records: "
        + ", ".join(sorted(missing))
        + ". Include the corresponding rows, parents and approved attributes. "
        "Runtime instructions alone cannot establish an existing record."
    )


def missing_named_prerequisites(
    output: SyntheticDataset, cases: Mapping[str, str]
) -> dict[str, str]:
    """Check the actual rows selected by each case before its first review."""
    tables = {table.entity_id: table for table in output.tables}
    errors = {}
    for item in output.scenario_coverage:
        if not isinstance(item, CaseFixture) or item.test_id not in cases:
            continue
        names = named_preconditions(cases[item.test_id])
        if missing := _missing_named_records(names, item, tables):
            errors[item.test_id] = named_record_error(item.test_id, missing)
    return errors


def validate_fixture_coverage(
    output: SyntheticDataset,
    tests: set[str] | Mapping[str, str],
    *,
    approved_totals: Mapping[str, Sequence[FixtureCount]] | None = None,
    uploaded: bool = False,
) -> None:
    """Bind each disposition to the approved cases and actual rows."""
    tables = {table.entity_id: table for table in output.tables}
    errors = []
    seen = set()
    mock_setups = defaultdict(lambda: defaultdict(list))
    if uploaded:
        if output.origin != "uploaded" or not re.fullmatch(
            r"[0-9a-f]{64}", output.source_sha256 or ""
        ):
            invalid("Uploaded fixtures need their original source checksum.")
    elif output.origin != "generated" or output.source_sha256 is not None:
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
        for query in item.read_scope or ():
            table = tables.get(query.entity_id)
            if table is None or any(
                f.column not in table.columns for f in query.filters
            ):
                errors.append(
                    f"{item.test_id} reads an unknown table or filter column."
                )
            elif item.disposition != "fixture":
                errors.append(
                    f"{item.test_id} cannot declare queries without a fixture."
                )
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
        named = named_preconditions(case_text or "")
        if missing_names := _missing_named_records(named, item, tables):
            errors.append(named_record_error(item.test_id, missing_names))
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
        columns = set(table.columns)
        if len(table.columns) != len(columns) or columns != fields.keys():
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
        unavailable = False
        for entity, index in sorted(selected):
            table = tables.get(entity)
            if table is not None and index <= len(table.rows):
                continue
            unavailable = True
            errors.append(
                {
                    "test_id": case.test_id,
                    "table": entity,
                    "row": index,
                    "message": (
                        "Isolated setup cites an unavailable row. "
                        f"Current row_count={len(table.rows)}."
                        if table is not None
                        else "Isolated setup cites an unavailable table."
                    ),
                }
            )
        if unavailable:
            continue
        # A repair addresses the original table, not positions in the isolated subset.
        positions = defaultdict(list)
        for entity, index in sorted(selected):
            positions[entity].append(index)
        fixture = output.model_copy(
            update={
                "scenario_coverage": [],
                "tables": [
                    table.model_copy(
                        update={
                            "rows": [
                                table.rows[i - 1] for i in positions[table.entity_id]
                            ]
                        }
                    )
                    for table in output.tables
                ],
            }
        )
        report = validate_dataset(fixture, model)
        checks += report["checks"]
        # An isolated case can pull an obsolete parent back in through another
        # record. Show conflicting paths to the repair writer before review.
        # The link checker expects complete columns and well-formed rows.
        missing_child = next(
            (e for e in report["errors"] if e.get("child_table")), None
        )
        if missing_child and all(
            e.get("parent_table") or e.get("child_table") for e in report["errors"]
        ):
            warnings = fixture_link_warnings(
                fixture, model, catalog_positions=positions
            )
            if warnings:
                missing_child["message"] += " Check linked records. " + " ".join(
                    warnings
                )
        for error in report["errors"]:
            if error.get("row"):
                error["row"] = positions[error["table"]][error["row"] - 1]
            errors.append({**error, "test_id": case.test_id})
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
        target = values.get((relation.from_entity_id, relation.from_field), set())
        if child and relation.to_field in child.columns:
            position = child.columns.index(relation.to_field)
            for index, row in enumerate(child.rows, 1):
                if position >= len(row):
                    continue
                value = row[position]
                checks += 1
                token = json.dumps(value, sort_keys=True)
                if value is not None and token not in target:
                    errors.append(
                        {
                            "table": child.entity_id,
                            "row": index,
                            "field": relation.to_field,
                            "parent_table": relation.from_entity_id,
                            "message": (
                                f"Foreign key has no referenced parent value: {token}. "
                                f"Required parent: {relation.from_entity_id}."
                                f"{relation.from_field}."
                            ),
                        }
                    )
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
        checks += len(source)

        if relation.to_minimum == 1:
            checks += len(target)
            errors.extend(
                {
                    "table": relation.from_entity_id,
                    "row": None,
                    "field": relation.from_field,
                    "child_table": relation.to_entity_id,
                    "message": (
                        f"Parent value requires a related record: {missing}. "
                        f"Required child: {relation.to_entity_id}."
                        f"{relation.to_field}."
                    ),
                }
                for missing in sorted(target - source)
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
        elif kind in {"datetime", "timestamp", "timestamptz", "timestamp_utc"}:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if kind == "timestamp_utc" and parsed.utcoffset() != timedelta(0):
                return False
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
