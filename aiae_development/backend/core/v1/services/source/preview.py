"""Preview uploads without flattening or evaluating spreadsheet cells.

Produces bounded sheet and text views while preserving exact raw formatting
and formula boundaries.
"""

import csv
from collections.abc import Iterable, Iterator
from io import BytesIO, StringIO
from pathlib import PurePath
from typing import Any

import xlrd
from openpyxl import load_workbook

from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    _decode,
    _display_value,
    _normalize,
    _validate_zip_archive,
    extract_source,
)
from model.api.v1.source import ArtifactPreview, PreviewSheet

_MAX_CHARS = 40_000
_MAX_SHEETS = 32
_MAX_ROWS = 250
_MAX_COLUMNS = 80


def extract_preview(filename: str, data: bytes) -> ArtifactPreview:
    """Keep ordinary document extraction and sample workbook cells in one pass."""
    path = PurePath(filename)
    extension = path.suffix.lower()
    try:
        if extension == ".csv":
            reader = csv.reader(StringIO(_decode(data), newline=""))
            return _tables([(path.stem, reader)], extension)
        if extension == ".xlsx":
            _validate_zip_archive(data)
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=False)
            try:
                return _tables(
                    (
                        (sheet.title, _xlsx_rows(sheet))
                        for sheet in workbook.worksheets
                        if sheet.sheet_state == "visible"
                    ),
                    extension,
                )
            finally:
                workbook.close()
        elif extension == ".xls" and not data.lstrip().startswith(b"<"):
            workbook = xlrd.open_workbook(file_contents=data, on_demand=True)
            try:
                return _tables(
                    (
                        (sheet.name, _xls_rows(sheet))
                        for sheet in workbook.sheets()
                        if getattr(sheet, "visibility", 0) == 0
                    ),
                    extension,
                )
            finally:
                workbook.release_resources()
        else:
            text = extract_source(
                filename, data, max_output_characters=_MAX_CHARS, extract_pdf_text=True
            )
            return ArtifactPreview(text=text if isinstance(text, str) else "")
    except SourceExtractionError:
        raise
    except Exception as error:
        raise SourceExtractionError("The document could not be read safely.") from error


def _xlsx_rows(sheet: Any) -> Iterator[list[str]]:
    """Ignore formatted padding and keep literal formula text and zero-padded IDs."""
    for row in sheet.iter_rows(max_col=_MAX_COLUMNS + 1):
        cells = [_display_value(cell.value, cell.number_format) for cell in row]
        while cells and cells[-1] == "":
            cells.pop()
        yield cells


def _xls_rows(sheet: Any) -> Iterator[list[str]]:
    """Limit the width before reading values from the legacy workbook."""
    for row in range(sheet.nrows):
        yield [
            _display_value(sheet.cell_value(row, column))
            for column in range(min(sheet.ncols, _MAX_COLUMNS + 1))
        ]


def _tables(
    sources: Iterable[tuple[str, Iterable[list[str]]]], extension: str
) -> ArtifactPreview:
    """Share a character budget across visible sheets."""
    sheets = []
    blocks = []
    remaining = _MAX_CHARS
    for name, records in sources:
        if len(sheets) >= _MAX_SHEETS or remaining <= 0:
            sheets[-1].truncated = True
            break
        rows, truncated = _sample(records, remaining)
        remaining -= len(name) + sum(len(cell) for row in rows for cell in row)
        if block := _text(name, rows, extension):
            blocks.append(block)
        width = max(map(len, rows), default=0)
        for row in rows:
            row.extend([""] * (width - len(row)))
        headers = rows.pop(0) if rows else []
        sheets.append(
            PreviewSheet(
                name=name,
                columns=[
                    value or f"Column {index}" for index, value in enumerate(headers, 1)
                ],
                rows=rows,
                truncated=truncated,
            )
        )
    text = "\n\n".join(blocks)[:_MAX_CHARS]
    return ArtifactPreview(text=_normalize(text) if text.strip() else "", sheets=sheets)


def _sample(
    records: Iterable[list[str]], remaining: int
) -> tuple[list[list[str]], bool]:
    """Take complete rows, except for an oversized first row."""
    rows = []
    truncated = False
    for record in records:
        if len(rows) > _MAX_ROWS:
            return rows, True
        truncated |= len(record) > _MAX_COLUMNS
        row = record[:_MAX_COLUMNS]
        size = sum(map(len, row))
        if size > remaining:
            if not rows:
                clipped = []
                for value in row:
                    clipped.append(value[:remaining])
                    remaining -= len(clipped[-1])
                rows.append(clipped)
            return rows, True
        remaining -= size
        rows.append(row)
    return rows, truncated


def _text(name: str, rows: list[list[str]], extension: str) -> str:
    """Render legacy text before adding synthetic labels and padding cells."""
    if extension == ".csv":
        output = StringIO(newline="")
        csv.writer(output, lineterminator="\n").writerows(rows)
        return output.getvalue()
    body = []
    for number, row in enumerate(rows, 1):
        value = "\t".join(row).rstrip()
        if value:
            body.append(f"Row {number}\t{value}" if extension == ".xlsx" else value)
    return f"Worksheet: {name}\n" + "\n".join(body) if body else ""
