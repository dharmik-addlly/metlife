"""Check exported A4 PDFs, including copy/search text and Japan requirement IDs."""
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

root = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/aiae-clarity-review/output")
report = {}
for name in ("reviewed", "repository", "prd", "brd", "architecture", "technical"):
    expected = json.loads((root / f"{name}-render.json").read_text())["print"]["pages"]
    reader = PdfReader(root / f"{name}.pdf")
    errors, landscape, extracted = [], [], []
    if len(reader.pages) != expected:
        errors.append(f"Expected {expected} pages; got {len(reader.pages)}")
    for number, page in enumerate(reader.pages, 1):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        sizes = sorted((width, height))
        if abs(sizes[0] - 595.28) > 1 or abs(sizes[1] - 841.89) > 1:
            errors.append(f"Page {number}: non-A4 size")
        if width > height:
            landscape.append(number)
        text = page.extract_text() or ""
        extracted.append(text)
        if f"Page {number} of {expected}" not in re.sub(r"\s+", " ", text):
            errors.append(f"Page {number}: missing or incorrect footer")
        if len(text.strip()) < 25:
            errors.append(f"Page {number}: almost empty")
        if any(0xE000 <= ord(c) <= 0xF8FF or c == "\ufffd" for c in text):
            errors.append(f"Page {number}: unreadable copy/search character")
        if re.search(r"\bG5\b|near.threshold|edge review|reference settings", text, re.I):
            errors.append(f"Page {number}: retired gate or settings-page content")
    if name in ("reviewed", "repository", "prd"):
        text = "\n".join(extracted)
        for requirement in (f"JP-{n:02}" for n in range(1, 31) if n != 28):
            if requirement not in text:
                errors.append(f"Missing searchable requirement: {requirement}")
        for term in ("丁寧語", "敬語", "最敬語", "はい", "イエス"):
            if term not in text:
                errors.append(f"Missing searchable Japanese term: {term}")
    report[name] = {"pages": len(reader.pages), "landscapePages": landscape, "errors": errors}
    print(name, len(reader.pages), "pages; errors:", len(errors), flush=True)
    if errors:
        print(errors[:10], flush=True)
(root / "pdf-validation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
if any(value["errors"] for value in report.values()):
    raise SystemExit("PDF validation failed")
