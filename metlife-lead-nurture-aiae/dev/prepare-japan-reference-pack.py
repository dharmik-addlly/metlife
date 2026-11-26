#!/usr/bin/env python3
"""Rebuild the local Japan reference pack from the supplied DOCX files.

Copies originals unchanged; creates clearly labelled working samples without customer records.
Run from any directory. No network access or third-party packages required.
"""
import hashlib
import json
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'assets/documents/japan'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}
ORIGINALS = [
    ('doc-asia-brd', 'Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx', 'Asia business requirements', 'brd'),
    ('doc-validation-approach', 'Market_Validation_Approach_v0.6_5th Nov_AG.docx', 'Validation approach · internal', 'notes'),
    ('doc-validation-request', 'Market_Validation_Request_v0.6_5th Nov_AG.docx', 'Market validation questionnaire', 'brd'),
]
DISCLAIMER = ('Working sample for Japan review. Derived from the supplied draft Asia BRD, market-validation documents '
               'and the earlier local Japan POC. It is not an approved Japan operating policy, verified integration '
               'contract or record of completed market validation. No customer records are included.')
POC = 'Earlier POC: lead_nurturing/BRD_CONTEXT_PACKAGE.md; metlife_agents_backend/core/v1/services/agents/'
SAMPLES = [
    ('doc-jp-brd', 'Japan_Lead_Management_Business_Brief_SAMPLE.docx', 'Japan business brief · sample', 'brd', [
        ('Purpose and first-release scope', 'Develop the Japan Digital Hybrid lead-management workflow. The regional BRD covers acquisition through policy sale, dormant leads and existing-customer engagement. Japan must confirm which stages, products and channels belong in the first release. Partner, bancassurance and offline-only distribution are outside the stated Digital Hybrid scope.\nSource: Asia BRD §§1–2, 4–6; Market Validation Request §§5–7.'),
        ('Workflow', '1. Engage traffic and audiences.\n2. Convert traffic into an enquiry.\n3. Capture, validate and identify the lead.\n4. Qualify, segment and score.\n5. Allocate or route.\n6. Make initial contact.\n7. Conduct needs analysis and advice.\n8. Track proposal, application and policy sale.\n9. Follow up non-converted or dormant leads.\n10. Support existing-customer opportunities and retention.\n11. Measure attribution and outcomes.\nThese are business stages, not the AIAE delivery sidebar stages. Source: Asia BRD §5.'),
        ('Japan confirmation needed', 'Confirm new-prospect versus existing-customer identification, agent ownership, permitted contact, handoff criteria and application outcomes. An advisor handoff must not be counted as a policy sold. The BRD does not approve a universal score of 80, three follow-ups, a five-minute handoff SLA or a 180-day dormancy rule.\nSource: Asia BRD §§4–6, 9–12; Market Validation Request §§5–12.'),
        ('People and decisions', 'Business, distribution, servicing, data, compliance and technology respondents confirm their own areas. Humans remain accountable for advice, suitability, pricing, underwriting, eligibility, KYC and acceptance. Approved automation needs explicit limits and an escalation route.\nSource: Asia BRD §§9, 14; Market Validation Request §11.'),
        ('Measures', 'Agree definitions for lead, qualified lead, contact, appointment, application and policy sold, then the reporting period, attribution and exclusions. Capture baselines and targets when available; do not invent them.\nSource: Asia BRD §11; Market Validation Request §12.'),
    ]),
    ('doc-jp-journeys', 'Japan_Customer_Journeys_SAMPLE.docx', 'Japan journeys · sample', 'diagram', [
        ('Reference journeys', 'The earlier POC implements S1 young-professional, S2 life-event, S3 senior-labelled, S4 dormant-revival, S5 active-buyer, S6 face-to-face and S7 web-to-call/seminar routes. These are POC observations, not seven approved market segments.\n' + POC + 'rules/scenario_rules.py and graph.py.'),
        ('Identity and routing', 'The BRD asks when a person becomes identifiable and how new prospects differ from existing customers. Confirm customer identifiers, duplicate handling and ownership when an agent link, app, portal or direct channel is used. Email equality alone must not silently merge customer records.\nSource: Asia BRD §§4, 6; Market Validation Request §§5–7.'),
        ('Follow-up and revival', 'Confirm first and later message intervals, channel-specific frequency limits, quiet hours, expiry and stop conditions. Include withdrawal, customer reply, advisor ownership, completed application, policy sale and failed delivery. The earlier POC has scenario-specific configuration; no universal cadence is approved by the BRD.\nSource: Market Validation Request §8.3; earlier POC rules/scenario_rules.py.'),
        ('Scoring and handoff', 'Confirm whether Japan consumes an existing score or authorises recalculation, the scale and event inputs, qualified-lead definition, exceptions, receiving queue and acknowledgement. The earlier POC calculates configurable scores on a 0–1 scale; a score of 80 is not a regional rule.\nSource: Market Validation Request §§9.3, 10; earlier POC rules/scoring_rules.py and nodes/hitl_gates.py.'),
        ('Existing customers', 'Confirm renewal, retention, upsell, cross-sell, referral and reactivation journeys that apply to Japan, their triggering events, exclusions and permitted policy or servicing data. Do not infer that these feeds already exist.\nSource: Asia BRD §6; Market Validation Request §7.'),
    ]),
    ('doc-jp-consent', 'Japan_Contact_and_Human_Review_SAMPLE.docx', 'Contact and review rules · sample', 'policy', [
        ('Contact permission', 'Japan must identify the authoritative permission source for each purpose and channel, its values, effective time and withdrawal updates. Unknown or withdrawn permission must not authorise contact. The older POC suppresses a send when its opt_in flag is true; do not interpret the raw field as permission without its dictionary.\nSource: Asia BRD §9; Market Validation Request §8.2; earlier POC nodes/send_engine.py.'),
        ('Timing and channels', 'Confirm allowed channels, contact windows, time zone, message limits, repeat-contact rules and unsubscribe handling. The POC quiet-hours configuration is a reference setting, not Japan approval. No live Adobe or CRM connection is established by these documents.\nSource: Market Validation Request §§8.1–8.3.'),
        ('Human reviews', 'Earlier POC gates: G1 email-content review; G2 low-confidence routing and S6/S7 review; G3 dormant-campaign approval; G4 human handoff; G5 near-threshold score review. Japan must confirm which reviews remain per message, which can use pre-approved journeys and how exceptions are escalated.\nSource: Asia BRD §9; Market Validation Request §§8.4, 11; earlier POC nodes/hitl_gates.py and graph.py.'),
        ('Privacy and AI boundaries', 'Confirm allowed personal and policy data, masking, access, retention, residency, model use and audit requirements. Advice, suitability, underwriting, pricing, eligibility and policy acceptance remain under approved human and enterprise controls.\nSource: Asia BRD §§8–10; Market Validation Request §§8.5–8.6, 11.'),
    ]),
    ('doc-jp-schema', 'Japan_Data_Inventory_SAMPLE.docx', 'Data inventory · sample', 'dictionary', [
        ('Observed POC inputs', 'The local POC contains quote/newsletter, consultation, seminar and analytics workbook inputs. This inventory does not establish production access, data quality, customer identity joins or permission to use those records. No workbook customer records are copied into this pack.\nSource: earlier POC BRD_CONTEXT_PACKAGE.md and input/import code.'),
        ('Proposed business records', 'Lead, source and campaign, customer identity, purpose/channel permission, journey assignment, engagement event, qualification decision, advisor allocation, review gate, application, policy outcome and decision history. These are proposed design records derived from the BRD, not an approved physical schema.\nSource: Asia BRD §§5–7, 10; Market Validation Request §9.'),
        ('Contracts requiring confirmation', 'For each selected system record the business identifier, field meanings, source of truth, update events, permitted purpose and join keys. Confirm raw consent meanings and avoid assumed gender-code conversion. Keep advisor handoff, application submitted and policy sold as distinct outcomes.\nSource: Market Validation Request §§5.3, 9.1–9.4.'),
        ('Data availability', 'Customer, policy and servicing feeds, channel permission events, agent ownership, application decisions and policy outcomes must be validated for Japan. A listed system or draft connector is not evidence of access or connectivity.\nSource: Asia BRD §10; Market Validation Request §§7.2, 9.'),
    ]),
    ('doc-jp-uat', 'Japan_Acceptance_Cases_SAMPLE.docx', 'Acceptance examples · sample', 'tests', [
        ('Identity and permission', 'Given two enquiries with uncertain customer identity, retain both source references and hold the match for review. Given missing or withdrawn purpose/channel permission, do not queue a customer message; record the reason. Expected outcomes need Japan validation.\nSource: Asia BRD §§4, 9; Market Validation Request §§5, 8.'),
        ('Human review and handoff', 'Given content awaiting a required review, prevent sending until the authorised decision is recorded. Given an advisor handoff, record receipt separately from application and policy-sale outcomes.\nSource: Asia BRD §§5, 9; Market Validation Request §11.'),
        ('Existing customer and attribution', 'Given an approved existing-customer trigger, check permitted data and channel permission before creating the next action. Given a repeated policy-outcome event, update the outcome once and preserve its acquisition/agent attribution.\nSource: Asia BRD §§6, 10–11; Market Validation Request §§7, 9.4, 12.'),
        ('Execution evidence', 'These are proposed acceptance examples, not executed tests. Record actual results, failures, evidence links, tested version and retest results during Application Testing. Leave business UAT outcomes blank until a user performs the checks.'),
    ]),
    ('doc-jp-workshop', 'Japan_POC_Review_and_Open_Decisions_SAMPLE.docx', 'POC findings and decisions · sample', 'notes', [
        ('What the earlier POC demonstrates', 'A local LangGraph flow with identity, persona, intent, content strategy, writing, sending, scoring, handoff, dormancy and cadence steps, plus human review gates. Local records and mocked adapters do not establish production connectivity or enterprise approval.\n' + POC + 'graph.py; BRD_CONTEXT_PACKAGE.md.'),
        ('Known interpretation conflicts', 'The POC score scale is 0–1, not an agreed 80-point handoff threshold. The raw opt_in flag is used as a suppression flag in the send path. A handoff marked Converted in the POC is not evidence of policy sale. Resolve these interpretations before treating them as market rules.\n' + POC + 'rules/scoring_rules.py; nodes/send_engine.py; nodes/hitl_gates.py.'),
        ('How to answer the questionnaire', 'Confirm, correct, extend or mark not applicable. Describe current practice separately from the requested first release. Answer material workflow, contact, control and integration questions first. Baseline volumes and other optional detail can follow. The internal validation approach is for the coordinating team, not a market operating policy.\nSource: Market Validation Approach §§2–7; Market Validation Request §§1–3.'),
        ('Open decisions', 'First-release scope; entry and ownership; customer identification; available data; contact permission and limits; qualification and scoring; human gates; existing-customer triggers; application/policy outcomes; dormancy; KPI definitions; privacy and AI constraints. These belong in Clarification questions, not a separate approval checklist.'),
    ]),
]


def sections_from_docx(path):
    with ZipFile(path) as archive:
        body = ET.fromstring(archive.read('word/document.xml')).find('w:body', NS)
    sections = [{'id': 'intro', 'title': 'Document details', 'body': ''}]
    for para in body.findall('.//w:p', NS):
        text = ''.join(t.text or '' for t in para.findall('.//w:t', NS)).strip()
        if not text:
            continue
        style = para.find('w:pPr/w:pStyle', NS)
        heading = style is not None and style.get('{' + W + '}val', '').lower() == 'heading1'
        if heading:
            sections.append({'id': 's' + str(len(sections)), 'title': text, 'body': ''})
        else:
            sections[-1]['body'] += ('\n\n' if sections[-1]['body'] else '') + text
    return sections


def write_docx(path, title, sections):
    def p(text, heading=False):
        style = '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>' if heading else ''
        return '<w:p>' + style + '<w:r><w:t xml:space="preserve">' + escape(text) + '</w:t></w:r></w:p>'
    body = p(title, True) + p(DISCLAIMER)
    for heading, text in sections:
        body += p(heading, True) + ''.join(p(line) for line in text.split('\n'))
    parts = {
        '[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
        '_rels/.rels': '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        'word/document.xml': '<w:document xmlns:w="' + W + '"><w:body>' + body + '<w:sectPr/></w:body></w:document>',
        'word/styles.xml': '<w:styles xmlns:w="' + W + '"><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>',
        'word/_rels/document.xml.rels': '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
    }
    with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            # Stable ZIP timestamps make generated file hashes reproducible.
            from zipfile import ZipInfo
            info = ZipInfo(name, (2026, 11, 26, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, text.encode())


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    documents = []
    for ident, name, short, kind in ORIGINALS:
        source = ROOT.parent / name
        target = DEST / name
        shutil.copyfile(source, target)
        documents.append(dict(id=ident, name=name, short=short, kind=kind, original=True,
                              sections=sections_from_docx(source)))
    for ident, name, short, kind, sections in SAMPLES:
        target = DEST / name
        write_docx(target, short, sections)
        documents.append(dict(id=ident + '-reference', name=name, short=short, kind=kind, derived=True,
                              builtFrom=[x[0] for x in ORIGINALS],
                              sections=[dict(id='s' + str(i + 1), title=h, body=t)
                                        for i, (h, t) in enumerate(sections)], notice=DISCLAIMER))
    for doc in documents:
        data = (DEST / doc['name']).read_bytes()
        doc.update(market='JP', bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                   download='assets/documents/japan/' + doc['name'])
    output = '/* Generated by dev/prepare-japan-reference-pack.py. Originals retain supplied wording. */\n'
    output += 'window.AIAE.defineDocuments(' + json.dumps(documents, ensure_ascii=True, indent=2) + ');\n'
    (ROOT / 'assets/js/data/japan-documents.js').write_text(output)
    print(f'Prepared {len(documents)} documents in {DEST}')


if __name__ == '__main__':
    main()
