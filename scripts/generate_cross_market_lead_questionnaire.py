"""Generate the cross-market MetLife lead-generation and management questionnaire."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo


OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "aiae"
    / "market-discovery"
    / "questionnaire"
    / "MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v1.1_Stakeholder_Ready.xlsx"
)

NAVY = "123850"
BLUE = "0875AD"
TEAL = "169B9B"
LIGHT_BLUE = "E9F2F7"
LIGHT_TEAL = "E8F6F5"
LIGHT_GREY = "F4F7F9"
MID_GREY = "D8E4EB"
TEXT = "263B49"
WHITE = "FFFFFF"
AMBER = "F4B942"
RED = "D9534F"
GREEN = "4A9B72"

THIN_GREY = Side(style="thin", color=MID_GREY)


def q(
    qid: str,
    category: str,
    topic: str,
    question: str,
    purpose: str,
    priority: str,
    scope: str,
    respondent: str,
    answer_format: str,
    evidence: str,
) -> tuple[str, ...]:
    return (
        qid,
        category,
        topic,
        question,
        purpose,
        priority,
        scope,
        respondent,
        answer_format,
        evidence,
        "",
        "",
        "Open",
        "",
    )


QUESTIONS = [
    q("MG-01", "Market context and goals", "Business objective", "What business outcomes should lead generation and lead management improve in this market?", "Establishes the market's objectives before discussing systems or channels.", "Critical", "Both", "Business/Product Owner", "Short narrative with ranked outcomes", "Current strategy, operating plan or agreed KPI list"),
    q("MG-02", "Market context and goals", "Scope", "Which products, customer segments, distribution channels and geographic areas are in scope today?", "Defines the business boundary and prevents assumptions from one market being applied to another.", "Critical", "Both", "Business/Product Owner", "Structured list", "Product/segment catalogue and distribution model"),
    q("MG-03", "Market context and goals", "Definitions", "How does this market define a lead, contactable lead, qualified lead, converted lead, closed lead and dormant lead?", "Creates consistent lifecycle definitions and measurable acceptance criteria.", "Critical", "Both", "Business Owner + Sales Operations", "Definition table", "SOP, funnel report or CRM status guide"),
    q("MG-04", "Market context and goals", "Pain points and change", "What are the main problems in the current lead journey, and what material business or technology changes are planned in the next 12–18 months?", "Identifies the highest-value needs and avoids designing for a process that is about to change.", "High", "Both", "Business Owner + Technology Lead", "Ranked list with planned dates", "Roadmap, issue log or transformation plan"),

    q("LS-01", "Lead origination and source inventory", "Source inventory", "What are all current lead sources in this market, including digital, campaign, referral, partner, branch, advisor and offline sources?", "Creates a complete inventory of the market's lead sources.", "Critical", "Both", "Marketing + Sales Operations", "Complete list; one source per row in Lead Source Inventory", "Source report, campaign list or partner list"),
    q("LS-02", "Lead origination and source inventory", "Volume", "What average and peak lead volumes come from each source, and over what period were they measured?", "Identifies the major sources and provides capacity inputs.", "Critical", "Both", "Marketing Analytics + Data Owner", "Numbers by source and period", "Source-volume report for the last 6–12 months"),
    q("LS-03", "Lead origination and source inventory", "Source performance", "How do contactability, qualification and conversion rates differ by source?", "Distinguishes high-volume sources from high-quality sources.", "High", "Both", "Business Analytics", "Funnel metrics by source", "Approved funnel or conversion report"),
    q("LS-04", "Lead origination and source inventory", "Ownership", "Who owns each source, partner relationship, campaign budget and source-data quality?", "Assigns accountability for rules, data and follow-up.", "High", "Both", "Marketing + Partner Management", "Owner matrix", "RACI, partner agreement or campaign owner list"),
    q("LS-05", "Lead origination and source inventory", "Provenance", "Which source, partner, campaign and consent identifiers are retained when a lead enters the market's systems?", "Ensures the original source and permission can be traced throughout the journey.", "Critical", "Both", "Data Owner + Marketing Technology", "Field list with examples", "Masked lead record or data dictionary"),
    q("LS-06", "Lead origination and source inventory", "Seasonality", "What seasonal, campaign or partner events create significant changes in lead volume or lead quality?", "Supports realistic capacity and timing assumptions.", "Medium", "Future Platform", "Marketing Analytics", "Trend summary and peak periods", "Monthly trend report"),
    q("LS-07", "Lead origination and source inventory", "Future sources", "Which new or changed lead sources are expected in the next 12–18 months?", "Identifies future configuration and integration needs without adding them to the current POC.", "Medium", "Future Platform", "Business Owner + Marketing", "Roadmap list", "Approved roadmap or planned campaign list"),

    q("CI-01", "Lead capture and intake", "Capture method", "How does each lead source enter the market's systems: API, file, batch, form, event stream, email or manual entry?", "Maps intake methods and integration patterns.", "Critical", "Both", "Technology Lead + Source Owner", "One method per source", "Interface document, sample file or screen"),
    q("CI-02", "Lead capture and intake", "Captured data", "Which fields are collected at the point of capture, and which are mandatory, optional or derived?", "Defines the minimum usable lead record and data gaps.", "Critical", "Both", "Data Owner + Source Owner", "Field dictionary", "Form, payload, sample file or data dictionary"),
    q("CI-03", "Lead capture and intake", "Validation", "What validation rules are applied at intake, and what happens to rejected, incomplete or invalid records?", "Defines safe hold, reject and correction behavior.", "High", "Both", "Data Owner + Operations", "Rule and exception table", "Validation rules and rejected-record report"),
    q("CI-04", "Lead capture and intake", "Identity and duplicates", "How are duplicate leads, existing customers and the same person from different sources identified and resolved?", "Prevents duplicate contact and incorrect identity merges.", "Critical", "Both", "Data Owner + CRM Owner", "Rules, identifiers and owner", "Matching logic, CRM screen or duplicate report"),
    q("CI-05", "Lead capture and intake", "Permission evidence", "What permission or consent evidence is captured with each lead, and how is its purpose, channel, date and source recorded?", "Determines whether contact is permitted and auditable.", "Critical", "Both", "Compliance + Data Owner", "Field/rule table", "Consent record, policy or masked example"),
    q("CI-06", "Lead capture and intake", "Timeliness and fallback", "How often does each source deliver leads, how long until they are available for action, and what fallback is used during an outage?", "Defines freshness, service expectations and continuity needs.", "High", "Both", "Technology Lead + Operations", "Frequency, latency and fallback by source", "SLA, batch schedule or operating procedure"),

    q("QP-01", "Lead processing and qualification", "Initial classification", "How is a new lead initially categorized, segmented or placed into a journey?", "Explains the first business decision after intake.", "High", "Both", "Business Owner + Operations", "Decision table", "Current rule or process flow"),
    q("QP-02", "Lead processing and qualification", "Priority or score", "Does the market use a supplied score, priority band or other ranking, and which system and owner produce it?", "Identifies the approved ranking source and ownership.", "Critical", "Both", "Model/Data Owner + Business Owner", "Source, value definitions and owner", "Model document, rule sheet or sample output"),
    q("QP-03", "Lead processing and qualification", "Freshness and override", "How fresh must a score or priority be, when is it updated, and who may override it?", "Prevents decisions based on stale or unauthorised values.", "High", "Both", "Model/Data Owner + Business Owner", "Rule table", "Scoring schedule and override policy"),
    q("QP-04", "Lead processing and qualification", "Qualification rule", "What exact evidence makes a lead qualified for advisor review or handoff?", "Separates simple engagement from an actionable sales signal.", "Critical", "Both", "Business Owner + Sales Operations", "Observable rule with examples", "Qualification policy and example cases"),
    q("QP-05", "Lead processing and qualification", "Human review", "Which qualification, content or exception decisions require a person, and who is the approver and deputy?", "Keeps required human decisions visible and accountable.", "High", "Both", "Business Owner + Compliance", "Approval matrix", "Policy, queue screenshot or RACI"),
    q("QP-06", "Lead processing and qualification", "Assignment", "How is a qualified lead assigned to an advisor or team, including territory, partner, product, language and capacity rules?", "Defines one-owner handoff and routing behavior.", "Critical", "Both", "Sales Operations", "Assignment decision table", "Routing policy or queue configuration"),
    q("QP-07", "Lead processing and qualification", "Acceptance and reassignment", "What are the advisor acceptance target, overflow, rejection, reassignment and return-to-nurture rules?", "Prevents unowned leads and conflicting follow-up.", "High", "Both", "Sales Operations", "SLA and exception table", "Advisor SLA report and escalation procedure"),

    q("LJ-01", "Lead journey and lifecycle", "End-to-end journey", "What is the complete current journey for each major lead source, from origination to conversion, closure or dormancy?", "Captures the complete lead journey for each major source.", "Critical", "Both", "Business Owner + Operations", "Process map plus Journey Mapping rows", "Approved process flow or workshop walkthrough"),
    q("LJ-02", "Lead journey and lifecycle", "Statuses", "What lead statuses are used, and what does each status mean in simple business terms?", "Creates a shared lifecycle vocabulary.", "Critical", "Both", "CRM Owner + Business Owner", "Status dictionary", "CRM status list or SOP"),
    q("LJ-03", "Lead journey and lifecycle", "Transitions", "Which event, rule or human decision moves a lead from one status or journey stage to another?", "Defines observable progression rules.", "Critical", "Both", "Business Owner + Operations", "Transition table", "Workflow configuration or SOP"),
    q("LJ-04", "Lead journey and lifecycle", "Automation and ownership", "For each journey step, what is manual or automated, who owns it and which system performs or records it?", "Separates business responsibility from system behavior.", "High", "Both", "Operations + Technology Lead", "Step-by-step matrix", "Process map and system screenshots"),
    q("LJ-05", "Lead journey and lifecycle", "No-response paths", "What happens when a lead cannot be reached, does not respond, asks to be contacted later or is not interested?", "Defines common exception and stop paths.", "High", "Both", "Operations + Sales", "Scenario table", "Disposition guide or SOP"),
    q("LJ-06", "Lead journey and lifecycle", "Re-entry and conflicts", "Can a lead move backward, re-enter a journey or be in multiple journeys at once, and how are conflicts resolved?", "Prevents duplicate or contradictory experiences.", "High", "Future Platform", "Business Owner + Campaign Operations", "Rule table", "Journey-priority or conflict policy"),
    q("LJ-07", "Lead journey and lifecycle", "Dormancy and revival", "When does a lead become dormant, which leads may be revived, and what waiting, permission, contact and stop rules apply?", "Defines revival as a controlled journey rather than automatic recontact.", "High", "Both", "Business Owner + Compliance", "Eligibility and timing rules", "Dormancy report and revival policy"),
    q("LJ-08", "Lead journey and lifecycle", "Examples", "Can the market provide one successful, one unsuccessful and one exception lead journey with all steps, systems and outcomes?", "Validates the documented process against real examples.", "Medium", "Both", "Operations + Data Owner", "Three masked examples", "Masked lead timelines or screenshots"),

    q("EC-01", "Customer engagement and channels", "Channel inventory", "Which channels are used at each journey stage, such as email, phone, SMS, WhatsApp, LINE, Telegram, branch or advisor contact?", "Builds a market-specific channel inventory without assuming the examples apply everywhere.", "Critical", "Both", "Campaign Operations + Business Owner", "Channel-by-stage matrix", "Campaign configuration or process map"),
    q("EC-02", "Customer engagement and channels", "Current versus future", "Which channels are live and approved today, which are planned, and which are not permitted?", "Separates current-state facts from future ideas and POC scope.", "Critical", "Both", "Business Owner + Compliance", "Three-part channel list", "Approval record or roadmap"),
    q("EC-03", "Customer engagement and channels", "Preference and reachability", "How are customer channel preference, language preference and reachability determined and updated?", "Supports suitable channel and language selection.", "High", "Both", "Customer Data Owner + Campaign Operations", "Rules and source fields", "Preference screen or data dictionary"),
    q("EC-04", "Customer engagement and channels", "Content governance", "Who creates, approves, versions and retires customer content, facts, disclosures and templates?", "Ensures only approved content is used.", "Critical", "Both", "Marketing + Compliance", "Approval workflow", "Approved templates and content policy"),
    q("EC-05", "Customer engagement and channels", "Cadence", "What waiting periods, maximum touches, quiet hours, shared contact caps and retry rules apply across teams and channels?", "Controls contact pressure and customer experience.", "Critical", "Both", "Business Owner + Compliance", "Numeric rule table by journey/channel", "Contact policy or campaign setup"),
    q("EC-06", "Customer engagement and channels", "Engagement signals", "How are delivery, bounce, open, click, reply and inbound responses captured, and which signals affect the journey?", "Defines what can be measured and what can change a lead's path.", "High", "Both", "Campaign Technology + Business Owner", "Event and rule table", "Event schema, campaign report or workflow"),
    q("EC-07", "Customer engagement and channels", "Stops and exceptions", "How quickly do opt-outs, complaints, invalid details and suppression events stop further contact across all relevant systems?", "Tests whether safety decisions propagate consistently.", "Critical", "Both", "Compliance + Operations + Technology", "Propagation flow and target time", "Suppression policy, incident example or audit log"),

    q("SI-01", "Systems and integrations", "System inventory", "Which systems, platforms and tools are involved at each stage of the lead lifecycle?", "Creates a complete view of the market's technology landscape.", "Critical", "Both", "Enterprise/Solution Architect", "One row per system in Systems & Integrations", "Architecture diagram or application inventory"),
    q("SI-02", "Systems and integrations", "Systems of record", "Which system is authoritative for lead identity, consent, campaign activity, assignment, advisor action and conversion outcome?", "Clarifies ownership and prevents conflicting data.", "Critical", "Both", "Data Owner + Solution Architect", "Domain-to-system matrix", "Data ownership record or architecture diagram"),
    q("SI-03", "Systems and integrations", "Data exchanges", "What information moves between systems at each journey step, in which direction and for what business purpose?", "Defines the required data flows before choosing integration technology.", "Critical", "Future Platform", "Solution Architect + Data Owner", "Data-flow matrix", "Data-flow diagram or interface catalogue"),
    q("SI-04", "Systems and integrations", "Integration pattern", "What method, frequency and expected latency apply to each exchange: API, event, batch, file or manual process?", "Identifies platform integration patterns and service needs.", "High", "Future Platform", "Integration Architect", "Interface table", "Interface specification or schedule"),
    q("SI-05", "Systems and integrations", "Contracts and identifiers", "What schemas, required fields, event IDs, lead/customer IDs and version rules are used by each interface?", "Supports reliable matching, replay and change management.", "High", "Future Platform", "Data Owner + Integration Architect", "Contract/field table", "API specification, schema or sample payload"),
    q("SI-06", "Systems and integrations", "Security and location", "What authentication, authorization, network, encryption and data-residency controls apply to each system and interface?", "Identifies market-specific technology and compliance constraints.", "Critical", "Future Platform", "Security + Architecture", "Control matrix", "Security standard or approved architecture"),
    q("SI-07", "Systems and integrations", "Failure handling", "How are receipts, retries, duplicate prevention, error queues, reconciliation and recovery handled for each exchange?", "Prevents lost or duplicate lead actions.", "High", "Future Platform", "Integration Architect + Operations", "Failure/recovery table", "Runbook, reconciliation report or interface design"),
    q("SI-08", "Systems and integrations", "Test readiness", "What non-production environments, synthetic or masked data, test identities and access approvals are available?", "Determines what can be tested safely and when.", "High", "Both", "Technology Lead + Security + Data Owner", "Environment/readiness matrix", "Access record, test-data approval or environment diagram"),
    q("SI-09", "Systems and integrations", "Constraints and roadmap", "What manual workarounds, vendor restrictions, end-of-life systems or planned replacements affect integration design?", "Avoids designing dependencies that cannot be implemented or will soon change.", "Medium", "Future Platform", "Technology Lead + Operations", "Constraint and roadmap list", "Technology roadmap, contract or risk log"),

    q("CR-01", "Consent, regulation and data governance", "Contact permission", "For each source and channel, what permission, purpose, expiry, withdrawal and suppression rules determine whether contact is allowed?", "Defines the primary contact-safety control.", "Critical", "Both", "Compliance + Legal + Business Owner", "Rule matrix", "Consent policy and sample record"),
    q("CR-02", "Consent, regulation and data governance", "Regulatory requirements", "Which local laws, regulatory guidance, partner rules and internal policies affect lead acquisition, nurturing and handoff?", "Captures market-specific legal and operational requirements.", "Critical", "Both", "Legal + Compliance", "Requirement list with owner", "Policy, legal guidance or partner agreement"),
    q("CR-03", "Consent, regulation and data governance", "Data location", "Where must lead, customer, communication and audit data be stored, and are any cross-border transfers restricted?", "Supports regional isolation and lawful processing.", "Critical", "Both", "Privacy + Security + Data Owner", "Data-location matrix", "Privacy assessment or architecture approval"),
    q("CR-04", "Consent, regulation and data governance", "Retention and deletion", "What retention, archival, legal-hold, correction and deletion rules apply to lead and engagement data?", "Defines the information lifecycle and deletion authority.", "High", "Both", "Data Owner + Privacy", "Retention schedule", "Records policy or approved schedule"),
    q("CR-05", "Consent, regulation and data governance", "Access and audit", "Which roles may view, change, approve or export lead data, and what audit evidence must be retained?", "Defines least privilege, accountability and review evidence.", "High", "Both", "Security + Business Owner", "Role/action matrix", "RBAC design, audit policy or sample log"),

    q("CO-01", "Conversion, outcomes and measurement", "Conversion definition", "What exact business event proves conversion for each product or journey?", "Creates a measurable and unambiguous success definition.", "Critical", "Both", "Business Owner + Analytics", "Outcome definition table", "Policy/application status guide or KPI definition"),
    q("CO-02", "Conversion, outcomes and measurement", "Outcome source and linkage", "Which system records the outcome, and how is it linked back to the original lead, source, campaign and advisor?", "Enables trustworthy attribution and reconciliation.", "Critical", "Future Platform", "Data Owner + Analytics", "System and matching-key table", "Outcome schema or reconciliation report"),
    q("CO-03", "Conversion, outcomes and measurement", "Attribution", "What attribution window and rules determine which source, journey, channel and advisor receive credit?", "Prevents inconsistent conversion reporting.", "High", "Future Platform", "Business Analytics", "Attribution rule table", "Approved reporting methodology"),
    q("CO-04", "Conversion, outcomes and measurement", "Funnel and targets", "Which funnel measures, baselines, targets, cohorts and observation windows are approved for this market?", "Defines how business performance will be measured without inventing targets.", "High", "Both", "Business Owner + Analytics", "Metric contract", "KPI catalogue or approved dashboard"),
    q("CO-05", "Conversion, outcomes and measurement", "Negative and missing outcomes", "How are rejection, cancellation, unreachable, duplicate, expired, late and unmatched outcomes recorded and interpreted?", "Prevents missing data from being treated as failure or success.", "High", "Future Platform", "Analytics + Operations", "Disposition and interpretation table", "Outcome report or data-quality rules"),
    q("CO-06", "Conversion, outcomes and measurement", "Feedback and reporting", "How are outcomes and reasons fed back to marketing, sales, partners and journey owners, and who reviews them?", "Supports governed improvement and clear ownership.", "Medium", "Future Platform", "Business Analytics + Operations", "Report/review schedule", "Dashboard, review pack or governance calendar"),

    q("OP-01", "Operations and platform readiness", "Users and decisions", "Which user groups will use or review the platform, and which decisions must each role approve?", "Defines users, human gates and permissions.", "Critical", "Both", "Business Owner + Security", "Role and decision matrix", "RACI or role catalogue"),
    q("OP-02", "Operations and platform readiness", "Capacity", "What peak lead-arrival rate, batch size, concurrent-user load and response-time expectations must the future solution support?", "Provides testable capacity assumptions rather than relying on monthly totals.", "High", "Future Platform", "Technology Lead + Operations", "Numeric workload profile", "Volume report and service target"),
    q("OP-03", "Operations and platform readiness", "Availability and recovery", "What availability, recovery time, permitted data loss and replay requirements apply to lead processing?", "Defines continuity and recovery expectations.", "High", "Future Platform", "Operations + Technology Lead", "Service target table", "BCP/DR standard or service catalogue"),
    q("OP-04", "Operations and platform readiness", "Monitoring and support", "What should be monitored, who receives alerts, and what are the support, incident and escalation processes?", "Clarifies operational ownership and failure response.", "High", "Future Platform", "Operations + Business Owner", "Monitoring and support matrix", "Runbook, support model or incident process"),
    q("OP-05", "Operations and platform readiness", "Common versus market-specific", "Which capabilities should be common across markets, configurable by market or developed only for this market, and which are current-POC versus future-platform priorities?", "Turns discovery into a market-agnostic foundation and a controlled market extension plan.", "Critical", "Both", "Regional Product Owner + Market Business/Technology Owners", "Capability classification table", "Workshop decision log or roadmap"),
]


QUESTION_HEADERS = [
    "Question ID",
    "Category",
    "Topic",
    "Open Question",
    "Why This Matters",
    "Priority",
    "Scope",
    "Suggested Respondent",
    "Recommended Answer Format",
    "Evidence / Example Requested",
    "Market",
    "MetLife Response",
    "Status",
    "Follow-up / Decision",
]


def style_title(ws, title: str, subtitle: str, end_column: int) -> None:
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=end_column)
    ws["A1"] = title
    ws["A1"].fill = PatternFill("solid", fgColor=NAVY)
    ws["A1"].font = Font(color=WHITE, bold=True, size=18)
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 32
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=end_column)
    ws["A2"] = subtitle
    ws["A2"].fill = PatternFill("solid", fgColor=LIGHT_BLUE)
    ws["A2"].font = Font(color=TEXT, italic=True, size=10)
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[2].height = 30


def style_header_row(ws, row: int, columns: int) -> None:
    for cell in ws[row][:columns]:
        cell.fill = PatternFill("solid", fgColor=BLUE)
        cell.font = Font(color=WHITE, bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = Border(bottom=Side(style="medium", color=NAVY))
    ws.row_dimensions[row].height = 32


def add_table(ws, ref: str, name: str) -> None:
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)


def add_list_validation(ws, formula: str, cell_range: str) -> None:
    validation = DataValidation(type="list", formula1=formula, allow_blank=True)
    validation.error = "Select a value from the list."
    validation.errorTitle = "Invalid value"
    validation.prompt = "Choose a value from the dropdown."
    validation.promptTitle = "Select value"
    ws.add_data_validation(validation)
    validation.add(cell_range)


def apply_body_style(ws, first_row: int, last_row: int, last_col: int) -> None:
    for row in ws.iter_rows(min_row=first_row, max_row=last_row, max_col=last_col):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = Border(bottom=THIN_GREY)
            cell.font = Font(color=TEXT, size=9)


def build_read_me(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "Read Me"
    style_title(
        ws,
        "MetLife Cross-Market Lead Discovery Questionnaire",
        "Stakeholder discovery workbook for market-level lead generation and lead management",
        8,
    )
    sections = [
        (4, "Purpose", "Collect the current business process, lead sources, customer journeys, systems and future integration needs for each MetLife market. The answers will help separate common AIAE capabilities from market-specific configuration or development."),
        (7, "How to use this workbook", "1. Filter Open Questions by Suggested Respondent, Priority, Scope or Category.\n2. Enter the market name and response; link an approved source or masked example where possible.\n3. Describe what happens today first. Record future ideas separately.\n4. If an answer is unknown, write TBC, name the owner and add an expected date in Follow-up / Decision.\n5. Use the inventory sheets for repeatable source, system and journey details."),
        (12, "Important scope boundary", "The questionnaire captures both current-POC and future-platform needs. External platform integrations are not automatically part of the current POC. A Future Platform or Both label records discovery needs; it does not approve delivery scope."),
        (16, "Answer quality", "Use simple business language and exact names, owners, rules, volumes, timing and identifiers. Do not include production credentials or unmasked customer data. Attach or link approved policies, diagrams, reports, screenshots, interface specifications or masked examples."),
        (20, "Workbook contents", "Open Questions — 64 filterable discovery questions.\nLead Source Inventory — one row for every lead source.\nSystems & Integrations — one row for every relevant platform or exchange.\nJourney Mapping — one row for every journey step.\nResponse Summary — completion and priority counts."),
        (25, "Key terms", "Current POC: work required to define or validate the present proof of concept.\nFuture Platform: information needed for the broader market-agnostic solution, not a current delivery commitment.\nBoth: required to understand the POC and the future platform.\nEvidence: approved source material or a masked example supporting the response."),
    ]
    for row, heading, text in sections:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        ws.cell(row, 1, heading)
        ws.cell(row, 1).fill = PatternFill("solid", fgColor=TEAL)
        ws.cell(row, 1).font = Font(color=WHITE, bold=True, size=11)
        ws.cell(row, 1).alignment = Alignment(vertical="center")
        ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=8)
        ws.cell(row + 1, 1, text)
        ws.cell(row + 1, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row + 1, 1).fill = PatternFill("solid", fgColor=LIGHT_GREY)
        ws.cell(row + 1, 1).font = Font(color=TEXT, size=10)
        ws.row_dimensions[row].height = 23
        ws.row_dimensions[row + 1].height = 52 if "\n" in text else 38
    for column in range(1, 9):
        ws.column_dimensions[chr(64 + column)].width = 15
    ws.freeze_panes = "A4"


def build_questions(wb: Workbook) -> None:
    ws = wb.create_sheet("Open Questions")
    ws.sheet_view.showGridLines = False
    ws.append(QUESTION_HEADERS)
    for record in QUESTIONS:
        ws.append(record)
    style_header_row(ws, 1, len(QUESTION_HEADERS))
    apply_body_style(ws, 2, ws.max_row, len(QUESTION_HEADERS))
    for row in range(2, ws.max_row + 1):
        ws.row_dimensions[row].height = 62
        ws.cell(row, 1).font = Font(color=NAVY, bold=True, size=9)
        ws.cell(row, 6).font = Font(color=NAVY, bold=True, size=9)
        ws.cell(row, 13).font = Font(color=NAVY, bold=True, size=9)
    widths = [13, 29, 22, 55, 42, 12, 17, 28, 28, 38, 17, 48, 18, 38]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, index).column_letter].width = width
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:N{ws.max_row}"
    add_table(ws, f"A1:N{ws.max_row}", "OpenQuestionsTable")
    add_list_validation(ws, "=Lists!$A$2:$A$5", f"F2:F{ws.max_row}")
    add_list_validation(ws, "=Lists!$B$2:$B$4", f"G2:G{ws.max_row}")
    add_list_validation(ws, "=Lists!$C$2:$C$6", f"M2:M{ws.max_row}")
    ws.conditional_formatting.add(
        f"A2:N{ws.max_row}",
        FormulaRule(formula=["$F2=\"Critical\""], fill=PatternFill("solid", fgColor="FCE8E6")),
    )
    ws.conditional_formatting.add(
        f"A2:N{ws.max_row}",
        FormulaRule(formula=["$M2=\"Answered\""], fill=PatternFill("solid", fgColor="E6F4EA")),
    )


def build_inventory_sheet(
    wb: Workbook,
    title: str,
    subtitle: str,
    headers: list[str],
    widths: list[int],
    table_name: str,
    blank_rows: int,
) -> None:
    ws = wb.create_sheet(title)
    style_title(ws, title, subtitle, len(headers))
    for column, header in enumerate(headers, start=1):
        ws.cell(4, column, header)
    style_header_row(ws, 4, len(headers))
    for row in range(5, 5 + blank_rows):
        for column in range(1, len(headers) + 1):
            ws.cell(row, column, "")
        ws.row_dimensions[row].height = 42
    apply_body_style(ws, 5, 4 + blank_rows, len(headers))
    for column, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(4, column).column_letter].width = width
    ws.freeze_panes = "D5"
    ws.auto_filter.ref = f"A4:{ws.cell(4, len(headers)).column_letter}{4 + blank_rows}"
    add_table(ws, f"A4:{ws.cell(4, len(headers)).column_letter}{4 + blank_rows}", table_name)


def build_summary(wb: Workbook) -> None:
    ws = wb.create_sheet("Response Summary")
    style_title(ws, "Response Summary", "Live completion view based on the Open Questions sheet", 8)
    ws["A4"] = "Measure"
    ws["B4"] = "Count"
    style_header_row(ws, 4, 2)
    metrics = [
        ("Total questions", "=COUNTA('Open Questions'!A:A)-1"),
        ("Open", '=COUNTIF(\'Open Questions\'!M:M,"Open")'),
        ("In Progress", '=COUNTIF(\'Open Questions\'!M:M,"In Progress")'),
        ("Answered", '=COUNTIF(\'Open Questions\'!M:M,"Answered")'),
        ("Needs Follow-up", '=COUNTIF(\'Open Questions\'!M:M,"Needs Follow-up")'),
        ("Not Applicable", '=COUNTIF(\'Open Questions\'!M:M,"Not Applicable")'),
        ("Critical priority", '=COUNTIF(\'Open Questions\'!F:F,"Critical")'),
        ("High priority", '=COUNTIF(\'Open Questions\'!F:F,"High")'),
        ("Medium priority", '=COUNTIF(\'Open Questions\'!F:F,"Medium")'),
        ("Future Platform scope", '=COUNTIF(\'Open Questions\'!G:G,"Future Platform")'),
    ]
    for row, (label, formula) in enumerate(metrics, start=5):
        ws.cell(row, 1, label)
        ws.cell(row, 2, formula)
    apply_body_style(ws, 5, 4 + len(metrics), 2)
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 14

    ws["D4"] = "Category"
    ws["E4"] = "Question Count"
    for cell in (ws["D4"], ws["E4"]):
        cell.fill = PatternFill("solid", fgColor=BLUE)
        cell.font = Font(color=WHITE, bold=True)
    categories = list(dict.fromkeys(record[1] for record in QUESTIONS))
    for row, category in enumerate(categories, start=5):
        ws.cell(row, 4, category)
        ws.cell(row, 5, f'=COUNTIF(\'Open Questions\'!B:B,D{row})')
    apply_body_style(ws, 5, 4 + len(categories), 5)
    ws.column_dimensions["D"].width = 39
    ws.column_dimensions["E"].width = 16

    chart = BarChart()
    chart.type = "bar"
    chart.style = 10
    chart.title = "Questions by Category"
    chart.y_axis.title = "Category"
    chart.x_axis.title = "Questions"
    data = Reference(ws, min_col=5, min_row=4, max_row=4 + len(categories))
    cats = Reference(ws, min_col=4, min_row=5, max_row=4 + len(categories))
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.height = 8.5
    chart.width = 15
    chart.legend = None
    ws.add_chart(chart, "A17")
    ws.freeze_panes = "A4"


def build_lists(wb: Workbook) -> None:
    ws = wb.create_sheet("Lists")
    values = {
        "A": ["Priority", "Critical", "High", "Medium", "Low"],
        "B": ["Scope", "Current POC", "Future Platform", "Both"],
        "C": ["Status", "Open", "In Progress", "Answered", "Needs Follow-up", "Not Applicable"],
        "D": ["Current/Future", "Current", "Future", "Both"],
        "E": ["Manual/Automated", "Manual", "Automated", "Mixed"],
        "F": ["Readiness", "Unknown", "Not Started", "In Progress", "Ready", "Blocked", "Not Applicable"],
    }
    for column, items in values.items():
        for row, value in enumerate(items, start=1):
            ws[f"{column}{row}"] = value
    ws.sheet_state = "hidden"


def apply_inventory_validations(wb: Workbook) -> None:
    lead = wb["Lead Source Inventory"]
    add_list_validation(lead, "=Lists!$D$2:$D$4", "O5:O104")
    add_list_validation(lead, "=Lists!$C$2:$C$6", "P5:P104")

    systems = wb["Systems & Integrations"]
    add_list_validation(systems, "=Lists!$B$2:$B$4", "S5:S104")
    add_list_validation(systems, "=Lists!$F$2:$F$7", "T5:T104")

    journey = wb["Journey Mapping"]
    add_list_validation(journey, "=Lists!$E$2:$E$4", "P5:P154")


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.properties.title = "MetLife Cross-Market Lead Generation and Management Questionnaire"
    wb.properties.subject = "Cross-market lead generation and lead management discovery questionnaire"
    wb.properties.creator = "AIAE Project Team"
    wb.properties.description = "Cross-market discovery questionnaire and inventory templates for lead generation, lead management, customer journeys, systems and integrations."

    build_read_me(wb)
    build_questions(wb)
    build_inventory_sheet(
        wb,
        "Lead Source Inventory",
        "Enter one row for every current or planned lead source in each market.",
        [
            "Market", "Source ID", "Source Name", "Source Type", "Owning Team / Partner",
            "Primary Product / Segment", "Capture Mechanism", "Average Monthly Volume",
            "Peak Volume / Period", "Intake Frequency", "Source / Campaign Identifier",
            "Consent Evidence", "Target System", "Data Owner", "Current / Future", "Status", "Notes",
        ],
        [16, 12, 24, 20, 28, 25, 22, 19, 19, 18, 25, 25, 22, 23, 16, 18, 36],
        "LeadSourceInventoryTable",
        100,
    )
    build_inventory_sheet(
        wb,
        "Systems & Integrations",
        "Enter one row for every system or information exchange; discovery does not approve current-POC integration scope.",
        [
            "Market", "System ID", "System / Platform", "Lifecycle Stage(s)", "Business Purpose",
            "Business Owner", "Technical Owner", "Source of Truth For", "Sends Data To",
            "Receives Data From", "Integration Method", "Direction", "Frequency / Latency",
            "Primary Identifiers", "Security / Authentication", "Data Region", "Failure / Retry / Reconciliation",
            "Test Environment / Data", "Scope", "Readiness", "Notes / Constraints",
        ],
        [16, 12, 25, 22, 30, 23, 23, 28, 24, 24, 20, 15, 22, 24, 28, 18, 34, 28, 18, 18, 38],
        "SystemsIntegrationsTable",
        100,
    )
    build_inventory_sheet(
        wb,
        "Journey Mapping",
        "Enter one row for every step in each market journey, including holds, stops and exception paths.",
        [
            "Market", "Journey ID", "Lead Source / Segment", "Step No.", "Stage / Status", "Entry Trigger",
            "Activity / Decision", "Business Rule", "Owner", "System", "Channel", "Data Required",
            "Exit / Next Status", "Hold / Stop / Exception", "SLA / Timing", "Manual / Automated", "Evidence / Notes",
        ],
        [16, 13, 25, 10, 20, 25, 34, 34, 22, 22, 18, 30, 24, 30, 18, 20, 38],
        "JourneyMappingTable",
        150,
    )
    build_summary(wb)
    build_lists(wb)
    apply_inventory_validations(wb)

    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    wb.save(OUTPUT)

    # Reopen to verify the generated artifact is structurally valid.
    check = load_workbook(OUTPUT, data_only=False, read_only=False)
    assert check.sheetnames == [
        "Read Me",
        "Open Questions",
        "Lead Source Inventory",
        "Systems & Integrations",
        "Journey Mapping",
        "Response Summary",
        "Lists",
    ]
    assert check["Open Questions"].max_row == len(QUESTIONS) + 1
    assert check["Open Questions"].tables["OpenQuestionsTable"].ref == f"A1:N{len(QUESTIONS) + 1}"
    print(f"Wrote {OUTPUT} with {len(QUESTIONS)} open questions")


if __name__ == "__main__":
    main()
