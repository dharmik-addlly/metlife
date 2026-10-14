from __future__ import annotations

import base64
from html import escape
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
HTML_PATH = ROOT / "MetLife-AIAE-India-Capability-Fitment-Pilot-Readiness.html"
DOCX_PATH = ROOT / "MetLife-AIAE-India-Capability-Fitment-Pilot-Readiness.docx"
LOGO_PATH = ROOT.parent / "data-flows" / "metlife-logo.png"

ASSESSMENT_DATE = "13 October 2026"
TITLE = "AIAE India Capability, Fitment and Pilot Readiness Assessment"

MATURITY = [
    ("1", "Concept", "Intent is described, but no working evidence exists."),
    ("2", "Documented", "Design, process or control is defined."),
    ("3", "Demonstrated", "A working sample-data experience can be shown."),
    ("4", "Pilot-ready", "Approved build, integrations, controls and UAT evidence exist."),
    ("5", "Production-ready", "Operating ownership, monitoring and release evidence are accepted."),
]

DECISION_LANES = [
    (
        "Capability coverage",
        "AMBER",
        "The end-to-end AIAE experience is demonstrated with sample data. The production platform is not yet built end to end.",
    ),
    (
        "India fitment and reuse",
        "AMBER",
        "The India opportunity and proposed five-stage journey are clear. Local rules, mappings and operating decisions still need approval.",
    ),
    (
        "Dependencies and ownership",
        "AMBER",
        "Several delivery owners are named in the milestone plan. Security, compliance, integration, data and support accountability still needs confirmation.",
    ),
    (
        "Pilot acceptance",
        "RED",
        "Build, connected testing, UAT, monitoring validation and business sign-off have not started according to the current milestone plan.",
    ),
]

CURRENT_ACTIVITIES = [
    (
        "Prototype development",
        "AIAE prototype v1 and its demonstration are recorded complete; post-feedback refinement is recorded in progress.",
        "In progress",
        "Close the feedback register and identify any deferred item with an owner.",
    ),
    (
        "India discovery",
        "Initial responses are complete; the consolidated India context is recorded in progress.",
        "In progress",
        "Approve the current process, proposed journeys, rules and exclusions.",
    ),
    (
        "Questionnaire review",
        "The response workbook contains a recorded response for 144 of 145 listed questions, including N/A. The clarification questionnaire has been shared.",
        "In progress",
        "Answer or assign every clarification and attach the requested source evidence.",
    ),
    (
        "Gap assessment",
        "Known gaps include mandatory fields, non-conversion reasons, dormancy/revival, detailed exceptions, integration evidence and operating ownership.",
        "In progress",
        "Convert each gap into a decision, accepted constraint or owned action.",
    ),
    (
        "India architecture mapping",
        "A platform technical architecture exists, and India-specific sources and journeys are demonstrated. The connected India target design is not approved.",
        "In progress",
        "Map authoritative systems, interfaces, data location, controls and owners to the approved platform design.",
    ),
]

CAPABILITIES = [
    (
        "Guided AIAE delivery lifecycle",
        "Demonstrated",
        "3",
        "The 18-page prototype covers context, requirements, data, design, plan, build, test, UAT, handover, monitoring and change. The current static check reports a 52-step guided walkthrough with no errors or warnings.",
        "Convert the demonstrated workflow into the approved platform build with persistent services and enterprise access.",
    ),
    (
        "Document intake and clarification",
        "Demonstrated",
        "3",
        "Prototype accepts starting documents such as BRDs, spreadsheets, meeting notes and transcripts, then supports conversational clarification and a context package.",
        "Confirm approved file types, malware scanning, retention, classification, extraction quality and India data owners.",
    ),
    (
        "Requirements, design and approval control",
        "Demonstrated",
        "3",
        "Prototype shows versioned requirements, architecture, data design, prototypes, decision gates and request-changes loops.",
        "Approve the technical design and define the authoritative approval roles for each gate.",
    ),
    (
        "Plan-to-code and repository workflow",
        "Demonstrated with sample data",
        "3",
        "Prototype shows repository connection, plan review, feature-branch work, code review and traceability to approved requirements.",
        "Connect an approved MetLife repository and prove branch permissions, pull-request controls and package policy.",
    ),
    (
        "Sandbox testing and retained UAT",
        "Demonstrated with sample data",
        "3",
        "Prototype shows test scenarios, isolated execution, evidence retention, issue correction, retest and version-specific UAT acceptance.",
        "Build the temporary test environment and execute the India acceptance catalogue against the exact candidate version.",
    ),
    (
        "Technical and business monitoring",
        "Documented and demonstrated",
        "3",
        "Architecture and prototype cover traces, logs, health, business outcomes, recommendations, approval and a controlled loop back to build and test.",
        "Connect real telemetry and outcome records; agree thresholds, incident handling and recommendation ownership.",
    ),
    (
        "India lead-nurturing journeys",
        "Demonstrated with sample data",
        "3",
        "India prototype demonstrates PSF and BRV intake, consent, P1/P2/Rest use, nurturing, qualification, advisor handoff, outcomes and revival across five proposed journeys.",
        "India owners must confirm the journeys, timing, channels, exceptions, handoff rules and evidence fields.",
    ),
    (
        "Platform application and APIs",
        "In progress",
        "1",
        "A React frontend exists and the FastAPI backend currently provides application lifecycle, PostgreSQL connectivity and a health endpoint only.",
        "Implement authentication, domain APIs, persistence, orchestration, background work and integration adapters.",
    ),
    (
        "Security, privacy and compliance controls",
        "Documented",
        "2",
        "Blueprint defines access, audit, secrets, data location, consent, safety, explainability and sign-off expectations.",
        "MetLife control owners must approve the design and provide executed security, privacy, compliance and recovery evidence.",
    ),
    (
        "Release, support and operations",
        "Demonstrated with sample data",
        "2",
        "Prototype includes handover documents, runbook, release decision, rollback, operations owner and monitoring setup.",
        "Agree the support model, service levels, escalation, release authority, rollback test and production ownership.",
    ),
]

INDIA_FITMENT = [
    (
        "Lead sources and scale",
        "Strong fit with local configuration",
        "PSF and BRV are in scope at approximately 50,000 and 30,000 leads per month respectively. eCommerce is out of scope for the initial phase.",
        "Keep source-specific schemas, quality rules and operating paths; size the pilot with masked representative volumes.",
    ),
    (
        "Scoring",
        "Reuse PMLI capability",
        "PMLI already has separate in-house PSF and BRV propensity models that produce P1, P2 and Rest bands.",
        "AIAE should consume governed model outputs and evidence; it should not replace or silently recalculate the models.",
    ),
    (
        "Current workflow",
        "Material incremental value",
        "Current responses describe equal treatment of leads, primarily through advisor visits or outbound calls, without a differentiated automated nurture sequence.",
        "Use AIAE to design, approve, test and improve controlled journeys while retaining human ownership of customer contact and sales decisions.",
    ),
    (
        "Channels and orchestration",
        "India-specific adaptation required",
        "Phone is primary today. WhatsApp is the priority proposed digital channel; MoEngage and khUshi are existing India capabilities. Adobe Campaign is not used by PMLI India.",
        "Replace Japan channel assumptions with approved India integrations, templates, consent rules and contact limits.",
    ),
    (
        "Identity and data",
        "Fit with source-specific mapping",
        "LEAD_ID identifies a lead record. The same person may have separate source records; hashed mobile supports matching and application number links conversion evidence.",
        "Approve identity-linking, duplicate handling, mandatory fields, data quality, masking, retention and outcome reconciliation.",
    ),
    (
        "Outcomes and revival",
        "Gap and value opportunity",
        "The response workbook identifies gaps in non-conversion reasons, dormant definition and revival process.",
        "Define dispositions, conversion evidence, inactivity threshold, eligibility, suppression and re-entry rules before build acceptance.",
    ),
]

REUSE = [
    (
        "Reuse unchanged",
        "AIAE delivery pattern: intake, clarification, versioned context, design, approvals, sandbox testing, UAT evidence, release records and monitoring-led change.",
    ),
    (
        "Reuse with India configuration",
        "Agent roles, workflow orchestration, evidence model, data mappings, channel adapters, identity rules, approval roles, monitoring measures and support runbook.",
    ),
    (
        "Do not reuse",
        "Japan customer data, business rules, thresholds, approved content, channels, consent assumptions, integration credentials or operating decisions.",
    ),
]

DEPENDENCIES = [
    (
        "Business scope and rules",
        "India Business Owner and market SMEs; Addlly discovery lead",
        "Five journeys, eligibility, cadence, exceptions, handoff, outcomes, dormancy and acceptance criteria are approved.",
        "In progress",
    ),
    (
        "Data",
        "PMLI Data Owner to confirm; Addlly data/design team",
        "Source dictionary, masked samples, identity rules, data quality thresholds, retention and outcome evidence are approved.",
        "Owner confirmation required",
    ),
    (
        "Integrations",
        "PMLI platform and integration owners; Addlly engineering",
        "CRM/Oracle ODS, scoring outputs, MoEngage/khUshi, WhatsApp/voice and sales-handoff interfaces have owners, specifications and test access.",
        "In progress",
    ),
    (
        "Architecture and platform",
        "Ajay Gautam, Ashish Tandon and regional platform reviewers; Harshit Agarwal and Lovish",
        "Stack, hosting, repository, environments, persistence, orchestration and market isolation are approved.",
        "In progress",
    ),
    (
        "Security, privacy and compliance",
        "PMLI Security, Privacy and Compliance owners to confirm",
        "Sign-in, roles, secrets, audit, data location, consent, DND/opt-out, scanning and recovery controls are approved and tested.",
        "Owner confirmation required",
    ),
    (
        "Testing and UAT",
        "Sourabh, Ajay Gautam and Piyush Singh with named business and technical testers; Addlly delivery team",
        "Approved scenarios, masked data, environment, expected results, defect process and version-specific acceptance are available.",
        "Not started",
    ),
    (
        "Operations and support",
        "PMLI Operations Owner to confirm; PMLI platform team and Addlly support",
        "Health measures, business measures, alert routing, service levels, escalation, rollback and ownership are accepted.",
        "Owner confirmation required",
    ),
]

SUPPORT_MODEL = [
    (
        "Level 1: business and operations",
        "PMLI operations monitors daily health, business outcomes and customer-impact controls; records incidents and routes issues.",
        "Proposed - owner and service hours to confirm",
    ),
    (
        "Level 2: application and workflow",
        "PMLI platform team and Addlly investigate AIAE workflow, agent, application and configuration issues; changes follow approval and retest.",
        "Proposed - responsibilities and response targets to confirm",
    ),
    (
        "Level 3: enterprise services",
        "PMLI data, integration, security and infrastructure owners resolve source-system, identity, network, secrets and platform-service issues.",
        "Proposed - resolver groups and escalation path to confirm",
    ),
]

ACCEPTANCE = [
    (
        "Scope and India requirements",
        "India scope, exclusions, journeys, rules, fields and expected outcomes are approved; unresolved items have owners and do not block the pilot.",
        "India Business Owner",
        "Not started",
    ),
    (
        "Architecture and controls",
        "MetLife approves hosting, stack, identity, access, data location, repositories, integrations, audit, security and recovery design.",
        "Platform, Architecture, Security and Data Owners",
        "Not started",
    ),
    (
        "Working pilot candidate",
        "The exact India version runs in the approved environment with source, scoring, channel, handoff and outcome connections required for the agreed scope.",
        "Engineering and Integration Owners",
        "Not started",
    ),
    (
        "Technical test evidence",
        "Unit, integration, end-to-end, regression, negative, security, performance and recovery tests meet agreed thresholds with no open critical or high blockers.",
        "Technical UAT Approver",
        "Not started",
    ),
    (
        "Business UAT",
        "Named users execute normal and exception journeys against the exact tested version; defects are triaged, fixed and retested.",
        "Business UAT Approver",
        "Not started",
    ),
    (
        "Monitoring and support",
        "Technical telemetry and business outcomes are visible; alerts, incident response, rollback, service ownership and monitoring-led change are exercised.",
        "Operations Owner",
        "Not started",
    ),
    (
        "Compliance and business sign-off",
        "Consent, DND/opt-out, content, customer treatment and evidence controls pass review; the business accepts residual risks and operating ownership.",
        "Compliance and Business Owners",
        "Not started",
    ),
    (
        "Pilot authorization",
        "Sponsors review the complete evidence pack and record approve, conditional approval or decline. Authorization is separate from prototype acceptance.",
        "PMLI Sponsors",
        "Not started",
    ),
]

ACTIONS = [
    (
        "1",
        "Confirm the pilot boundary",
        "Approve PSF/BRV scope, exclusions, success measures and the distinction between prototype, pilot and production.",
        "PMLI Business and Platform Owners",
        "Signed scope and success-measure record",
    ),
    (
        "2",
        "Close India discovery decisions",
        "Resolve the clarification questionnaire, field dictionary, mandatory data, identity, consent, cadence, outcomes, dormancy and revival rules.",
        "PMLI Business and Data Owners with Addlly discovery team",
        "Approved India requirements and decision log",
    ),
    (
        "3",
        "Approve the technical design",
        "Confirm architecture, stack, hosting, repository, environment, market isolation, security, privacy, retention and recovery choices.",
        "PMLI Architecture, Platform, Security and Data Owners",
        "Approved technical design and control decisions",
    ),
    (
        "4",
        "Secure dependencies and access",
        "Name each integration owner and provide specifications, masked data, repository access, test environments and approved model/service access.",
        "PMLI Integration and Platform Owners",
        "Access and dependency register with no unowned blocker",
    ),
    (
        "5",
        "Build one controlled India baseline",
        "Implement only the approved journeys and connections, preserving PMLI scoring and keeping India rules and records isolated.",
        "Addlly Engineering with PMLI reviewers",
        "Versioned pilot candidate and traceability record",
    ),
    (
        "6",
        "Test and accept the exact version",
        "Execute technical tests and business UAT, fix accepted defects, rerun regression and retain evidence against the same version.",
        "Technical and Business UAT Approvers",
        "Accepted test pack and UAT record",
    ),
    (
        "7",
        "Exercise monitoring and support",
        "Prove logs, traces, business outcomes, alerts, incident routing, rollback and one approved monitoring-led improvement loop.",
        "PMLI Operations Owner with Platform and Addlly support",
        "Operations readiness and recovery evidence",
    ),
    (
        "8",
        "Make the pilot decision",
        "Review the evidence, residual risks, support readiness and success measures; record authorization separately from design or prototype approval.",
        "PMLI Sponsors",
        "Pilot authorization decision",
    ),
]

EVIDENCE = [
    (
        "AIAE Regional Pilot Blueprint v2",
        "Platform scope, agents, controls, architecture, sign-off and operating model",
        "../blueprint/V2/AIAE Lead Nurturing Platform – Regional Pilot Blueprint v2.html",
    ),
    (
        "AIAE Technical Data Architecture",
        "Data flow, agent flow, ER model, processing, storage, outputs and monitoring loop",
        "../data-flows/MetLife-AIAE-Technical-Data-Architecture.html",
    ),
    (
        "AIAE clickable prototype",
        "Demonstrated lifecycle, human approvals, repository, sandbox, UAT, handover, monitoring and change",
        "../../../metlife-lead-nurture-aiae/index.html",
    ),
    (
        "India lead-nurturing prototype",
        "Five proposed journeys and sample-data operating experience",
        "../india_prototype/MetLife-India-Lead-Nurturing.html",
    ),
    (
        "India discovery responses v1",
        "Current process, volumes, source data, scoring, channels and known gaps; 144 of 145 listed questions contain a response, including N/A where information is unavailable",
        "../india-discovery/responses/INDIA_Responses_v1.xlsx",
    ),
    (
        "India clarification questions v2",
        "Open decisions and requested supporting evidence",
        "../india-discovery/questionnaire/Meltlife-Addlly-AIAE-Clarrification_Questions v2.xlsx",
    ),
    (
        "AIAE milestone plan v3",
        "Recorded status, owners, dependencies and acceptance gates used for this assessment",
        "../planning/milestones/AIAE Lead Nurturing Milestone Plan v3.xlsx",
    ),
    (
        "India value case v3 (updated)",
        "Expected incremental value and assumptions requiring validation",
        "../value-estimate/India_AIAE_Value_Case_Standalonev3_updated.html",
    ),
]


def status_class(value: str) -> str:
    v = value.lower()
    if "complete" in v or v == "green":
        return "green"
    if "not started" in v or v == "red":
        return "red"
    if "owner confirmation" in v:
        return "blue"
    return "amber"


def badge(value: str) -> str:
    return f'<span class="status {status_class(value)}">{escape(value)}</span>'


def table(headers: list[str], rows: list[tuple[str, ...]], status_column: int | None = None) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = []
    for row in rows:
        cells = []
        for index, value in enumerate(row):
            rendered = badge(value) if status_column == index else escape(value)
            cells.append(f"<td>{rendered}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def build_html() -> str:
    logo = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
    decision_html = "".join(
        f'<article class="decision"><div>{badge(status)}</div><h3>{escape(title)}</h3><p>{escape(detail)}</p></article>'
        for title, status, detail in DECISION_LANES
    )
    maturity_html = "".join(
        f'<div class="maturity"><b>{number}</b><span><strong>{escape(name)}</strong>{escape(detail)}</span></div>'
        for number, name, detail in MATURITY
    )
    reuse_html = "".join(
        f'<div class="reuse"><h3>{escape(title)}</h3><p>{escape(text)}</p></div>' for title, text in REUSE
    )
    evidence_rows = []
    for name, use, href in EVIDENCE:
        evidence_rows.append((f'<a href="{escape(href, quote=True)}">{escape(name)}</a>', escape(use)))
    evidence_table = (
        '<div class="table-wrap"><table><thead><tr><th>Evidence</th><th>How it was used</th></tr></thead><tbody>'
        + "".join(f"<tr><td>{name}</td><td>{use}</td></tr>" for name, use in evidence_rows)
        + "</tbody></table></div>"
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{TITLE}</title>
<style>
:root{{--ink:#14213d;--muted:#5c6f89;--line:#cad7e6;--soft:#f4f7fb;--blue:#086fd6;--blue-soft:#eaf4ff;--green:#138a63;--green-soft:#eaf7f2;--amber:#a85c00;--amber-soft:#fff6e8;--red:#b4233b;--red-soft:#fff0f2;--max:1480px}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:#fff;color:var(--ink);font:16px/1.55 Arial,Helvetica,sans-serif;letter-spacing:0}}a{{color:#075fbd}}header{{border-bottom:1px solid var(--line);background:#fff}}.top{{max-width:var(--max);margin:auto;min-height:92px;padding:18px 30px;display:flex;align-items:center;gap:26px}}.logo{{width:170px;height:auto;display:block}}.brand{{border-left:1px solid var(--line);padding-left:26px}}.brand small{{display:block;color:var(--green);font-weight:800;letter-spacing:2px;text-transform:uppercase}}.brand strong{{font-size:20px}}main{{max-width:var(--max);margin:auto;padding:42px 30px 80px}}.hero{{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:42px;align-items:end;padding-bottom:30px;border-bottom:2px solid var(--ink)}}.eyebrow{{font-size:13px;color:var(--blue);font-weight:800;letter-spacing:1.6px;text-transform:uppercase}}h1{{font-size:42px;line-height:1.1;margin:10px 0 14px;max-width:950px}}h2{{font-size:28px;line-height:1.2;margin:0 0 10px}}h3{{font-size:17px;line-height:1.3;margin:10px 0 6px}}p{{margin:0 0 12px}}.lead{{font-size:19px;color:var(--muted);max-width:980px}}.meta{{border-left:4px solid var(--green);padding:4px 0 4px 18px;color:var(--muted)}}.meta b{{display:block;color:var(--ink);font-size:14px}}nav{{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.97);border-bottom:1px solid var(--line)}}nav .inner{{max-width:var(--max);margin:auto;padding:10px 30px;display:flex;gap:8px;overflow:auto}}nav a{{white-space:nowrap;text-decoration:none;padding:8px 12px;font-size:14px;font-weight:700;border:1px solid transparent}}nav a:hover,nav a:focus{{border-color:#9fc5ee;background:var(--blue-soft);outline:none}}section{{padding:44px 0;border-bottom:1px solid var(--line);scroll-margin-top:62px}}.section-intro{{color:var(--muted);max-width:1020px;margin-bottom:22px}}.callout{{margin:24px 0;padding:20px 22px;border-left:5px solid var(--blue);background:var(--blue-soft)}}.callout strong{{display:block;font-size:19px;margin-bottom:5px}}.decision-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:22px 0}}.decision{{border:1px solid var(--line);padding:18px;min-height:190px}}.status{{display:inline-block;border:1px solid currentColor;padding:4px 9px;font-size:12px;font-weight:800;text-transform:uppercase}}.status.green{{color:var(--green);background:var(--green-soft)}}.status.amber{{color:var(--amber);background:var(--amber-soft)}}.status.red{{color:var(--red);background:var(--red-soft)}}.status.blue{{color:var(--blue);background:var(--blue-soft)}}.maturity-grid{{display:grid;grid-template-columns:repeat(5,1fr);gap:0;border:1px solid var(--line);margin:20px 0}}.maturity{{padding:15px;border-right:1px solid var(--line);display:flex;gap:10px}}.maturity:last-child{{border-right:0}}.maturity b{{display:grid;place-items:center;flex:0 0 30px;height:30px;border-radius:50%;background:var(--ink);color:#fff}}.maturity strong,.maturity span{{display:block}}.maturity span{{font-size:13px;color:var(--muted)}}.maturity strong{{font-size:15px;color:var(--ink);margin-bottom:3px}}.table-wrap{{overflow:auto;border:1px solid var(--line)}}table{{width:100%;border-collapse:collapse;min-width:880px}}th{{background:#edf3f9;text-align:left;font-size:12px;text-transform:uppercase;color:#425774;letter-spacing:.5px}}th,td{{padding:13px 14px;border-right:1px solid var(--line);border-bottom:1px solid var(--line);vertical-align:top}}th:last-child,td:last-child{{border-right:0}}tbody tr:last-child td{{border-bottom:0}}td{{font-size:14px}}tbody tr:nth-child(even){{background:#fbfcfe}}.three{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}.reuse{{border-top:4px solid var(--blue);background:var(--soft);padding:18px}}.facts{{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);margin:18px 0 24px}}.fact{{padding:17px;border-right:1px solid var(--line)}}.fact:last-child{{border-right:0}}.fact b{{display:block;font-size:25px}}.fact span{{font-size:13px;color:var(--muted)}}.note{{font-size:13px;color:var(--muted);margin-top:14px}}.footer{{padding-top:28px;color:var(--muted);font-size:13px;display:flex;justify-content:space-between;gap:20px}}@media (max-width:1000px){{.hero{{grid-template-columns:1fr}}.decision-grid,.facts{{grid-template-columns:repeat(2,1fr)}}.maturity-grid{{grid-template-columns:1fr}}.maturity{{border-right:0;border-bottom:1px solid var(--line)}}.three{{grid-template-columns:1fr}}}}@media (max-width:640px){{.top,main,nav .inner{{padding-left:18px;padding-right:18px}}.top{{align-items:flex-start;gap:14px}}.logo{{width:130px}}.brand{{padding-left:14px}}h1{{font-size:32px}}.decision-grid,.facts{{grid-template-columns:1fr}}.fact{{border-right:0;border-bottom:1px solid var(--line)}}}}@media print{{nav{{display:none}}body{{font-size:10pt}}header{{position:static}}main{{max-width:none;padding:18px}}section{{break-inside:auto;padding:22px 0}}h1{{font-size:28pt}}h2{{font-size:19pt}}.decision,.reuse,.callout,tr{{break-inside:avoid}}.table-wrap{{overflow:visible}}table{{min-width:0}}th,td{{padding:7px;font-size:8.5pt}}a{{color:inherit;text-decoration:none}}}}
</style>
</head>
<body>
<header><div class="top"><img class="logo" alt="MetLife" src="data:image/png;base64,{logo}"><div class="brand"><small>AIAE India</small><strong>Capability and Pilot Readiness</strong></div></div></header>
<nav aria-label="Document sections"><div class="inner"><a href="#decision">Decision view</a><a href="#capability">Capability</a><a href="#fitment">India fitment</a><a href="#dependencies">Dependencies</a><a href="#acceptance">Acceptance</a><a href="#actions">Actions</a><a href="#evidence">Evidence</a></div></nav>
<main>
<div class="hero"><div><div class="eyebrow">Stakeholder assessment</div><h1>{TITLE}</h1><p class="lead">A simple, evidence-based view of what exists today, what can be reused for India, what still depends on MetLife decisions, and what must be proven before a live pilot is authorized.</p></div><div class="meta"><b>Assessment date</b>{ASSESSMENT_DATE}<b style="margin-top:10px">Evidence basis</b>Repository artifacts and milestone statuses available on this date.</div></div>

<section id="decision"><h2>Executive decision view</h2><p class="section-intro">The material demonstrates a credible AIAE concept and a strong India discovery base. It does not yet demonstrate a production-integrated or accepted pilot.</p><div class="callout"><strong>Recommended decision: continue controlled design and evidence closure.</strong>Do not authorize a live pilot yet. Authorize the next delivery phase only after scope, local rules, architecture and dependency owners are confirmed.</div><div class="decision-grid">{decision_html}</div><div class="facts"><div class="fact"><b>18</b><span>platform prototype pages</span></div><div class="fact"><b>52</b><span>guided prototype steps in the current static check</span></div><div class="fact"><b>5</b><span>proposed India lead journeys</span></div><div class="fact"><b>144 / 145</b><span>India discovery questions with a recorded response, including N/A</span></div></div><h3>Current activity status</h3>{table(['Activity','What the evidence says','Status','Next closure'], CURRENT_ACTIVITIES, 2)}<p class="note">Status is based on the milestone plan v3 and repository evidence. “Demonstrated” means demonstrated with sample data; it is not evidence of production integration, control approval or live operating readiness.</p></section>

<section id="capability"><h2>Capability coverage and current progress</h2><p class="section-intro">Maturity describes the strongest evidence available today. It does not replace a formal approval.</p><div class="maturity-grid">{maturity_html}</div>{table(['Capability','Current evidence','Maturity','What is genuinely shown','What remains'], CAPABILITIES)}</section>

<section id="fitment"><h2>India fitment and reuse</h2><p class="section-intro">India should reuse the AIAE delivery method, not Japan’s business logic. PMLI’s current scoring and source systems remain authoritative unless MetLife explicitly changes that decision.</p>{table(['India area','Assessment','Evidence from discovery','Required treatment'], INDIA_FITMENT)}<h3 style="margin-top:26px">Japan-to-India reuse boundary</h3><div class="three">{reuse_html}</div></section>

<section id="dependencies"><h2>Dependencies and responsibilities</h2><p class="section-intro">A dependency is ready only when the input, owner and acceptance evidence are all present. Names below reflect the current milestone plan; “to confirm” means the plan does not yet name an accountable owner.</p>{table(['Dependency','Current owner or role','Ready when','Status'], DEPENDENCIES, 3)}<h3 style="margin-top:26px">Proposed support model</h3>{table(['Support level','Responsibility','Current position'], SUPPORT_MODEL)}</section>

<section id="acceptance"><h2>Pilot acceptance</h2><p class="section-intro">Prototype approval, design approval, build acceptance and live-pilot authorization are separate decisions. A live pilot should proceed only when every mandatory line below has accepted evidence or a formally accepted condition.</p>{table(['Acceptance area','Evidence required','Decision owner','Current status'], ACCEPTANCE, 3)}</section>

<section id="actions"><h2>Actions and decisions</h2><p class="section-intro">This is the shortest credible path from the current prototype and discovery position to a defensible pilot decision.</p>{table(['Sequence','Action','What must happen','Accountable role','Completion evidence'], ACTIONS)}</section>

<section id="evidence"><h2>Evidence used</h2><p class="section-intro">This assessment consolidates existing artifacts; it does not replace them. Open the source when detailed architecture, journey or control information is needed.</p>{evidence_table}<div class="callout"><strong>Interpretation rule</strong>Where a source describes a proposed design or simulated result, this assessment treats it as proposed or demonstrated, not approved or operational. Owner confirmation is required where the evidence does not identify an accountable person.</div></section>

<div class="footer"><span>MetLife AIAE India capability, fitment and pilot readiness</span><span>Prepared from available evidence · {ASSESSMENT_DATE}</span></div>
</main>
</body>
</html>"""


BLUE = "086FD6"
GREEN = "138A63"
AMBER = "A85C00"
RED = "B4233B"
INK = "14213D"
MUTED = "5C6F89"
LINE = "CAD7E6"
SOFT = "EDF3F9"


def set_cell_fill(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_margins(cell, top=100, start=110, bottom=100, end=110) -> None:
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


def set_cell_text(cell, text: str, *, bold=False, color=INK, size=8.5) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(text))
    run.bold = bold
    run.font.name = "Arial"
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_margins(cell)


def add_table(document: Document, headers: list[str], rows: list[tuple[str, ...]], status_column=None):
    table_obj = document.add_table(rows=1, cols=len(headers))
    table_obj.alignment = WD_TABLE_ALIGNMENT.CENTER
    table_obj.autofit = True
    for i, header in enumerate(headers):
        set_cell_fill(table_obj.rows[0].cells[i], SOFT)
        set_cell_text(table_obj.rows[0].cells[i], header.upper(), bold=True, color="425774", size=7.8)
    for row_index, row in enumerate(rows):
        cells = table_obj.add_row().cells
        for i, value in enumerate(row):
            if row_index % 2:
                set_cell_fill(cells[i], "F8FAFD")
            color = INK
            bold = False
            if status_column == i:
                bold = True
                klass = status_class(value)
                color = {"green": GREEN, "amber": AMBER, "red": RED, "blue": BLUE}[klass]
            set_cell_text(cells[i], value, bold=bold, color=color)
    document.add_paragraph().paragraph_format.space_after = Pt(1)
    return table_obj


def add_heading(document: Document, text: str, level: int = 1) -> None:
    p = document.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    p.add_run(text)


def add_intro(document: Document, text: str) -> None:
    p = document.add_paragraph(text)
    p.style = document.styles["Intense Quote"]


def build_docx() -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.58)
    section.bottom_margin = Inches(0.58)
    section.left_margin = Inches(0.62)
    section.right_margin = Inches(0.62)
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Inches(11)
    section.page_height = Inches(8.5)

    styles = document.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(9.5)
    styles["Normal"].font.color.rgb = RGBColor.from_string(INK)
    styles["Normal"].paragraph_format.space_after = Pt(5)
    for name, size, color in (("Title", 28, INK), ("Heading 1", 19, INK), ("Heading 2", 13, BLUE)):
        styles[name].font.name = "Arial"
        styles[name].font.size = Pt(size)
        styles[name].font.color.rgb = RGBColor.from_string(color)
    styles["Title"].font.bold = True
    styles["Heading 1"].font.bold = True
    styles["Heading 2"].font.bold = True
    styles["Intense Quote"].font.name = "Arial"
    styles["Intense Quote"].font.size = Pt(10)
    styles["Intense Quote"].font.color.rgb = RGBColor.from_string(MUTED)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.add_run().add_picture(str(LOGO_PATH), width=Inches(1.35))
    header_run = header.add_run("   AIAE INDIA  |  CAPABILITY AND PILOT READINESS")
    header_run.bold = True
    header_run.font.name = "Arial"
    header_run.font.size = Pt(8)
    header_run.font.color.rgb = RGBColor.from_string(GREEN)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run(f"MetLife AIAE India assessment  |  {ASSESSMENT_DATE}")
    run.font.name = "Arial"
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor.from_string(MUTED)

    title = document.add_paragraph(style="Title")
    title.add_run(TITLE)
    subtitle = document.add_paragraph(
        "What exists today, what can be reused for India, what still depends on MetLife decisions, and what must be proven before a live pilot is authorized."
    )
    subtitle.style = styles["Intense Quote"]
    p = document.add_paragraph()
    p.add_run("Assessment date: ").bold = True
    p.add_run(ASSESSMENT_DATE)
    p.add_run("    Evidence basis: ").bold = True
    p.add_run("Repository artifacts and milestone statuses available on this date.")

    add_heading(document, "Executive decision view")
    add_intro(
        document,
        "The material demonstrates a credible AIAE concept and a strong India discovery base. It does not yet demonstrate a production-integrated or accepted pilot.",
    )
    p = document.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run("Recommended decision: continue controlled design and evidence closure. Do not authorize a live pilot yet.")
    run.bold = True
    run.font.color.rgb = RGBColor.from_string(BLUE)
    add_table(document, ["Assessment area", "Status", "Reason"], DECISION_LANES, 1)
    add_table(
        document,
        ["Evidence signal", "Current position"],
        [
            ("Platform prototype", "18 pages and 52 guided steps; current static check has no errors or warnings"),
            ("India experience", "Five proposed journeys demonstrated with sample data"),
            ("India discovery", "144 of 145 listed questions contain a response, including N/A where information is unavailable"),
            ("Evidence boundary", "Demonstrated with sample data is not evidence of production integration, control approval or live readiness"),
        ],
    )
    add_heading(document, "Current activity status", 2)
    add_table(document, ["Activity", "What the evidence says", "Status", "Next closure"], CURRENT_ACTIVITIES, 2)

    add_heading(document, "Capability coverage and current progress")
    add_intro(document, "Maturity describes the strongest evidence available today. It does not replace a formal approval.")
    add_table(document, ["Level", "Meaning", "Evidence standard"], MATURITY)
    add_table(
        document,
        ["Capability", "Current evidence", "Level", "What is shown", "What remains"],
        CAPABILITIES,
    )

    add_heading(document, "India fitment and reuse")
    add_intro(
        document,
        "India should reuse the AIAE delivery method, not Japan's business logic. PMLI's current scoring and source systems remain authoritative unless MetLife explicitly changes that decision.",
    )
    add_table(document, ["India area", "Assessment", "Evidence", "Required treatment"], INDIA_FITMENT)
    add_heading(document, "Japan-to-India reuse boundary", 2)
    add_table(document, ["Reuse decision", "Boundary"], REUSE)

    add_heading(document, "Dependencies and responsibilities")
    add_intro(
        document,
        "A dependency is ready only when the input, owner and acceptance evidence are all present. Names reflect the current milestone plan; 'to confirm' means an accountable owner is not yet named.",
    )
    add_table(document, ["Dependency", "Owner or role", "Ready when", "Status"], DEPENDENCIES, 3)
    add_heading(document, "Proposed support model", 2)
    add_table(document, ["Support level", "Responsibility", "Current position"], SUPPORT_MODEL)

    add_heading(document, "Pilot acceptance")
    add_intro(
        document,
        "Prototype approval, design approval, build acceptance and live-pilot authorization are separate decisions. Every mandatory line requires accepted evidence or a formally accepted condition.",
    )
    add_table(document, ["Acceptance area", "Evidence required", "Decision owner", "Current status"], ACCEPTANCE, 3)

    add_heading(document, "Actions and decisions")
    add_intro(document, "The shortest credible path from the current position to a defensible pilot decision.")
    add_table(document, ["Seq.", "Action", "What must happen", "Accountable role", "Completion evidence"], ACTIONS)

    add_heading(document, "Evidence used")
    add_intro(document, "This assessment consolidates existing artifacts; it does not replace them.")
    add_table(document, ["Evidence", "How it was used", "Repository location"], EVIDENCE)
    p = document.add_paragraph()
    r = p.add_run("Interpretation rule: ")
    r.bold = True
    p.add_run(
        "Proposed designs and simulated results are treated as proposed or demonstrated, not approved or operational. Owner confirmation is required where the evidence does not name an accountable person."
    )

    document.save(DOCX_PATH)


def main() -> None:
    HTML_PATH.write_text(build_html(), encoding="utf-8")
    build_docx()
    print(HTML_PATH)
    print(DOCX_PATH)


if __name__ == "__main__":
    main()
