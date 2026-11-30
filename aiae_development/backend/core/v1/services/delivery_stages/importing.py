"""Read original CSV/Excel/JSON values using approved ER names and storage types.

Imports preserve supplied values and provenance. CSV and Excel representations
are interpreted using approved ER types; invalid records remain visible in
preview.
"""

import csv
import hashlib
import io
import json
from datetime import date, datetime
from zipfile import ZipFile

from openpyxl import load_workbook

from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.schemas import SyntheticDataset, SyntheticTable
from core.v1.services.delivery_stages.validation import valid_type, validate_dataset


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
        payload = json.loads(data)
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
            columns = list(rows[0])
            if any(set(row) != set(columns) for row in rows):
                raise ValueError("Every JSON row must have exactly the same columns.")
            tables[name] = (columns, [[row[n] for n in columns] for row in rows])
    elif suffix == "csv":
        if not entity_id:
            raise ValueError("Supply the exact ER entity ID for a CSV table.")
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True))
        if len(rows) < 2:
            raise ValueError("CSV needs a header and at least one row.")
        tables[entity_id] = (rows[0], rows[1:])
    elif suffix == "xlsx":
        # Read values only; formulas are not executed or accepted as cached results.
        with ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 50_000_000:
                raise ValueError("Expanded Excel dataset exceeds 50 MB.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        try:
            for sheet in book:
                rows = list(sheet.values)
                if len(rows) < 2:
                    raise ValueError("Each Excel table needs a header and rows.")
                if any(
                    isinstance(v, str) and v.startswith("=")
                    for row in rows
                    for v in row
                ):
                    raise ValueError("Upload literal Excel values, not formulas.")
                tables[sheet.title] = (list(rows[0]), [list(r) for r in rows[1:]])
        finally:
            book.close()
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


def parse_datasets(
    files: tuple[tuple[str, bytes], ...], model: EntityRelationshipDesign
) -> SyntheticDataset:
    """Combine explicit per-table CSV uploads without replacing missing records."""
    if sum(len(data) for _, data in files) > 20_000_000:
        raise ValueError("Combined dataset upload exceeds 20 MB.")
    digest = hashlib.sha256()
    tables = []
    for name, data in files:
        identity = name.rsplit(".", 1)[0]
        aliases = {entity.name: entity.entity_id for entity in model.entities}
        identity = aliases.get(identity, identity)
        parsed = parse_dataset(data, name, model, identity)
        tables.extend(parsed.tables)
        digest.update(len(name.encode()).to_bytes(8, "big") + name.encode())
        digest.update(len(data).to_bytes(8, "big") + data)
    if len({table.entity_id for table in tables}) != len(tables):
        raise ValueError("Each uploaded ER table must appear only once.")
    return SyntheticDataset(
        title="Uploaded test dataset",
        origin="uploaded",
        source_sha256=digest.hexdigest(),
        tables=tables,
        scenario_coverage=[],
        limitations=["Review scenario coverage against the approved cases."],
    )
