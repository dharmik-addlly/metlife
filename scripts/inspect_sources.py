from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader


def cell_value(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def inspect_workbook(path: Path) -> dict:
    workbook = load_workbook(path, data_only=False, read_only=False)
    sheets = []
    for sheet in workbook.worksheets:
        populated = []
        for row in sheet.iter_rows():
            values = [cell_value(cell.value) for cell in row]
            if any(value not in (None, "") for value in values):
                populated.append({"row": row[0].row, "values": values})
        sheets.append(
            {
                "title": sheet.title,
                "max_row": sheet.max_row,
                "max_column": sheet.max_column,
                "freeze_panes": str(sheet.freeze_panes) if sheet.freeze_panes else None,
                "merged_ranges": [str(rng) for rng in sheet.merged_cells.ranges],
                "tables": list(sheet.tables.keys()),
                "charts": len(sheet._charts),
                "images": len(sheet._images),
                "auto_filter": sheet.auto_filter.ref,
                "populated_rows": populated,
            }
        )
    return {"path": str(path), "sheetnames": workbook.sheetnames, "sheets": sheets}


def inspect_pdf(path: Path) -> dict:
    reader = PdfReader(path)
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        pages.append({"page": index, "text": page.extract_text() or ""})
    return {"path": str(path), "pages": pages}


def main() -> None:
    source_workbook = Path(sys.argv[1])
    source_pdf = Path(sys.argv[2])
    template_workbook = Path(sys.argv[3])
    output_dir = Path(sys.argv[4])
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "source_workbook.json").write_text(
        json.dumps(inspect_workbook(source_workbook), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (output_dir / "blueprint_pdf.json").write_text(
        json.dumps(inspect_pdf(source_pdf), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (output_dir / "template_workbook.json").write_text(
        json.dumps(inspect_workbook(template_workbook), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
