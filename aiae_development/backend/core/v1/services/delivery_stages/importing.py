"""Read original CSV/Excel/JSON values using approved ER names and storage types.

Imports preserve supplied values and provenance. CSV and Excel representations
are interpreted using approved ER types; invalid records remain visible in
preview.
"""

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from itertools import islice
from math import isfinite
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import (
    MAX_DATASET_ROWS_PER_TABLE,
    CaseFixture,
    SyntheticDataset,
    SyntheticTable,
)
from core.v1.services.delivery_stages.validation import (
    approved_fixture_totals,
    valid_type,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.requirements.case_baseline import case_sections, deferred_tests
from utils.v1.errors import ProviderUnavailableError


def typed_cell(value: object, declaration: str) -> object:
    """Parse storage representations, never repair or fabricate business values."""
    if value is None or value == "":
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        if valid_type(value, declaration):
            return value
        for parsed in (value == "true" if value in {"true", "false"} else value,):
            if valid_type(parsed, declaration):
                return parsed
        try:
            parsed = json.loads(value)
            if valid_type(parsed, declaration):
                return parsed
        except ValueError:
            pass
    return value


def parse_dataset(
    data: bytes,
    filename: str,
    model: EntityRelationshipDesign,
    entity_id: str | None = None,
) -> SyntheticDataset:
    """Accept an explicit table CSV, JSON table map or Excel sheets named by ER IDs."""
    if len(data) > 20_000_000:
        raise ValueError("Dataset upload exceeds 20 MB.")
    entities = {e.entity_id: e for e in model.entities}
    aliases = {e.name: e.entity_id for e in model.entities}
    suffix = filename.rsplit(".", 1)[-1].lower()
    tables = {}
    if suffix == "json":
        try:
            payload = json.loads(
                data,
                parse_float=_finite_json_float,
                parse_constant=_invalid_json_constant,
            )
        except (UnicodeDecodeError, RecursionError, json.JSONDecodeError) as error:
            raise ValueError("JSON dataset is malformed or unsupported.") from error
        if isinstance(payload, dict) and isinstance(payload.get("tables"), list):
            return SyntheticDataset.model_validate(payload).model_copy(
                update={
                    "origin": "uploaded",
                    "source_sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        if not isinstance(payload, dict):
            if not entity_id:
                raise ValueError("Supply an ER entity ID for a JSON row array.")
            payload = {entity_id: payload}
        for name, rows in payload.items():
            if (
                not isinstance(rows, list)
                or not rows
                or not all(isinstance(r, dict) for r in rows)
            ):
                raise ValueError(
                    "JSON tables must contain nonempty arrays of row objects."
                )
            _check_row_budget(len(rows))
            columns = list(rows[0])
            expected = set(columns)
            if any(row.keys() != expected for row in rows):
                raise ValueError("Every JSON row must have exactly the same columns.")
            tables[name] = (columns, [[row[n] for n in columns] for row in rows])
    elif suffix == "csv":
        if not entity_id:
            raise ValueError("Supply the exact ER entity ID for a CSV table.")
        entity = entities.get(aliases.get(entity_id, entity_id))
        if entity is None:
            raise ValueError("Unknown ER table: " + entity_id)
        try:
            reader = csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True)
            tables[entity_id] = _bounded_rows(reader, "CSV", len(entity.fields))
        except (UnicodeDecodeError, csv.Error) as error:
            raise ValueError("CSV is malformed or is not UTF-8.") from error
    elif suffix == "xlsx":
        # Read values only; formulas are not executed or accepted as cached results.
        try:
            with ZipFile(io.BytesIO(data)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 50_000_000:
                    raise ValueError("Expanded Excel dataset exceeds 50 MB.")
                if any(i.flag_bits & 1 for i in archive.infolist()):
                    raise ValueError("Encrypted Excel workbooks are unsupported.")
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
            try:
                for sheet in book:
                    entity = entities.get(aliases.get(sheet.title, sheet.title))
                    if entity is None:
                        raise ValueError("Unknown ER table: " + sheet.title)
                    if sheet.max_column and sheet.max_column > len(entity.fields):
                        raise ValueError(
                            "An uploaded column is absent from the ER model."
                        )
                    columns, rows = _bounded_rows(
                        sheet.values, "Excel", len(entity.fields)
                    )
                    if any(
                        isinstance(v, str) and v.startswith("=")
                        for row in (columns, *rows)
                        for v in row
                    ):
                        raise ValueError("Upload literal Excel values, not formulas.")
                    tables[sheet.title] = (columns, rows)
            finally:
                book.close()
        except (
            BadZipFile,
            DefusedXmlException,
            InvalidFileException,
            KeyError,
            OSError,
            ParseError,
        ) as error:
            raise ValueError("Excel workbook is malformed or unsupported.") from error
    else:
        raise ValueError("Supported dataset formats are .xlsx, .csv and .json.")
    result = []
    for name, (columns, rows) in tables.items():
        key = aliases.get(name, name)
        if key not in entities:
            raise ValueError("Unknown ER table: " + name)
        fields = {f.name: f for f in entities[key].fields}
        if any(c not in fields for c in columns):
            raise ValueError("An uploaded column is absent from the ER model.")
        result.append(
            SyntheticTable(
                entity_id=key,
                columns=columns,
                rows=[
                    [
                        value
                        if suffix == "json"
                        else typed_cell(value, fields[col].data_type)
                        for col, value in zip(columns, row, strict=True)
                    ]
                    for row in rows
                ],
                record_count_rationale="Original uploaded records.",
            )
        )
    return SyntheticDataset(
        title="Uploaded test dataset",
        origin="uploaded",
        source_sha256=hashlib.sha256(data).hexdigest(),
        tables=result,
        scenario_coverage=[],
        limitations=["Scenario coverage needs review against the approved cases."],
    )


def _check_row_budget(count: int) -> None:
    """Reject excess records instead of silently truncating a table."""
    if count > MAX_DATASET_ROWS_PER_TABLE:
        raise ValueError(
            f"Each dataset table supports at most {MAX_DATASET_ROWS_PER_TABLE} rows."
        )


def _invalid_json_constant(_value: str) -> None:
    """Reject non-finite numbers before values reach a JSON response."""
    raise ValueError("JSON dataset requires finite numbers.")


def _finite_json_float(value: str) -> float:
    """Reject overflow from otherwise valid JSON numeric syntax."""
    number = float(value)
    if not isfinite(number):
        _invalid_json_constant(value)
    return number


def _bounded_rows(
    source: Iterable[Sequence[object]], format_name: str, max_columns: int
) -> tuple[list[object], list[Sequence[object]]]:
    """Read a header and bounded rows while enforcing the approved width."""
    rows = []
    for row in islice(source, MAX_DATASET_ROWS_PER_TABLE + 2):
        if len(row) > max_columns:
            raise ValueError("An uploaded column is absent from the ER model.")
        rows.append(row)
    if len(rows) < 2:
        raise ValueError(
            f"{format_name} needs a header and at least one row per table."
        )
    _check_row_budget(len(rows) - 1)
    return list(rows[0]), rows[1:]


def import_report(
    data: bytes,
    filename: str,
    model: EntityRelationshipDesign,
    entity_id: str | None = None,
) -> tuple[SyntheticDataset, dict]:
    """Return original parsed values and all measured constraint failures for
    preview.
    """
    dataset = parse_dataset(data, filename, model, entity_id)
    return dataset, validate_dataset(dataset, model)


def check_uploaded_cases(
    dataset: SyntheticDataset,
    model: EntityRelationshipDesign,
    baseline: str,
    report: dict,
) -> dict:
    """Measure approved case coverage over the original uploaded rows."""
    if not report["ok"]:
        return report
    try:
        cases = case_sections(baseline)
        if not cases:
            raise ValueError("The approved test baseline has no recognized case IDs.")
        deferred = deferred_tests(baseline)
        active = {key: section for key, section in cases.items() if key not in deferred}
        entries = []
        supplied_deferrals = set()
        for entry in dataset.scenario_coverage:
            if isinstance(entry, CaseFixture):
                if entry.test_id in deferred:
                    if (
                        entry.test_id in supplied_deferrals
                        or entry.disposition != "blocked"
                        or entry.rows
                        or entry.execution_input
                        or entry.count_checks
                        or entry.read_scope
                    ):
                        raise ValueError(
                            f"{entry.test_id} needs one approved deferral."
                        )
                    supplied_deferrals.add(entry.test_id)
                    continue
                if entry.disposition == "blocked":
                    raise ValueError(
                        f"Supply the approved setup for runnable case {entry.test_id}."
                    )
            entries.append(entry)
        checked = dataset.model_copy(update={"scenario_coverage": entries})
        totals = approved_fixture_totals(
            active, {e.entity_id: e.name for e in model.entities}
        )
        validate_fixture_coverage(
            checked, active, approved_totals=totals, uploaded=True
        )
        dataset.scenario_coverage = [
            *entries,
            *(
                CaseFixture(test_id=key, rows=[], disposition="blocked", reason=reason)
                for key, reason in sorted(deferred.items())
            ),
        ]
    except (ProviderUnavailableError, ValueError) as error:
        detail = (
            error.detail if isinstance(error, ProviderUnavailableError) else str(error)
        )
        return {
            **report,
            "ok": False,
            "coverage_verified": False,
            "errors": [
                {
                    "table": None,
                    "row": None,
                    "field": "scenario_coverage",
                    "message": detail
                    + " Supply scenario_coverage in the dataset JSON or attach "
                    "scenario-coverage.json with the tables.",
                }
            ],
        }
    return {**report, "coverage_verified": True, "covered_case_ids": sorted(cases)}


def parse_datasets(
    files: tuple[tuple[str, bytes], ...], model: EntityRelationshipDesign
) -> SyntheticDataset:
    """Combine explicit per-table CSV uploads without replacing missing records."""
    if sum(len(data) for _, data in files) > 20_000_000:
        raise ValueError("Combined dataset upload exceeds 20 MB.")
    digest = hashlib.sha256()
    tables = []
    coverage = []
    manifest_seen = False
    aliases = {entity.name: entity.entity_id for entity in model.entities}
    for name, data in files:
        identity = name.rsplit(".", 1)[0]
        identity = aliases.get(identity, identity)
        if name.casefold() == "scenario-coverage.json":
            if manifest_seen:
                raise ValueError("Supply one scenario-coverage.json per dataset.")
            manifest_seen = True
            payload = json.loads(data)
            if (
                not isinstance(payload, dict)
                or set(payload) != {"scenario_coverage"}
                or not isinstance(payload["scenario_coverage"], list)
            ):
                raise ValueError(
                    "scenario-coverage.json must contain a scenario_coverage list."
                )
            coverage.extend(
                CaseFixture.model_validate(row) for row in payload["scenario_coverage"]
            )
        else:
            parsed = parse_dataset(data, name, model, identity)
            tables.extend(parsed.tables)
            coverage.extend(parsed.scenario_coverage)
        digest.update(len(name.encode()).to_bytes(8, "big") + name.encode())
        digest.update(len(data).to_bytes(8, "big") + data)
    if len({table.entity_id for table in tables}) != len(tables):
        raise ValueError("Each uploaded ER table must appear only once.")
    return SyntheticDataset(
        title="Uploaded test dataset",
        origin="uploaded",
        source_sha256=digest.hexdigest(),
        tables=tables,
        scenario_coverage=coverage,
        limitations=["Review scenario coverage against the approved cases."],
    )
