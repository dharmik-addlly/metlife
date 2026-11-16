"""Render the concise AIAE BRD as a self-contained four-page A4 HTML file."""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "AIAE_Business_Requirements_Document_v1.0.md"
TARGET = HERE / "AIAE_Business_Requirements_Document_v1.0.html"


def data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def inline(value: str) -> str:
    value = html.escape(value.strip())
    value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", value)
    return value


def render_blocks(markdown: str) -> str:
    lines = markdown.strip().splitlines()
    rendered: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line or line == "---" or line.startswith("<!--"):
            index += 1
            continue
        if line.startswith("### "):
            rendered.append(f"<h2>{inline(line[4:])}</h2>")
            index += 1
            continue
        if line.startswith("| "):
            rows: list[list[str]] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append([cell.strip() for cell in lines[index].strip().strip("|").split("|")])
                index += 1
            header = rows[0]
            body_start = 2 if len(rows) > 1 and all(re.fullmatch(r":?-{3,}:?", cell) for cell in rows[1]) else 1
            table = ["<table><thead><tr>"]
            table.extend(f"<th>{inline(cell)}</th>" for cell in header)
            table.append("</tr></thead><tbody>")
            for row in rows[body_start:]:
                table.append("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>")
            table.append("</tbody></table>")
            rendered.append("".join(table))
            continue
        if re.match(r"^- ", line):
            items: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(lines[index].strip()[2:])
                index += 1
            rendered.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
            continue
        if re.match(r"^\d+\. ", line):
            items = []
            while index < len(lines) and re.match(r"^\d+\. ", lines[index].strip()):
                items.append(re.sub(r"^\d+\. ", "", lines[index].strip()))
                index += 1
            rendered.append("<ol>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ol>")
            continue
        paragraph = [line]
        index += 1
        while index < len(lines):
            next_line = lines[index].strip()
            if not next_line or next_line == "---" or re.match(r"^(### |\| |- |\d+\. |<!--)", next_line):
                break
            paragraph.append(next_line)
            index += 1
        rendered.append(f"<p>{inline(' '.join(paragraph))}</p>")
    return "\n".join(rendered)


source = SOURCE.read_text(encoding="utf-8")
title = re.search(r"^# (.+)$", source, re.MULTILINE)
subtitle = re.search(r"^## (.+)$", source, re.MULTILINE)
pages = list(re.finditer(r"^## Page (\d+) — (.+)$", source, re.MULTILINE))
if not title or not subtitle or len(pages) != 4:
    raise ValueError("Expected a title, subtitle and exactly four page sections")

metadata = source[subtitle.end() : pages[0].start()].strip().replace("---", "").strip()
addlly_logo = data_uri(HERE / "addlly-logo.png")
metlife_logo = data_uri(HERE / "metlife-logo.png")


def page_header() -> str:
    return (
        '<header class="sheet-head">'
        f'<img src="{addlly_logo}" alt="Addlly AI">'
        '<span>AIAE · Business Requirements</span>'
        f'<img src="{metlife_logo}" alt="MetLife">'
        "</header>"
    )


sections: list[str] = []
for page_index, match in enumerate(pages):
    number = int(match.group(1))
    page_name = match.group(2).strip()
    end = pages[page_index + 1].start() if page_index + 1 < len(pages) else len(source)
    body = source[match.end() : end]
    if number == 1:
        heading = f"<h1>{html.escape(title.group(1))}</h1><div class=\"subtitle\">{html.escape(subtitle.group(1))}</div>"
        meta = f'<div class="metadata">{render_blocks(metadata)}</div>'
    else:
        heading = f"<h1>{html.escape(page_name)}</h1>"
        meta = ""
    sections.append(
        f'<section class="sheet page-{number}" aria-label="Page {number}: {html.escape(page_name)}">'
        + page_header()
        + f'<div class="kicker">PAGE {number} OF 4</div>'
        + heading
        + meta
        + f'<main>{render_blocks(body)}</main>'
        + f'<footer><span>AIAE Lead-Nurturing POC Generation Pilot · BRD v1.0</span><span>{number} / 4</span></footer>'
        + "</section>"
    )


css = """
:root{--navy:#123850;--blue:#0875ad;--teal:#169b9b;--ink:#263b49;--muted:#637985;--line:#d8e4eb;--wash:#f3f7fa;--head:#e9f2f7}
*{box-sizing:border-box}html{background:#e9eef2}body{margin:0;color:var(--ink);font:8.65pt/1.34 "Segoe UI",Arial,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}.document{padding:8mm 0 16mm}.sheet{display:flex;flex-direction:column;width:210mm;height:297mm;overflow:hidden;margin:0 auto 8mm;padding:9mm 13mm 7mm;background:#fff;border-top:2.2mm solid var(--navy);box-shadow:0 3mm 11mm rgba(19,49,67,.14);break-after:page;page-break-after:always}.sheet+.sheet{break-before:page;page-break-before:always}.sheet:last-child{break-after:auto;page-break-after:auto}.sheet-head,.kicker,h1,.subtitle,.metadata,footer{flex-shrink:0}.sheet-head{display:flex;align-items:center;justify-content:space-between;height:9mm;padding-bottom:2mm;border-bottom:.25mm solid var(--line);color:var(--muted);font-size:6.8pt;letter-spacing:.04em}.sheet-head span{flex:1;text-align:center}.sheet-head img:first-child{width:21mm;height:5mm;object-fit:contain;object-position:left}.sheet-head img:last-child{width:29mm;height:7mm;object-fit:contain;object-position:right}.kicker{margin:4mm 0 1mm;color:var(--blue);font-size:6.7pt;font-weight:750;letter-spacing:.16em}h1{margin:0 0 2mm;color:var(--navy);font-size:20pt;line-height:1.08;letter-spacing:-.02em}.page-1 h1{font-size:25pt;margin-bottom:1mm}.subtitle{margin-bottom:2mm;color:var(--blue);font-size:11pt;font-weight:650}.metadata{padding:2mm 2.5mm;background:var(--wash);border-left:.8mm solid var(--teal)}.metadata p{margin:0;font-size:7.2pt;line-height:1.3}.metadata br{display:none}main{flex:1;min-height:0}h2{margin:2.7mm 0 1.1mm;color:var(--navy);font-size:10.3pt;line-height:1.15}p{margin:0 0 1.8mm}strong{color:var(--navy)}code{padding:.1mm .5mm;background:var(--wash);border-radius:.5mm;font:7.8pt Consolas,monospace;color:var(--navy)}table{width:100%;margin:.8mm 0 2mm;border-collapse:collapse;table-layout:fixed;font-size:7.45pt;line-height:1.24}th{padding:1.2mm 1.5mm;text-align:left;vertical-align:top;background:var(--head);color:var(--navy);border-bottom:.4mm solid #b8d2e1}td{padding:1.05mm 1.5mm;vertical-align:top;border-bottom:.2mm solid var(--line);overflow-wrap:anywhere}tbody tr:nth-child(even){background:#fafcfd}th:first-child,td:first-child{width:20%;color:var(--navy);font-weight:650}.page-2 th:first-child,.page-2 td:first-child{width:10%}.page-4 th:first-child,.page-4 td:first-child{width:33%}ul,ol{margin:.7mm 0 2mm;padding-left:5mm}li{margin-bottom:.75mm;padding-left:.5mm}li::marker{color:var(--teal);font-weight:700}.page-2 table{font-size:7.15pt}.page-2 td{padding:.9mm 1.35mm}.page-3 table{font-size:7.35pt}.page-4{font-size:8.25pt}.page-4 h2{margin-top:2.3mm}.page-4 li{margin-bottom:.55mm}footer{display:flex;justify-content:space-between;align-items:end;height:6mm;margin-top:1.5mm;padding-top:1.7mm;border-top:.25mm solid var(--line);color:var(--muted);font-size:6.6pt;letter-spacing:.02em}@media print{@page{size:A4 portrait;margin:0}html,body{width:210mm;background:#fff}.document{padding:0}.sheet{margin:0;box-shadow:none}}
"""

document = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    '<title>AIAE Lead-Nurturing POC Generation Pilot · BRD v1.0</title>'
    '<meta name="description" content="Four-page business requirements document for the AIAE lead-nurturing POC generation pilot.">'
    f"<style>{css}</style></head><body><div class=\"document\">{''.join(sections)}</div></body></html>"
)
TARGET.write_text(document, encoding="utf-8")
print(f"Wrote {TARGET} ({len(sections)} A4 pages)")
