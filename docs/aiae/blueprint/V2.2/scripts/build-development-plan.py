#!/usr/bin/env python3
"""Build the blueprint-aligned AIAE development plan workbook.

The script starts from the shared-sheet export, preserves the detailed task plan,
and adds the lifecycle, enterprise-readiness, governance, evidence and boundary
views required by blueprint v2.2.
"""

from __future__ import annotations

import json
import re
from copy import copy
from pathlib import Path

from lxml import html
from openpyxl import load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation


ROOT = Path(__file__).resolve().parents[5]
V22 = ROOT / "docs/aiae/blueprint/V2.2"
SOURCE = Path("/tmp/metlife_plan.xlsx")
OUTPUT = V22 / "AIAE Blueprint-Aligned Complete Development Plan v2.2.xlsx"

BLUE = "0875BB"
NAVY = "0A2D4F"
INK = "212D3F"
MUTED = "52697B"
LINE = "CDDFE9"
WASH = "F4F8FB"
PALE_BLUE = "E8F2F9"
TEAL = "237F85"
PALE_TEAL = "EAF7F4"
GREEN = "287C60"
PALE_GREEN = "EAF6EF"
AMBER = "B87900"
PALE_AMBER = "FFF4D6"
RED = "B94A55"
PALE_RED = "FCECEC"
WHITE = "FFFFFF"

THIN = Side(style="thin", color=LINE)
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def clean(value):
    if value is None:
        return ""
    return " ".join(str(value).split())


def normalize_terms(text):
    """Apply the blueprint's current terminology without changing product names."""
    if not isinstance(text, str):
        return text
    replacements = [
        (r"\bAzure Repos\b", "GitHub"),
        (r"\bapplication shell\b", "system shell"),
        (r"\bApplication Pages and APIs\b", "System Pages and APIs"),
        (r"\blead application APIs\b", "lead-system APIs"),
        (r"\bapplication APIs\b", "system APIs"),
        (r"\bapplication code\b", "system code"),
        (r"\bapplication image\b", "system image"),
        (r"\bapplication images\b", "system images"),
        (r"\bapplication branch\b", "system branch"),
        (r"\bapplication branches\b", "system branches"),
        (r"\bapplication database\b", "system database"),
        (r"\bReact application\b", "React system interface"),
        (r"\bapplications\b", "systems"),
        (r"\bapplication\b", "system"),
        (r"\bSandboxes\b", "Dev environments"),
        (r"\bsandboxes\b", "dev environments"),
        (r"\bSandbox\b", "Dev Environment"),
        (r"\bsandbox\b", "dev environment"),
    ]
    result = text
    for pattern, replacement in replacements:
        # Keep the Azure Monitor product name Application Insights unchanged.
        protected = "__APPLICATION_INSIGHTS__"
        result = result.replace("Application Insights", protected)
        result = re.sub(pattern, replacement, result)
        result = result.replace(protected, "Application Insights")
    return result


def stage_data():
    source = (V22 / "AIAE Complete Delivery Lifecycle Flow v2.2.html").read_text()
    match = re.search(r"const stages\s*=\s*(\[.*?\n\]);", source, re.S)
    if not match:
        raise RuntimeError("Lifecycle stage data was not found")
    return json.loads(match.group(1))


def checklist_data():
    blueprint = V22 / "AIAE Lead Nurturing Platform – Regional Pilot Blueprint v2.2.html"
    doc = html.parse(str(blueprint))

    # Source checklist supplies the accountable team wording.
    source_doc = html.parse(str(ROOT / "MetLife_New_Use_Case_E2E_Checklist_v2.html"))
    owner_by_no = {}
    for tr in source_doc.xpath("//table//tbody/tr"):
        cells = [clean(td.text_content()) for td in tr.xpath("./th|./td")]
        if len(cells) >= 3 and re.fullmatch(r"\d{2}", cells[0]):
            owner_by_no[cells[0]] = cells[2]

    output = []
    rows = doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," applicability-matrix ")]//tbody/tr')
    for tr in rows:
        cells = tr.xpath("./td")
        if len(cells) != 4:
            continue
        title = clean(" ".join(cells[0].xpath("./b//text()")))
        number_match = re.match(r"(\d{2})\s*·\s*(.*)", title)
        if not number_match:
            continue
        number, action = number_match.groups()
        stage_ref = clean(" ".join(cells[0].xpath('.//*[contains(@class,"stage-ref")]//text()')))

        def unpack(cell):
            status = clean(" ".join(cell.xpath('.//*[contains(@class,"status")]//text()')))
            note = clean(" ".join(cell.xpath("./small//text()")))
            route = clean(" ".join(cell.xpath('.//*[contains(@class,"route-detail")]//text()')))
            text = clean(cell.text_content())
            return status, note, route, text

        platform_status, platform_note, platform_route, _ = unpack(cells[1])
        india_status, india_note, india_route, _ = unpack(cells[2])
        execution = clean(cells[3].text_content())
        output.append(
            {
                "number": number,
                "action": action,
                "stage": stage_ref,
                "source_owner": owner_by_no.get(number, "MetLife service owner"),
                "platform_status": platform_status,
                "platform_action": " ".join(x for x in (platform_note, platform_route) if x),
                "india_status": india_status,
                "india_action": " ".join(x for x in (india_note, india_route) if x),
                "execution": execution,
            }
        )
    if len(output) != 45:
        raise RuntimeError(f"Expected 45 enterprise actions, found {len(output)}")
    return output


def title_row(ws, title, subtitle, width):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=width)
    c = ws.cell(1, 1, title)
    c.fill = PatternFill("solid", fgColor=NAVY)
    c.font = Font(name="Arial", size=16, bold=True, color=WHITE)
    c.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 34
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=width)
    c = ws.cell(2, 1, subtitle)
    c.fill = PatternFill("solid", fgColor=PALE_BLUE)
    c.font = Font(name="Arial", size=10, color=MUTED)
    c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[2].height = 32


def style_header(ws, row, start, end, fill=NAVY):
    for col in range(start, end + 1):
        c = ws.cell(row, col)
        c.fill = PatternFill("solid", fgColor=fill)
        c.font = Font(name="Arial", size=10, bold=True, color=WHITE)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[row].height = 28


def style_table(ws, start_row, end_row, start_col, end_col):
    for row in ws.iter_rows(min_row=start_row, max_row=end_row, min_col=start_col, max_col=end_col):
        for c in row:
            c.font = Font(name="Arial", size=9, color=INK)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDER
    for r in range(start_row, end_row + 1):
        if r % 2 == 0:
            for c in ws[r][start_col - 1 : end_col]:
                c.fill = PatternFill("solid", fgColor="F8FAFC")


def add_status_validation(ws, cell_range):
    dv = DataValidation(
        type="list",
        formula1='"Not started,In progress,Blocked,Ready for review,Complete,Not applicable"',
        allow_blank=True,
    )
    ws.add_data_validation(dv)
    dv.add(cell_range)


def scope_for(epic):
    return {
        "System Setup and Database": "AIAE platform",
        "Authentication": "AIAE platform",
        "React Frontend Foundation": "AIAE platform",
        "Security and AI Guardrails": "Shared control",
        "Japan PoC - Parallel AIAE Validation": "Japan validation POC",
        "Document Upload": "AIAE platform",
        "Context and Understanding": "AIAE platform",
        "Requirements": "AIAE platform",
        "Data Design": "AIAE platform",
        "Architecture and Prototype": "AIAE platform + India design",
        "Application Pages and APIs": "AIAE platform",
        "Build and Integrations": "India system POC",
        "Testing - India lead nurturing": "AIAE platform + India POC",
        "Monitoring": "Conditional evidence route",
        "AIAE Platform Deployment ": "Conditional regional activation",
        "System Production Deployment and Handover - India": "Future / separate MetLife release",
    }.get(epic, "Cross-cutting")


def stage_for(epic, task):
    t = (task or "").lower()
    if epic == "Document Upload": return "01"
    if epic == "Context and Understanding": return "01a–01b"
    if epic == "Requirements": return "02"
    if epic == "Data Design": return "03–03b"
    if epic == "Architecture and Prototype": return "04–04b"
    if epic == "Japan PoC - Parallel AIAE Validation": return "00–16"
    if epic == "Build and Integrations": return "07–12"
    if epic == "Monitoring": return "17–17a"
    if epic == "System Production Deployment and Handover - India": return "Separate release governance"
    if epic == "AIAE Platform Deployment ": return "00 / 04c / 14a (conditional)"
    if epic == "Testing - India lead nurturing":
        if "uat" in t: return "14–16"
        return "08–12"
    if epic == "Application Pages and APIs":
        if "plan" in t or "scenario" in t: return "05"
        if "uat" in t or "handover" in t: return "13–16"
        return "01–17"
    if epic in {"System Setup and Database", "Authentication", "React Frontend Foundation", "Security and AI Guardrails"}:
        return "Platform foundation / cross-cutting"
    return "Cross-cutting"


def governance_for(epic, stage):
    mapping = {
        "01": ("Business Product Owner approves Context Package", "Approved Context Package version", "Incomplete context holds requirements; technical setup may continue"),
        "01a–01b": ("Business Product Owner approves Context Package", "Questions, answers, sources and approved package version", "Unresolved context holds dependent requirements"),
        "02": ("Business Owner + Technical Lead approve requirements", "Versioned requirements, acceptance criteria and decision record", "Unapproved requirements hold design and coding"),
        "03–03b": ("Solution Architect approves mapping, ER diagram and data-flow diagram separately", "Approved mappings and diagram versions", "Affected design waits; independent approved work may continue"),
        "04–04b": ("Business Product Owner approves prototype; Solution Architect approves system and AI architecture", "Prototype, architecture and approval records", "Build plan cannot baseline until required designs pass"),
        "07–12": ("Engineering Technical Lead + QA Lead approve final engineering evidence", "PR/CI, image digest, task tests and full-system evidence", "Failed task returns to its feature branch and test loop"),
        "08–12": ("Automated checks plus Engineering Technical Lead and QA evidence gate", "Exact commit, image, scan and test results", "Failed checks hold merge/promotion only for affected candidate"),
        "14–16": ("MetLife QA/UAT Lead and Business Product Owner decide acceptance", "Executed SIT/UAT results and signed POC decision", "No UAT acceptance means no POC acceptance or production claim"),
        "17–17a": ("Business Product Owner + Data Owner approve any improvement", "Permitted evidence, uncertainty and decision", "No evidence means unknown; no monitoring or learning claim"),
        "Separate release governance": ("MetLife release, security and environment owners", "Separate production approvals, release record and operations acceptance", "Outside current POC; no autonomous deployment"),
    }
    if stage in mapping:
        return mapping[stage]
    if "conditional" in stage.lower() or "foundation" in stage.lower():
        return (
            "Platform Owner, Technical Lead and relevant MetLife service owners",
            "Verified access, configuration, pipeline and control evidence",
            "Only dependent work waits; no permission bypass",
        )
    return ("Named artifact owner and independent reviewer", "Versioned artifact and review record", "Only dependent work waits")


def upgrade_development_plan(wb):
    ws = wb["Weekly Plan"]
    ws.title = "Development Plan"
    original = list(ws.iter_rows(min_row=2, values_only=True))
    # The source sheet vertically merges epic cells. Remove those ranges before
    # rebuilding the normalized plan so they cannot swallow Plan IDs or filters.
    for merged_range in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(merged_range))
    ws.delete_rows(1, ws.max_row)

    headers = [
        "Plan ID", "Scope", "Epic", "Task", "Description", "Delivery owner", "Lifecycle stage",
        "Dependency / entry condition", "Approval / decision", "Completion evidence", "Hold / can continue",
        "Indicative week", "Status", "Comment", "Start date", "End date",
    ]
    for col, value in enumerate(headers, 1):
        ws.cell(1, col, value)
    style_header(ws, 1, 1, len(headers))

    extra_tasks = {
        "System Setup and Database": [
            ("Create the enterprise readiness register", "Track all 45 MetLife readiness actions, owners, prerequisites, evidence, status and the dependent lifecycle stage. Checklist order is a reference; dependencies control execution.", "Delivery Governance", "W1"),
            ("Start manual IT requests at the required stage", "AIAE may draft request content, but enterprise IT ticketing has no API that AIAE can use to submit or update tickets. MetLife service owners submit, track and attach evidence. Only dependent work waits.", "Technical Lead", "W1 onward"),
            ("Plan separate MetIQ consumers and onboarding", "Create separate platform and India-system MetIQ consumers. Allow a minimum of seven days after a complete human-submitted onboarding request, then verify credentials, approved models, quota and connectivity before dependent AI work.", "AI / DevOps", "W1 onward"),
            ("Baseline GitHub and Azure DevOps connectivity", "Use GitHub for source repositories and feature/development/base branch controls; use Azure Boards for work items and Azure Pipelines for CI/CD. Verify service connections before coding.", "DevOps", "W1"),
        ],
        "Data Design": [
            ("Approve data mapping", "Review source-to-system fields, transformations, validation, classification and unresolved mappings as a separate artifact.", "Solution Architect", "W7"),
            ("Approve ER diagram", "Review entities, keys, relationships, history and ownership as a separate artifact before migrations run.", "Solution Architect", "W8"),
            ("Approve data-flow diagram", "Review sources, trust boundaries, processing, storage, outputs, failures and retention as a separate artifact.", "Solution Architect", "W8"),
        ],
        "Architecture and Prototype": [
            ("Approve prototype design", "Business Product Owner reviews each required screen and feedback version before the delivery plan is baselined.", "Business Product Owner", "W9"),
            ("Approve system and infrastructure architecture", "Solution Architect reviews components, APIs, integrations, stores, identities, environments, recovery and operational boundaries.", "Solution Architect", "W9-W10"),
            ("Approve AI architecture where applicable", "Solution Architect and AI Technical Lead review agent boundaries, MetIQ routing, tools, memory, evaluation, limits and human oversight.", "AI Technical Lead", "W9-W10"),
        ],
        "Application Pages and APIs": [
            ("Approve delivery plan and test plan", "Engineering Technical Lead and QA Lead approve requirement-to-task traceability, dependencies, positive/negative/boundary/edge cases and the task sequence.", "Engineering Technical Lead / QA", "W10"),
            ("Approve time and budget assumptions", "Business Product Owner and Budget Owner approve the estimate assumptions after the plan is complete. Do not present an unverified estimate as a committed date or cost.", "Business Product Owner / Budget Owner", "W10"),
        ],
    }

    current_epic = ""
    task_counter = 0
    output_rows = []
    for values in original:
        epic, task, description, engineer, status, comment, week, start, end = values
        if epic:
            current_epic = str(epic)
            scope = scope_for(current_epic)
            output_rows.append(["", scope, normalize_terms(current_epic.strip()), "", normalize_terms(description), "", stage_for(current_epic, ""), "", "", "", "", week or "", status or "", comment or "", start or "", end or ""])
            for t, d, owner, w in extra_tasks.get(current_epic, []):
                task_counter += 1
                stage = stage_for(current_epic, t)
                approval, evidence, blocked = governance_for(current_epic, stage)
                output_rows.append([
                    f"DEV-{task_counter:03}", scope, normalize_terms(current_epic.strip()), t, d, owner, stage,
                    "Approved prior-stage artifact or verified service access, as applicable", approval, evidence, blocked,
                    w, "Not started", "", "", "",
                ])
        else:
            task_counter += 1
            scope = scope_for(current_epic)
            normalized_task = normalize_terms(task)
            normalized_description = normalize_terms(description)
            stage = stage_for(current_epic, normalized_task)
            approval, evidence, blocked = governance_for(current_epic, stage)

            if "cleanup" in (normalized_task or "").lower() or "clean up" in (normalized_task or "").lower():
                normalized_task = "Pause and retain temporary dev resources; delete only with approval"
                normalized_description = (
                    "After evidence capture, pause supported compute and retain required storage and records. "
                    "The MetLife Platform Owner and Project Owner choose keep paused, resume or approved deletion; never auto-delete shared resources or evidence."
                )
                approval = "MetLife Platform Owner + Project Owner decide pause, resume or deletion"
                evidence = "Pause/resume verification, retained evidence and any approved deletion receipt"
                blocked = "Unapproved deletion is prohibited; MetLife QA/UAT may continue in its separate environment"

            if current_epic == "AIAE Platform Deployment ":
                normalized_description = "Conditional regional activation after separate MetLife approval. " + normalized_description
            if current_epic == "System Production Deployment and Handover - India":
                normalized_description = "Future MetLife-led production activity outside current POC delivery. " + normalized_description

            dependency = "Previous approved lifecycle artifact and working access required by this task"
            if current_epic == "Build and Integrations":
                dependency = "Japan POC accepted; India requirements/design/plan approved; engineering access verified"
            elif current_epic == "Japan PoC - Parallel AIAE Validation":
                dependency = "Regional AIAE validation workspace and synthetic data approved"
            elif current_epic == "Monitoring":
                dependency = "POC accepted and permitted evidence source explicitly approved"
            elif current_epic == "System Production Deployment and Handover - India":
                dependency = "Separate MetLife production governance, QA/UAT, security, integration and operations approval"

            output_rows.append([
                f"DEV-{task_counter:03}", scope, normalize_terms(current_epic.strip()), normalized_task,
                normalized_description, engineer or "", stage, dependency, approval, evidence, blocked,
                week or "", status or "Not started", comment or "", start or "", end or "",
            ])

    for row in output_rows:
        ws.append(row)

    # Epic rows are visually distinct and remain useful as scannable separators.
    for r in range(2, ws.max_row + 1):
        if not ws.cell(r, 1).value:
            for c in range(1, len(headers) + 1):
                cell = ws.cell(r, c)
                cell.fill = PatternFill("solid", fgColor=PALE_BLUE)
                cell.font = Font(name="Arial", size=10, bold=True, color=NAVY)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = BORDER
            ws.row_dimensions[r].height = 36
        else:
            for c in range(1, len(headers) + 1):
                cell = ws.cell(r, c)
                cell.font = Font(name="Arial", size=9, color=INK)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = BORDER
            ws.row_dimensions[r].height = 54

    widths = [12, 24, 30, 40, 62, 20, 18, 42, 42, 42, 42, 15, 18, 28, 14, 14]
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = width
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:P{ws.max_row}"
    add_status_validation(ws, f"M2:M{ws.max_row}")
    ws.sheet_view.showGridLines = False
    ws.conditional_formatting.add(
        f"A2:P{ws.max_row}", FormulaRule(formula=['$M2="Blocked"'], fill=PatternFill("solid", fgColor=PALE_RED))
    )
    ws.conditional_formatting.add(
        f"A2:P{ws.max_row}", FormulaRule(formula=['$M2="Complete"'], fill=PatternFill("solid", fgColor=PALE_GREEN))
    )
    return task_counter


def build_overview(wb, task_count, lifecycle_count, readiness_count):
    ws = wb.create_sheet("Plan Overview", 0)
    title_row(
        ws,
        "AIAE blueprint-aligned complete development plan · v2.2",
        "Authoritative planning view for the regional AIAE platform, Japan validation POC and India lead-nurturing system POC. Unknown dates, named people and approvals remain explicit inputs; the plan does not invent them.",
        6,
    )
    rows = [
        (4, "Purpose", "Build and validate AIAE as a governed engineering platform, prove it against the Japan POC, then create and test the India lead-nurturing system POC from approved requirements."),
        (5, "Current delivery boundary", "AIAE creates POC foundations, reviewable code, tests, evidence and handover packages. It is not automatically production-ready."),
        (6, "MetLife authority", "People approve context, requirements, data design, prototype, architecture, plan, spend, code/evidence, SIT/UAT, acceptance and any later release."),
        (7, "Repository and CI/CD", "GitHub holds source and feature/development/base branch controls. Azure Boards tracks engineering work. Azure Pipelines performs CI/CD and required checks."),
        (8, "Enterprise requests", "Enterprise IT ticketing has no API that AIAE can use to automate ticket submission or status updates. AIAE may draft request content; MetLife submits, tracks and records evidence. Only dependent work waits."),
        (9, "MetIQ", "Separate platform and India-system consumers are required. Allow a minimum seven days after a complete human-submitted request, then verify credentials, model permission, quota and connectivity."),
        (10, "Production boundary", "Production deployment and live operation require separate MetLife validation, approvals, integrations, security review, operations readiness and release authority. They are outside current POC acceptance."),
        (11, "Maintenance boundary", "AIAE supports registered AIAE-managed components. External-system maintenance and full blended-system maintenance are outside the current scope."),
        (12, "Improvement boundary", "AIAE may analyze permitted evidence and propose improvements. Missing evidence is reported as unknown. AIAE cannot change or deploy itself, or change a system, without human approval."),
    ]
    for r, label, value in rows:
        ws.cell(r, 1, label)
        ws.cell(r, 2, value)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
        ws.cell(r, 1).fill = PatternFill("solid", fgColor=PALE_BLUE)
        ws.cell(r, 1).font = Font(name="Arial", size=10, bold=True, color=NAVY)
        ws.cell(r, 2).font = Font(name="Arial", size=10, color=INK)
        for c in range(1, 7):
            ws.cell(r, c).border = BORDER
            ws.cell(r, c).alignment = Alignment(vertical="top", wrap_text=True)
        ws.row_dimensions[r].height = 42

    ws["A15"] = "Coverage"
    ws["A15"].font = Font(name="Arial", size=12, bold=True, color=NAVY)
    summary = [
        ("Detailed development tasks", task_count, "Development Plan"),
        ("Lifecycle stages and branches", lifecycle_count, "Lifecycle & Gates"),
        ("Enterprise readiness actions", readiness_count, "Enterprise Readiness"),
        ("Core India journeys", 3, "PSF, BRV and dormant-lead revival"),
        ("Delivery status", "POC", "No production-readiness claim"),
    ]
    for i, (metric, value, note) in enumerate(summary, 16):
        ws.cell(i, 1, metric)
        ws.cell(i, 2, value)
        ws.cell(i, 3, note)
        ws.merge_cells(start_row=i, start_column=3, end_row=i, end_column=6)
        for c in range(1, 7):
            ws.cell(i, c).border = BORDER
            ws.cell(i, c).alignment = Alignment(vertical="center", wrap_text=True)
            ws.cell(i, c).font = Font(name="Arial", size=10, color=INK, bold=(c == 2))
        ws.cell(i, 1).fill = PatternFill("solid", fgColor=WASH)
        ws.cell(i, 2).fill = PatternFill("solid", fgColor=PALE_TEAL)

    ws["A23"] = "Plan-use rule"
    ws["B23"] = "Lifecycle dependencies and evidence gates control execution. Indicative weeks do not authorize dependent work and move when external approvals or access take longer."
    ws.merge_cells("B23:F23")
    for c in range(1, 7):
        ws.cell(23, c).border = BORDER
        ws.cell(23, c).alignment = Alignment(vertical="center", wrap_text=True)
    ws["A23"].fill = PatternFill("solid", fgColor=PALE_AMBER)
    ws["A23"].font = Font(name="Arial", size=10, bold=True, color=AMBER)
    ws["B23"].font = Font(name="Arial", size=10, color=INK)
    ws.row_dimensions[23].height = 36
    for col, width in zip("ABCDEF", [25, 18, 26, 26, 26, 26]):
        ws.column_dimensions[col].width = width
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A4"


def build_lifecycle(wb, stages):
    ws = wb.create_sheet("Lifecycle & Gates")
    headers = ["Stage", "Ownership", "Stage name", "Purpose", "Detailed work", "Output / evidence", "Decision or automated gate", "Decision owner", "Pass route", "Failure / return route", "Hold", "Can continue"]
    title_row(ws, "Connected delivery lifecycle and decision gates", "Exact lifecycle from blueprint v2.2. Human decisions authorize the next dependent stage; automated checks never replace named human approvals.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    for stage in stages:
        detail = [normalize_terms(x) for x in (stage.get("items") or [])]
        if stage.get("artifacts"):
            detail = [f"{normalize_terms(a[0])} — approval: {a[1]}" for a in stage["artifacts"]]
        if stage.get("flows"):
            detail = detail + [f"{f[0]}: {' → '.join(normalize_terms(x).replace('Veracode Sandbox', 'Veracode SAST') for x in f[1])}" for f in stage["flows"]]
        gate_type = "Automated policy check" if stage.get("auto") else "Human decision"
        routes = "; ".join(f"{r['when']} → {r['to']}" for r in stage.get("routes", []))
        ws.append([
            stage["no"], stage.get("group", ""), stage["title"], stage.get("summary", ""), "\n".join(detail),
            stage.get("output", ""), f"{gate_type}: {stage.get('gate','')}", stage.get("owner", ""), routes,
            stage.get("fail", ""), stage.get("hold", ""), stage.get("parallel", ""),
        ])
    style_table(ws, 5, ws.max_row, 1, len(headers))
    fills = {"design": PALE_BLUE, "engineering": PALE_GREEN, "metlife": PALE_AMBER, "outcome": PALE_TEAL}
    for r in range(5, ws.max_row + 1):
        fill = fills.get(ws.cell(r, 2).value, WHITE)
        ws.cell(r, 1).fill = PatternFill("solid", fgColor=fill)
        ws.cell(r, 2).fill = PatternFill("solid", fgColor=fill)
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 72
    widths = [9, 14, 28, 36, 62, 42, 38, 34, 34, 40, 40, 40]
    for i, w in enumerate(widths, 1): ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "E5"
    ws.auto_filter.ref = f"A4:L{ws.max_row}"
    ws.sheet_view.showGridLines = False


def build_readiness(wb, actions):
    ws = wb.create_sheet("Enterprise Readiness")
    headers = ["Action", "Enterprise action", "Lifecycle dependency", "Source owner/team", "Regional AIAE platform", "Platform action / proof", "India system", "India action / proof", "Execution / blocking rule", "Status", "Comment"]
    title_row(ws, "MetLife enterprise readiness · all 45 actions", "Human-led registration, access, architecture, security, infrastructure, network, test and sign-off actions. AIAE may draft request content; people submit manual IT requests and record evidence.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    for a in actions:
        ws.append([
            a["number"], a["action"], a["stage"], a["source_owner"], a["platform_status"], a["platform_action"],
            a["india_status"], a["india_action"], a["execution"], "Not started", "",
        ])
    style_table(ws, 5, ws.max_row, 1, len(headers))
    for r in range(5, ws.max_row + 1):
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 84
    widths = [9, 34, 23, 25, 28, 55, 27, 55, 44, 18, 30]
    for i, w in enumerate(widths, 1): ws.column_dimensions[chr(64 + i)].width = w
    add_status_validation(ws, f"J5:J{ws.max_row}")
    ws.conditional_formatting.add(f"A5:K{ws.max_row}", FormulaRule(formula=['$J5="Blocked"'], fill=PatternFill("solid", fgColor=PALE_RED)))
    ws.conditional_formatting.add(f"A5:K{ws.max_row}", FormulaRule(formula=['$J5="Complete"'], fill=PatternFill("solid", fgColor=PALE_GREEN)))
    ws.freeze_panes = "E5"
    ws.auto_filter.ref = f"A4:K{ws.max_row}"
    ws.sheet_view.showGridLines = False


def build_scope(wb):
    ws = wb.create_sheet("Scope & Boundaries")
    headers = ["Classification", "AIAE platform", "India lead-nurturing system", "Decision implication"]
    title_row(ws, "Scope, evidence status and delivery boundaries", "This tab separates current, proposed, unvalidated and future/excluded capability so the plan does not imply unsupported functionality.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    rows = [
        ("Current basis", "Blueprint, reference designs, workflow definitions and governed POC delivery model.", "Documented discovery and prototype journeys; owner confirmation remains required.", "Use as planning baseline; do not claim executed proof."),
        ("Proposed delivery", "Regional workspace, controlled agent workflow, traceable build/test evidence and handover.", "PSF existing-customer nurture, BRV bank-referral nurture and dormant-lead revival using India-approved rules.", "Build only after the applicable human gates and enterprise dependencies pass."),
        ("Not yet validated", "Coding benchmarks, regional enforcement, adaptation behavior and measured time/cost.", "Real interfaces, executed QA/SIT/UAT, capacity and business outcomes.", "Report as unverified until the exact candidate has evidence."),
        ("Future or excluded", "External-system maintenance, full blended-system maintenance and autonomous platform deployment or self-change.", "Voice bot and other additional channels, new scoring models and live operation under separate scope.", "Requires separate discovery, design, approval, funding, tests and operations readiness."),
        ("Maintenance boundary", "Maintain only registered AIAE-managed components and versioned AIAE artifacts.", "Human-built or externally built components may be identified and assessed, but full maintenance is not included.", "Do not promise adoption or maintenance of any external system."),
        ("Production boundary", "AIAE produces a reviewable POC candidate and evidence package.", "AIAE output is not production-ready without MetLife-led SIT/UAT, security, integration, operational and release approval.", "Production release remains a separate MetLife decision."),
        ("Monitoring boundary", "Analyze only permitted, sufficiently fresh evidence and show uncertainty.", "No database/log access means no live monitoring or learning claim; use approved reports/exports only if authorized.", "Missing or stale evidence is Unknown, not Healthy or Improved."),
    ]
    for row in rows: ws.append(row)
    style_table(ws, 5, ws.max_row, 1, len(headers))
    class_fill = {"Current basis": PALE_BLUE, "Proposed delivery": PALE_GREEN, "Not yet validated": PALE_AMBER, "Future or excluded": PALE_RED}
    for r in range(5, ws.max_row + 1):
        ws.cell(r, 1).fill = PatternFill("solid", fgColor=class_fill.get(ws.cell(r, 1).value, WASH))
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 70
    for i, w in enumerate([24, 66, 66, 54], 1): ws.column_dimensions[chr(64+i)].width = w
    ws.freeze_panes = "A5"
    ws.sheet_view.showGridLines = False


def build_roles(wb, stages):
    ws = wb.create_sheet("Roles & Approvals")
    headers = ["Lifecycle stage", "Artifact / decision", "Approval type", "Owner / approver", "Authority and boundary", "Required record"]
    title_row(ws, "Role and approval matrix", "Human approvers authorize exact versions and next dependent stages. AIAE and automated pipelines may check policy or prepare evidence but cannot self-approve.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    for stage in stages:
        if stage.get("compact"):
            continue
        approval_type = "Automated policy check" if stage.get("auto") else "Human approval"
        authority = stage.get("hold", "")
        record = stage.get("output", "")
        ws.append([stage["no"], stage["title"], approval_type, stage.get("owner", ""), authority, record])
        for extra in stage.get("extraGates", []):
            ws.append([stage["no"], extra[0], "Human approval", extra[1], "Approves the named artifact version only", record])
    style_table(ws, 5, ws.max_row, 1, len(headers))
    for r in range(5, ws.max_row + 1):
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        if ws.cell(r, 3).value == "Human approval":
            ws.cell(r, 3).fill = PatternFill("solid", fgColor=PALE_AMBER)
        else:
            ws.cell(r, 3).fill = PatternFill("solid", fgColor=PALE_BLUE)
        ws.row_dimensions[r].height = 55
    for i, w in enumerate([13, 38, 24, 40, 56, 48], 1): ws.column_dimensions[chr(64+i)].width = w
    ws.freeze_panes = "D5"
    ws.auto_filter.ref = f"A4:F{ws.max_row}"
    ws.sheet_view.showGridLines = False


def build_tests(wb):
    ws = wb.create_sheet("Test & Evidence")
    headers = ["Test / control", "When", "Scope", "Pass criteria", "Evidence retained", "Owner", "Failure route"]
    title_row(ws, "Test, quality and evidence matrix", "Checks are bound to the exact requirement, task, commit, image, configuration and candidate version. Changed code or configuration repeats affected checks.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    rows = [
        ("Requirement and scenario quality", "02–02a", "Every requirement; positive, negative, boundary and edge cases", "Clear expected results, stable IDs, source and owner links", "Approved requirement and test-case versions", "Business Owner + Technical Lead + QA Lead", "Clarify and reapprove affected requirement/case"),
        ("Data-design review", "03–03b", "Mapping, ER diagram and data-flow diagram", "Complete fields, ownership, transformations, trust boundaries, failures and retention", "Three separately approved artifacts", "Solution Architect", "Return only failed artifact for revision"),
        ("Prototype and architecture review", "04–04b", "Screens, system/infrastructure and AI design where used", "Matches approved requirements and control boundaries", "Approved artifact versions and comments", "Business Product Owner / Solution Architect / AI Technical Lead", "Revise affected design and invalidate only dependent approvals"),
        ("Task preflight", "07", "One requirement-linked task", "Approved baseline, branch, access, runner, test data and dependencies", "Preflight result and task version", "AIAE against approved policy", "Hold task; other ready tasks may continue"),
        ("Unit/component/API tests", "07b–08", "Changed code", "All required cases pass; no weakened tests", "Results linked to commit and requirement", "Engineering + QA", "Fix same feature branch and rerun"),
        ("Independent code review", "07c", "Exact diff and commit", "Correctness, security, dependencies, maintainability and IaC findings resolved", "Review findings and resolution", "Independent reviewer under Technical Lead policy", "Return to producing task"),
        ("PR checks", "08", "Feature branch to development branch", "Checkout, tests, build, SonarQube and Veracode SAST pass under approved policy", "Pipeline, scan and merge record", "Azure Pipelines + branch policy", "Fix branch and rerun failed checks"),
        ("Image and CI checks", "09", "Built container image", "Docker/BuildKit build; dependency/image checks; signed fixed digest; approved registry publication", "SBOM, signature, scans and digest", "Azure Pipelines / DevSecOps", "Do not admit image to dev environment"),
        ("Dev-environment smoke test", "10–10b", "Isolated temporary environment and synthetic data", "Authorized environment, known image/config, working health and no real data", "Environment record, data approval and smoke results", "AIAE checks + Technical Lead/MetIQ/Data owners", "Hold affected testing; correct access/config"),
        ("Task scenario execution", "11", "Requirement-linked approved cases", "Actual result matches expected result with retained evidence", "Case results, logs and artifact links", "AIAE test runner; QA owns criteria", "Return failed task to code/review loop"),
        ("AI behavior evaluation", "11a", "Any AI feature", "Approved evaluation set, grounded output, safety and model/config criteria pass", "Evaluation dataset/version, metrics and reviewer decision", "Independent evaluator + QA + AI Technical Lead", "Return AI task; do not promote"),
        ("Full-system evidence", "12", "Complete POC journeys and regression", "Security, recovery, accessibility and agreed performance thresholds pass", "Final evidence report and generated UAT sheet", "Engineering Technical Lead + QA Lead", "Authorize focused fix and rerun affected regression"),
        ("MetLife-led SIT", "14b", "Approved real interfaces and enterprise test target", "Entry/exit criteria satisfied for exact candidate", "Executed SIT results and defect links", "MetLife QA Lead + Technical Lead", "Return approved defect through build loop"),
        ("MetLife-led business UAT", "15", "PSF, BRV and dormant revival plus consent, failures and handoff", "Business cases accepted; failed/blocked cases have feedback and disposition", "Executed UAT sheet and sign-off", "Business Product Owner + QA/UAT Lead", "Approve defect, scope change or environment correction"),
        ("POC acceptance", "16", "Exact tested candidate and accepted limitations", "Human accept/defer/reject decision recorded", "Signed POC decision and human-closed work items", "Business Product Owner + QA/UAT Lead", "No acceptance or production-readiness claim"),
        ("Outcome evidence and improvement", "17–17a", "Only permitted live/report evidence", "Fresh, sufficient evidence with uncertainty and human-approved change", "Evidence access mode, proposal and decision", "Business Product Owner + Data Owner", "Unknown/no claim; keep baseline"),
    ]
    for row in rows: ws.append(row)
    style_table(ws, 5, ws.max_row, 1, len(headers))
    for r in range(5, ws.max_row + 1):
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 72
    for i, w in enumerate([34, 15, 49, 54, 48, 40, 42], 1): ws.column_dimensions[chr(64+i)].width = w
    ws.freeze_panes = "C5"
    ws.auto_filter.ref = f"A4:G{ws.max_row}"
    ws.sheet_view.showGridLines = False


def build_risks(wb):
    ws = wb.create_sheet("Risks & Decisions")
    headers = ["ID", "Type", "Priority", "Decision / dependency", "Current handling", "Owner", "Due stage", "What waits", "What can continue", "Evidence required", "Status"]
    title_row(ws, "Open decisions, dependencies and delivery risks", "Known unknowns are visible and do not become invented commitments. Owners update this register as evidence arrives.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    rows = [
        ("R-01", "Dependency", "P0", "Japan POC acceptance before India system generation", "India planning may prepare; India build waits for the recorded Japan decision.", "Business Product Owner + QA/UAT Lead", "Before India build", "India code generation and candidate claims", "AIAE platform engineering and India discovery/design", "Signed Japan POC decision", "Open"),
        ("R-02", "Dependency", "P0", "MetIQ platform and India-system consumers", "Submit separate complete requests; allow minimum seven days; verify credentials/model/quota/connectivity.", "MetIQ service owner + AI Technical Lead", "Before dependent AI execution", "Affected AI agent execution", "Non-AI work and approved mock-path development", "Verified consumer records and connection test", "Open"),
        ("R-03", "Dependency", "P0", "Manual enterprise IT requests", "AIAE drafts; MetLife submits and tracks because the ticketing services expose no usable API to AIAE.", "Technical Lead + service owners", "Per 45-action register", "Only work requiring missing permission", "Context, design and independent approved tasks", "Ticket ID, decision and working-access verification", "Open"),
        ("R-04", "Decision", "P0", "Production release scope", "Current plan ends at POC acceptance and handover; later release requires separate MetLife governance.", "Business Product Owner + Release Owner", "After POC acceptance", "Production deployment/live processing", "Evidence retention and future planning", "Separate release approval and operations acceptance", "Open"),
        ("R-05", "Dependency", "P1", "Real interface contracts and test access", "Use mocks/synthetic data until service owners approve interfaces and provide working access.", "Integration owners", "Before SIT", "Real-interface SIT", "Build against approved contracts and mocks", "Connection, contract and SIT evidence", "Open"),
        ("R-06", "Decision", "P1", "Monitoring evidence access", "Record no feed, approved export/report or restricted feed. Missing/stale data is Unknown.", "Data Owner + Operations Owner", "Stage 17", "Live monitoring and learning claims", "POC support and non-outcome engineering", "Approved purpose, fields, route, owner and freshness", "Open"),
        ("R-07", "Decision", "P1", "Named people, capacity and calendar dates", "Weeks remain indicative until owners and availability are confirmed.", "Delivery Lead", "Plan baseline", "Committed date/cost claim", "Dependency sequencing and technical preparation", "Approved resourcing and baseline schedule", "Open"),
        ("R-08", "Boundary", "P1", "Voice bot and additional channels", "Explicitly future/excluded; requires separate discovery, architecture, data, security, tests and funding.", "Business Product Owner", "Future scope decision", "Voice-channel implementation", "Current PSF/BRV/dormant email journeys", "Approved change request and full lifecycle baseline", "Not applicable"),
        ("R-09", "Boundary", "P0", "External and blended-system maintenance", "Limit maintenance to registered AIAE-managed components; assess external code without promising full maintenance.", "Platform Owner + Solution Architect", "Before change approval", "Unsupported maintenance work", "Impact assessment and approved managed-component work", "Component registry and ownership decision", "Open"),
        ("R-10", "Risk", "P1", "Temporary dev-resource retention cost", "Pause after evidence capture where supported; humans choose retain, resume or delete.", "Platform Owner + Project Owner", "13a–13b", "Unapproved deletion or unsupported zero-cost claim", "MetLife testing in separate environment", "Pause/resume proof, owner, review date and deletion receipt if applicable", "Open"),
    ]
    for row in rows: ws.append(row)
    style_table(ws, 5, ws.max_row, 1, len(headers))
    for r in range(5, ws.max_row + 1):
        priority = ws.cell(r, 3).value
        ws.cell(r, 3).fill = PatternFill("solid", fgColor=PALE_RED if priority == "P0" else PALE_AMBER)
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 72
    for i, w in enumerate([11, 15, 11, 44, 52, 34, 24, 40, 40, 44, 18], 1): ws.column_dimensions[chr(64+i)].width = w
    add_status_validation(ws, f"K5:K{ws.max_row}")
    ws.freeze_panes = "D5"
    ws.auto_filter.ref = f"A4:K{ws.max_row}"
    ws.sheet_view.showGridLines = False


def build_glossary(wb):
    ws = wb.create_sheet("Glossary")
    headers = ["Term", "Full form / meaning", "Use in this plan"]
    title_row(ws, "Abbreviations and defined terms", "Full forms are provided so business, technical and governance readers use the same language.", len(headers))
    for c, h in enumerate(headers, 1): ws.cell(4, c, h)
    style_header(ws, 4, 1, len(headers))
    rows = [
        ("AIAE", "AI-First Adaptive Engineering", "Governed engineering platform that creates and maintains approved POC artifacts and registered managed components."),
        ("POC", "Proof of concept", "Reviewable candidate used to validate requirements and technical feasibility; not automatically production-ready."),
        ("ARB", "Architecture Review Board", "Human architecture governance and approval."),
        ("EAI", "Enterprise Application Integration", "MetLife registration/code request in the enterprise-readiness path."),
        ("DPC", "Data Privacy and Compliance", "MetLife project/control registration code in the readiness path."),
        ("RUAI", "Responsible Use of Artificial Intelligence", "MetLife AI governance questionnaire/review."),
        ("PRA", "Privacy Risk Assessment", "MetLife privacy questionnaire/review."),
        ("CAF", "Cloud Adoption Framework", "Cloud onboarding and infrastructure-governance path."),
        ("MetIQ", "MetLife model access and AI gateway service", "Approved model access; platform and system use separate consumers."),
        ("SIT", "System Integration Testing", "MetLife-led verification of approved real interfaces before UAT."),
        ("UAT", "User Acceptance Testing", "MetLife business/QA execution and decision on the exact candidate."),
        ("SSO", "Single Sign-On", "Enterprise identity integration; this plan uses Microsoft Entra ID where approved."),
        ("FQDN", "Fully Qualified Domain Name", "Enterprise DNS name required for approved environments."),
        ("CSR", "Certificate Signing Request", "Input used to issue an approved service certificate."),
        ("CI/CD", "Continuous Integration / Continuous Delivery", "Azure Pipelines checks, builds and controlled promotions; release remains human-authorized."),
        ("SAST", "Static Application Security Testing", "Source-code security analysis, including approved Veracode checks."),
        ("DAST", "Dynamic Application Security Testing", "Runtime security testing in an approved environment."),
        ("SBOM", "Software Bill of Materials", "Versioned inventory linked to the exact image digest."),
        ("ACR", "Azure Container Registry", "Approved registry for fixed-version container images where applicable."),
        ("AKS", "Azure Kubernetes Service", "Possible approved container runtime; not a default production commitment."),
        ("ACA", "Azure Container Apps", "Possible approved container runtime; selection requires architecture approval."),
        ("ER diagram", "Entity-Relationship diagram", "Separately approved data-model artifact."),
        ("DFD", "Data-flow diagram", "Separately approved view of sources, processing, stores, outputs and trust boundaries."),
        ("KT", "Knowledge transfer", "Recorded handover session and supporting operating material."),
        ("PSF", "India journey label retained from approved discovery", "Existing-customer lead-nurturing journey; exact business expansion remains owner-confirmed."),
        ("BRV", "India journey label retained from approved discovery", "Bank-referral lead-nurturing journey; exact business expansion remains owner-confirmed."),
    ]
    for row in rows: ws.append(row)
    style_table(ws, 5, ws.max_row, 1, len(headers))
    for r in range(5, ws.max_row + 1):
        ws.cell(r, 1).font = Font(name="Arial", size=9, bold=True, color=NAVY)
        ws.row_dimensions[r].height = 44
    for i, w in enumerate([20, 52, 88], 1): ws.column_dimensions[chr(64+i)].width = w
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:C{ws.max_row}"
    ws.sheet_view.showGridLines = False


def main():
    if not SOURCE.exists():
        raise SystemExit(f"Missing shared-sheet export: {SOURCE}")
    wb = load_workbook(SOURCE)
    stages = stage_data()
    actions = checklist_data()
    task_count = upgrade_development_plan(wb)
    build_overview(wb, task_count, len(stages), len(actions))
    build_lifecycle(wb, stages)
    build_readiness(wb, actions)
    build_scope(wb)
    build_roles(wb, stages)
    build_tests(wb)
    build_risks(wb)
    build_glossary(wb)

    # Workbook-wide print and accessibility defaults.
    for ws in wb.worksheets:
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.outlinePr.summaryBelow = True
        ws.sheet_view.zoomScale = 85

    wb.save(OUTPUT)
    print(json.dumps({
        "output": str(OUTPUT),
        "sheets": wb.sheetnames,
        "development_tasks": task_count,
        "lifecycle_stages": len(stages),
        "enterprise_actions": len(actions),
    }, indent=2))


if __name__ == "__main__":
    main()
