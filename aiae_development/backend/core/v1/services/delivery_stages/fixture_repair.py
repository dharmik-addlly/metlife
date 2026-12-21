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

from pydantic import Field, ValidationError

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    FixtureCount,
    FixtureRow,
    FixtureValue,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.requirements.case_baseline import case_sections
from utils.v1.errors import ProviderUnavailableError

_INPUT_ACTION = re.compile(
    r"^(?:fill|enter|select|set|provide)\b|^(?:submit|create)\b.*\bwith\b", re.I
)
_QUOTED_VALUE = re.compile(r"(?<!\w)(?:'[^'\n]+'|\"[^\"\n]+\")")
_BLANK_INPUT = re.compile(r"^leave\b.*\b(?:blank|empty|unselected)\b", re.I)
_TEST_ID = re.compile(r"\bTC-\d{3,}\b")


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


class SyntheticDatasetRevision(StructuredOutput):
    """Return only changed records, tables and case mappings for an exact draft."""

    dataset_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    row_edits: list[FixtureRowEdit] = Field(default_factory=list)
    tables: list[SyntheticTable] = Field(default_factory=list)
    scenario_coverage: list[CaseFixture] = Field(default_factory=list)
    limitations: list[str] | None = None


def fixture_revision_request(
    request: AIRequest, candidate: SyntheticDataset, feedback: list[str]
) -> AIRequest:
    """Supply the current dataset once and request only the changed values."""
    content = candidate.model_dump_json()
    lines = [
        line.strip() for note in feedback for line in note.splitlines() if line.strip()
    ]
    test_ids = {test_id for line in lines for test_id in _TEST_ID.findall(line)}
    sources = request.sources
    if test_ids and all(
        _TEST_ID.match(line) or line.startswith("Missing fixture dispositions for ")
        for line in lines
    ):
        for source in request.sources:
            if source.category != "test_case_baseline" or not isinstance(
                source.content, str
            ):
                continue
            cases = case_sections(source.content)
            if test_ids < cases.keys():
                scoped = replace(
                    source,
                    content="".join(
                        section for key, section in cases.items() if key in test_ids
                    ),
                )
                sources = tuple(scoped if item is source else item for item in sources)
                break
    return replace(
        request,
        sources=sources,
        response_schema=SyntheticDatasetRevision,
        prompt_version=request.prompt_version + "-fixture-repair-v1",
        system_instruction=request.system_instruction
        + "\n\n"
        + render_prompt("synthetic_test_data/fixture_messages", "targeted_revision"),
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "synthetic_test_data/fixture_messages",
                    "revision_base",
                    dataset_sha256=hashlib.sha256(content.encode()).hexdigest(),
                    candidate=content,
                    feedback="\n".join(dict.fromkeys(feedback)),
                ),
            ),
        ),
    )


def apply_fixture_revision(
    candidate: SyntheticDataset, revision: SyntheticDatasetRevision
) -> SyntheticDataset:
    """Apply edits atomically. The caller validates and reviews the assembled data."""

    def invalid(detail: str) -> None:
        """Reject the patch with a correction the provider can act on."""
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = detail
        raise error

    if (
        hashlib.sha256(candidate.model_dump_json().encode()).hexdigest()
        != revision.dataset_sha256
    ):
        invalid("Copy dataset_sha256 from the current repair base.")
    output = candidate.model_copy(deep=True)
    tables = {table.entity_id: table for table in output.tables}
    replaced = set()
    for table in revision.tables:
        if table.entity_id in replaced:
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
    cases = {
        case.test_id: case
        for case in output.scenario_coverage
        if isinstance(case, CaseFixture)
    }
    changed = set()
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
    if revision.limitations is not None:
        output.limitations = list(revision.limitations)
    try:
        return SyntheticDataset.model_validate(output.model_dump())
    except ValidationError:
        invalid("Keep the repaired dataset within the supplied schema limits.")


def format_fixture_feedback(detail: str) -> str:
    """Keep the full review in storage, not in the repair request."""
    try:
        review = ArtifactQualityReview.model_validate_json(detail)
    except ValidationError:
        return detail
    findings = [
        finding.model_dump(
            include={"item_key", "location", "issue", "evidence", "correction"}
        )
        for finding in review.findings
    ]
    return render_prompt(
        "synthetic_test_data/fixture_messages",
        "review_repair",
        findings=json.dumps(findings, ensure_ascii=False),
    )
