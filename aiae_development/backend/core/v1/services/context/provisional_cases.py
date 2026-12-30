"""Resolve model-selected acceptance tables against the original extracted rows.

Never infer business outcomes or include unselected fields. Preserve the exact
cited text so source validation and independent semantic review still apply.
"""

import re

from pydantic import Field, StrictInt

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    SourceInventoryItem,
    StructuredOutput,
)
from core.v1.services.context.source_inventory import PreparedSource, owning_paths


class CaseTable(StructuredOutput):
    """Select exact worksheet columns and rows, leaving interpretation to review."""

    source_reference: str
    worksheet: str
    header_row: StrictInt
    first_row: StrictInt
    last_row: StrictInt
    id_column: str
    columns: list[str] = Field(min_length=1)
    heading: str = Field(min_length=1, max_length=120)

    def _rows(self, source: AISource) -> dict[int, list[str]]:
        """Reject ambiguous worksheet or row labels and non-original evidence."""
        if (
            isinstance(source, PreparedSource)
            or not isinstance(source.content, str)
            or not source.display_name.lower().endswith(".xlsx")
        ):
            raise ValueError("Expected original worksheet rows.")
        rows = _worksheet_rows(source).get(self.worksheet, {})
        if not 0 < self.header_row < self.first_row <= self.last_row or (
            self.last_row - self.first_row >= len(rows)
        ):
            raise ValueError("Invalid acceptance row range.")
        return rows

    def append(self, package: ContextPackageOutput, source: AISource) -> None:
        """Attach each explicit example with exact source evidence, once."""
        rows = self._rows(source)
        self._append(package, source, rows)

    def _append(
        self,
        package: ContextPackageOutput,
        source: AISource,
        rows: dict[int, list[str]],
    ) -> None:
        """Use already indexed original cells for a complete, bounded selection."""
        header = rows.get(self.header_row, [])
        names = [self.id_column, *self.columns]
        if len(set(names)) != len(names) or any(
            not name or header.count(name) != 1 for name in names
        ):
            raise ValueError("Unresolved worksheet columns.")
        key, *columns = [header.index(name) for name in names]
        if columns != list(range(key + 1, key + len(names))):
            raise ValueError("Use a contiguous set of evidence columns.")
        ref = str(source.artifact_id)
        inventory = []
        statements = []
        seen = {item.identifier for item in package.source_inventory}
        for number in range(self.first_row, self.last_row + 1):
            cells = rows.get(number, [])
            identifier = cells[key].strip() if key < len(cells) else ""
            values = [
                f"{header[i]}: {cells[i]}"
                for i in columns
                if i < len(cells) and cells[i].strip()
            ]
            if not identifier or identifier in seen or not values:
                raise ValueError("Ambiguous or empty example.")
            seen.add(identifier)
            inventory.append(
                SourceInventoryItem(
                    source_reference=ref,
                    kind="case",
                    identifier=identifier,
                    quote="\t".join(cells[key : columns[-1] + 1]),
                )
            )
            statements.append(
                ContextPackageStatementOutput(
                    text=f"{identifier}: " + " · ".join(values),
                    classification="supported",
                    source_references=[ref],
                )
            )
        if owning_paths(package, {item.identifier for item in inventory}):
            raise ValueError("Acceptance examples already have an owner.")
        sections = [s for s in package.sections if s.heading == self.heading]
        if len(sections) > 1:
            raise ValueError("Ambiguous section.")
        if sections:
            sections[0].statements.extend(statements)
        else:
            package.sections.append(
                ContextPackageSectionOutput(heading=self.heading, statements=statements)
            )
        package.source_inventory.extend(inventory)


def _worksheet_rows(source: AISource) -> dict[str, dict[int, list[str]]]:
    """Index each worksheet once, rejecting duplicate labels and row addresses."""
    sheets = {}
    current = None
    for line in source.content.splitlines():
        if line.startswith("Worksheet: "):
            name = line.removeprefix("Worksheet: ")
            if name in sheets:
                raise ValueError("Duplicate worksheet.")
            current = sheets[name] = {}
        elif current is not None and line.startswith("Row "):
            label, _, cells = line.partition("\t")
            number = int(label[4:])
            if number in current:
                raise ValueError("Duplicate worksheet row.")
            current[number] = cells.split("\t")
    return sheets


def _result_table(
    source: AISource, name: str, rows: dict[int, list[str]]
) -> CaseTable | None:
    """Recognize a test result form with an explicit ID and blank verdict column."""
    for number, header in rows.items():
        if not header or not re.fullmatch(r"(?:.+ )?ID", header[0], re.I):
            continue
        columns = [cell.casefold().strip() for cell in header]
        if "verdict" not in columns or not {
            "expected outcome",
            "expected result",
            "first stop",
        }.intersection(columns):
            continue
        stop = columns.index("verdict")
        if "actual stop" in columns:
            stop = min(stop, columns.index("actual stop"))
        if stop < 2 or not all(header[:stop]) or len(set(header[:stop])) != stop:
            return None
        last = max(rows)
        if not 0 < last - number <= 500 or not 0 < len(name) <= 120:
            return None
        for index in range(number + 1, last + 1):
            cells = rows.get(index, [])
            if (
                len(cells) < stop
                or any(cells[stop:])
                or not any(cells[1:stop])
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*[0-9]", cells[0])
            ):
                return None
        return CaseTable(
            source_reference=str(source.artifact_id),
            worksheet=name,
            header_row=number,
            first_row=number + 1,
            last_row=last,
            id_column=header[0],
            columns=header[1:stop],
            heading=name,
        )
    return None


def result_tables(
    sources: tuple[AISource, ...],
) -> dict[tuple[str, str], ContextPackageOutput]:
    """Recover exact rows only from unambiguous, unfilled result forms."""
    found = {}
    for source in sources:
        if (
            isinstance(source, PreparedSource)
            or not isinstance(source.content, str)
            or not source.display_name.lower().endswith(".xlsx")
        ):
            continue
        try:
            sheets = _worksheet_rows(source)
            for name, rows in sheets.items():
                table = _result_table(source, name, rows)
                if not table:
                    continue
                draft = ContextPackageOutput(
                    sections=[ContextPackageSectionOutput(heading=name)]
                )
                table._append(draft, source, rows)
                found[str(source.artifact_id), name] = draft
        except ValueError:
            # Ambiguous or irregular sources keep the existing model-selected path.
            continue
    return found
