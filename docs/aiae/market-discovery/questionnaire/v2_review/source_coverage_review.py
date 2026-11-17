"""Independent source-to-deliverable coverage and file integrity check."""
from pathlib import Path
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v2.0.xlsx"
REQUEST = Path(r"C:\Users\mallickramtirth\Downloads\Market_Validation_Request_v0.6_5th Nov_AG.docx")
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
COVERAGE = {
    "5.1": "MH-04", "5.2": "MH-05, MH-08", "5.3": "MH-10", "5.4": "MH-04, MH-05, MH-23",
    "5.5": "MH-11", "5.6": "MH-06", "5.7": "MH-07", "5.8": "MH-07",
    "6.1": "MH-03, MH-20", "6.2": "MH-20, MH-22", "6.3": "MH-17, MH-19", "6.4": "MH-21", "6.5": "MH-18",
    "7.1": "MH-23", "7.2": "MH-12", "7.3": "MH-23", "7.3a": "MH-23, MH-24", "7.4": "MH-17", "7.5": "MH-25",
    "8.1": "MH-26", "8.2": "MH-31", "8.3": "MH-29, MH-32", "8.4": "MH-28", "8.5": "MH-33, MH-34, MH-42", "8.6": "MH-35",
    "9.1": "MH-38, MH-39", "9.2": "MH-10", "9.3": "MH-14", "9.4": "MH-43, MH-44, MH-45", "9.5": "MH-46, GH-10",
    "10.1": "MH-14", "10.2": "MH-17", "10.3": "MH-16, GH-06", "10.4": "GH-05",
    "11.1": "MH-36, MH-52", "12.1": "MH-46", "12.2": "GH-08, GH-09", "12.3": "GH-10",
    "13.1": "GH-02", "13.2": "MH-03",
}

with ZipFile(REQUEST) as archive:
    root = ET.fromstring(archive.read("word/document.xml"))
paras = ["".join(t.text or "" for t in p.findall(".//w:t", NS)) for p in root.findall(".//w:p", NS)]
numbered = {p: paras[i+1] for i, p in enumerate(paras) if re.fullmatch(r"\d+\.\d+[a-z]?", p)}
assert set(numbered) == set(COVERAGE)
assert len(numbered) == 40

book = load_workbook(OUTPUT)
assert book.sheetnames == ["Must Have", "Good To Have"]
questions = {s.cell(r,1).value: (s.title, s.cell(r,3).value, s.cell(r,4).value) for s in book for r in range(7,s.max_row+1)}
for refs in COVERAGE.values():
    assert all(ref in questions for ref in refs.split(", "))
for name, digest in json.loads((HERE / "source_hashes.json").read_text()).items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name

native = json.loads((HERE / "excel_layout_check.json").read_text(encoding="utf-8-sig"))
assert len(native) == 62 and all(row["Fits"] for row in native)
assert len(questions) == 62
assert not any(c.data_type in ("f", "e") for s in book for row in s for c in row)
assert not any("\ufffd" in str(c.value or "") for s in book for row in s for c in row)

report = """SOURCE COVERAGE AND RECONCILIATION REVIEW — v2.0

Inputs reviewed in full
- Exact workspace v1.1 base workbook: all four actual sheets, all 63 Open Questions, headers, guidance, scope/priority fields, hidden Lists and summary formulas.
- Both supplied DOCX files at the user's Downloads paths, including all body paragraphs and all tables (Request: 14; Approach: 4). Neither contains comments, tracked insertions/deletions, embedded documents or media requiring a separate content review.
- Existing v1.2–v1.5 files were identified for output-version selection only; their contents were not used as requirements. v2.0 was available.
- Source SHA-256 hashes checked unchanged after generation and native Excel review. The output is a new workbook.

A. Existing coverage retained
The base already covers source inventories, intake, fields, duplicate matching, qualification/scoring, allocation, lifecycle, engagement, consent, integration contracts/failures, security, retention/access, outcomes, attribution, reporting, capacity/recovery/support and test readiness. Its business headings and eight useful column labels were retained. Priority/Scope columns were replaced by sheet-level classification and explicit scope/current-versus-required responses.

B. Missing or insufficiently explicit requirements strengthened
- Agent-led form/link distribution, agent linkage and subsequent ownership (Request 5.6): MH-06.
- D2C self-service versus human intervention across purchase steps, plus organic/paid route selection (5.7–5.8): MH-07.
- Explicit new-prospect/existing-customer recognition and usable customer/policy/servicing/app data (5.3, 7.2): MH-10/MH-12.
- Existing-customer onboarding, renewal, retention, up-sell/cross-sell triggers, lapsed-policy reactivation and referral (7.1, 7.3, 7.3a, stage 10): MH-23/MH-24.
- Eleven prepared workflow-stage descriptions and A/B/C/D comparisons (section 6): MH-20. All eleven are present; missing/merged/reordered/skipped stages and needed-versus-current are explicit.
- Seven prepared human-control assumptions, additional/fewer approvals, and AI policy/current-use questions (sections 8.6, 10.3, 11): MH-16/MH-35/MH-36. All seven gate assumptions are preserved as assumptions for validation, not imposed market rules.
- Named coordinator/respondents and material-variance treatment/readiness (Request section 4/13.2; Approach sections 3/6/7): MH-02/MH-03/MH-52.
- Software UAT criteria/sign-off refined from Base LJ-08/SI-08/MG-03 to satisfy the user's build-validation objective (MH-51). The Approach's questionnaire pilot is not represented as a software UAT requirement.

C. Consolidation and removal
- MG-03/LJ-02: shared definitions/statuses; LS-02/LS-06/OP-01: launch capacity with optional historical trends separated.
- CI-05/CR-01: permission rules and evidence; CI-06/SI-03/SI-04: exchange methods/timing; CI-06/SI-07: exchange fallback/failure handling.
- SI-01/SI-02: system inventory and authoritative record; CR-02/CR-03/SI-06: governance and location, with technical controls kept distinct.
- CO-01/CO-02: conversion evidence and linkage; CO-04/CO-06: required definitions/reports, with optional baselines and deeper analytics separated.
- Related sections cross-reference shared rules instead of requesting duplicate specifications. Intake identity is distinct from duplicate-record treatment; qualification remains distinct from prioritisation.
- LS-04 campaign-budget ownership removed: no identified platform-build dependency. Source, partner and data-quality accountability retained.
- Base Read Me claims 64 questions and refers to inventory sheets that do not exist in the actual workbook; Open Questions contains 63. Five Response Summary formulas contain #REF!. These stale references/formulas and the hidden Lists sheet are not carried forward. No new inventory tabs were added; linked response tables can be entered in the response cells.
- Every original question has a disposition in base_disposition.txt; no question was simply carried forward unexamined.

D. Classification decisions
The user's build-dependency test overrides the documents' regional-standard-change test. No baseline Critical/High/Medium label was mechanically translated into Must/Good.
- Capture fields, identity reliability, duplicate rules, route selection, ownership/handoff mechanics, advisor routing, response targets and relevant dormancy rules become Must when required by the launch scope, despite optional source labels.
- Product scope and an agreed sizing/performance envelope are Must; detailed historical volume trends, relative channel shares and performance baselines are Good.
- Base MG-04/SI-09 are split: constraints affecting initial design are Must, non-blocking roadmaps are Good. LS-07 future sources go to Good unless already a launch dependency.
- CO-04 separates required definitions/acceptance criteria from optional historical baselines/stretch ambitions. LJ-08 separates necessary acceptance examples from optional historical case studies.
- Request 10.3 keeps existing launch AI/automation dependencies in Must and its 'results if available' in Good. Optional richer segmentation, future scoring/AI, nurture learning and extra analytics are labelled refinements rather than new mandatory source requirements.
- Must answers start with scope confirmation. A documented 'none/not applicable' is valid where a capability is excluded; detailed model/channel/journey specifications are conditional. Unknown required items need an owner/date and are not treated as approved defaults.

E. Ambiguities and assumptions preserved
1. Filename/version mismatch: both DOCX filenames are v0.6_5th Nov, while both internal title lines state Draft v0.3, 4 November 2026. The exact supplied bytes were used; no newer text was inferred. The workbook flags revision confirmation at sign-off.
2. Ownership priority mismatch: Approach section 4 treats 'who changes ownership' as Must; Request 6.3 labels the handover question Good. This is explicitly flagged in MH-17; the user's build test makes the required ownership/routing answer Must.
3. Scope mismatch: the validation material defines Digital Hybrid as digitally generated leads, while the base includes non-digital sources. MH-01/MH-04 ask markets to confirm actual initial scope and flag differences; no offline-source requirement is silently imposed.
4. The separate BRD and BRD summary referenced by the DOCX files were not supplied as part of this task and are not claimed as reviewed. Only stage/definition/gate baselines actually reproduced in the supplied Request are used.
5. A/B/C/D is used for the prepared workflow/gate baselines. Structured factual questions use structured responses instead of forcing a confirmation code against a question with no proposition. D distinguishes not applicable from not done today; neither silently means unneeded at launch.
6. No market-specific rules, model, CRM, channel provider, legal framework or hosting stack were invented. Business scope and requirements remain to be supplied by each market.

Approach coverage and process-only material
- Sections 1–2: prepared baseline, comparable questions, fact/preference separation and respondent routing implemented.
- Section 3: coordinator, variance decisions, readiness and approval captured. Internal alignment, piloting the pack, sending it, clarification calls and BRD updates are process guidance, not new platform features or instructions to perform external actions. No emails were sent or dates/contacts invented.
- Section 4: all listed requirement themes covered; priority criterion deliberately replaced by the user's test, with rationale recorded.
- Section 5: suggested respondents retained per question.
- Section 6: stage/gate codes and differences, market/owner identification, and variance impact/treatment fields included. Cross-market comparison is a later consolidation activity, not an extra questionnaire sheet.
- Section 7: material effects and regional/local/exception/not-ready treatment captured in MH-03; decisions remain subject to agreement.
- Section 8: actual-versus-needed columns, explanations/examples, functional routing and conditional details address the identified interpretation and fatigue risks.

Workbook and review checks
- Exactly two visible sheets: Must Have (52 questions), Good To Have (10 questions).
- Ten base categories preserved; sequential sheet-specific IDs, category grouping, full source traceability, separate current/needed response cells.
- Frozen headers and first three identifying columns; filters, wrapped text, readable column widths, consistent base blue/teal styling, highlighted editable responses; no hidden rows/columns, extra sheets, formulas or Excel error cells.
- Opened the generated file read-only in installed Microsoft Excel; tested every question row with native AutoFit. All 62 configured row heights meet/exceed Excel's required height. No source workbook was opened for writing.
- Native Excel PDF exported for visual inspection. Selected pages reviewed; workbook is the deliverable. The wide print view spans two pages horizontally; workbook filters/frozen columns support digital completion.
- Automated checks verify source hashes, all 63 Base IDs mapped, all 40 Request numbered questions mapped, valid cross-references, unique final question wording, expected saved text, no Unicode replacement characters and exact sheet counts.

REQUEST NUMBERED-QUESTION CROSSWALK
"""
for ref, question in numbered.items():
    report += f"\n{ref} | {question}\n  -> {COVERAGE[ref]}\n"
report += """
REQUEST TABLE/NARRATIVE CROSSWALK
Section 2 response instructions -> current/needed response columns, source legend, TBC/owner/date and evidence guidance; baseline codes in MH-20/MH-36.
Section 3 definitions -> MH-21 and MH-43; Digital Hybrid/channel definitions -> MH-04/MH-06/MH-07.
Section 4 market profile -> MH-01/MH-02/MH-04/MH-47 and optional GH-03.
Section 6 eleven-stage table -> MH-20, with workflow detail in MH-05–MH-30 and MH-43–MH-46.
Section 11 seven human-control gates -> MH-36, with consent/content/scoring and change controls in their linked rows.
"""
(HERE / "source_coverage_review.txt").write_text(report, encoding="utf-8")
print(json.dumps({"request_questions_covered": len(COVERAGE), "native_excel_rows_fit": len(native),
                  "source_hashes_unchanged": True, "output_bytes": OUTPUT.stat().st_size,
                  "review": str(HERE / "source_coverage_review.txt")}, indent=2))
