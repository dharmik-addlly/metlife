"""Apply targeted corrections to reviewed synthetic test fixtures.

Revision requests identify the affected rows and cases. Isolated cases include
referenced parent rows from the approved dataset to preserve their relationships.
"""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta

from pydantic import Field, ValidationError
from pydantic.json_schema import SkipJsonSchema

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.evidence import design_prompt_sources
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    MAX_DATASET_ROWS_PER_TABLE,
    CaseFixture,
    FixtureCount,
    FixtureRow,
    FixtureValue,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    executable_cases,
    scope_scenarios,
)
from core.v1.services.requirements.case_baseline import (
    case_requirement_links,
    case_sections,
)
from utils.v1.errors import ProviderUnavailableError

_INPUT_ACTION = re.compile(
    r"^(?:fill|enter|select|set|provide)\b|^(?:submit|create)\b.*\bwith\b", re.I
)
_QUOTED_VALUE = re.compile(r"(?<!\w)(?:'[^'\n]+'|\"[^\"\n]+\")")
_BLANK_INPUT = re.compile(r"^leave\b.*\b(?:blank|empty|unselected)\b", re.I)
_TEST_ID = re.compile(r"\bTC-\d{3,}\b")
_INVALID_PATCH = "The fixture patch was not applied. "


class InvalidFixtureRevisionError(ProviderUnavailableError):
    """Retain the original issue when a proposed edit could not be applied."""

    def __init__(self, detail: str) -> None:
        """Retain the rejected fixture edit details for the next repair."""
        super().__init__("provider_invalid_response")
        self.detail = _INVALID_PATCH + detail


def normalize_fixture_blanks(
    dataset: SyntheticDataset, model: EntityRelationshipDesign
) -> None:
    """Decode empty placeholders only where the generated seed cannot store ''."""
    if dataset.origin != "generated":
        return
    tables = {t.entity_id: t for t in dataset.tables}
    optional_links = set()
    protected = set()
    for link in model.relationships:
        if link.status != "supported" or link.cardinality not in {
            "one_to_one",
            "one_to_many",
        }:
            continue
        key = (link.to_entity_id, link.to_field)
        parent = tables.get(link.from_entity_id)
        optional = (
            link.from_minimum == 0
            if link.from_minimum is not None
            else link.required is False
        )
        if not optional or not parent or link.from_field not in parent.columns:
            protected.add(key)
            continue
        index = parent.columns.index(link.from_field)
        if any(index >= len(row) or row[index] == "" for row in parent.rows):
            protected.add(key)
        else:
            optional_links.add(key)

    for entity in model.entities:
        table = tables.get(entity.entity_id)
        if not table:
            continue
        for field in entity.fields:
            key = (entity.entity_id, field.name)
            if field.required is not False or field.primary_key or key in protected:
                continue
            kind = re.split(r"[\s(]", field.data_type.strip().lower())[0]
            if key not in optional_links and kind not in {
                "int",
                "integer",
                "bigint",
                "smallint",
                "serial",
                "bigserial",
                "numeric",
                "decimal",
                "float",
                "double",
                "real",
                "number",
                "boolean",
                "bool",
                "uuid",
                "date",
                "datetime",
                "timestamp",
                "timestamptz",
                "timestamp_utc",
                "json",
                "jsonb",
                "object",
                "array",
            }:
                continue
            if field.name in table.columns:
                index = table.columns.index(field.name)
                for row in table.rows:
                    if index < len(row) and row[index] == "":
                        row[index] = None


def fixture_errors(errors: list[dict]) -> str:
    """Report each distinct constraint once with the original row numbers."""
    groups = defaultdict(list)
    global_errors = set()
    for error in errors:
        row = error.get("row")
        defect = (
            error.get("table"),
            error.get("field"),
            error["message"],
            error.get("parent_table"),
        )
        if error.get("test_id") is None:
            global_errors.add((defect, row))
        elif (defect, row) in global_errors:
            continue
        key = (*defect, error.get("test_id"))
        if row is not None:
            groups[key].append(row)
        else:
            groups.setdefault(key, [])
    return json.dumps(
        [
            {
                "table": table,
                "field": field,
                "message": message,
                "rows": rows,
                "test_id": test_id,
                **({"parent_table": parent} if parent else {}),
            }
            for (table, field, message, parent, test_id), rows in groups.items()
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def restore_explicit_fixture_inputs(
    dataset: SyntheticDataset, approved_cases: Mapping[str, str]
) -> None:
    """Copy concrete input steps from approved cases when fixture setup is empty."""
    present = set()
    for case in dataset.scenario_coverage:
        if not isinstance(case, CaseFixture):
            continue
        present.add(case.test_id)
        if case.disposition == "fixture" and not case.has_setup:
            case.execution_input = _explicit_input(approved_cases.get(case.test_id, ""))
    for test_id in sorted(approved_cases.keys() - present):
        if execution_input := _explicit_input(approved_cases[test_id]):
            dataset.scenario_coverage.append(
                CaseFixture(test_id=test_id, rows=[], execution_input=execution_input)
            )


def predictable_fixture(
    model: EntityRelationshipDesign,
    cases: dict[str, str],
    totals: dict[str, list[FixtureCount]],
) -> SyntheticDataset | None:
    """Materialize empty setups and plain integer-key populations without a writer."""
    if not cases:
        return None
    tables = {
        entity.entity_id: SyntheticTable(
            entity_id=entity.entity_id,
            columns=[field.name for field in entity.fields],
            rows=[],
            record_count_rationale="Approved isolated case prerequisites.",
        )
        for entity in model.entities
    }
    key_only = {
        entity.entity_id
        for entity in model.entities
        if len(entity.fields) == 1
        and entity.fields[0].primary_key
        and entity.fields[0].data_type.casefold() in {"int", "integer"}
        and not entity.unique_rules
    }
    structured = []
    for test_id, body in cases.items():
        _, start, tail = body.partition("- **Preconditions:**\n")
        lines = [
            line.removeprefix("- ").strip()
            for line in tail.partition("\n- **")[0].splitlines()
            if line.strip()
        ]
        if not start or not lines:
            return None
        checks = totals.get(test_id, [])
        counts = {c.entity_id: c.expected for c in checks}
        if len(checks) != len(counts) or any(
            c.filters or c.expected > MAX_DATASET_ROWS_PER_TABLE for c in checks
        ):
            return None
        # Mixed or implicit setup can imply permissions, relationships or eligibility;
        # send it to the fixture writer and the independent reviewer.
        empty = len(lines) == 1 and re.fullmatch(
            r"(?:The )?(?:database|data store) (?:is|starts) (?:empty|unpopulated)\.?",
            lines[0],
            re.I,
        )
        if not empty and (
            not counts
            or set(lines) != {c.evidence_quote for c in checks}
            or not counts.keys() <= key_only
            or model.relationships
        ):
            return None
        rows = []
        for entity_id, total in counts.items():
            table = tables[entity_id]
            table.rows.extend([[i] for i in range(len(table.rows) + 1, total + 1)])
            rows.extend(
                FixtureRow(entity_id=entity_id, row=i) for i in range(1, total + 1)
            )
        execution_input = _explicit_input(body)
        if not rows and not execution_input:
            return None
        structured.append(
            CaseFixture(
                test_id=test_id,
                seed_mode="isolated",
                rows=rows,
                execution_input=execution_input,
                count_checks=checks,
            )
        )
    return SyntheticDataset(
        title="Approved test fixtures",
        tables=list(tables.values()),
        scenario_coverage=structured,
        limitations=[],
    )


def _explicit_input(case_text: str) -> str | None:
    """Use literal values from action steps and preserve intentional omissions."""
    _, marker, steps = case_text.partition("\n- **Steps:**\n")
    if not marker:
        return None
    actions = re.findall(r"(?m)^\d+\.\s+(.+)$", steps.partition("\n- **")[0])
    explicit = {
        step
        for step in actions
        if _INPUT_ACTION.search(step) and _QUOTED_VALUE.search(step)
    }
    if not explicit:
        return None
    return "\n".join(
        step for step in actions if step in explicit or _BLANK_INPUT.search(step)
    )


def reconcile_isolated_fixture_counts(
    dataset: SyntheticDataset,
    approved_cases: Mapping[str, str],
    approved_totals: Mapping[str, Sequence[FixtureCount]],
) -> None:
    """Select existing rows for independent, explicitly stated category counts."""
    tables = {table.entity_id: table for table in dataset.tables}
    for case in dataset.scenario_coverage:
        if (
            not isinstance(case, CaseFixture)
            or case.disposition != "fixture"
            or case.seed_mode != "isolated"
            or not case.rows
            or len(case.count_checks) < 2
            or case.test_id in approved_totals
        ):
            continue
        _, _, preconditions = approved_cases.get(case.test_id, "").partition(
            "\n- **Preconditions:**"
        )
        prereqs = preconditions.partition("\n- **")[0]
        counts = _category_counts(case.count_checks, prereqs)
        if counts is None:
            continue
        entity_id, column, expected = counts
        table = tables.get(entity_id)
        if table is None or column not in table.columns:
            continue
        position = table.columns.index(column)
        existing = {ref.row for ref in case.rows if ref.entity_id == entity_id}
        buckets = {
            value: [
                index
                for index, row in enumerate(table.rows, 1)
                if position < len(row) and row[position] == value
            ]
            for value in expected
        }
        if any(len(buckets[value]) < count for value, count in expected.items()):
            continue
        selectable = {index for indexes in buckets.values() for index in indexes}
        chosen = {
            index
            for value, count in expected.items()
            for index in sorted(buckets[value], key=lambda n: (n not in existing, n))[
                :count
            ]
        }
        case.rows = [
            row
            for row in case.rows
            if row.entity_id != entity_id
            or row.row not in selectable
            or row.row in chosen
        ] + [
            FixtureRow(entity_id=entity_id, row=index)
            for index in sorted(chosen - existing)
        ]


def _category_counts(
    checks: Sequence[FixtureCount], prerequisites: str
) -> tuple[str, str, dict[str, int]] | None:
    """Accept only single-column, disjoint buckets quoted from the prerequisites."""
    fields = set()
    expected = {}
    for check in checks:
        if len(check.filters) != 1 or check.evidence_quote not in prerequisites:
            return None
        condition = check.filters[0]
        value = condition.value
        if (
            condition.operator != "eq"
            or not isinstance(value, str)
            or value in expected
        ):
            return None
        label = re.sub(r"[^\w]+", " ", value).strip().casefold()
        quote = re.sub(r"[^\w]+", " ", check.evidence_quote).casefold()
        if not label or not re.search(
            rf"\b{check.expected} {re.escape(label)}\b", quote
        ):
            return None
        expected[value] = check.expected
        fields.add((check.entity_id, condition.column))
    if len(fields) != 1:
        return None
    entity_id, column = fields.pop()
    return entity_id, column, expected


def include_isolated_fixture_parents(
    dataset: SyntheticDataset, model: EntityRelationshipDesign
) -> None:
    """Include existing referenced rows without changing their values or case scope."""
    tables = {table.entity_id: table for table in dataset.tables}
    references: dict[tuple[str, int], set[tuple[str, int]]] = defaultdict(set)
    for relation in model.relationships:
        if relation.status == "proposed" or relation.cardinality not in {
            "one_to_one",
            "one_to_many",
        }:
            continue
        parent = tables.get(relation.from_entity_id)
        child = tables.get(relation.to_entity_id)
        if (
            parent is None
            or child is None
            or relation.from_field not in parent.columns
            or relation.to_field not in child.columns
        ):
            continue
        source_column = parent.columns.index(relation.from_field)
        target_column = child.columns.index(relation.to_field)
        parent_rows: dict[str, list[int]] = defaultdict(list)
        for index, row in enumerate(parent.rows, 1):
            if source_column < len(row) and row[source_column] is not None:
                parent_rows[json.dumps(row[source_column], sort_keys=True)].append(
                    index
                )
        for index, row in enumerate(child.rows, 1):
            if target_column >= len(row) or row[target_column] is None:
                continue
            matches = parent_rows.get(
                json.dumps(row[target_column], sort_keys=True), []
            )
            if len(matches) == 1:
                references[child.entity_id, index].add((parent.entity_id, matches[0]))

    for case in dataset.scenario_coverage:
        if not isinstance(case, CaseFixture) or case.seed_mode != "isolated":
            continue
        selected = {(row.entity_id, row.row) for row in case.rows}
        known = set(selected)
        pending = list(known)
        while pending:
            parents = references.get(pending.pop(), set()) - known
            known.update(parents)
            pending.extend(parents)
        case.rows.extend(
            FixtureRow(entity_id=entity_id, row=index)
            for entity_id, index in sorted(known - selected)
        )


class FixtureRowEdit(StructuredOutput):
    """Replace a one-based row or append the next row without shifting references."""

    entity_id: str
    row: int = Field(ge=1)
    values: list[FixtureValue]


class FixtureCellEdit(StructuredOutput):
    """Change one value without copying an entire wide storage record."""

    entity_id: str
    row: int = Field(ge=1)
    column: str
    value: FixtureValue


class SyntheticDatasetRevision(StructuredOutput):
    """Return only changed records, tables and case mappings for an exact draft."""

    # Only legacy callers supply this. The provider edits data, the host binds it.
    dataset_sha256: SkipJsonSchema[str | None] = None
    title: str | None = None
    remove_table_ids: list[str] = Field(default_factory=list)
    remove_test_ids: list[str] = Field(default_factory=list)
    row_edits: list[FixtureRowEdit] = Field(default_factory=list)
    cell_edits: list[FixtureCellEdit] = Field(default_factory=list)
    tables: list[SyntheticTable] = Field(default_factory=list)
    scenario_coverage: list[CaseFixture] = Field(default_factory=list)
    limitations: list[str] | None = None


class FixtureSeries(StructuredOutput):
    """Generate a bounded sequence of otherwise identical synthetic records."""

    entity_id: str
    first: int = Field(ge=0, le=999_999_999)
    count: int = Field(ge=2, le=MAX_DATASET_ROWS_PER_TABLE)
    width: int = Field(default=1, ge=1, le=12)
    template: list[FixtureValue] = Field(min_length=1)
    date_start: date | None = Field(default=None, exclude_if=lambda v: v is None)
    date_step_days: int = Field(default=1, ge=-366, le=366)

    def row(self, number: int) -> list[FixtureValue]:
        """Expand numeric IDs and explicit date series using literal tokens."""
        text = str(number).zfill(self.width)
        result = []
        for value in self.template:
            if value == "{integer}":
                result.append(number)
            elif value == "{date}":
                if self.date_start is None:
                    raise InvalidFixtureRevisionError(
                        "Supply date_start for a date series."
                    )
                try:
                    offset = timedelta(days=(number - self.first) * self.date_step_days)
                    result.append((self.date_start + offset).isoformat())
                except OverflowError:
                    raise InvalidFixtureRevisionError(
                        "Fixture date exceeds the ISO calendar."
                    ) from None
            elif isinstance(value, str):
                result.append(value.replace("{n}", text))
            else:
                result.append(value)
        return result


class FixtureSeedDraft(SyntheticDataset):
    """Provider-only encoding. All checks and corrections see ordinary stored rows."""

    series: list[FixtureSeries] = Field(default_factory=list)

    def materialize(self) -> SyntheticDataset:
        """Expand bounded series into ordinary validated dataset rows."""
        dataset = SyntheticDataset.model_validate(self.model_dump(exclude={"series"}))
        if not self.series:
            return dataset
        tables = {table.entity_id: table for table in dataset.tables}
        if self.origin != "generated" or len(tables) != len(dataset.tables):
            raise InvalidFixtureRevisionError(
                "Use one generated table per entity for series."
            )
        remaining = 4_000_000
        for block in self.series:
            table = tables.get(block.entity_id)
            if not table or len(block.template) != len(table.columns):
                raise InvalidFixtureRevisionError(
                    "Match each series to an existing table and its columns."
                )
            if len(table.rows) + block.count > MAX_DATASET_ROWS_PER_TABLE:
                raise InvalidFixtureRevisionError(
                    "The expanded series exceeds the table row limit."
                )
            first = block.row(block.first)
            last = block.row(block.first + block.count - 1)
            remaining -= len(json.dumps(last).encode()) * block.count
            if first == last or remaining < 0:
                raise InvalidFixtureRevisionError(
                    "Use a varying ID and a smaller synthetic series."
                )
            table.rows.extend(
                block.row(n) for n in range(block.first, block.first + block.count)
            )
        return dataset


class FixtureCatalogDraft(FixtureSeedDraft):
    """The host assigns case setups in parallel only after row order is fixed."""

    scenario_coverage: SkipJsonSchema[list[CaseFixture | str]] = Field(
        default_factory=list, max_length=0
    )


def named_record_message(cases: Mapping[str, str]) -> AIMessage | None:
    """Render the exact prerequisite inventory for the cases in one request."""
    from core.v1.services.delivery_stages.validation import named_preconditions

    named = {
        key: sorted(names)
        for key, text in cases.items()
        if (names := named_preconditions(text))
    }
    if not named:
        return None
    return AIMessage(
        "user",
        render_prompt(
            "synthetic_test_data/fixture_messages",
            "named_records",
            records=json.dumps(named, ensure_ascii=False),
        ),
    )


def fixture_generation_request(
    request: AIRequest, *, allow_series: bool = False
) -> AIRequest:
    """Use executable inputs and compact ER definitions for drafting."""
    for source in request.sources:
        if source.category != "test_case_baseline" or not isinstance(
            source.content, str
        ):
            continue
        message = named_record_message(case_sections(source.content))
        if message:
            request = replace(
                request,
                messages=(*request.messages, message),
            )
    if allow_series:
        request = replace(
            request,
            response_schema=FixtureSeedDraft,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt("synthetic_test_data/fixture_messages", "fixture_series"),
        )
    return replace(
        request,
        sources=tuple(
            compact_scenario_rows(executable_cases(s), keep_headings=True)
            for s in design_prompt_sources(request.sources)
        ),
        system_instruction=request.system_instruction
        + "\n\n"
        + render_prompt("synthetic_test_data/fixture_messages", "seed_design"),
    )


def _catalog_consumers(
    dataset: SyntheticDataset, location: str, issue: str
) -> set[str]:
    """Resolve a bounded catalog defect only when the pointer and row span agree."""
    match = re.fullmatch(r"/?tables[./](ENT-\d+)[./]rows[./]([1-9]\d{0,7})", location)
    if not match:
        return set()
    entity, first = match.groups()
    span = re.match(rf"^{entity} rows {first}[-–]([1-9]\d{{0,7}})\b", issue)
    table = next((t for t in dataset.tables if t.entity_id == entity), None)
    if not span or not table or not int(first) <= int(span[1]) <= len(table.rows):
        return set()
    return row_consumers(
        dataset, {(entity, n) for n in range(int(first), int(span[1]) + 1)}
    )


def fixture_review_targets(
    review: ArtifactQualityReview, dataset: SyntheticDataset
) -> set[str]:
    """Narrow only findings with an explicit case owner or a matching verdict."""
    if any(row.status != "consistent" for row in review.decision_checks):
        return set()
    owners = {}
    for row in review.coverage:
        if row.status == "covered":
            continue
        match = _TEST_ID.match(row.evidence)
        if not match:
            return set()
        owners[(row.candidate_location, row.evidence, row.explanation)] = match[0]
    targets = set(owners.values())
    for item in review.findings:
        key = item.item_key or owners.get((item.location, item.evidence, item.issue))
        targets.update(
            _TEST_ID.findall(item.issue + " " + item.correction + " " + item.evidence)
        )
        # A bare row pointer or a passing mention cannot establish ownership.
        if not key:
            consumers = _catalog_consumers(dataset, item.location, item.issue)
            if not consumers:
                return set()
            targets.update(consumers)
            continue
        pointer = re.match(r"^/scenario_coverage/(TC-\d{3,})(?:/|$)", item.location)
        if pointer:
            targets.add(pointer[1])
        if not _TEST_ID.fullmatch(key):
            return set()
        targets.add(key)
    return targets


def _repair_sources(
    request: AIRequest, targets: set[str], *, isolated: bool
) -> tuple[AISource, ...]:
    """Select fixture evidence for the requested correction targets."""
    if targets:
        for source in request.sources:
            if source.category != "test_case_baseline" or not isinstance(
                source.content, str
            ):
                continue
            cases = case_sections(source.content)
            if targets < cases.keys():
                scoped = replace(
                    source,
                    cacheable=False,
                    content="".join(
                        section for key, section in cases.items() if key in targets
                    ),
                )
                remaining = tuple(s for s in request.sources if s is not source)
                if isolated:
                    try:
                        links = case_requirement_links(source.content)
                    except ValueError:
                        pass  # Uncertain ownership needs complete requirement evidence.
                    else:
                        owners = set().union(*(links[key] for key in targets))
                        remaining = scope_scenarios(remaining, owners)
                return (*remaining, scoped)
    return request.sources


def _constraint_targets(dataset: SyntheticDataset, detail: str) -> set[str]:
    """Include every case that can load a broken row, including shared seeds."""
    issues = json.loads(detail)
    changed = set()
    targets = set()
    for item in issues:
        if item.get("test_id"):
            targets.add(item["test_id"])
        elif item.get("table") and item.get("rows"):
            changed.update((item["table"], row) for row in item["rows"])
        else:
            return set()
    if changed:
        targets.update(row_consumers(dataset, changed))
    return targets


def row_consumers(dataset: SyntheticDataset, changed: set[tuple[str, int]]) -> set[str]:
    """A shared case always loads the whole catalog."""
    return {
        c.test_id
        for c in dataset.scenario_coverage
        if isinstance(c, CaseFixture)
        and (
            c.seed_mode == "shared"
            or any((ref.entity_id, ref.row) in changed for ref in c.rows)
        )
    }


def selected_fixture(
    dataset: SyntheticDataset,
    target: str,
) -> tuple[SyntheticTable, int, str | None] | None:
    """Resolve one immutable row address; never infer positions from feedback."""
    match = re.fullmatch(r"(ENT-[0-9]{3,})/([1-9][0-9]{0,7})(?:/([^/\r\n]+))?", target)
    if not match:
        return None
    tables = [table for table in dataset.tables if table.entity_id == match[1]]
    row, column = int(match[2]), match[3]
    if len(tables) != 1 or row > len(tables[0].rows):
        return None
    table = tables[0]
    if len(table.rows[row - 1]) != len(table.columns) or (
        column is not None and table.columns.count(column) != 1
    ):
        return None
    return table, row, column


def validate_owner_fixture(
    before: SyntheticDataset, after: SyntheticDataset, target: str
) -> None:
    """Include host-side normalization in the final scope and no-op checks."""
    original = selected_fixture(before, target)
    address = selected_fixture(after, target)
    if not original or not address:
        raise InvalidFixtureRevisionError(
            "Keep the selected row and its existing columns."
        )
    table, row, column = address
    prior = original[0].rows[row - 1]
    revised = table.rows[row - 1]
    if table.columns != original[0].columns:
        raise InvalidFixtureRevisionError("Preserve the selected row's columns.")
    restored = revised.copy()
    if column is None:
        restored = prior
    else:
        index = table.columns.index(column)
        restored[index] = prior[index]
    if json.dumps(restored) == json.dumps(revised):
        raise InvalidFixtureRevisionError(
            "The selected value is unchanged after validation."
        )
    try:
        table.rows[row - 1] = restored
        if after.model_dump_json() != before.model_dump_json():
            raise InvalidFixtureRevisionError(
                "Preserve all data outside the selected fixture."
            )
    finally:
        table.rows[row - 1] = revised


def _base_header(content: str) -> str:
    """Bind even a partial view to the exact dataset supplied by the worker."""
    return f"Repair base {hashlib.sha256(content.encode()).hexdigest()}\n"


def _prior_case_fixes(feedback: list[str], targets: set[str]) -> str:
    """Preserve the reason for a new row when a subsequent constraint fails."""
    for note in reversed(feedback):
        if not note.startswith('{"coverage":'):
            continue
        try:
            review = ArtifactQualityReview.model_validate_json(note)
        except ValidationError:
            continue
        fixes = [
            (finding.item_key, finding.correction)
            for finding in review.findings
            if finding.item_key in targets
        ]
        if fixes:
            return render_prompt(
                "synthetic_test_data/fixture_messages",
                "preserve_fixes",
                corrections=json.dumps(fixes, ensure_ascii=False),
            )
        break
    return ""


def _parent_projection(
    request: AIRequest, candidate: SyntheticDataset, detail: str
) -> tuple[AIRequest, set[str]]:
    """Narrow a missing root record to its child and parent storage contracts."""
    issues = json.loads(detail)
    parents = {i.get("parent_table") for i in issues}
    designs = [s for s in request.sources if s.category == "entity_relationship_design"]
    if not parents or None in parents or len(designs) != 1:
        return request, set()
    try:
        model = EntityRelationshipDesign.model_validate_json(designs[0].content)
    except ValidationError:
        return request, set()
    # A parent that needs other parents may require a multi-table correction.
    if any(r.to_entity_id in parents for r in model.relationships):
        return request, set()
    selected = parents | {i["table"] for i in issues}
    entities = [e for e in model.entities if e.entity_id in selected]
    if len(entities) != len(selected) or not selected <= {
        t.entity_id for t in candidate.tables
    }:
        return request, set()
    scope = model.model_dump(exclude={"entities", "relationships"})
    scope["entities"] = [e.model_dump() for e in entities]
    scope["relationships"] = [
        r.model_dump()
        for r in model.relationships
        if r.from_entity_id in selected or r.to_entity_id in selected
    ]
    scope["append_only"] = sorted(parents)
    schema = replace(
        designs[0],
        category="fixture_parent_schema",
        content=json.dumps(scope, ensure_ascii=False, separators=(",", ":")),
        cacheable=False,
    )
    sources = tuple(schema if s is designs[0] else s for s in request.sources)
    return replace(request, sources=sources), selected


def numbered_catalog(candidate: SyntheticDataset, *, setups: bool) -> str:
    """Expose stable row addresses even when sending a complete table."""
    data = candidate.model_dump(exclude=set() if setups else {"scenario_coverage"})
    for table in data["tables"]:
        table["row_count"] = len(table["rows"])
        table["rows"] = dict(enumerate(table["rows"], 1))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def fixture_projection(
    candidate: SyntheticDataset, targets: set[str], selected_tables: set[str]
) -> str:
    """Preserve row positions even when hiding unrelated tables or setups."""
    selected = [
        case
        for case in candidate.scenario_coverage
        if isinstance(case, CaseFixture) and case.test_id in targets
    ]
    if (
        selected
        and not selected_tables
        and all(c.seed_mode == "isolated" for c in selected)
    ):
        refs = {(ref.entity_id, ref.row) for case in selected for ref in case.rows}
        tables = [
            {
                "entity_id": table.entity_id,
                "columns": table.columns,
                "row_count": len(table.rows),
                "rows": {
                    str(i): row
                    for i, row in enumerate(table.rows, 1)
                    if (table.entity_id, i) in refs
                },
            }
            for table in candidate.tables
        ]
        return json.dumps(
            {
                "tables": tables,
                "scenario_coverage": [c.model_dump() for c in selected],
                "limitations": candidate.limitations,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return candidate.model_dump_json(
        exclude={
            "tables": {
                i
                for i, table in enumerate(candidate.tables)
                if selected_tables and table.entity_id not in selected_tables
            },
            "scenario_coverage": {
                i
                for i, case in enumerate(candidate.scenario_coverage)
                if isinstance(case, CaseFixture) and case.test_id not in targets
            },
        }
    )


def _explicit_findings(review: ArtifactQualityReview) -> list[ReviewFinding]:
    """Ignore a host-generated duplicate only for a case with its own finding."""
    owners = {f.item_key for f in review.findings if f.item_key}
    derived = {
        (row.candidate_location, row.explanation, row.evidence, row.coverage_correction)
        for row in review.coverage
        if row.status != "covered"
        and (key := _TEST_ID.match(row.evidence))
        and key[0] in owners
    }
    return [
        f
        for f in review.findings
        if f.item_key or (f.location, f.issue, f.evidence, f.correction) not in derived
    ]


def fixture_revision_request(
    request: AIRequest, candidate: SyntheticDataset, feedback: list[str]
) -> AIRequest:
    """Supply the current dataset once and request only the changed values."""
    content = candidate.model_dump_json()
    selected_tables = set()
    latest = next(
        (note for note in reversed(feedback) if not note.startswith(_INVALID_PATCH)),
        feedback[-1],
    )
    try:
        review = ArtifactQualityReview.model_validate_json(latest)
    except ValidationError:
        lines = [line.strip() for line in latest.splitlines() if line.strip()]
        json_lines = [line for line in lines if line.startswith('[{"table":')]
        text_lines = [line for line in lines if not line.startswith('[{"table":')]
        targets = set()
        if json_lines and not text_lines and len(json_lines) == 1:
            targets = _constraint_targets(candidate, latest)
        elif text_lines and all(
            _TEST_ID.match(line)
            or line.startswith("Missing fixture dispositions for ")
            for line in text_lines
        ):
            targets = set(_TEST_ID.findall("\n".join(text_lines)))
            for jline in json_lines:
                targets.update(_constraint_targets(candidate, jline))
        notes = latest
        if latest.startswith('[{"table":') and not text_lines:
            if targets:
                notes += "\n" + _prior_case_fixes(feedback, targets)
            # For local ER violations, approved cases, rules and the schema
            # already establish the constraint. Review still sees all originals.
            if targets and {
                "test_case_baseline",
                "requirement_baseline",
                "entity_relationship_design",
            } <= {s.category for s in request.sources if s.content}:
                request = replace(
                    request, sources=repair_sources(request.sources, set())
                )
                if latest == feedback[-1]:
                    request, selected_tables = _parent_projection(
                        request, candidate, latest
                    )
        elif json_lines and targets:
            notes += "\n" + _prior_case_fixes(feedback, targets)
    else:
        targets = fixture_review_targets(review, candidate)
        notes = format_fixture_feedback(review)
        explicit = _explicit_findings(review)
        if (
            targets
            and explicit
            and all(item.repair_source_ids is not None for item in explicit)
        ):
            selected = {key for item in explicit for key in item.repair_source_ids}
            request = replace(
                request, sources=repair_sources(request.sources, selected)
            )
    if latest != feedback[-1]:
        notes += "\n" + feedback[-1]
    owner_row = None
    if request.owner_patch_target:
        owner_row = selected_fixture(candidate, request.owner_patch_target)
        if owner_row is None:
            raise InvalidFixtureRevisionError(
                "The selected fixture address is unavailable."
            )
        table, row, _ = owner_row
        targets = row_consumers(candidate, {(table.entity_id, row)})
        notes += (
            f"\nEdit only {request.owner_patch_target} using cell_edits or row_edits. "
            "For one column use cell_edits."
        )
    isolated = {
        case.test_id
        for case in candidate.scenario_coverage
        if isinstance(case, CaseFixture) and case.seed_mode == "isolated"
    }
    sources = _repair_sources(request, targets, isolated=targets <= isolated)
    slim_repair = bool(owner_row or selected_tables)
    if slim_repair:
        request = replace(request, sources=sources)
        revision_instruction = render_prompt(
            "synthetic_test_data/fixture_messages", "targeted_revision"
        )
    else:
        request = fixture_generation_request(replace(request, sources=sources))
        revision_instruction = (
            request.system_instruction
            + "\n\n"
            + render_prompt(
                "synthetic_test_data/fixture_messages", "targeted_revision"
            )
        )
    known = {
        c.test_id for c in candidate.scenario_coverage if isinstance(c, CaseFixture)
    }
    if owner_row:
        table, row, _ = owner_row
        projection = json.dumps(
            {
                "tables": [
                    {
                        "entity_id": table.entity_id,
                        "columns": table.columns,
                        "rows": {row: table.rows[row - 1]},
                        "row_count": len(table.rows),
                    }
                ],
                "scenario_coverage": [
                    c.model_dump()
                    for c in candidate.scenario_coverage
                    if isinstance(c, CaseFixture) and c.test_id in targets
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    elif selected_tables or (
        targets
        and targets < known
        and (
            latest == feedback[-1]
            or "The edit left the dataset unchanged." in feedback[-1]
        )
    ):
        projection = fixture_projection(candidate, targets, selected_tables)
    elif any(len(t.rows) > 24 for t in candidate.tables):
        projection = numbered_catalog(candidate, setups=True)
    else:
        projection = content
    return replace(
        request,
        response_schema=SyntheticDatasetRevision,
        thinking_level="low"
        if (owner_row or selected_tables)
        else gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        if (targets and targets < known)
        else request.thinking_level,
        prompt_version=request.prompt_version + "-fixture-repair-v6",
        fixture_case_ids=tuple(sorted(targets)),
        system_instruction=revision_instruction,
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=_base_header(content)
                + render_prompt(
                    "synthetic_test_data/fixture_messages",
                    "revision_base",
                    candidate=projection,
                    feedback=notes,
                ),
            ),
        ),
    )


def _check_parent_append(
    candidate: SyntheticDataset, revision: SyntheticDatasetRevision, schema: dict
) -> None:
    """Prevent a narrow repair from editing existing records or unseen tables."""
    sizes = {t.entity_id: len(t.rows) for t in candidate.tables}
    if (
        not revision.row_edits
        or revision.title is not None
        or revision.remove_table_ids
        or revision.remove_test_ids
        or revision.tables
        or revision.cell_edits
        or revision.scenario_coverage
        or any(
            edit.entity_id not in schema["append_only"]
            or edit.row <= sizes[edit.entity_id]
            for edit in revision.row_edits
        )
    ):
        raise InvalidFixtureRevisionError("Append only the missing parent records.")


def _protect_shared_records(
    candidate: SyntheticDataset, output: SyntheticDataset, targets: tuple[str, ...]
) -> None:
    """Keep another case's starting records unchanged during a targeted repair."""
    protected = {
        (ref.entity_id, ref.row)
        for case in candidate.scenario_coverage
        if isinstance(case, CaseFixture) and case.test_id not in targets
        for ref in case.rows
    }
    if not protected:
        return
    before = {t.entity_id: t for t in candidate.tables}
    after = {t.entity_id: t for t in output.tables}
    for entity, index in sorted(protected):
        if entity not in before or index > len(before[entity].rows):
            continue
        if (
            entity not in after
            or index > len(after[entity].rows)
            or before[entity].columns != after[entity].columns
            or json.dumps(before[entity].rows[index - 1])
            != json.dumps(after[entity].rows[index - 1])
        ):
            raise InvalidFixtureRevisionError(
                f"{entity} row {index} belongs to another case. Preserve it and append "
                "a distinct record for the affected setup if needed."
            )


def apply_fixture_revision(
    candidate: SyntheticDataset,
    revision: SyntheticDatasetRevision,
    *,
    request: AIRequest | None = None,
) -> SyntheticDataset:
    """Apply edits atomically. The caller validates and reviews the assembled data."""

    def invalid(detail: str) -> None:
        """Reject the patch with a correction the provider can act on."""
        raise InvalidFixtureRevisionError(detail)

    content = candidate.model_dump_json()
    # Compare against the immutable host-generated header, never model text.
    # It covers every row and case, including those omitted from the projection.
    if request is not None and (
        request.response_schema is not SyntheticDatasetRevision
        or not request.messages
        or not request.messages[-1].text.startswith(_base_header(content))
    ):
        invalid("The draft changed after the repair request was prepared.")
    if request is None and revision.dataset_sha256 is None:
        invalid("A repair base is required.")
    if request is not None:
        if target := request.owner_patch_target:
            address = selected_fixture(candidate, target)
            if address is None:
                invalid("The selected fixture address is unavailable.")
            table, row, column = address
            if (
                revision.tables
                or revision.remove_table_ids
                or revision.scenario_coverage
                or revision.remove_test_ids
                or revision.title is not None
                or revision.limitations is not None
                or any(
                    (edit.entity_id, edit.row) != (table.entity_id, row)
                    for edit in (*revision.row_edits, *revision.cell_edits)
                )
                or (
                    column is not None
                    and (
                        revision.row_edits
                        or any(e.column != column for e in revision.cell_edits)
                    )
                )
            ):
                invalid(f"Edit only the selected fixture {target}.")
        for source in request.sources:
            if source.category == "fixture_parent_schema":
                _check_parent_append(candidate, revision, json.loads(source.content))
    if (
        revision.dataset_sha256 is not None
        and revision.dataset_sha256 != hashlib.sha256(content.encode()).hexdigest()
    ):
        invalid("The edit belongs to a different draft.")
    output = candidate.model_copy(deep=True)
    if revision.title is not None:
        output.title = revision.title
    tables = {table.entity_id: table for table in output.tables}
    for key in revision.remove_table_ids:
        if tables.pop(key, None) is None:
            invalid("Remove an existing fixture table only once.")
    replaced = set()
    for table in revision.tables:
        if table.entity_id in replaced or table.entity_id in revision.remove_table_ids:
            invalid("Supply each changed table once using its approved entity_id.")
        tables[table.entity_id] = table.model_copy(deep=True)
        replaced.add(table.entity_id)
    edited = set()
    for edit in revision.row_edits:
        table = tables.get(edit.entity_id)
        key = (edit.entity_id, edit.row)
        if (
            table is None
            or edit.entity_id in replaced
            or key in edited
            or edit.row > len(table.rows) + 1
            or len(edit.values) != len(table.columns)
        ):
            invalid(
                "Use each row once on an existing table, with every column. "
                "Append consecutive row numbers. Do not combine row edits "
                "with a replacement of that table."
            )
        if edit.row == len(table.rows) + 1:
            table.rows.append(list(edit.values))
        else:
            table.rows[edit.row - 1] = list(edit.values)
        edited.add(key)
    cells = set()
    for cell in revision.cell_edits:
        table = tables.get(cell.entity_id)
        position = (cell.entity_id, cell.row, cell.column)
        if (
            table is None
            or cell.entity_id in replaced
            or (cell.entity_id, cell.row) in edited
            or position in cells
            or cell.row > len(table.rows)
            or table.columns.count(cell.column) != 1
            or len(table.rows[cell.row - 1]) != len(table.columns)
        ):
            invalid(
                "Edit an existing cell once, separately from table or row replacements."
            )
        table.rows[cell.row - 1][table.columns.index(cell.column)] = cell.value
        cells.add(position)
    cases = {
        case.test_id: case
        for case in output.scenario_coverage
        if isinstance(case, CaseFixture)
    }
    for key in revision.remove_test_ids:
        if cases.pop(key, None) is None:
            invalid("Remove an existing case setup only once.")
    changed = set(revision.remove_test_ids)
    for case in revision.scenario_coverage:
        if case.test_id in changed:
            invalid("Supply each changed case mapping once using its approved test_id.")
        changed.add(case.test_id)
        previous = cases.get(case.test_id)
        if (
            previous is not None
            and previous.disposition == case.disposition == "fixture"
            and previous.has_setup
            and not case.has_setup
        ):
            continue
        cases[case.test_id] = case.model_copy(deep=True)
    output.tables = list(tables.values())
    output.scenario_coverage = list(cases.values())
    if request is not None and request.fixture_case_ids:
        _protect_shared_records(candidate, output, request.fixture_case_ids)
    if revision.limitations is not None:
        output.limitations = list(revision.limitations)
    try:
        return SyntheticDataset.model_validate(output.model_dump())
    except ValidationError:
        invalid("Keep the repaired dataset within the supplied schema limits.")


def format_fixture_feedback(
    review: ArtifactQualityReview, *, review_only: bool = False
) -> str:
    """Keep the full review in storage, not in the repair request."""
    findings = [
        finding.model_dump(
            include={"item_key", "location", "issue", "evidence", "correction"}
        )
        for finding in _explicit_findings(review)
    ]
    # Keep distinct prerequisite details even when the issue already has
    # a specific correction. The complete approved case accompanies it.
    owners = {f["item_key"] for f in findings}
    for row in review.coverage:
        key = _TEST_ID.match(row.evidence)
        if row.status != "covered" and key and key[0] in owners:
            findings.append(dict(item_key=key[0], prerequisite=row.explanation))
    details = json.dumps(findings, ensure_ascii=False, separators=(",", ":"))
    if review_only:
        return details
    return render_prompt(
        "synthetic_test_data/fixture_messages",
        "review_repair",
        findings=details,
        case_ids=", ".join(sorted(key for key in owners if key)) or "see findings",
    )
