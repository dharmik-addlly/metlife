"""Measure sample rows during extraction without inferring business rules.

The private index records physical row numbers and observed storage types.
It never establishes identity, production uniqueness, authority or allowed use.
"""

from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date, datetime, time

from pydantic import BaseModel, Field

_MAX_CELLS = 50_000


class ColumnObservation(BaseModel):
    """A candidate field in the visible sample, with no retained customer values."""

    name: str
    empty: int
    observed_types: dict[str, int]
    number_formats: list[str] = Field(default_factory=list)
    duplicate_count: int
    candidate_identifier: bool


class TableObservation(BaseModel):
    """Use one-based worksheet row or CSV record numbers as evidence coordinates."""

    sheet: str | None
    candidate_header_row: int | None
    data_rows: list[int]
    columns: list[ColumnObservation]
    preserve_document: bool


def cell_type(value: object) -> str:
    """Describe cell storage, preserving numeric-looking text and formulas."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, datetime):
        return "datetime"
    if isinstance(value, date):
        return "date"
    if isinstance(value, time):
        return "time"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str) and value.startswith("="):
        return "formula (not evaluated)"
    return "text"


def table_headers(row: Sequence[object]) -> list[str] | None:
    """Only complete and distinct text labels are possible headers."""
    headers = list(row)
    while headers and headers[-1] is None:
        headers.pop()
    if not headers or any(not isinstance(h, str) or not h.strip() for h in headers):
        return None
    return headers if len(set(headers)) == len(headers) else None


class SampleScan:
    """Bound the optional index independently of the document extraction limit."""

    def __init__(self) -> None:
        """Set one shared cell allowance for all sheets in the source file."""
        self.remaining = _MAX_CELLS
        self.rows: dict[str | None, list[tuple[int, tuple]]] = defaultdict(list)

        self.formats: dict[str | None, dict[int, tuple]] = defaultdict(dict)

    def add(
        self,
        sheet: str | None,
        number: int,
        row: Sequence[object],
        formats: Sequence[str | None] = (),
    ) -> None:
        """Capture actual cells from the existing reader, never a reparsed preview."""
        if self.remaining < 0:
            return
        self.remaining -= max(len(row), 1)
        if self.remaining < 0:
            self.rows.clear()
            self.formats.clear()
        elif any(v is not None for v in row):
            self.rows[sheet].append((number, tuple(row)))
            if any(f and f != "General" for f in formats):
                self.formats[sheet][number] = tuple(formats)

    def observations(self) -> list[TableObservation]:
        """Retain locations and counts, never the duplicate or identifying values."""
        if (
            sum(
                max(len(row) for _, row in rows) * len(rows)
                for rows in self.rows.values()
            )
            > _MAX_CELLS
        ):
            return []
        return [
            _observe(sheet, rows, self.formats[sheet])
            for sheet, rows in self.rows.items()
        ]


def _observe(
    sheet: str | None, rows: list[tuple[int, tuple]], formats: dict[int, tuple]
) -> TableObservation:
    """A preamble or ambiguous layout always keeps the full document for review."""
    width = max(
        (j for _, row in rows for j, v in enumerate(row, 1) if v is not None),
        default=0,
    )
    # Only the first full-width row can be a candidate header. A later
    # data row must never stand in for a blank or duplicated header.
    start, headers = -1, []
    for i, (_, row) in enumerate(rows):
        if width and len(row) >= width and row[width - 1] is not None:
            if labels := table_headers(row):
                start, headers = i, labels
            break
    data = rows[start + 1 :]
    columns = []
    for index, name in enumerate(headers):
        nonempty = [
            row[index]
            for _, row in data
            if len(row) > index and row[index] not in ("", None)
        ]
        distinct = {(cell_type(v), str(v)) for v in nonempty}
        columns.append(
            ColumnObservation(
                name=name,
                empty=len(data) - len(nonempty),
                observed_types=dict(Counter(map(cell_type, nonempty))),
                number_formats=sorted(
                    {
                        formats[n][index]
                        for n, row in data
                        if n in formats
                        and len(row) > index
                        and row[index] not in (None, "")
                        and len(formats[n]) > index
                        and formats[n][index] not in (None, "General", "")
                    }
                ),
                duplicate_count=len(nonempty) - len(distinct),
                candidate_identifier=len(data) > 1 and len(distinct) == len(data),
            )
        )
    return TableObservation(
        sheet=sheet,
        candidate_header_row=rows[start][0] if start >= 0 else None,
        data_rows=[n for n, _ in data],
        columns=columns,
        preserve_document=start != 0,
    )
