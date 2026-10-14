from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
OUTPUT = ROOT / "MetLife-AIAE-India-Capability-Dependency-Delivery-Assessment.docx"
ASSETS = ROOT / "assets"

HEADER_IMAGE = ASSETS / "document-header.png"
PROGRESS_IMAGE = ASSETS / "capability-current-progress.png"
OVERLAP_IMAGE = ASSETS / "pmli-japan-aiae-overlap.png"
REUSE_IMAGE = ASSETS / "japan-to-india-reuse.png"
ACCEPTANCE_IMAGE = ASSETS / "pilot-acceptance-path.png"

AIAE_URL = "https://staging.addlly.ai/metlife-lead-nurture-aiae/index.html"
AIAE_PASSWORD = "MetLife-AIAE@07*"
INDIA_URL = "https://metlife-aiae.addlly.ai/MetLife-India-Lead-Nurturing.html"
JAPAN_URL = "https://metlife.addlly.ai/"
JAPAN_PASSWORD = "MetlifeJP@AddllyAi!07*"
SIGNOFF_URL = "https://docs.google.com/spreadsheets/d/1kDeZK7S879lgrmPIRYOuLdP5f8xJ8l3iDHViD9uMcq8/edit?usp=sharing"

NAVY = "0B3553"
DARK = "17233C"
BLUE = "0072CE"
CYAN = "20A8D2"
GREEN = "138A63"
METLIFE_GREEN = "72BF44"
AMBER = "9A5B00"
RED = "B42318"
MUTED = "5C6F8A"
LINE = "CDD9E6"
SOFT = "F4F7FA"
PALE_BLUE = "EAF4FC"
PALE_GREEN = "EAF7F1"
PALE_AMBER = "FFF4E5"
PALE_RED = "FDEDEC"
WHITE = "FFFFFF"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for key, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{key}"))
        if node is None:
            node = OxmlElement(f"w:{key}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, color=LINE, size="6") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:color"), color)


def set_width(cell, width: float) -> None:
    cell.width = Inches(width)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.find(qn("w:tcW"))
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(int(width * 1440)))
    tc_w.set(qn("w:type"), "dxa")


def repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    element = OxmlElement("w:tblHeader")
    element.set(qn("w:val"), "true")
    tr_pr.append(element)


def keep_row(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def style_run(run, size=10, color=DARK, bold=False, italic=False) -> None:
    run.font.name = "Arial"
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    run.bold = bold
    run.italic = italic


def add_hyperlink(paragraph, label: str, url: str) -> None:
    rel_id = paragraph.part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rel_id)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), BLUE)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    props.extend([color, underline])
    run.append(props)
    text = OxmlElement("w:t")
    text.text = label
    run.append(text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_field(paragraph, instruction: str, fallback="") -> None:
    run = paragraph.add_run()._r
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    value = OxmlElement("w:t")
    value.text = fallback
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run.extend([begin, instr, separate, value, end])


def update_fields_on_open(document: Document) -> None:
    settings = document.settings.element
    existing = settings.find(qn("w:updateFields"))
    if existing is None:
        existing = OxmlElement("w:updateFields")
        settings.append(existing)
    existing.set(qn("w:val"), "true")


def preserve_image_quality(document: Document) -> None:
    settings = document.settings.element
    if settings.find(qn("w:doNotAutoCompressPictures")) is None:
        settings.append(OxmlElement("w:doNotAutoCompressPictures"))
    default_dpi = settings.find(qn("w14:defaultImageDpi"))
    if default_dpi is None:
        default_dpi = OxmlElement("w14:defaultImageDpi")
        settings.append(default_dpi)
    default_dpi.set(qn("w14:val"), "330")


def add_table(document, headers, rows, widths, font_size=8.4, header_fill=NAVY):
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        set_width(cell, widths[index])
        set_cell_shading(cell, header_fill)
        set_cell_margins(cell, 105, 110, 105, 110)
        set_cell_border(cell)
        style_run(cell.paragraphs[0].add_run(header), 8.2, WHITE, True)
    repeat_header(table.rows[0])
    for row_index, values in enumerate(rows):
        row = table.add_row()
        keep_row(row)
        for col_index, value in enumerate(values):
            cell = row.cells[col_index]
            set_width(cell, widths[col_index])
            set_cell_margins(cell, 95, 110, 95, 110)
            set_cell_border(cell)
            if row_index % 2:
                set_cell_shading(cell, SOFT)
            style_run(cell.paragraphs[0].add_run(str(value)), font_size)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    document.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_ownership_table(document: Document) -> None:
    widths = [2.18, 2.42, 1.92, 1.92, 1.92]
    table = document.add_table(rows=1, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    header_data = [
        ("", ""),
        ("", ""),
        ("Regional", "Shared AIAE design, reuse and approval"),
        ("India", "Local needs, data and business approval"),
        ("Addlly", "AIAE delivery, testing and support"),
    ]
    for index, (title, subtitle) in enumerate(header_data):
        cell = table.rows[0].cells[index]
        set_width(cell, widths[index])
        set_cell_margins(cell, 120, 120, 120, 120)
        set_cell_border(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        if index < 2:
            set_cell_shading(cell, SOFT)
            continue
        set_cell_shading(cell, NAVY)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style_run(paragraph.add_run(title + "\n"), 12.5, WHITE, True)
        style_run(paragraph.add_run(subtitle), 7.8, WHITE, False, True)
    repeat_header(table.rows[0])

    rows = [
        ("Business Product Owner", "Outcomes, priorities, business decisions & acceptance", "Agnisha", "Sourabh", "Tina", "08737D", True),
        ("Enablement / Project Lead", "Planning, coordination & end-to-end delivery", "Pris", "Abhishek Gupta", "Ramtirth", "9DDEDD", False),
        ("Architecture Lead", "AIAE design, feasibility and safeguards", "Calvin", "Ajay Gautam", "Harshit", CYAN, True),
        ("Data Lead", "Data readiness, quality & access", "Nitin / Javed", "Ashish Tandon", "Harshit", "5CC8C8", False),
        ("Solutioning Lead", "India journeys, requirements and solution design", "Bhagath / Yash", "Piyush Singh", "Harshit / Lovish", "9DDEDD", True),
        ("AIAE System Owner", "AIAE roadmap, releases, support & reuse", "TBC", "TBC", "TBC", "1480B8", False),
    ]
    for role, purpose, regional, india, addlly, role_fill, odd in rows:
        row = table.add_row()
        keep_row(row)
        values = [role, purpose, regional, india, addlly]
        for index, value in enumerate(values):
            cell = row.cells[index]
            set_width(cell, widths[index])
            set_cell_margins(cell, 125, 135, 125, 135)
            set_cell_border(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cell.paragraphs[0]
            if index == 0:
                set_cell_shading(cell, role_fill)
                role_color = WHITE if role_fill in {"08737D", CYAN, "1480B8"} else NAVY
                style_run(paragraph.add_run(value), 9.4, role_color, True)
            elif index == 1:
                set_cell_shading(cell, "E7F1F5")
                style_run(paragraph.add_run(value), 8.8, NAVY)
            else:
                set_cell_shading(cell, "F5F8FB" if odd else "EAF1F6")
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                is_tbc = value == "TBC"
                style_run(paragraph.add_run(value), 9.8, RED if is_tbc else NAVY, is_tbc, is_tbc)

    note = document.add_table(rows=1, cols=2)
    note.alignment = WD_TABLE_ALIGNMENT.CENTER
    note.autofit = False
    for index, text in enumerate([
        "Names are working assignments from the supplied ownership list.",
        "The AIAE System Owner must be confirmed before build approval.",
    ]):
        cell = note.rows[0].cells[index]
        set_width(cell, 5.18)
        set_cell_border(cell, WHITE, "0")
        set_cell_margins(cell, 130, 0, 0, 0)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if index == 0 else WD_ALIGN_PARAGRAPH.RIGHT
        style_run(paragraph.add_run(text), 7.8, MUTED)


def add_status(cell, status: str) -> None:
    mapping = {
        "Demonstrated": (BLUE, PALE_BLUE),
        "In progress": (BLUE, PALE_BLUE),
        "Documented": (NAVY, "E8EFF5"),
        "Awaiting India response": (AMBER, PALE_AMBER),
        "Preliminary": (AMBER, PALE_AMBER),
        "Not started": (RED, PALE_RED),
        "To be confirmed": (AMBER, PALE_AMBER),
        "Available": (GREEN, PALE_GREEN),
    }
    color, fill = mapping.get(status, (MUTED, SOFT))
    cell.text = ""
    set_cell_shading(cell, fill)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    style_run(p.add_run(status), 8.2, color, True)


def add_section_heading(document, number: str, title: str, subtitle: str) -> None:
    p = document.add_paragraph(style="Heading 1")
    p.paragraph_format.space_after = Pt(4)
    style_run(p.add_run(f"{number}. {title}"), 20, NAVY, True)
    sub = document.add_paragraph()
    sub.paragraph_format.space_after = Pt(12)
    style_run(sub.add_run(subtitle), 10.5, MUTED)


def add_subheading(document, text: str) -> None:
    p = document.add_paragraph(style="Heading 2")
    style_run(p.add_run(text), 13, NAVY, True)


def add_callout(document, title: str, text: str, tone="blue") -> None:
    colors = {
        "blue": (BLUE, PALE_BLUE),
        "green": (GREEN, PALE_GREEN),
        "amber": (AMBER, PALE_AMBER),
        "red": (RED, PALE_RED),
    }
    accent, fill = colors[tone]
    table = document.add_table(rows=1, cols=2)
    table.autofit = False
    set_width(table.cell(0, 0), 0.10)
    set_width(table.cell(0, 1), 6.70)
    set_cell_shading(table.cell(0, 0), accent)
    set_cell_shading(table.cell(0, 1), fill)
    set_cell_margins(table.cell(0, 1), 130, 155, 130, 155)
    p = table.cell(0, 1).paragraphs[0]
    style_run(p.add_run(title + "\n"), 9.5, accent, True)
    style_run(p.add_run(text), 9.5, DARK)
    document.add_paragraph().paragraph_format.space_after = Pt(1)


def add_picture(document, path: Path, width: float, caption: str | None = None) -> None:
    p = document.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(3)
    p.add_run().add_picture(str(path), width=Inches(width))
    if caption:
        cp = document.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.space_after = Pt(10)
        style_run(cp.add_run(caption), 8, MUTED, italic=True)


def add_link_register(document, rows) -> None:
    table = document.add_table(rows=1, cols=4)
    table.autofit = False
    widths = [1.45, 2.6, 1.25, 1.5]
    for index, header in enumerate(["Evidence / artifact", "URL or file", "Password", "Current use"]):
        cell = table.rows[0].cells[index]
        set_width(cell, widths[index])
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell)
        set_cell_border(cell)
        style_run(cell.paragraphs[0].add_run(header), 8.1, WHITE, True)
    repeat_header(table.rows[0])
    for idx, row_data in enumerate(rows):
        row = table.add_row()
        keep_row(row)
        if idx % 2:
            for cell in row.cells:
                set_cell_shading(cell, SOFT)
        for cell, width in zip(row.cells, widths):
            set_width(cell, width)
            set_cell_margins(cell)
            set_cell_border(cell)
        label, target, password, purpose, is_url = row_data
        style_run(row.cells[0].paragraphs[0].add_run(label), 8.2, DARK, True)
        if is_url:
            add_hyperlink(row.cells[1].paragraphs[0], target, target)
        else:
            style_run(row.cells[1].paragraphs[0].add_run(target), 7.6, DARK)
        style_run(row.cells[2].paragraphs[0].add_run(password), 8.0, DARK)
        style_run(row.cells[3].paragraphs[0].add_run(purpose), 8.0, DARK)
    document.add_paragraph().paragraph_format.space_after = Pt(1)


def configure_section(section, landscape=False, first=False) -> None:
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = Inches(11.69)
        section.page_height = Inches(8.27)
        section.left_margin = Inches(0.45)
        section.right_margin = Inches(0.45)
        section.top_margin = Inches(0.42)
        section.bottom_margin = Inches(0.42)
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)
        section.top_margin = Inches(0.58)
        section.bottom_margin = Inches(0.55)
    if first:
        section.different_first_page_header_footer = True


def add_header_footer(section) -> None:
    section.header.is_linked_to_previous = True
    header = section.header
    if not header.paragraphs:
        header.add_paragraph()
    p = header.paragraphs[0]
    p.text = ""
    usable_width = (section.page_width - section.left_margin - section.right_margin) / Inches(1)
    p.add_run().add_picture(str(HEADER_IMAGE), width=Inches(usable_width))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    footer = section.footer
    if not footer.paragraphs:
        footer.add_paragraph()
    fp = footer.paragraphs[0]
    fp.text = ""
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    style_run(fp.add_run("Internal working document  |  14 October 2026  |  "), 7.8, MUTED)
    add_field(fp, "PAGE", "1")


def configure_document(document: Document) -> None:
    configure_section(document.sections[0], first=True)
    add_header_footer(document.sections[0])
    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9.8)
    normal.font.color.rgb = RGBColor.from_string(DARK)
    normal.paragraph_format.space_after = Pt(5)
    for level, size in ((1, 20), (2, 13)):
        style = document.styles[f"Heading {level}"]
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(NAVY)
        style.paragraph_format.space_before = Pt(9)
        style.paragraph_format.space_after = Pt(5)
        style.paragraph_format.keep_with_next = True
    update_fields_on_open(document)
    preserve_image_quality(document)


def add_cover(document: Document) -> None:
    p = document.add_paragraph()
    p.add_run().add_picture(str(HEADER_IMAGE), width=Inches(6.95))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(20)
    p = document.add_paragraph()
    style_run(p.add_run("AIAE System &\nIndia Lead Nurturing"), 28, NAVY, True)
    p.paragraph_format.space_after = Pt(11)
    p = document.add_paragraph()
    style_run(p.add_run("Capability, Dependency and Delivery Assessment"), 17, BLUE, True)
    p.paragraph_format.space_after = Pt(16)


def add_contents(document: Document) -> None:
    p = document.add_paragraph()
    style_run(p.add_run("Contents"), 25, NAVY, True)
    p.paragraph_format.space_after = Pt(18)

    toc = document.add_table(rows=1, cols=3)
    toc.alignment = WD_TABLE_ALIGNMENT.CENTER
    toc.autofit = False
    left, gutter, right = toc.rows[0].cells
    for cell in (left, right):
        set_width(cell, 3.2)
        set_cell_margins(cell, top=80, start=70, bottom=80, end=70)
        set_cell_border(cell, WHITE, "0")
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    set_width(gutter, 0.3)
    set_cell_margins(gutter, top=0, start=0, bottom=0, end=0)
    set_cell_border(gutter, WHITE, "0")

    left_entries = [
        ("1  Capability Coverage & Current Progress", "2", [
            ("1.1  Build status and maturity", "2"),
            ("1.2  Evidence and discovery status", "2"),
        ]),
        ("2  India Fitment & Reuse", "3", [
            ("2.1  Requirements coverage", "3"),
            ("2.2  PMLI overlap and incremental value", "4"),
            ("2.3  Japan lead-nurturing reuse for India", "5"),
        ]),
    ]
    right_entries = [
        ("3  Dependencies & Responsibilities", "6", [
            ("3.1  Ownership and support model", "6"),
        ]),
        ("4  Pilot Acceptance & Next Steps", "7", [
            ("4.1  Testing, UAT and approvals", "7"),
            ("4.2  Outstanding actions", "8"),
            ("4.3  Monitoring and sign-off evidence", "8"),
        ]),
    ]

    def add_toc_line(cell, label: str, page: str, main: bool, first: bool = False) -> None:
        paragraph = cell.paragraphs[0] if first else cell.add_paragraph()
        paragraph.paragraph_format.space_before = Pt(8 if main else 1)
        paragraph.paragraph_format.space_after = Pt(2)
        if not main:
            paragraph.paragraph_format.left_indent = Inches(0.16)
        tabs = OxmlElement("w:tabs")
        tab = OxmlElement("w:tab")
        tab.set(qn("w:val"), "right")
        tab.set(qn("w:leader"), "dot")
        tab.set(qn("w:pos"), "4300")
        tabs.append(tab)
        paragraph._p.get_or_add_pPr().append(tabs)
        style_run(paragraph.add_run(label), 10.3 if main else 9.0, NAVY if main else DARK, main)
        paragraph.add_run().add_tab()
        style_run(paragraph.add_run(page), 10.3 if main else 9.0, BLUE, True)

    for cell, entries in ((left, left_entries), (right, right_entries)):
        first = True
        for title, page, subs in entries:
            add_toc_line(cell, title, page, True, first)
            first = False
            for label, sub_page in subs:
                add_toc_line(cell, label, sub_page, False)
    document.add_page_break()


def add_section_one(document: Document) -> None:
    add_section_heading(
        document,
        "1",
        "Capability Coverage and Current Progress",
        "What is available today, how the Japan POC will validate AIAE, and what India must confirm before India development.",
    )
    add_picture(
        document,
        PROGRESS_IMAGE,
        6.85,
        None,
    )

    add_subheading(document, "Evidence and discovery status")
    add_link_register(
        document,
        [
            ("AIAE system prototype", AIAE_URL, AIAE_PASSWORD, "Shows the proposed AIAE work stages. The Japan POC will provide build and test evidence.", True),
            ("India lead-nurturing prototype", INDIA_URL, AIAE_PASSWORD, "Current India design and discovery evidence only. India development has not started.", True),
            ("First India response sheet", "docs/aiae/india-discovery/responses/INDIA_Responses_v1.xlsx", "N/A", "Initial input used for the current India design.", False),
            ("Second clarification questionnaire", "docs/aiae/india-discovery/questionnaire/Meltlife-Addlly-AIAE-Clarrification_Questions v2.xlsx", "N/A", "Waiting for India's response in the questionnaire 2 sheet. It will confirm sources and data, priority journeys, and channels and campaign tools.", False),
        ],
    )
    document.add_page_break()


def add_section_two(document: Document) -> None:
    add_section_heading(
        document,
        "2",
        "India Fitment and Reuse",
        "What India must confirm, what PMLI already has, and what can be reused from the Japan approach.",
    )
    add_subheading(document, "Requirements coverage")
    table = add_table(
        document,
        ["Requirement area", "What is needed next", "Status", "Owner / validation"],
        [
            ["India lead sources", "For each lead source, provide the source system, owner, lead identifier, sample extract, refresh frequency and delivery method.", "Waiting for India", "India team"],
            ["India data fields available for lead nurturing", "List every available field that may be used to select, personalise, route, contact or measure a lead. For each field, provide its name, business meaning, format, sample value, completeness, update frequency, source system and permitted use.", "Waiting for India", "India team"],
            ["Propensity model inputs and outputs", "Provide the data fields used by the model, score or band output columns, definitions, thresholds, batch schedule, latest sample, model version and owner.", "Waiting for India", "India team"],
            ["Existing journeys and campaigns", "List current journey and campaign names, target audience, entry and exit rules, cadence, messages, expected outcome and owner.", "Waiting for India", "India team"],
            ["Available channels and campaign tools", "Confirm available channels, campaign tools, sender setup, delivery and response data, and the owner of each connection.", "Waiting for India", "India team"],
            ["Advisor handoff and results", "Provide qualifying signals, assignment rules, advisor owner, service level, outcome codes and return-to-nurture rules.", "Waiting for India", "India team"],
            ["Messaging, consent and contact controls", "Provide the approved message process, language needs, consent and opt-out fields, suppression rules, contact limits and review owner.", "Waiting for India", "India team"],
            ["Reporting, outcomes and lead revival", "Provide current report fields, lead, advisor and policy identifiers, conversion and closure outcomes, revival rules, measures and reporting owner.", "Waiting for India", "India team"],
        ],
        [1.35, 2.0, 1.0, 2.45],
        7.5,
    )
    for row in table.rows[1:]:
        add_status(row.cells[2], row.cells[2].text)

    landscape = document.add_section(WD_SECTION.NEW_PAGE)
    configure_section(landscape, landscape=True)
    add_header_footer(landscape)
    add_subheading(document, "PMLI overlap and incremental value")
    add_picture(document, OVERLAP_IMAGE, 10.45, None)

    document.add_page_break()
    add_subheading(document, "Japan lead-nurturing reuse for India")
    p = document.add_paragraph()
    style_run(p.add_run("Reference demonstration: "), 9, DARK, True)
    add_hyperlink(p, JAPAN_URL, JAPAN_URL)
    style_run(p.add_run(f"  |  Password: {JAPAN_PASSWORD}"), 9, DARK)
    add_picture(document, REUSE_IMAGE, 10.45, None)


def add_section_three(document: Document) -> None:
    landscape = document.add_section(WD_SECTION.NEW_PAGE)
    configure_section(landscape, landscape=True)
    add_header_footer(landscape)
    add_section_heading(
        document,
        "3",
        "Dependencies and Responsibilities",
        "Who owns the AIAE system work and who owns the India lead-nurturing decisions, data and approvals.",
    )
    add_ownership_table(document)


def add_section_four(document: Document) -> None:
    portrait = document.add_section(WD_SECTION.NEW_PAGE)
    configure_section(portrait, landscape=False)
    add_header_footer(portrait)
    add_section_heading(
        document,
        "4",
        "Pilot Acceptance and Next Steps",
        "How the Japan POC will validate AIAE before India lead nurturing is developed, tested and handed over.",
    )
    add_picture(
        document,
        ACCEPTANCE_IMAGE,
        6.85,
        None,
    )

    add_subheading(document, "Testing, UAT and approvals")
    table = add_table(
        document,
        ["Approval area", "What must be ready", "Decision owner", "Status"],
        [
            ["Japan POC AIAE validation", "A working AIAE version tested through the agreed Japan POC use cases, with passed function, data, security, recovery and monitoring checks and resolved critical issues.", "Japan POC owners; Calvin; named technical and control approvers", "Not started"],
            ["India lead-nurturing development and UAT", "India lead-nurturing development starts only after the Japan POC validates AIAE and India approves its sources, fields, journeys, channels, consent rules and owners.", "Sourabh; Tina; India business, technical and compliance approvers", "Not started"],
            ["India release approval", "The exact tested India version, release plan, back-out plan, operating guide, known risks, support contacts and approvals.", "AIAE System Owner TBC; India business and release approvers", "Not started"],
            ["Monitoring and approved improvements", "AIAE health records, India lead-nurturing results, agreed alert levels, review timing and an approved change process.", "AIAE System Owner TBC; India Business Product Owner", "Not started"],
            ["Handover", "Accepted operating guide, named owners, support route, support hours and knowledge transfer for AIAE and India lead nurturing.", "AIAE System Owner TBC; Abhishek Gupta; Ramtirth", "Not started"],
        ],
        [1.3, 3.1, 1.6, 0.8],
        7.5,
    )
    for row in table.rows[1:]:
        add_status(row.cells[3], row.cells[3].text)

    add_subheading(document, "Outstanding actions and owners")
    add_table(
        document,
        ["#", "Action", "Working owner(s)", "Required output"],
        [
            ["1", "Confirm the Japan POC scope, use cases, safeguards and acceptance measures. In parallel, India returns the questionnaire 2 sheet with sources and fields, journeys, channels and campaign tools.", "Japan POC; Regional; India and Addlly leads", "Approved Japan POC plan and confirmed India input pack."],
            ["2", "Build and test AIAE through the Japan POC, resolve critical issues and record the validation decision.", "Addlly engineering; Japan POC and technical approvers", "Validated AIAE version or an approved change list."],
            ["3", "After India responds, update the India lead-nurturing design and confirm requirements, gaps, systems, data, controls and owners.", "Harshit; Lovish; India and Regional reviewers", "Approved India scope and adaptation decisions."],
            ["4", "After Japan POC validation and India approval, develop and test India lead nurturing using the validated AIAE foundation.", "Addlly; India technical and business teams", "Tested India solution ready for UAT, release and handover."],
        ],
        [0.3, 3.1, 1.9, 1.5],
        7.5,
        GREEN,
    )

    add_subheading(document, "Monitoring and sign-off evidence")
    status = document.add_paragraph()
    status.paragraph_format.space_after = Pt(5)
    style_run(status.add_run("Status: "), 9.5, BLUE, True)
    style_run(
        status.add_run("The technical and business sign-off sheet is ready. The AIAE UAT sheet is still in progress."),
        9.5,
        DARK,
    )
    add_link_register(
        document,
        [
            ("Pilot testing and sign-off workbook", SIGNOFF_URL, "Access controlled", "Tracks AIAE testing, India business testing, monitoring and approvals.", True),
        ],
    )
def build_document() -> Document:
    document = Document()
    configure_document(document)
    add_cover(document)
    add_contents(document)
    add_section_one(document)
    add_section_two(document)
    add_section_three(document)
    add_section_four(document)
    return document


def main() -> None:
    required = [HEADER_IMAGE, PROGRESS_IMAGE, OVERLAP_IMAGE, REUSE_IMAGE, ACCEPTANCE_IMAGE]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing assets:\n" + "\n".join(missing))
    document = build_document()
    document.core_properties.title = "AIAE System and India Lead Nurturing - Capability, Dependency and Delivery Assessment"
    document.core_properties.subject = "Four-point stakeholder assessment for capability, fitment, dependencies and pilot acceptance"
    document.core_properties.author = "MetLife / PNB MetLife / Addlly working team"
    document.core_properties.keywords = "AIAE, India, lead nurturing, capability, fitment, dependencies, pilot acceptance"
    document.save(OUTPUT)
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    main()
