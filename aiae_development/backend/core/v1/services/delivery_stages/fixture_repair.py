"""Send only actionable findings from a fixture review to the repair model."""

import hashlib
import json
from dataclasses import replace

from pydantic import Field, ValidationError

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.delivery_stages.schemas import (
    CaseFixture,
    FixtureValue,
    SyntheticDataset,
    SyntheticTable,
)
from utils.v1.errors import ProviderUnavailableError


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
    return replace(
        request,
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
        cases[case.test_id] = case.model_copy(deep=True)
        changed.add(case.test_id)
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
