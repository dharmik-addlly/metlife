"""Build the self-contained, three-page A4 HTML build brief."""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "AIAE_Business_Requirements_Document_v0.1.md"
TARGET = HERE / "AIAE_Business_Requirements_Document_v0.1.html"
ADDLLY_LOGO = HERE / "addlly-logo.png"
METLIFE_LOGO = HERE / "metlife-logo.png"


def data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


addlly_logo_uri = data_uri(ADDLLY_LOGO)
metlife_logo_uri = data_uri(METLIFE_LOGO)


def header() -> str:
    return (
        '<header class="sheet-head">'
        f'<img class="addlly-logo" src="{addlly_logo_uri}" alt="Addlly AI">'
        '<span>AIAE · Build Requirements</span>'
        f'<img class="metlife-logo" src="{metlife_logo_uri}" alt="MetLife">'
        '</header>'
    )


def inline(value: str) -> str:
    value = html.escape(value.strip())
    value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", value)
    value = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", value)
    return value


def render_flow(line: str) -> str:
    steps = [item.strip() for item in line.removeprefix(":::flow").split("|") if item.strip()]
    items: list[str] = []
    for index, step in enumerate(steps, 1):
        items.append(
            f'<div class="flow-step"><span>{index:02d}</span><strong>{inline(step)}</strong></div>'
        )
        if index < len(steps):
            items.append('<div class="flow-arrow" aria-hidden="true">›</div>')
    return '<div class="flow" role="img" aria-label="Process flow">' + "".join(items) + "</div>"


def blocks(markdown: str) -> str:
    lines = markdown.strip().splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or line == "---":
            i += 1
            continue
        if line.startswith(":::flow"):
            out.append(render_flow(line))
            i += 1
            continue
        if line.startswith("### "):
            out.append(f"<h2>{inline(line[4:])}</h2>")
            i += 1
            continue
        if line.startswith("| "):
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([cell.strip() for cell in lines[i].strip().strip("|").split("|")])
                i += 1
            head = rows[0]
            body = rows[2:] if len(rows) > 1 and all(re.fullmatch(r":?-{3,}:?", c) for c in rows[1]) else rows[1:]
            table = ["<table><thead><tr>"]
            table.extend(f"<th>{inline(cell)}</th>" for cell in head)
            table.append("</tr></thead><tbody>")
            table.extend(
                "<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>"
                for row in body
            )
            table.append("</tbody></table>")
            out.append("".join(table))
            continue
        if line.startswith("- "):
            items: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:])
                i += 1
            out.append('<ul>' + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
            continue
        para = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^(?:### |\| |- |:::flow|---$)", lines[i].strip()
        ):
            para.append(lines[i].strip())
            i += 1
        content = inline(" ".join(para))
        css_class = ' class="source-note"' if content.startswith("This build brief was prepared") else ""
        out.append(f"<p{css_class}>{content}</p>")
    return "\n".join(out)


source = SOURCE.read_text(encoding="utf-8")
title_match = re.search(r"^# (.+)$", source, flags=re.M)
if not title_match:
    raise ValueError("Document title is missing")
title = title_match.group(1)

page_matches = list(re.finditer(r"^## Page (\d+) — (.+)$", source, flags=re.M))
if len(page_matches) != 3:
    raise ValueError(f"Expected 3 pages; found {len(page_matches)}")

front = source[title_match.end():page_matches[0].start()].strip()
pages: list[str] = []
for index, match in enumerate(page_matches):
    number = int(match.group(1))
    name = match.group(2).strip()
    end = page_matches[index + 1].start() if index + 1 < len(page_matches) else len(source)
    body = source[match.end():end].strip()
    intro = f'<div class="document-intro">{blocks(front)}</div>' if number == 1 else ""
    display_title = title if number == 1 else name
    subtitle = f'<div class="page-subtitle">{html.escape(name)}</div>' if number == 1 else ""
    pages.append(
        f'<section class="sheet page-{number}" id="page-{number}" aria-label="Page {number}: {html.escape(name)}">'
        + header()
        + f'<div class="section-kicker">PAGE {number} OF 3</div>'
        + f'<h1>{html.escape(display_title)}</h1>{subtitle}{intro}'
        + f'<main class="sheet-body">{blocks(body)}</main>'
        + f'<footer><span>MetLife Lead Management · AIAE</span><span>Page {number} of 3</span></footer>'
        + '</section>'
    )


css = r"""
:root{--navy:#123850;--blue:#0875ad;--teal:#1f9d9a;--ink:#263b49;--muted:#607584;--line:#d8e4eb;--wash:#f3f7fa;--head:#e9f2f7}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#e9eef2;color:var(--ink);font:9.25pt/1.42 "Segoe UI",Arial,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.document{padding:8mm 0 16mm}
.sheet{display:flex;flex-direction:column;position:relative;width:210mm;height:297mm;overflow:hidden;margin:0 auto 8mm;padding:10mm 15mm 9mm;background:#fff;border-top:2.5mm solid var(--navy);box-shadow:0 3mm 11mm rgba(19,49,67,.14);break-after:page;page-break-after:always}
.sheet:last-child{break-after:auto;page-break-after:auto}
.sheet-head{display:flex;align-items:center;justify-content:space-between;gap:5mm;height:10mm;padding-bottom:2.2mm;border-bottom:.25mm solid var(--line);color:var(--muted);font-size:7.2pt;letter-spacing:.035em}
.sheet-head,.section-kicker,h1,.page-subtitle,.document-intro,footer{flex-shrink:0}
.sheet-head span{flex:1;text-align:center}
.sheet-head img{display:block;object-fit:contain}
.addlly-logo{width:22mm;height:5mm;object-position:left center}
.metlife-logo{width:29mm;height:7mm;object-position:right center}
.section-kicker{margin:5mm 0 1.2mm;color:var(--blue);font-size:7pt;font-weight:750;letter-spacing:.15em}
h1{margin:0;color:var(--navy);font-size:21pt;line-height:1.1;letter-spacing:-.025em}
.page-1 h1{font-size:25pt;max-width:150mm}
.page-subtitle{margin:1.6mm 0 2.6mm;color:var(--blue);font-size:11pt;font-weight:650}
.document-intro{margin:0 0 2mm;padding:2.4mm 3mm;background:linear-gradient(90deg,var(--wash),#fff);border-left:.8mm solid var(--teal)}
.document-intro p{margin:0 0 1mm;font-size:8.3pt;color:var(--muted)}
.document-intro p:last-child{margin-bottom:0;color:var(--ink)}
.sheet-body{flex:1;min-height:0}
h2{margin:3.7mm 0 1.5mm;color:var(--navy);font-size:11pt;line-height:1.2}
p{margin:0 0 2.4mm}
strong{color:var(--navy)}
table{width:100%;margin:1.2mm 0 2.8mm;border-collapse:collapse;table-layout:fixed;font-size:8.35pt;line-height:1.3}
th{padding:1.7mm 2mm;text-align:left;vertical-align:top;background:var(--head);color:var(--navy);border-bottom:.4mm solid #b8d2e1}
td{padding:1.55mm 2mm;vertical-align:top;border-bottom:.2mm solid var(--line);overflow-wrap:anywhere}
td:first-child{width:28%;color:var(--navy);font-weight:650}
tbody tr:nth-child(even){background:#f8fafc}
ul{display:grid;gap:1.25mm;margin:1mm 0 2.8mm;padding-left:5.2mm}
li{padding-left:.7mm}
li::marker{color:var(--teal)}
.flow{display:flex;align-items:stretch;gap:1.1mm;margin:2.6mm 0 3.4mm;padding:2.4mm;background:var(--wash);border:1px solid var(--line);border-radius:1.5mm}
.flow-step{display:flex;flex:1;min-width:0;flex-direction:column;justify-content:center;gap:.7mm;padding:2.1mm 1.3mm;background:#fff;border-top:.7mm solid var(--blue);box-shadow:0 .5mm 1.5mm rgba(18,56,80,.06)}
.flow-step span{color:var(--teal);font-size:6.3pt;font-weight:750;letter-spacing:.08em}
.flow-step strong{font-size:7.15pt;line-height:1.25}
.flow-arrow{align-self:center;color:var(--blue);font-size:15pt;line-height:1}
.source-note{margin-top:3mm!important;padding-top:2mm;border-top:.25mm solid var(--line);color:var(--muted);font-size:7.2pt}
.page-2 table{font-size:8pt}.page-2 td{padding:1.35mm 2mm}.page-2 h2{margin-top:3mm}
.page-3 table{font-size:7.9pt}.page-3 td{padding:1.25mm 2mm}.page-3 h2{margin-top:2.7mm}.page-3 ul{gap:.9mm;margin-bottom:2.2mm}
footer{display:flex;justify-content:space-between;align-items:center;height:8mm;margin-top:2mm;padding-top:2mm;border-top:.25mm solid var(--line);color:var(--muted);font-size:7pt;letter-spacing:.02em}
@media screen{.sheet:target{outline:1mm solid var(--teal);outline-offset:2mm}}
@media print{@page{size:A4 portrait;margin:0}html,body{width:210mm;background:#fff}.document{padding:0}.sheet{margin:0;box-shadow:none;break-after:page;page-break-after:always}.sheet:last-child{break-after:auto;page-break-after:auto}}
"""


document = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    f'<title>{html.escape(title)} · v0.2</title>'
    '<meta name="description" content="Three-page A4 build requirements brief for AIAE Lead Management.">'
    f'<style>{css}</style></head><body><div class="document">{"".join(pages)}</div></body></html>'
)
TARGET.write_text(document, encoding="utf-8")
print(f"Wrote {TARGET} (3 A4 pages)")
