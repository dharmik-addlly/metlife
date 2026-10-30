from __future__ import annotations

import sys
from pathlib import Path

import pymupdf


def main() -> None:
    source = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])
    pages = [int(value) for value in sys.argv[3:]]
    output_dir.mkdir(parents=True, exist_ok=True)
    document = pymupdf.open(source)
    matrix = pymupdf.Matrix(2.0, 2.0)
    for page_number in pages:
        page = document[page_number - 1]
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        pixmap.save(output_dir / f"page-{page_number:02d}.png")


if __name__ == "__main__":
    main()
