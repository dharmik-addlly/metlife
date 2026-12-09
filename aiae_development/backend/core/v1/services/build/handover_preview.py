"""Create bounded spreadsheet previews for approved handover artifacts. The API

can show a sample of rows and columns without returning the whole workbook.
"""

import csv
from collections.abc import Iterable, Sequence
from io import BytesIO, StringIO
from itertools import islice
from pathlib import PurePosixPath

from openpyxl import load_workbook

_ROWS = 250
_COLUMNS = 80


def spreadsheet_preview(path: str, content: bytes) -> list[dict] | None:
    """Return headers and literal rows for package CSVs and the generated workbook."""
    if path.lower().endswith(".csv"):
        try:
            reader = csv.reader(StringIO(content.decode("utf-8-sig"), newline=""))
            return [_sheet(PurePosixPath(path).stem, reader)]
        except UnicodeDecodeError, csv.Error:
            return None
    if path != "dataset/test-data.xlsx":
        return None
    workbook = load_workbook(BytesIO(content), read_only=True)
    try:
        return [
            _sheet(sheet.title, sheet.iter_rows(max_col=_COLUMNS + 1, values_only=True))
            for sheet in workbook.worksheets
        ]
    finally:
        workbook.close()


def _sheet(name: str, rows: Iterable[Sequence[object]]) -> dict:
    """Build a bounded preview with column names and a limited set of data rows."""
    sampled = list(islice(rows, _ROWS + 2))
    width = max(
        (
            index + 1
            for row in sampled
            for index, value in enumerate(row)
            if value not in (None, "")
        ),
        default=0,
    )
    headers = sampled[0] if sampled else ()
    return {
        "name": name,
        "columns": [
            str(headers[index])
            if index < len(headers) and headers[index] not in (None, "")
            else f"Column {index + 1}"
            for index in range(min(width, _COLUMNS))
        ],
        "rows": [list(row[: min(width, _COLUMNS)]) for row in sampled[1 : _ROWS + 1]],
        "truncated": len(sampled) > _ROWS + 1 or width > _COLUMNS,
    }
