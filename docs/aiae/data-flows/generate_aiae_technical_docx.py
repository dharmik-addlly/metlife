from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "MetLife-AIAE-Technical-Data-Architecture.docx"
LOGO = ROOT / "metlife-logo.png"
HTML_COMPANION = "MetLife-AIAE-Technical-Data-Architecture.html"
VISUAL_VIEWS = [
    ("Data Flow view", ROOT / "visuals" / "data-flow.png"),
    ("Agent Flow view", ROOT / "visuals" / "agent-flow.png"),
    ("ER Diagram view", ROOT / "visuals" / "er-diagram.png"),
    ("Processing Flow view", ROOT / "visuals" / "processing-flow.png"),
    ("Storage & Outputs view", ROOT / "visuals" / "storage-outputs.png"),
]

NAVY = "111C36"
BLUE = "006FD6"
GREEN = "008A65"
LIGHT_BLUE = "EAF4FF"
LIGHT_GREEN = "EAF7F2"
LIGHT_GREY = "F4F7FA"
MID_GREY = "D2DDEA"
TEXT_GREY = "52657F"
AMBER = "C87500"
LIGHT_AMBER = "FFF5E6"
VIOLET = "6658C7"
WHITE = "FFFFFF"


def set_cell_fill(cell, color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=90, start=100, bottom=90, end=100):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def keep_table_rows_together(table):
    for row in table.rows:
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)


def set_col_widths(table, widths):
    for row in table.rows:
        for index, width in enumerate(widths):
            row.cells[index].width = Inches(width)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Page ")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor.from_string(TEXT_GREY)
    fld_char_1 = OxmlElement("w:fldChar")
    fld_char_1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char_2 = OxmlElement("w:fldChar")
    fld_char_2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char_1, instr_text, fld_char_2])


def add_hyperlink(paragraph, text, target):
    relationship_id = paragraph.part.relate_to(target, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), BLUE)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    properties.extend([color, underline])
    run.append(properties)
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_embedded_visual_views(doc):
    add_small_heading(doc, "Interactive HTML companion")
    paragraph = doc.add_paragraph(
        "The five views below are embedded at high resolution. Use Word zoom for detailed reading. "
        "For live tabs, diagram zoom and drag controls, open "
    )
    add_hyperlink(paragraph, HTML_COMPANION, HTML_COMPANION)
    for title, image_path in VISUAL_VIEWS:
        if not image_path.exists():
            raise FileNotFoundError(f"Missing rendered HTML view: {image_path}")
        doc.add_page_break()
        add_small_heading(doc, title)
        picture = doc.add_paragraph()
        picture.alignment = WD_ALIGN_PARAGRAPH.CENTER
        picture.add_run().add_picture(str(image_path), width=Inches(7.0))


def add_header_footer(section):
    header = section.header
    header.is_linked_to_previous = False
    table = header.add_table(rows=1, cols=2, width=Inches(7.05))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Inches(1.55)
    table.columns[1].width = Inches(5.5)
    logo_cell, text_cell = table.rows[0].cells
    if LOGO.exists():
        logo_cell.paragraphs[0].add_run().add_picture(str(LOGO), width=Inches(1.25))
    text = text_cell.paragraphs[0]
    text.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = text.add_run("AIAE TECHNICAL DATA ARCHITECTURE")
    run.bold = True
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor.from_string(GREEN)
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.add_run("Technical Architecture Reference  |  Platform baseline v1").font.size = Pt(8)
    add_page_number(p)


def add_label(doc, text, color=BLUE):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text.upper())
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string(color)
    return p


def add_section_title(doc, number, title, description=None):
    p = doc.add_paragraph()
    p.style = doc.styles["Heading 1"]
    p.paragraph_format.page_break_before = True
    p.add_run(f"{number}. {title}")
    if description:
        q = doc.add_paragraph(description)
        q.style = doc.styles["Subtitle"]


def add_small_heading(doc, title):
    p = doc.add_paragraph(title)
    p.style = doc.styles["Heading 2"]
    return p


def add_callout(doc, title, text, color=LIGHT_BLUE, border=BLUE):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    set_cell_fill(cell, color)
    set_cell_margins(cell, 150, 170, 150, 170)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:color"), border)
    borders.append(left)
    tc_pr.append(borders)
    p = cell.paragraphs[0]
    r = p.add_run(title)
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(NAVY)
    q = cell.add_paragraph(text)
    q.paragraph_format.space_after = Pt(0)
    return table


def add_table(doc, headers, rows, widths=None, font_size=8, header_fill=NAVY):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    header = table.rows[0]
    set_repeat_table_header(header)
    for index, value in enumerate(headers):
        cell = header.cells[index]
        set_cell_fill(cell, header_fill)
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(str(value))
        run.bold = True
        run.font.size = Pt(font_size)
        run.font.color.rgb = RGBColor.from_string(WHITE)
    for row_index, values in enumerate(rows):
        cells = table.add_row().cells
        if row_index % 2 == 1:
            for cell in cells:
                set_cell_fill(cell, LIGHT_GREY)
        for index, value in enumerate(values):
            cell = cells[index]
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(value))
            run.font.size = Pt(font_size)
            run.font.color.rgb = RGBColor.from_string(NAVY)
            if index == 0:
                run.bold = True
    if widths:
        set_col_widths(table, widths)
    keep_table_rows_together(table)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_flow_table(doc, title, rows):
    add_small_heading(doc, title)
    prepared = []
    for index, row in enumerate(rows, 1):
        prepared.append((index, row[0], row[1], row[2], row[3], ", ".join(row[4])))
    add_table(
        doc,
        ["#", "Step", "Input", "Processing", "Output", "Key data"],
        prepared,
        [0.35, 1.15, 1.45, 2.0, 1.45, 1.55],
        7,
    )


level_1_nodes = [
    ("External", "E1", "Platform User / Reviewer", "Works, converses and decides through AIAE", "user_id, session_id, workspace_id", "Company identity and assigned role"),
    ("External", "E2", "Microsoft Entra ID", "Authenticates company identity", "tenant_id, object_id, email, roles", "Approved tenant and conditional access"),
    ("External", "E3", "Connected Enterprise Systems", "Provides approved APIs, data and tools", "integration_id, operation, resource_id, result_status", "Private access and allow-listed operations"),
    ("External", "E4", "Delivered Application", "Runs the approved business application", "deployment_id, live_version, health_status", "Separate runtime identity and data store"),
    ("External", "E5", "Technical Monitoring Sources", "Provides approved logs, metrics and distributed traces", "trace_id, log_event_id, metric_name, observed_at", "Read-only scope, redaction and source retention"),
    ("External", "E6", "Business Outcome Database", "Provides approved journey and outcome records", "record_id, journey_status, handoff_status, conversion_status", "Read-only approved fields; no unrestricted copy"),
    ("Process", "1.0", "AIAE Web Application Access", "Creates a verified AIAE session", "user_id, session_id, sign_in_status", "OIDC with PKCE and secure session"),
    ("Process", "2.0", "Authorize Request", "Resolves workspace, system, role, region and stage", "workspace_id, system_id, policy_id, correlation_id", "Default deny and row-level scope"),
    ("Process", "3.0", "Create System and Project", "Creates the governed project record, owners and initial version", "system_id, system_key, project_name, market_code, working_version", "Authorized requester and unique project key"),
    ("Process", "4.0", "Connect and Validate Repository", "Connects an approved Git repository and confirms usable scope", "integration_id, repository_url, default_branch, credential_ref, validation_status", "Scoped credential reference and least privilege"),
    ("Process", "5.0", "Conversation and Clarification", "Records messages, attachments, questions and outcomes", "conversation_id, message_id, stage_key, outcome", "System scope and governed attachments"),
    ("Process", "6.0", "Source Intake and Extraction", "Categorizes, validates, extracts and cites sources", "artifact_id, source_category_id, ingestion_method, extraction_status", "Type checks, malware scan and lineage"),
    ("Process", "7.0", "Workflow Orchestration", "Coordinates lifecycle state, jobs, versions and gates", "stage_key, run_type, version_no, job_id", "Valid transition and exact version"),
    ("Process", "8.0", "Agent Runtime and Tool Broker", "Runs bounded graphs and approved external operations", "execution_id, tool_id, thread_id, checkpoint_id", "Approved model and scoped tools"),
    ("Process", "9.0", "Human Approval and Change", "Records Approve or Request changes", "approval_id, subject_id, version_no, decision", "Assigned human role decides"),
    ("Process", "10.0", "Build and Package", "Creates reviewed code and immutable package", "branch_name, commit_sha, pull_request_id, image_digest", "Protected branch and signed build"),
    ("Process", "11.0", "Sandbox and Test", "Applies schema and runs synthetic scenarios", "sandbox_id, dataset_id, test_run_id, evidence_link", "No production records"),
    ("Process", "12.0", "Release and Handover", "Deploys, verifies and transfers ownership", "release_id, deployment_status, live_version, runbook_id", "Guarded deployment and rollback"),
    ("Process", "13.0", "Connect Technical Monitoring", "Validates access and records technical evidence", "integration_id, trace_id, metric_key, observed_at", "Read-only access, redaction and freshness"),
    ("Process", "14.0", "Connect Business Monitoring", "Reads approved records showing business outcomes", "integration_id, source_record_ref, outcome_type, observed_at", "Approved fields, read-only access and completeness"),
    ("Process", "15.0", "Analyse Health and Outcomes", "Aligns technical and business evidence by version and time", "analysis_window, live_version, technical_finding, business_finding", "Fresh, comparable and traceable evidence"),
    ("Process", "16.0", "Create Suggested Change", "Creates a governed recommendation without changing the live system", "recommendation_id, recommendation_type, proposed_change, status", "Named human approval is required"),
    ("Data store", "D1", "AIAE Product Schema (PostgreSQL)", "Lifecycle, monitoring evidence, recommendation, approval and audit records", "systems, integrations, monitoring_observations, recommendations, approvals", "Regional PostgreSQL, encryption and RLS"),
    ("Data store", "D2", "Artifact Blob Storage", "Quarantine, approved content and delivery evidence", "ingress-quarantine, system-content, delivery-evidence", "Private storage, scan, versioning and retention"),
    ("Data store", "D3", "LangGraph Checkpoint Schema (PostgreSQL)", "Separate logical schema on the same PostgreSQL service as D1", "checkpoints, checkpoint_blobs, checkpoint_writes", "Private runtime role"),
    ("Data store", "D4", "Code Repository (Git)", "Protected branches, commits, reviews and merges outside PostgreSQL", "repository_url, default_branch, commit_sha, pull_request_id", "Scoped connection and protected main branch"),
]

relationships = [
    ("users", "ACCESS_ASSIGNMENTS", "1 to many", "A user can hold roles at workspace or system scope."),
    ("workspaces", "ACCESS_ASSIGNMENTS", "1 to many", "Workspace-scoped roles use workspace_id and leave system_id empty."),
    ("systems", "ACCESS_ASSIGNMENTS", "1 to many", "System-scoped roles use system_id and leave workspace_id empty."),
    ("workspaces", "systems", "1 to many", "Every system belongs to one regional workspace."),
    ("systems", "SYSTEM_VERSIONS", "1 to many", "Each governed revision and release has one master version record."),
    ("SYSTEM_VERSIONS", "SYSTEM_VERSIONS", "Parent to derived versions", "based_on_id preserves version lineage."),
    ("systems", "conversations", "1 to many", "Conversations remain within one system."),
    ("SYSTEM_VERSIONS", "conversations", "1 to many", "Clarifications and change conversations identify the exact working version."),
    ("conversations", "messages", "1 to many", "Messages are ordered inside a conversation."),
    ("MESSAGES", "ARTIFACTS", "1 to many", "A message can originate multiple governed artifact attachments."),
    ("SYSTEM_VERSIONS", "work_items", "1 to many", "Requirements, designs, tasks and test scenarios belong to one exact system version."),
    ("work_items", "work_items", "Parent to children", "Parent links preserve decomposition and lineage."),
    ("SYSTEM_VERSIONS", "approvals", "1 to many", "Each gate reviews one exact system version."),
    ("SOURCE_CATEGORIES", "ARTIFACTS", "1 to many", "Each source artifact uses one controlled category and extraction policy."),
    ("systems", "artifacts", "1 to many", "Artifact metadata is scoped to one system."),
    ("work_items", "artifacts", "1 to many", "A work item can produce multiple artifact versions."),
    ("ARTIFACTS", "ARTIFACT_OBJECTS", "1 to many", "One business artifact can have quarantine, promoted and evidence object versions."),
    ("ARTIFACT_OBJECTS", "ARTIFACT_OBJECTS", "Parent to promoted versions", "The promoted_from_id link preserves physical object lineage."),
    ("ARTIFACT_OBJECTS", "BLOB_STORAGE", "1 to 1", "PostgreSQL stores the governed pointer and integrity metadata; Blob stores immutable bytes only."),
    ("WORK_ITEMS", "EVIDENCE_LINKS", "1 to many", "A work item can cite multiple exact source locations."),
    ("ARTIFACT_OBJECTS", "EVIDENCE_LINKS", "1 to many", "Each citation identifies the exact immutable object version used."),
    ("systems", "executions", "1 to many", "Agent, build, test and release runs remain system-scoped."),
    ("SYSTEM_VERSIONS", "EXECUTIONS", "1 to many", "Every execution uses one exact version as input."),
    ("ARTIFACTS", "EXECUTIONS", "1 to many", "Versioned input and output packages are referenced instead of embedded in execution rows."),
    ("EXECUTIONS", "EXECUTIONS", "Parent to child runs", "parent_execution_id preserves root, lead-agent and subagent nesting."),
    ("systems", "integrations", "1 to many", "Connections are configured per system."),
    ("ARTIFACTS", "INTEGRATIONS", "1 to many", "Optional non-secret configuration documents remain versioned artifacts."),
    ("EXECUTIONS", "TOOL_INVOCATIONS", "1 to many", "Tool Broker calls remain linked to the execution that requested them."),
    ("INTEGRATIONS", "TOOL_INVOCATIONS", "1 to many", "Each tool call uses one approved connection."),
    ("SYSTEM_VERSIONS", "TEST_RUNS", "1 to many", "Automated, security and UAT runs test an exact version."),
    ("TEST_RUNS", "TEST_RESULTS", "1 to many", "A run records expected-versus-actual outcomes for approved scenarios."),
    ("WORK_ITEMS", "TEST_RESULTS", "1 to many", "The scenario_work_item_id points to an approved test scenario."),
    ("SYSTEM_VERSIONS", "RELEASES", "1 to many", "A release authorizes and deploys one exact system version."),
    ("EXECUTIONS", "RELEASES", "1 to many", "Deployment and rollback executions remain linked to the release."),
    ("INTEGRATIONS", "monitoring_observations", "1 to many", "A technical or business monitoring integration produces normalized observations."),
    ("RELEASES", "monitoring_observations", "1 to many", "Every observation is tied to the exact live release measured."),
    ("systems", "recommendations", "1 to many", "Evidence can produce technical or business suggested changes."),
    ("RELEASES", "RECOMMENDATIONS", "1 to many", "Recommendations state which live release was analysed."),
    ("recommendations", "recommendation_evidence", "1 to many", "A recommendation links to every observation supporting it."),
    ("monitoring_observations", "recommendation_evidence", "1 to many", "One observation may support multiple recommendations over time."),
    ("WORKSPACES", "AUDIT_EVENTS", "1 to many", "Workspace-scoped governed activity has append-only audit evidence."),
    ("SYSTEMS", "AUDIT_EVENTS", "1 to many", "System-scoped governed activity has append-only audit evidence."),
    ("USERS", "AUDIT_EVENTS", "1 to many", "Human actions identify the responsible user when applicable."),
    ("EXECUTIONS", "CHECKPOINTS", "1 to many", "The execution thread_id links to its durable graph snapshots."),
    ("CHECKPOINTS", "CHECKPOINT_BLOBS", "1 to many", "PostgreSQL BYTEA channel values are stored separately from external Blob objects."),
    ("CHECKPOINTS", "CHECKPOINT_WRITES", "1 to many", "Pending task writes belong to a checkpoint."),
]

erd_document_entities = [
    ("USERS", "Enterprise user identity", [
        ("id", "UUID", "PK", "Unique internal user identifier"),
        ("tenant_id", "VARCHAR(64)", "", "Approved Microsoft Entra tenant"),
        ("object_id", "VARCHAR(64)", "", "User object identifier from Entra ID"),
        ("email", "CITEXT", "", "Normalized company email address"),
        ("status", "VARCHAR(20)", "", "Active, suspended or disabled state"),
        ("last_login_at", "TIMESTAMPTZ", "", "Most recent successful sign-in time"),
    ]),
    ("WORKSPACES", "Regional tenant boundary", [
        ("id", "UUID", "PK", "Unique workspace identifier"),
        ("workspace_key", "VARCHAR(80)", "", "Stable business key"),
        ("region_code", "VARCHAR(16)", "", "Approved data residency region"),
        ("environment", "VARCHAR(20)", "", "Development, test or production"),
        ("status", "VARCHAR(20)", "", "Active, suspended or archived workspace"),
    ]),
    ("ACCESS_ASSIGNMENTS", "User role at exactly one scope: workspace or system", [
        ("id", "UUID", "PK", "Unique access assignment identifier"),
        ("user_id", "UUID", "FK", "User receiving the role"),
        ("workspace_id", "UUID", "FK", "Workspace scope; set only when system_id is empty"),
        ("system_id", "UUID", "FK", "System scope; set only when workspace_id is empty"),
        ("role_key", "VARCHAR(40)", "", "Workspace admin, business owner, data owner, technical owner, reviewer or operations owner"),
        ("is_primary", "BOOLEAN", "", "Whether this is the primary person for the role"),
        ("status", "VARCHAR(20)", "", "Pending, active or revoked assignment"),
        ("assigned_by_id", "UUID", "FK", "User who made the assignment"),
        ("assigned_at", "TIMESTAMPTZ", "", "Time the assignment became effective"),
    ]),
    ("SYSTEMS", "AIAE project and lifecycle root", [
        ("id", "UUID", "PK", "Unique system identifier"),
        ("workspace_id", "UUID", "FK", "Workspace that owns the system"),
        ("created_by_id", "UUID", "FK", "User who created the system"),
        ("system_key", "VARCHAR(80)", "", "Stable project key"),
        ("market_code", "VARCHAR(16)", "", "Business market or country"),
        ("status", "VARCHAR(20)", "", "Active, paused or archived state"),
        ("current_stage", "VARCHAR(40)", "", "Current governed lifecycle stage"),
        ("lifecycle_template_key", "VARCHAR(60)", "", "Configured lifecycle definition used by this system"),
        ("working_version_id", "UUID", "FK", "System version currently being edited"),
        ("live_version_id", "UUID", "FK", "System version currently released"),
    ]),
    ("SYSTEM_VERSIONS", "Master version record used by work, approvals, executions, tests and releases", [
        ("id", "UUID", "PK", "Unique system version identifier"),
        ("system_id", "UUID", "FK", "System owning this version"),
        ("version_no", "INTEGER", "", "Human-readable version number within the system"),
        ("based_on_id", "UUID", "FK", "Prior version from which this version was created"),
        ("status", "VARCHAR(24)", "", "Draft, review, approved, released or superseded"),
        ("created_by_id", "UUID", "FK", "User or service that created the version"),
        ("created_at", "TIMESTAMPTZ", "", "Time the version was created"),
    ]),
    ("CONVERSATIONS", "Conversation for one lifecycle stage", [
        ("id", "UUID", "PK", "Unique conversation identifier"),
        ("system_id", "UUID", "FK", "System discussed in the conversation"),
        ("system_version_id", "UUID", "FK", "Exact working version receiving the clarification or change"),
        ("created_by_id", "UUID", "FK", "User who opened the conversation"),
        ("stage_key", "VARCHAR(40)", "", "Lifecycle stage receiving the discussion"),
        ("view_key", "VARCHAR(40)", "", "Screen or workflow context"),
        ("status", "VARCHAR(20)", "", "Open, resolved or closed state"),
        ("resolution_summary", "TEXT", "", "Plain-language summary of the agreed outcome"),
        ("resolved_at", "TIMESTAMPTZ", "", "Time the conversation was resolved"),
    ]),
    ("MESSAGES", "Ordered conversation message", [
        ("id", "UUID", "PK", "Unique message identifier"),
        ("conversation_id", "UUID", "FK", "Conversation containing the message"),
        ("sender_id", "UUID", "FK", "Human sender when applicable"),
        ("sender_type", "VARCHAR(20)", "", "User, agent or system sender"),
        ("sequence_no", "INTEGER", "", "Stable message order inside the conversation"),
        ("body", "TEXT", "", "Message content after policy checks"),
        ("message_kind", "VARCHAR(24)", "", "Comment, clarification or decision request"),
        ("created_at", "TIMESTAMPTZ", "", "Time the message was recorded"),
    ]),
    ("WORK_ITEMS", "Versioned lifecycle content", [
        ("id", "UUID", "PK", "Unique work item identifier"),
        ("system_version_id", "UUID", "FK", "Exact system version containing the work item"),
        ("parent_id", "UUID", "FK", "Optional parent work item"),
        ("item_revision", "INTEGER", "", "Revision of this item inside the system version"),
        ("item_type", "VARCHAR(40)", "", "Requirement, design, task or test scenario"),
        ("item_key", "VARCHAR(100)", "", "Stable key inside its item type"),
        ("title", "VARCHAR(240)", "", "Short human-readable name"),
        ("description", "TEXT", "", "Requirement, design, task or scenario content"),
        ("acceptance_criteria", "TEXT", "", "Testable completion or acceptance condition"),
        ("status", "VARCHAR(24)", "", "Draft, review, approved or superseded"),
    ]),
    ("APPROVALS", "One required role decision for an exact version and lifecycle gate", [
        ("id", "UUID", "PK", "Unique role-decision identifier"),
        ("approval_group_id", "UUID", "", "Groups all required role decisions for the same gate"),
        ("system_id", "UUID", "FK", "System receiving the decision and row-level security scope"),
        ("system_version_id", "UUID", "FK", "Exact system version presented for decision"),
        ("gate_key", "VARCHAR(40)", "", "Context, requirements, data, design, plan, code, UAT release, UAT or go-live"),
        ("subject_type", "VARCHAR(40)", "", "Type of reviewed work item or recommendation"),
        ("subject_id", "UUID", "", "Identifier of the reviewed subject"),
        ("required_role_key", "VARCHAR(40)", "", "Role required to decide this row"),
        ("approver_id", "UUID", "FK", "Named human assigned to or completing this decision"),
        ("evidence_artifact_id", "UUID", "FK", "Immutable evidence package presented for review"),
        ("requested_by_id", "UUID", "FK", "User or service requesting review"),
        ("status", "VARCHAR(24)", "", "Pending, approved, changes requested, declined or invalidated"),
        ("comment", "TEXT", "", "Reason or requested change"),
        ("requested_at", "TIMESTAMPTZ", "", "Time the exact version was submitted"),
        ("decided_at", "TIMESTAMPTZ", "", "Time the human decision was recorded"),
    ]),
    ("SOURCE_CATEGORIES", "Controlled source type and extraction policy", [
        ("id", "UUID", "PK", "Unique source category identifier"),
        ("category_key", "VARCHAR(50)", "", "Stable machine-readable category code"),
        ("label", "VARCHAR(80)", "", "Clear category name shown to the user"),
        ("description", "TEXT", "", "What belongs in this category"),
        ("allowed_extensions", "TEXT[]", "", "Permitted file extensions for this source type"),
        ("extraction_strategy", "VARCHAR(40)", "", "Document, table, transcript or presentation extraction"),
        ("requires_human_review", "BOOLEAN", "", "Whether extracted context must be approved"),
        ("active", "BOOLEAN", "", "Whether new sources may use this category"),
        ("created_at", "TIMESTAMPTZ", "", "Category creation time"),
    ]),
    ("ARTIFACTS", "Metadata for files and evidence", [
        ("id", "UUID", "PK", "Unique artifact identifier"),
        ("system_id", "UUID", "FK", "System that owns the artifact"),
        ("introduced_in_version_id", "UUID", "FK", "System version that first used or produced the artifact"),
        ("work_item_id", "UUID", "FK", "Work item that produced the artifact"),
        ("origin_message_id", "UUID", "FK", "Message that originally supplied this attachment"),
        ("source_category_id", "UUID", "FK", "Controlled source category and extraction policy"),
        ("created_by_id", "UUID", "FK", "User or service creating the artifact metadata"),
        ("kind", "VARCHAR(40)", "", "Source, design, test or release evidence"),
        ("ingestion_method", "VARCHAR(24)", "", "Upload, chat attachment or conversational description"),
        ("original_filename", "TEXT", "", "Original name when a file was supplied"),
        ("media_type", "VARCHAR(120)", "", "Validated media type, not only the declared type"),
        ("file_extension", "VARCHAR(12)", "", "Normalized extension from the accepted allow-list"),
        ("scan_status", "VARCHAR(24)", "", "Pending, passed, rejected or not applicable"),
        ("extraction_status", "VARCHAR(24)", "", "Pending, running, completed, needs review or failed"),
        ("artifact_revision", "INTEGER", "", "Revision of the logical artifact"),
        ("classification", "VARCHAR(24)", "", "Information sensitivity class"),
        ("uploaded_at", "TIMESTAMPTZ", "", "Time the source was received"),
    ]),
    ("ARTIFACT_OBJECTS", "Versioned reference to each physical object stored outside PostgreSQL", [
        ("id", "UUID", "PK", "Unique physical object reference"),
        ("artifact_id", "UUID", "FK", "Business artifact represented by this object version"),
        ("container_name", "VARCHAR(63)", "", "Approved external storage container"),
        ("object_key", "TEXT", "", "Unique object path inside the container"),
        ("blob_version_id", "VARCHAR(128)", "", "Immutable provider version identifier"),
        ("checksum_sha256", "CHAR(64)", "", "Integrity hash of the exact stored bytes"),
        ("content_type", "VARCHAR(120)", "", "Validated content type of this object version"),
        ("size_bytes", "BIGINT", "", "Exact byte count of this object version"),
        ("storage_status", "VARCHAR(24)", "", "Quarantined, approved, evidence or deleted"),
        ("promoted_from_id", "UUID", "FK", "Prior object reference when a version is promoted"),
        ("retention_until", "TIMESTAMPTZ", "", "Earliest permitted deletion time"),
        ("created_at", "TIMESTAMPTZ", "", "Time the object reference was recorded"),
    ]),
    ("EVIDENCE_LINKS", "Source-level lineage from governed work to one exact artifact object and location", [
        ("id", "UUID", "PK", "Unique evidence link identifier"),
        ("system_id", "UUID", "FK", "System scope used for authorization"),
        ("work_item_id", "UUID", "FK", "Requirement, design, task or scenario supported by the evidence"),
        ("artifact_id", "UUID", "FK", "Logical source or evidence artifact"),
        ("artifact_object_id", "UUID", "FK", "Exact immutable object version used"),
        ("locator_type", "VARCHAR(24)", "", "Page, sheet, cell, slide, timestamp or message"),
        ("locator_value", "TEXT", "", "Typed location value such as page 12, Sheet1!B4 or 00:04:12"),
        ("evidence_role", "VARCHAR(24)", "", "Source, supporting, decision or result evidence"),
        ("excerpt_hash", "CHAR(64)", "", "Integrity hash of the cited extracted text or value"),
        ("created_at", "TIMESTAMPTZ", "", "Time the evidence link was recorded"),
    ]),
    ("EXECUTIONS", "Root run, lead-agent step or subagent step in one execution hierarchy", [
        ("id", "UUID", "PK", "Unique execution or step identifier"),
        ("parent_execution_id", "UUID", "FK", "Parent run or lead-agent step; empty for the root run"),
        ("system_id", "UUID", "FK", "System receiving the execution and row-level security scope"),
        ("system_version_id", "UUID", "FK", "Exact system version used as input"),
        ("run_type", "VARCHAR(40)", "", "Agent, extraction, build, test or deploy"),
        ("agent_key", "VARCHAR(80)", "", "Configured lead agent or subagent identity when applicable"),
        ("step_key", "VARCHAR(100)", "", "Stable workflow step name when this row is a step"),
        ("status", "VARCHAR(24)", "", "Queued, running, completed, failed or blocked"),
        ("input_artifact_id", "UUID", "FK", "Versioned bounded input package when one is retained"),
        ("output_artifact_id", "UUID", "FK", "Versioned result package when one is retained"),
        ("result_summary", "TEXT", "", "Short searchable result or failure summary"),
        ("input_hash", "CHAR(64)", "", "Hash of bounded input when no artifact is retained"),
        ("output_hash", "CHAR(64)", "", "Hash of bounded output when no artifact is retained"),
        ("thread_id", "VARCHAR(128)", "", "Non-guessable checkpoint thread"),
        ("checkpoint_id", "VARCHAR(128)", "", "Last durable checkpoint"),
        ("correlation_id", "UUID", "", "End-to-end trace identifier"),
        ("started_at", "TIMESTAMPTZ", "", "Execution or step start time"),
        ("completed_at", "TIMESTAMPTZ", "", "Execution or step completion time"),
    ]),
    ("INTEGRATIONS", "Approved external connection", [
        ("id", "UUID", "PK", "Unique integration identifier"),
        ("system_id", "UUID", "FK", "System allowed to use the connection"),
        ("integration_type", "VARCHAR(40)", "", "Repository, API, model, technical monitoring or business monitoring"),
        ("provider_key", "VARCHAR(60)", "", "Approved provider or adapter identifier"),
        ("endpoint_ref", "TEXT", "", "Approved repository, API or service endpoint"),
        ("scope_text", "TEXT", "", "Human-readable least-privilege scope"),
        ("config_artifact_id", "UUID", "FK", "Versioned non-secret configuration document when required"),
        ("secret_ref", "TEXT", "", "Reference to regional secret manager"),
        ("monitor_type", "VARCHAR(20)", "", "Technical or business; empty for non-monitoring integrations"),
        ("source_kind", "VARCHAR(30)", "", "Logs, metrics, traces or business outcome database"),
        ("source_name", "VARCHAR(120)", "", "Approved monitoring source name"),
        ("read_only", "BOOLEAN", "", "Must be true for monitoring integrations"),
        ("freshness_limit_minutes", "INTEGER", "", "Maximum evidence age accepted for analysis"),
        ("last_checked_at", "TIMESTAMPTZ", "", "Most recent connection validation time"),
        ("check_status", "VARCHAR(24)", "", "Ready, failed, stale or incomplete"),
        ("status", "VARCHAR(20)", "", "Pending, active, blocked or revoked"),
    ]),
    ("TOOL_INVOCATIONS", "Auditable Tool Broker request and sanitized result", [
        ("id", "UUID", "PK", "Unique tool invocation identifier"),
        ("execution_id", "UUID", "FK", "Execution that requested the operation"),
        ("integration_id", "UUID", "FK", "Approved connection used for the operation"),
        ("tool_key", "VARCHAR(80)", "", "Allow-listed tool identifier"),
        ("operation", "VARCHAR(100)", "", "Bounded operation requested"),
        ("request_hash", "CHAR(64)", "", "Hash of redacted validated parameters"),
        ("response_hash", "CHAR(64)", "", "Hash of the sanitized result"),
        ("status", "VARCHAR(24)", "", "Allowed, blocked, succeeded or failed"),
        ("started_at", "TIMESTAMPTZ", "", "Invocation start time"),
        ("completed_at", "TIMESTAMPTZ", "", "Invocation completion time"),
    ]),
    ("TEST_RUNS", "One automated, security or UAT execution against an exact system version", [
        ("id", "UUID", "PK", "Unique test run identifier"),
        ("system_version_id", "UUID", "FK", "Exact system version tested"),
        ("execution_id", "UUID", "FK", "Workflow execution running the tests"),
        ("run_kind", "VARCHAR(24)", "", "Functional, integration, security, regression or UAT"),
        ("environment_key", "VARCHAR(40)", "", "Approved isolated environment"),
        ("dataset_artifact_id", "UUID", "FK", "Synthetic dataset definition or evidence"),
        ("evidence_artifact_id", "UUID", "FK", "Immutable test evidence package"),
        ("status", "VARCHAR(24)", "", "Queued, running, passed, failed or accepted"),
        ("started_at", "TIMESTAMPTZ", "", "Test start time"),
        ("completed_at", "TIMESTAMPTZ", "", "Test completion time"),
    ]),
    ("TEST_RESULTS", "Expected-versus-actual result for one approved test scenario", [
        ("id", "UUID", "PK", "Unique test result identifier"),
        ("test_run_id", "UUID", "FK", "Test run containing the result"),
        ("scenario_work_item_id", "UUID", "FK", "Approved test scenario from WORK_ITEMS"),
        ("status", "VARCHAR(24)", "", "Passed, failed, blocked or not run"),
        ("expected_summary", "TEXT", "", "Approved expected result"),
        ("actual_summary", "TEXT", "", "Observed bounded result"),
        ("evidence_artifact_id", "UUID", "FK", "Screenshot, log or report evidence when needed"),
        ("executed_at", "TIMESTAMPTZ", "", "Time the scenario completed"),
    ]),
    ("RELEASES", "Controlled deployment, rollback and operations handover record", [
        ("id", "UUID", "PK", "Unique release identifier"),
        ("system_id", "UUID", "FK", "System receiving the release and row-level security scope"),
        ("system_version_id", "UUID", "FK", "Exact system version authorized for release"),
        ("deployment_execution_id", "UUID", "FK", "Execution that performed deployment or rollback"),
        ("package_ref", "TEXT", "", "External repository or registry reference for the deployable package"),
        ("package_digest", "VARCHAR(160)", "", "Immutable digest proving the exact package"),
        ("status", "VARCHAR(24)", "", "Authorized, deploying, live, rolled back or failed"),
        ("health_status", "VARCHAR(24)", "", "Post-deployment health result"),
        ("runbook_artifact_id", "UUID", "FK", "Approved operations runbook"),
        ("operations_owner_id", "UUID", "FK", "Named owner accepting handover"),
        ("released_at", "TIMESTAMPTZ", "", "Time the version became live"),
    ]),
    ("MONITORING_OBSERVATIONS", "Normalized technical measurement or business outcome", [
        ("id", "UUID", "PK", "Unique observation identifier"),
        ("system_id", "UUID", "FK", "System producing the evidence and row-level security scope"),
        ("integration_id", "UUID", "FK", "Monitoring integration that read the source"),
        ("release_id", "UUID", "FK", "Exact live release associated with the evidence"),
        ("observation_type", "VARCHAR(40)", "", "Trace, log, metric, health, journey, handoff, conversion or drop-off"),
        ("metric_key", "VARCHAR(120)", "", "Stable technical or business measurement name"),
        ("numeric_value", "NUMERIC", "", "Measured numeric value when applicable"),
        ("text_value", "TEXT", "", "Bounded status or category when applicable"),
        ("source_record_ref", "TEXT", "", "Reference to source trace, log or business record without unrestricted copying"),
        ("window_start", "TIMESTAMPTZ", "", "Start of the measured period"),
        ("window_end", "TIMESTAMPTZ", "", "End of the measured period"),
        ("observed_at", "TIMESTAMPTZ", "", "Time reported by the source"),
        ("freshness_status", "VARCHAR(20)", "", "Fresh, stale, incomplete or unavailable"),
        ("evidence_hash", "CHAR(64)", "", "Integrity hash for the normalized evidence record"),
    ]),
    ("RECOMMENDATIONS", "Evidence-backed technical or business suggested change", [
        ("id", "UUID", "PK", "Unique recommendation identifier"),
        ("system_id", "UUID", "FK", "System that may receive the proposed change"),
        ("release_id", "UUID", "FK", "Exact live release analysed"),
        ("recommendation_type", "VARCHAR(20)", "", "Technical or business change"),
        ("title", "VARCHAR(180)", "", "Short explanation of the measured issue"),
        ("proposed_change", "TEXT", "", "Bounded change proposed for human review"),
        ("expected_result", "TEXT", "", "Measurable result expected after release"),
        ("status", "VARCHAR(24)", "", "Draft, pending review, approved, changes requested, declined or implemented"),
        ("created_at", "TIMESTAMPTZ", "", "Time the recommendation was created"),
    ]),
    ("RECOMMENDATION_EVIDENCE", "Recommendation-to-observation link", [
        ("recommendation_id", "UUID", "PK FK", "Recommendation supported by the evidence"),
        ("observation_id", "UUID", "PK FK", "Technical or business observation used in analysis"),
        ("evidence_role", "VARCHAR(24)", "", "Primary, supporting or comparison evidence"),
        ("linked_at", "TIMESTAMPTZ", "", "Time the evidence was attached"),
    ]),
    ("AUDIT_EVENTS", "Append-only governed activity history", [
        ("id", "UUID", "PK", "Unique audit event identifier"),
        ("workspace_id", "UUID", "FK", "Workspace where the event occurred"),
        ("system_id", "UUID", "FK", "Related system when applicable"),
        ("user_id", "UUID", "FK", "Responsible human when applicable"),
        ("event_type", "VARCHAR(60)", "", "Machine-readable event category"),
        ("subject_type", "VARCHAR(40)", "", "Type of governed subject"),
        ("subject_id", "UUID", "", "Identifier of governed subject"),
        ("correlation_id", "UUID", "", "Trace shared across related actions"),
        ("occurred_at", "TIMESTAMPTZ", "", "Server-recorded event time"),
    ]),
    ("CHECKPOINT_MIGRATIONS", "LangGraph schema version history", [
        ("v", "INTEGER", "PK", "Applied checkpoint schema version"),
    ]),
    ("CHECKPOINTS", "Durable graph state snapshot", [
        ("thread_id", "TEXT", "PK", "Execution thread owning the state"),
        ("checkpoint_ns", "TEXT", "PK", "Checkpoint namespace"),
        ("checkpoint_id", "TEXT", "PK", "Unique state snapshot identifier"),
        ("parent_checkpoint_id", "TEXT", "FK", "Previous snapshot in the thread"),
        ("type", "TEXT", "", "Serialization type"),
        ("checkpoint", "JSONB", "", "Serialized graph state"),
        ("metadata", "JSONB", "", "Runtime metadata and step information"),
    ]),
    ("CHECKPOINT_BLOBS", "Serialized runtime values stored as PostgreSQL BYTEA; not external file storage", [
        ("thread_id", "TEXT", "PK FK", "Owning execution thread"),
        ("checkpoint_ns", "TEXT", "PK FK", "Checkpoint namespace"),
        ("channel", "TEXT", "PK", "Graph channel name"),
        ("version", "TEXT", "PK", "Channel value version"),
        ("type", "TEXT", "", "Serialization type"),
        ("blob", "BYTEA", "", "Serialized channel value"),
    ]),
    ("CHECKPOINT_WRITES", "Pending graph task writes", [
        ("thread_id", "TEXT", "PK FK", "Owning execution thread"),
        ("checkpoint_ns", "TEXT", "PK FK", "Checkpoint namespace"),
        ("checkpoint_id", "TEXT", "PK FK", "Checkpoint receiving the write"),
        ("task_id", "TEXT", "PK", "Graph task identifier"),
        ("idx", "INTEGER", "PK", "Write order within the task"),
        ("channel", "TEXT", "", "Target graph channel"),
        ("type", "TEXT", "", "Serialization type"),
        ("blob", "BYTEA", "", "Serialized pending value"),
        ("task_path", "TEXT", "", "Graph path that created the write"),
    ]),
    ("BLOB_STORAGE", "External object storage for immutable source and evidence bytes; not a PostgreSQL table and does not duplicate governed metadata", [
        ("container_name", "VARCHAR(63)", "PK", "Quarantine, system content or delivery evidence container"),
        ("object_key", "TEXT", "PK", "Unique provider path to the stored bytes"),
        ("blob_version_id", "VARCHAR(128)", "PK", "Immutable provider version identifier"),
        ("provider_etag", "VARCHAR(128)", "", "Provider-side object version token"),
        ("immutable_bytes", "BINARY", "", "Source or evidence bytes; never stored in PostgreSQL"),
        ("stored_at", "TIMESTAMPTZ", "", "Provider-recorded storage time"),
    ]),
]

processing_architecture = [
    ("Access and authenticate", "Company identity and sign-in request", "Verify the approved company identity and create a secure session", "Verified user session", ["user_id", "session_id", "identity_provider"]),
    ("Authorize request", "Session, workspace, system and requested action", "Check membership, role, region, stage and row-level scope", "Scoped request or recorded denial", ["workspace_id", "system_id", "policy_id", "correlation_id"]),
    ("Create workspace and system", "Project name, region, owners and starting details", "Create the governed project record and first working version", "System ID and project baseline", ["system_id", "system_key", "working_version", "owner_id"]),
    ("Connect repository and integrations", "Approved Git and service references", "Validate provider, repository, branch, permissions and scoped connection settings", "Usable least-privilege connections", ["integration_id", "repository_url", "default_branch", "secret_ref"]),
    ("Classify incoming sources", "BRD, spreadsheet, transcript, presentation, schema or typed context", "Choose the controlled source category, accepted format and intake route", "Pending source record and processing policy", ["artifact_id", "source_category_id", "ingestion_method"]),
    ("Scan, extract and register", "Quarantined source or saved conversational input", "Verify type, size and checksum; scan files; extract content and preserve citations", "Versioned source with lineage", ["scan_status", "extraction_status", "blob_version_id", "checksum_sha256"]),
    ("Clarify and create context", "Validated sources, citations, conflicts and gaps", "Ask focused questions in conversation and assemble facts, rules, definitions, constraints and assumptions", "Context Package ready for review", ["conversation_id", "context_version", "citation_id"]),
    ("Context approval", "Context Package, source register and unresolved items", "Data Owner approves the exact version or requests changes through a recorded conversation and new version", "Approved context baseline or revision route", ["approval_id", "version_no", "decision", "comment"]),
    ("Define requirements and acceptance", "Approved context and business objectives", "Create traceable requirements and an acceptance check for each agreed outcome", "Requirements baseline and acceptance criteria", ["work_item_id", "requirement_id", "acceptance_criteria"]),
    ("Requirements approval", "Requirements, acceptance checks, assumptions and source links", "Business Owner approves the exact baseline or requests changes through conversation", "Approved requirements or a new revision", ["approval_id", "subject_id", "version_no", "decision"]),
    ("Design data and mappings", "Requirements, source structures, consent rules and destination needs", "Define source-to-target mappings, validation, transformation, lineage, DFD and entity model", "Governed data design", ["mapping_id", "source_field", "target_field", "validation_rule"]),
    ("Data design approval", "Sources, mappings, protection rules, conflicts, DFD and entity model", "Business Owner and Data Owner sign off the same version or request changes", "Approved data design or a new revision", ["approval_id", "mapping_version", "decision", "comment"]),
    ("Design architecture and experience", "Requirements, data design, standards and user journeys", "Align components, integrations, security boundaries, schema and clickable experience", "Reviewed solution design", ["design_id", "interface_id", "control_id", "prototype_version"]),
    ("Solution design approval", "Architecture, interfaces, security, experience and requirement coverage", "Design Reviewers approve the exact package or request a revised design", "Approved solution design or a new revision", ["approval_id", "design_id", "version_no", "decision"]),
    ("Create delivery plan and test scenarios", "Approved design, dependencies and acceptance criteria", "Order the work and define functional, negative, integration, security and acceptance scenarios", "Traceable implementation and test plan", ["task_id", "dependency_id", "scenario_id", "expected_result"]),
    ("Delivery plan approval", "Tasks, dependencies, affected components, delivery order and test coverage", "Design Reviewers approve the Build plan and Test scenarios or request changes", "Approved delivery plan or a new revision", ["approval_id", "plan_version", "decision", "comment"]),
    ("Run governed agent work", "Approved baseline, task scope and allowed tools", "Orchestrate bounded agents, use only brokered tools and checkpoint durable execution state", "Versioned results and execution evidence", ["execution_id", "thread_id", "checkpoint_id", "tool_id"]),
    ("Build, review and package", "Approved plan and protected repository scope", "Implement in a feature branch, complete independent reviews and create an immutable package", "Reviewed commit and signed package", ["commit_sha", "pull_request_id", "image_digest", "build_id"]),
    ("Code approval", "Reviewed commit, package and engineering evidence", "Pull Request Reviewer approves the exact changes or requests a new code version", "Approved build candidate or revision route", ["approval_id", "commit_sha", "decision", "review_finding_id"]),
    ("Test in sandbox", "Approved package, schema and test scenarios", "Provision isolation, load synthetic data and run functional, integration and security tests", "Repeatable test evidence and defect status", ["sandbox_id", "dataset_id", "test_run_id", "evidence_link"]),
    ("UAT release approval", "Mandatory test results, open defects, package identity and UAT readiness", "Business Owner and Technical UAT Approver authorize the exact test release or request fixes", "UAT-ready release or revision route", ["approval_id", "test_run_id", "image_digest", "decision"]),
    ("Run business UAT", "Tested candidate and approved business scenarios", "Compare expected and actual results and record acceptance issues without production customer data", "Accepted candidate or recorded UAT issues", ["uat_run_id", "scenario_id", "uat_status", "issue_id"]),
    ("UAT acceptance", "Expected and actual results, resolved issues and regression evidence", "Technical and Business UAT Approvers sign off the same candidate or request corrections", "Accepted release candidate or revision route", ["approval_id", "uat_run_id", "uat_status", "decision"]),
    ("Prepare release and rollback", "Accepted candidate, deployment settings and operations needs", "Bind the package, approvals, release window, runbook, monitoring and tested rollback plan", "Release candidate ready for decision", ["release_id", "image_digest", "runbook_id", "rollback_plan_id"]),
    ("Go-live approval", "UAT sign-off, release package, rollback, monitoring, runbook and support readiness", "Deployment Owner authorizes handover and go-live or requests changes", "Release authorization or revision route", ["approval_id", "release_id", "decision", "release_window"]),
    ("Deploy, verify and hand over", "Authorized package, configuration, runbook and rollback plan", "Deploy the exact package, run health checks, retain rollback evidence and transfer ownership", "Verified live version and accepted operations ownership", ["deployment_id", "live_version", "health_status", "operations_owner"]),
    ("Monitor technical health", "Live version and read-only log, metric and trace integrations", "Validate freshness and record scoped technical observations", "Technical evidence for the exact version and time window", ["integration_id", "observation_id", "freshness_status"]),
    ("Measure business outcomes", "Approved read-only business outcome fields", "Record journey, handoff, conversion and drop-off observations without copying unrestricted data", "Business evidence for the same version and time window", ["source_record_ref", "observation_type", "evidence_hash"]),
    ("Correlate evidence and recommend change", "Comparable technical and business evidence for one live version and time window", "Explain the combined impact and create one bounded, versioned recommendation", "Recommendation with linked evidence and expected result", ["recommendation_id", "live_version", "observation_id", "expected_result"]),
    ("Improvement approval", "Recommendation, evidence, expected result, risk and delivery scope", "Business and Technical Owners decide. Nothing changes automatically; approval creates governed work and request changes opens conversation", "Approved work returns to Build, review and package or a new recommendation version is created", ["approval_id", "recommendation_id", "decision", "work_item_id"]),
]

processing_controls = [
    ("Authorization", "Every protected action", "Check identity, role, region, system and lifecycle stage before execution"),
    ("Orchestration", "Lifecycle and dependencies", "Run only valid next steps and preserve stage state"),
    ("Tool Broker", "External tools and services", "Allow-list operations, use scoped secret references and sanitize results"),
    ("Checkpoint and resume", "Agent execution", "Persist durable state so retries and recovery preserve history"),
    ("Versioning and audit", "Inputs, outputs and decisions", "Link each result to its exact version, evidence, owner and recorded event"),
]

stores = [
    ("AIAE Database (PostgreSQL)", "Projects, conversations, versions, approvals, monitoring results and governed file metadata", "Keeps official records. The file pointer, checksum, type, size, status and retention live once in PostgreSQL", "Private, encrypted, access-controlled and recoverable"),
    ("File Storage (Blob)", "Immutable file bytes only for uploads, approved documents and test or release evidence; grouped as ingress-quarantine, system-content and delivery-evidence", "Keeps large file content outside PostgreSQL without duplicating metadata", "Private, scanned, versioned and retained by policy"),
    ("Agent State Database", "Agent progress and checkpoints in a separate schema on the same PostgreSQL service", "Allows interrupted agent work to continue safely", "Only the agent runtime can access it"),
    ("Code Repository and Package Registry", "Source code, reviews and deployable packages", "Provides the approved build and release source", "Protected branches, limited access and signed packages"),
    ("Secret Manager", "Repository, API and database credentials", "Keeps secrets out of AIAE records and logs", "Managed access, rotation and revocation"),
    ("Connected Business Systems", "Live customer and business records", "Remain outside AIAE and provide approved monitoring data", "AIAE uses approved read-only fields only"),
]

source_categories = [
    ("Business requirements", "Business brief, BRD, scope or objective", "PDF, DOC, DOCX, TXT, MD", "Document text and heading extraction", "Goals, scope, requirements, rules and success measures"),
    ("Meeting records", "Meeting notes, transcript or chat export", "DOC, DOCX, TXT, MD, VTT", "Speaker, timestamp and decision extraction", "Decisions, actions, questions and conflicts"),
    ("Journey and workflow", "Customer journey, scenario or process flow", "PDF, DOCX, PPT, PPTX", "Step, actor and decision extraction", "Current journey, future flow and handoffs"),
    ("Data definition", "Field list, data dictionary, schema or sample structure", "XLS, XLSX, CSV, TXT", "Table, column, type and sample extraction", "Fields, types, keys, validation and mappings"),
    ("Consent and contact", "Consent policy, contact rules or communication limits", "PDF, DOC, DOCX, TXT", "Policy clause and rule extraction", "Consent, channel, frequency, quiet-hour and opt-out rules"),
    ("Integration specification", "API, CRM, event or interface specification", "PDF, DOCX, XLSX, CSV, TXT", "Endpoint, event and field extraction", "Interface contracts, identifiers and mapping rules"),
    ("Test scenarios", "Test case, expected result or acceptance criteria", "XLS, XLSX, CSV, DOCX, TXT", "Scenario and expected-result extraction", "Functional, negative, security and acceptance coverage"),
    ("Message and brand", "Message template, content library or tone guide", "DOC, DOCX, PPT, PPTX, TXT, MD", "Template, variable and content extraction", "Approved wording, variables, language and brand constraints"),
    ("Advisor routing", "Routing, assignment, handoff or escalation rules", "PDF, DOCX, XLSX, CSV", "Rule and decision-table extraction", "Ownership, routing conditions, SLA and handoff evidence"),
    ("Performance reference", "KPI, baseline, dashboard export or past result", "XLS, XLSX, CSV, PDF", "Metric, period and table extraction", "Baseline, targets, measurement definitions and evidence"),
    ("Product rules", "Product, eligibility, segment or exclusion rules", "PDF, DOCX, XLSX, CSV", "Rule and decision-table extraction", "Product constraints, eligibility and segmentation logic"),
    ("Architecture standards", "DFD, security standard or technical constraint", "PDF, DOCX, PPT, PPTX, TXT, MD", "Technical control and dependency extraction", "Architecture boundaries, controls, dependencies and standards"),
]

outputs = [
    ("Approved project documents", "Context, requirements, mappings, architecture, design and plan", "AIAE Database + File Storage", "Project owners and delivery teams"),
    ("Build package", "Reviewed code and signed application package", "Code Repository and Package Registry", "Engineering and deployment teams"),
    ("Test, release and handover evidence", "Test results, approvals, deployment result, rollback record and runbook", "AIAE Database + File Storage", "Reviewers, operations and support"),
    ("Monitoring results", "Technical health and business outcome records", "AIAE Database", "Engineering, operations and business owners"),
    ("Improvement request", "Evidence, proposed change, human decision and resulting work item", "AIAE Database + linked evidence", "Business and engineering owners"),
]

def build_document():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)
    add_header_footer(section)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9)
    normal.font.color.rgb = RGBColor.from_string(NAVY)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.08
    styles["Title"].font.name = "Arial"
    styles["Title"].font.size = Pt(30)
    styles["Title"].font.bold = True
    styles["Title"].font.color.rgb = RGBColor.from_string(NAVY)
    styles["Heading 1"].font.name = "Arial"
    styles["Heading 1"].font.size = Pt(20)
    styles["Heading 1"].font.bold = True
    styles["Heading 1"].font.color.rgb = RGBColor.from_string(NAVY)
    styles["Heading 1"].paragraph_format.space_before = Pt(6)
    styles["Heading 1"].paragraph_format.space_after = Pt(8)
    styles["Heading 2"].font.name = "Arial"
    styles["Heading 2"].font.size = Pt(13)
    styles["Heading 2"].font.bold = True
    styles["Heading 2"].font.color.rgb = RGBColor.from_string(BLUE)
    styles["Heading 2"].paragraph_format.space_before = Pt(10)
    styles["Heading 2"].paragraph_format.space_after = Pt(5)
    styles["Subtitle"].font.name = "Arial"
    styles["Subtitle"].font.size = Pt(10)
    styles["Subtitle"].font.color.rgb = RGBColor.from_string(TEXT_GREY)

    # Cover
    doc.add_paragraph().paragraph_format.space_after = Pt(70)
    if LOGO.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.add_run().add_picture(str(LOGO), width=Inches(2.0))
    add_label(doc, "AIAE Platform", GREEN)
    title = doc.add_paragraph("AIAE Technical\nData Architecture")
    title.style = doc.styles["Title"]
    subtitle = doc.add_paragraph("Data Flow Diagram, Entity Relationship Diagram, Processing Flow, Storage and Output Documentation")
    subtitle.style = doc.styles["Subtitle"]
    subtitle.runs[0].font.size = Pt(14)
    doc.add_paragraph().paragraph_format.space_after = Pt(55)
    add_callout(
        doc,
        "Technical Architecture Reference",
        "Platform baseline v1 | One focused document for implementation and technical review",
        LIGHT_GREEN,
        GREEN,
    )
    p = doc.add_paragraph("Prepared for architecture, engineering, data, security and operations reviewers")
    p.paragraph_format.space_before = Pt(18)
    p.runs[0].font.color.rgb = RGBColor.from_string(TEXT_GREY)

    add_embedded_visual_views(doc)

    add_section_title(doc, "1", "Data Flow Diagram", "One complete view from user and connected services through AIAE controls, regional persistence, delivery and monitoring.")
    add_small_heading(doc, "DFD entities, processes and data stores")
    add_table(doc, ["DFD type", "ID", "Component", "Responsibility", "Key data", "Primary control"], level_1_nodes, [0.7, 0.45, 1.45, 1.8, 1.75, 1.65], 6.7)
    add_small_heading(doc, "End-to-end flow register")
    single_data_flows = [
        ("F01", "Company sign-in", "E1 User → 1.0 Access", "Company email and sign-in action", "Secure browser session and anti-forgery checks", "Sign-in request accepted or retried"),
        ("F02", "Request identity verification", "1.0 Access → E2 Entra ID", "OIDC authorization request and challenge", "Approved tenant, PKCE and conditional access", "Identity request accepted or denied"),
        ("F03", "Return identity claims", "E2 Entra ID → 1.0 Access", "Signed tenant, user, email and role claims", "Issuer, audience, signature and expiry validation", "Verified company identity"),
        ("F04", "Resolve access context", "1.0 Access → 2.0 Authorize", "Session, workspace, system and requested action", "Role, region, stage and RLS policy", "Authorized command with correlation ID"),
        ("F05", "Create system and project", "2.0 Authorize → 3.0 System setup", "Authorized system name, project details, owners and source references", "Requester role, required fields and unique project key", "Validated project setup request"),
        ("F06", "Register system configuration", "3.0 System setup → D1 Product schema", "System record, project settings, owners and working version", "Atomic write, workspace scope and audit event", "System ID and governed project baseline"),
        ("F07", "Begin repository connection", "3.0 System setup → 4.0 Repository connection", "System ID, provider, URL, target branch and connection intent", "System ownership and approved repository provider", "Bounded repository validation request"),
        ("F08", "Connect repository", "4.0 Repository connection → D4 Git", "Repository URL, scoped credential reference and validation operation", "No secret value stored; least-privilege metadata check", "Repository access request"),
        ("F09", "Validate repository access", "D4 Git → 4.0 Repository connection", "Repository identity, accessible scope, default branch and permissions", "Expected provider, repository and branch policy match", "Validated connection or actionable access error"),
        ("F10", "Register repository connection", "4.0 Repository connection → D1 Product schema", "Integration ID, repository metadata, branch strategy and status", "Credential reference only, system scope and audit event", "Governed repository connection record"),
        ("F11", "Open governed conversation", "4.0 Repository connection → 5.0 Conversation", "System, repository context, stage, user and initial message", "Workspace/system scope and message policy", "Conversation and first recorded message"),
        ("F12", "Submit source context", "5.0 Conversation → 6.0 Source intake", "Category, file or typed description and attachment reference", "Allowed category and intake method", "Pending source intake record"),
        ("F13", "Quarantine uploaded bytes", "6.0 Source intake → D2 Blob", "File bytes, object key, declared type and checksum", "Short-lived write grant and private ingress container", "Versioned quarantine object"),
        ("F14", "Read validated source", "D2 Blob → 6.0 Source intake", "Exact object version and stored checksum", "Actual type, size, malware and classification checks", "Accepted source or replacement request"),
        ("F15", "Clarification question", "6.0 Source intake → 5.0 Conversation", "Conflict, gap, citation and focused question", "Question linked to system, stage and artifact version", "Open clarification request"),
        ("F16", "Clarification response", "5.0 Conversation → 6.0 Source intake", "Response, replacement attachment or confirmed fact", "Authorized sender and source lineage", "Resolved fact or another bounded question"),
        ("F17", "Recorded outcome", "5.0 Conversation → D1 Product schema", "Messages, attachment links, status and structured outcome", "Validated transaction and append-only audit event", "Recorded outcome and reusable conversation evidence"),
        ("F18", "Register approved source", "6.0 Source intake → D1 Product schema", "Category, metadata, Blob version, extraction status and citations", "Version, checksum and classification match", "Approved source record and lineage"),
        ("F19", "Start governed work", "6.0 Source intake → 7.0 Workflow", "Approved context, goals, rules, mappings and open issues", "Context approval and lifecycle stage check", "Bounded workflow request"),
        ("F20", "Create agent execution", "7.0 Workflow → 8.0 Agent runtime", "Run type, exact system version, context and tool policy", "Execution ID, private thread ID and allowed tools", "Running durable execution"),
        ("F21", "Load approved state", "D1 Product schema → 8.0 Agent runtime", "Approved work, source metadata, configuration and decisions", "System/version scope and sensitive-field filtering", "Bounded agent input"),
        ("F22", "Request enterprise operation", "8.0 Agent runtime → E3 Enterprise", "Allow-listed operation and minimum parameters", "Tool Broker and scoped secret reference", "Approved request or blocked call"),
        ("F23", "Return enterprise result", "E3 Enterprise → 8.0 Agent runtime", "Business or technical result and service status", "Schema validation, output sanitization and redaction", "Usable result or controlled error"),
        ("F24", "Checkpoint progress", "8.0 Agent runtime → D3 Checkpoint schema", "Graph state, channel values and pending writes", "Private runtime role and non-guessable thread", "Durable resume or fork point"),
        ("F25", "Store versioned result", "8.0 Agent runtime → D1 Product schema", "Draft requirement, design, mapping, task, test or result", "Schema, parent/version lineage and audit validation", "Governed draft with evidence link"),
        ("F26", "Request human review", "7.0 Workflow → 9.0 Approval", "Exact subject version, evidence, issues and required role", "Assigned reviewer and immutable decision boundary", "Pending human gate"),
        ("F27", "Present review package", "9.0 Approval → E1 Reviewer", "Subject version, evidence, issues and allowed decisions", "Reviewer assignment and read-only evidence access", "Review package shown to named person"),
        ("F28", "Submit human decision", "E1 Reviewer → 9.0 Approval", "Approve or Request changes plus comment", "Current identity, assigned role and exact version", "Validated human decision"),
        ("F29", "Record decision", "9.0 Approval → D1 Product schema", "Decision, reviewer, time, comment and evidence", "Atomic write and append-only audit event", "Immutable approval history"),
        ("F30", "Return requested changes", "9.0 Approval → 5.0 Conversation", "Change comment, affected version and evidence reference", "Original approved version remains unchanged", "Recorded discussion and new revision path"),
        ("F31", "Begin approved delivery", "9.0 Approval → 10.0 Build", "Approved design, task plan, repository scope and criteria", "Required approvals present for same version", "Authorized build work"),
        ("F32", "Commit reviewed package", "10.0 Build → D4 Git", "Branch, code, commit, pull request and package digest", "Protected branch, reviewer and signed build", "Approved commit and immutable package"),
        ("F33", "Send candidate to sandbox", "D4 Git → 11.0 Sandbox", "Approved commit, package, schema and test configuration", "Commit and package digest verification", "Isolated test candidate"),
        ("F34", "Store test evidence", "11.0 Sandbox → D2 Blob", "Scenario results, expected/actual values, logs and evidence", "Synthetic data and immutable evidence version", "Traceable test and UAT evidence"),
        ("F35", "Request release decision", "11.0 Sandbox → 9.0 Approval", "Test evidence, UAT, defects, runbook and rollback plan", "Required tests passed and evidence versions match", "Release approval request"),
        ("F36", "Issue release authorization", "9.0 Approval → 12.0 Release", "Release ID, package digest, window and named owners", "Separation of duties and guarded environment", "Release authorization or blocked deployment"),
        ("F37", "Deploy approved version", "12.0 Release → E4 Delivered app", "Signed package, configuration and deployment command", "Digest match, health check and rollback guard", "Verified live version or rollback record"),
        ("F38", "Connect technical monitoring", "12.0 Release → 13.0 Technical monitoring", "Live version, runbook, technical source references and monitoring window", "Verified release and read-only access", "Technical setup for the exact live version"),
        ("F39", "Query technical sources", "13.0 Technical monitoring → E5 Technical sources", "System, version, time window and approved signal list", "Scoped identity, secret reference only and read-only query", "Bounded technical evidence request"),
        ("F40", "Read logs, metrics and traces", "E5 Technical sources → 13.0 Technical monitoring", "Traces, logs, metrics, errors, latency and service health", "Redaction, source time and freshness", "Validated evidence or unavailable/stale result"),
        ("F41", "Record technical observations", "13.0 Technical monitoring → D1 Product schema", "Connection status, version, evidence window, measurements and source references", "Freshness, version, evidence hash and system scope", "Traceable technical observations"),
        ("F42", "Connect business monitoring", "12.0 Release → 14.0 Business monitoring", "Live version, database reference, approved outcome fields and time window", "Verified release and approved source mapping", "Business setup for the exact live version"),
        ("F43", "Query business outcome records", "14.0 Business monitoring → E6 Business database", "Approved columns, system key, live version and time window", "Read-only query and no unrestricted customer-data copy", "Bounded business outcome request"),
        ("F44", "Read business outcomes", "E6 Business database → 14.0 Business monitoring", "Journey progress, handoff, conversion and drop-off records", "Required fields, source time, duplicates and completeness", "Validated evidence or incomplete/stale result"),
        ("F45", "Record business observations", "14.0 Business monitoring → D1 Product schema", "Connection status, outcome type, measured value, time window and source record reference", "System/version scope, approved mapping and evidence hash", "Traceable business observations"),
        ("F46", "Load monitoring evidence", "D1 Product schema → 15.0 Analysis", "Fresh technical and business observations for one version and time window", "Evidence sets must be comparable and traceable", "Combined package or insufficient-evidence result"),
        ("F47", "Analyse combined evidence", "15.0 Analysis → 16.0 Suggested change", "Technical finding, business finding, affected version, impact and evidence references", "Current evidence from one or both monitoring paths", "Draft technical or business recommendation"),
        ("F48", "Store suggested change", "16.0 Suggested change → D1 Product schema", "Recommendation type, proposed change, expected result, status and evidence links", "Versioned record; no live system change", "Reviewable recommendation and evidence chain"),
        ("F49", "Request recommendation approval", "16.0 Suggested change → 9.0 Approval", "Recommendation version, technical and business evidence, expected result and reviewer role", "Named human decides; nothing changes automatically", "Approved work enters build and test or opens revision conversation"),
    ]
    add_table(doc, ["Flow", "Step", "From → To", "Data exchanged", "Validation / control", "Result or return"], single_data_flows, [0.45, 1.2, 1.55, 1.95, 1.85, 1.75], 6.5, GREEN)

    add_section_title(doc, "2", "Entity Relationship Diagram", "Normalized logical model for 27 PostgreSQL tables and one external Blob Storage boundary. Queryable platform data uses typed columns; JSONB is limited to package-managed LangGraph checkpoint state. Blob contains immutable bytes only; PostgreSQL stores the governed pointer and integrity metadata. PK means primary key; FK means foreign key.")
    relationship_rows = relationships
    add_small_heading(doc, "Relationship register")
    add_table(doc, ["Parent", "Child", "Cardinality", "Meaning"], relationship_rows, [1.35, 1.35, 1.1, 3.35], 7.5, GREEN)
    for entity_name, purpose, fields in erd_document_entities:
        add_small_heading(doc, f"{entity_name} | {purpose}")
        add_table(doc, ["Field", "Data type", "Key", "Description"], fields, [1.65, 1.35, 0.7, 3.4], 7.5)

    add_section_title(doc, "3", "Processing Flow", "One end-to-end technical lifecycle showing the governed path, human decisions and improvement loop.")
    add_flow_table(doc, "3.1 End-to-end processing architecture", processing_architecture)
    add_small_heading(doc, "3.2 Platform controls applied throughout")
    add_table(doc, ["Control", "Applies to", "Technical rule"], processing_controls, [1.6, 2.0, 4.2], 7.5, VIOLET)

    add_section_title(doc, "4", "Storage and Output Documentation", "A concise technical view of where AIAE data is kept and where each controlled deliverable is recorded.")
    add_small_heading(doc, "4.1 Storage architecture")
    add_table(doc, ["Component", "Stored data", "Purpose", "Key control"], stores, [1.45, 2.15, 2.05, 2.3], 7)
    add_small_heading(doc, "4.2 Controlled outputs")
    add_table(doc, ["Output group", "Includes", "Recorded in", "Primary consumer"], outputs, [1.55, 2.45, 1.85, 1.9], 7)

    doc.core_properties.title = "MetLife AIAE Technical Data Architecture"
    doc.core_properties.subject = "Data flow, entity relationships, processing flows, storage and outputs"
    doc.core_properties.author = "MetLife AIAE"
    doc.core_properties.keywords = "AIAE, DFD, ERD, processing, storage, outputs, architecture"
    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build_document())
