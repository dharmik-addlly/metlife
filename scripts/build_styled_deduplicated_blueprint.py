"""Restore the V0 blueprint's fixed PDF design while removing repeated banners.

The Word export of the deduplicated DOCX reflowed the fixed-layout blueprint.
This script applies the same visible editorial removals to the styled backup PDF.
"""

from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
V0 = ROOT / "docs/aiae/blueprint/V0"
SOURCE = V0 / "AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Original_Backup.pdf"
OUTPUT = V0 / "AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Deduplicated.pdf"
TEMP = V0 / "AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Styled_Candidate.pdf"

# Physical page numbers. The first meaningful copy of each standalone banner stays.
BANNERS = {
    "Design reference for a separately approved later market implementation.":
        [34, 35, 38, 39, 40, 57, 61, 65, 66, 80, 82, 144, 149, 150],
    "MetLife leads SIT, QA and UAT.": [80, 82, 83],
    "Reference design for a separately approved future outcome study.": [57, 58, 61],
    "Japan POC validation reference": [16, 20],
}


def banner_rectangle(page: pymupdf.Page, phrase: str) -> pymupdf.Rect:
    hits = page.search_for(phrase)
    if len(hits) != 1:
        raise ValueError(f"Page {page.number + 1}: expected one hit for {phrase!r}, got {len(hits)}")
    hit = hits[0]
    drawings = [
        item["rect"]
        for item in page.get_drawings()
        if item.get("fill") is not None
        and item["rect"].contains(hit)
        and 450 < item["rect"].width < 500
        and item["rect"].height < 85
    ]
    if len(drawings) != 1:
        raise ValueError(f"Page {page.number + 1}: expected one banner box, got {drawings}")
    rect = drawings[0]
    if abs(rect.x0 - 51) > 0.1 or abs(rect.x1 - 544.5) > 0.1:
        raise ValueError(f"Page {page.number + 1}: unexpected banner bounds {rect}")
    return rect


def main() -> None:
    document = pymupdf.open(SOURCE)
    if len(document) != 192:
        raise ValueError(f"Expected 192 source pages, got {len(document)}")
    removed = 0
    for phrase, numbers in BANNERS.items():
        for number in numbers:
            page = document[number - 1]
            rect = banner_rectangle(page, phrase)
            # Expand slightly to cover the coloured edge without touching adjacent content.
            page.add_redact_annot(rect + (-0.2, -0.2, 0.2, 0.2), fill=(1, 1, 1), cross_out=False)
            removed += 1
    for number in sorted({n for numbers in BANNERS.values() for n in numbers}):
        document[number - 1].apply_redactions(images=0, graphics=1, text=0)
    document.set_metadata({**document.metadata, "title": "AIAE Lead Nurturing Pilot – POC Generation Blueprint V0 (Deduplicated)"})
    document.save(TEMP, garbage=4, deflate=True)
    document.close()

    expected_counts = {
        "Design reference for a separately approved later market implementation.": 1,
        "MetLife leads SIT, QA and UAT.": 2,  # Primary banner and a contextual sentence.
        "Reference design for a separately approved future outcome study.": 1,
        "Japan POC validation reference": 3,  # Primary banner and two contextual uses.
    }
    with pymupdf.open(TEMP) as result:
        if len(result) != 192:
            raise ValueError("The styled PDF does not have 192 pages")
        for phrase, expected in expected_counts.items():
            actual = sum(page.get_text().count(phrase) for page in result)
            if actual != expected:
                raise ValueError(f"Unexpected count for {phrase!r}: {actual} instead of {expected}")
        if sum(len(page.get_links()) for page in result) != 290:
            raise ValueError("The styled PDF lost a hyperlink")

    TEMP.replace(OUTPUT)
    print(f"Saved {OUTPUT} with {removed} repeated visual banners removed")


if __name__ == "__main__":
    main()
