"""Publish the reviewed regional edition with the requested Version 0.1 cover."""
from pathlib import Path
from datetime import date, timedelta
from html import escape
import hashlib
import json
import shutil
import base64
import subprocess
from urllib.parse import unquote, urlsplit
from lxml import html, etree
from blueprint_executive_v01 import update_executive, CSS as EXECUTIVE_CSS
from blueprint_stakeholder_v01 import update_stakeholder, CSS as STAKEHOLDER_CSS
from blueprint_editorial_v01 import CSS as EDITORIAL_CSS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/aiae/blueprint/V0.0'
OUT = ROOT / 'docs/aiae/blueprint/V0.1'
OUT.mkdir(parents=True, exist_ok=True)
reference_files = {}
constraint_name = 'MetLife_Identity_API_Privileged_Access_Boundary.txt'
constraint_copy = OUT / 'references' / constraint_name
constraint_attachment = Path('/Users/sahilsingh/.codex/attachments/02f13fa9-4c4a-4ba0-9caa-52d7b8384a6b/Pasted text.txt')
constraint_copy.parent.mkdir(exist_ok=True)
if constraint_attachment.exists():
    shutil.copy2(constraint_attachment, constraint_copy)
assert constraint_copy.is_file(), 'The supplied MetLife identity/API/PAM constraints must remain bundled.'
reference_files[constraint_name] = {'source': str(constraint_attachment), 'copy': 'references/' + constraint_name, 'sha256': hashlib.sha256(constraint_copy.read_bytes()).hexdigest()}

# Only blueprint progress and the approximate handoff target are confirmed by
# the user. Intermediate windows are proposed planning dates, not actuals.
SCHEDULE = [
    ('Blueprint review + scope', '2026-11-06', '2026-11-20', 'work', '6–20 Nov 2026', 'M1.1–1.7 · In progress. Close feedback and agree scope, owners and acceptance approach.'),
    ('Japan inputs + prototype', '2026-11-09', '2026-11-27', 'work', '9–27 Nov 2026', 'M3.1–3.2 · Lock the reference inputs, approved samples and reviewed prototype.'),
    ('Design + protected cases', '2026-11-23', '2026-12-04', 'gate', '23 Nov–4 Dec 2026', 'M4.1–4.2 / M6.1–6.2 · Approve architecture, build plan and protected expected results.'),
    ('Platform foundation', '2026-11-30', '2026-12-14', 'work', '30 Nov–14 Dec 2026', 'M7.1 · Workspace, saved progress and verified model, tool and environment access.'),
    ('Requirements to code', '2027-01-04', '2027-01-15', 'work', '4–15 Jan 2027', 'M8.1 · Connect approved requirements to controlled code generation, review and traceability.'),
    ('Checks + development proof', '2027-01-11', '2027-01-22', 'work', '11–22 Jan 2027', 'M9.1–9.4 · Run protected tests, security and quality checks; save candidate evidence.'),
    ('Japan POC build + tests', '2027-01-18', '2027-01-29', 'work', '18–29 Jan 2027', 'M10.1–10.2 · Generate the scoped POC and compare behavior with the approved Japan reference.'),
    ('Controlled change + fixes', '2027-01-25', '2027-02-05', 'work', '25 Jan–5 Feb 2027', 'M11.1–12.2 / M9.6 · Demonstrate an approved change and synthetic proposal; fix defects and rerun affected tests.'),
    ('Platform + Japan review', '2027-02-01', '2027-02-05', 'gate', '1–5 Feb 2027', 'M9.5 / M9.7 / M13.1–13.2 · Review platform results and Japan-reference evidence; record findings and readiness decisions.'),
    ('Final regression + handoff pack', '2027-02-08', '2027-02-12', 'work', '8–12 Feb 2027', 'Close blocking findings, rerun regression and prepare the exact candidate, evidence, documentation and knowledge transfer.'),
    ('AIAE handoff target', '2027-02-15', '2027-02-15', 'target', 'Around 15 Feb 2027', 'Hand off AIAE and the scoped POC candidate with evidence, known limits and an open PR. MetLife leads formal validation and decides final acceptance.'),
]

def table(headers, rows):
    return '<table><thead><tr>' + ''.join(f'<th>{escape(x)}</th>' for x in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{escape(x)}</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table>'

def replace_content(document, sid, markup):
    body = document.get_element_by_id(sid).xpath('./div[contains(@class,"content")]')[0]
    body.clear()
    body.set('class', 'content regional-copy')
    for part in html.fragments_fromstring(markup):
        body.append(part)

def gantt():
    start, end = date(2026, 11, 2), date(2027, 2, 22)
    def x(day):
        return 230 + (day-start).days / (end-start).days * 452
    chart = ['<svg class="regional-gantt" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 560" role="img" aria-label="Proposed AIAE schedule from November 2026 to handoff around 15 February 2027"><title>Blueprint in progress; AIAE handoff target around 15 February 2027</title>']
    for day, label in [(start,'Nov 2026'),(date(2026,12,1),'Dec'),(date(2027,1,1),'Jan 2027'),(date(2027,2,1),'Feb')]:
        chart.append(f'<text x="{x(day)+2}" y="24" class="gantt-month">{label}</text>')
    for offset in range(0, (end-start).days+1, 7):
        day = start + timedelta(days=offset)
        chart.append(f'<text x="{x(day)}" y="52" text-anchor="middle" class="gantt-week">{day.day}</text><path d="M{x(day)} 64V470" stroke="#edf4f8"/>')
    shade_start, shade_end = x(date(2026,12,15)), x(date(2027,1,4))
    chart.append(f'<rect x="{shade_start}" y="64" width="{shade_end-shade_start}" height="406" fill="#fff0cf" opacity=".75"/>')
    for i,(label,begin,finish,kind,_,_) in enumerate(SCHEDULE):
        y = 85+i*35
        a,b = x(date.fromisoformat(begin)),x(date.fromisoformat(finish))
        color = '#248567' if kind=='target' else '#b77913' if kind=='gate' else '#087abd'
        chart.append(f'<text x="0" y="{y+8}" class="gantt-label">{escape(label)}</text><path d="M0 {y+23}H690" stroke="#e1ebf0"/>')
        if begin==finish:
            chart.append(f'<path d="M{a} {y-6}l8 8-8 8-8-8Z" fill="{color}"/><text x="{a-12}" y="{y+8}" text-anchor="end" class="gantt-week">15 Feb</text>')
        else:
            chart.append(f'<rect x="{a}" y="{y-5}" width="{b-a}" height="15" rx="3" fill="{color}"/>')
            if i in (0, 1, 2, 3, 8, 9):
                chart.append(f'<path d="M{b} {y-6}l8 8-8 8-8-8Z" fill="#b77913" stroke="white" stroke-width="1"/>')
    now = x(date(2026,11,6))
    chart.append(f'<path d="M{now} 64V470" stroke="#103f59" stroke-dasharray="4 4"/><text x="230" y="496" class="gantt-week">Status: 6 Nov 2026 · blueprint in progress</text>')
    for lx,color,label in [(0,'#087abd','Planned work'),(180,'#b77913','Exit review / decision'),(400,'#248567','Approximate handoff')]:
        chart.append(f'<rect x="{lx}" y="524" width="12" height="10" fill="{color}"/><text x="{lx+20}" y="534" class="gantt-week">{label}</text>')
    return ''.join(chart)+'</svg>'

def update_schedule(document):
    replace_content(document, 'baseline-25', '<p class="story-kicker">Revised plan · November 2026 to February 2027</p><h1>10 Milestones</h1><h2>10.1 Updated regional Gantt chart</h2><p><b>Blueprint: in progress. AIAE handoff: around 15 February 2027.</b> Intermediate windows are proposed and depend on approved inputs, access and reviewer availability.</p><figure class="gantt-publication">'+gantt()+'<figcaption>Bars show proposed work windows, not completion. Shading marks a planning allowance from 15 December to 3 January; confirm holiday and reviewer coverage.</figcaption></figure><div class="ownership-rules"><article><b>November–December</b><span>Close blueprint feedback, agree the Japan reference and prepare the platform foundation.</span></article><article><b>January–early February</b><span>Build, test, compare results, resolve findings and prepare the handoff package.</span></article><article><b>Around 15 February</b><span>AIAE handoff target. MetLife formal testing and final acceptance dates remain to be agreed.</span></article></div><div class="note"><b>Planning basis</b><p>This replaces the inherited September–January milestone dates. Blueprint work is in progress and handoff is targeted around 15 February 2027. Delivery owners must confirm capacity, dependencies and the intervening windows.</p></div>')
    replace_content(document, 'baseline-26', '<h1>10.2 Blueprint and build milestones</h1><p>Current status as of 6 November 2026: the blueprint is still being developed. The following proposed sequence works towards AIAE handoff around 15 February 2027.</p>'+table(['Proposed window','Milestone and exit evidence'],[(r[4],r[5]) for r in SCHEDULE[:6]])+'<h2>10.3 Conditions before commitment</h2><p>Confirm approved scope, Japan inputs, protected cases, named reviewers, budget and verified model/tool and environment access before dependent work starts. Parallel work may proceed only with its own inputs and permissions.</p><div class="note"><b>Year-end planning allowance</b><p>The plan avoids required approval gates from 15 December to 3 January and resumes scheduled build work on 4 January. This is a planning allowance, not a confirmed shutdown. Any work during that period needs confirmed staff and reviewer coverage.</p></div>')
    replace_content(document, 'baseline-27', '<h1>10.4 Validation and handoff milestones</h1><p>These proposed windows include comparison with the Japan reference, controlled changes, fixes and final regression. No test result or acceptance is assumed complete.</p>'+table(['Proposed window','Milestone and exit evidence'],[(r[4],r[5]) for r in SCHEDULE[6:]])+'<h2>10.5 Handoff decision</h2><p><b>Target: around 15 February 2027.</b> Addlly prepares the AIAE platform and scoped POC candidate, versioned code/configuration, test and review evidence, defects and limitations, operating notes and knowledge transfer. MetLife reviews readiness and records the decision for the exact version.</p><div class="note"><b>Handoff and acceptance are separate</b><p>MetLife leads formal SIT/QA/UAT and decides final POC acceptance. Those dates remain to be agreed. Blocking findings or missing dependencies require a revised handoff forecast; a calendar target cannot waive a required check.</p></div>')
    readiness = document.get_element_by_id('v22-schedule').xpath('./div[contains(@class,"content")]/p')[0]
    readiness.text = 'The revised planning target is AIAE handoff around 15 February 2027. Blueprint work is in progress. Intermediate milestone windows are proposed; owners must confirm access, inputs, capacity and approvals before committing dependent dates.'
    handoff = document.get_element_by_id('baseline-28').xpath('./div[contains(@class,"content")]/p')[0]
    handoff.text = 'AIAE handoff is targeted for around 15 February 2027, subject to readiness. The package includes the platform and versioned POC candidate with one open, unmerged development-to-main PR. MetLife leads formal SIT, QA and UAT; applicable corrections return to AIAE, and final POC acceptance follows required UAT passes.'


COVER = '''<div class="regional-cover cover-v01">
<div class="cover-hero">
<p class="cover-kicker">AI-first Adaptive Engineering</p>
<h1>AIAE<span>Lead Management<br>Platform</span></h1>
<p class="cover-explain">AIAE uses MetLife’s approved lead management business context, end-to-end processes, business rules and scope boundaries to guide development. It turns approved requirements into a working POC through design, code generation, review and testing, with human oversight.</p>
</div>
<div class="cover-path" aria-label="MetLife requirements pass through AIAE engineering to generate the Japan POC">
<p>From business requirements to a testable application</p>
<ol><li><span>01</span><b>MetLife<br>requirements</b></li><li><span>02</span><b>AIAE<br>engineering</b></li><li><span>03</span><b>Japan<br>POC</b></li></ol>
</div>
<section class="cover-validation"><h2>Validating AIAE with the Japan POC</h2>
<p>AIAE will recreate the agreed Japan lead-nurturing POC and test it against the approved reference using synthetic or approved sample data.</p>
<p>MetLife will review the application and test evidence, lead formal validation and decide acceptance.</p></section>
<div class="cover-meta"><div><span>Version</span><b>0.1</b></div><div><span>Date</span><b><time datetime="2026-11-05">5 November<br>2026</time></b></div><div><span>Prepared by</span><b>Addlly AI</b></div><div><span>Prepared for</span><b>MetLife Asia</b></div></div>
<div class="cover-stripe" aria-hidden="true"><i></i><i></i><i></i></div>
</div>'''

CSS = '''
html body #document #baseline-1{padding:0!important}
html body #document #baseline-1>.ph{display:flex!important;top:6mm!important;height:12mm!important;z-index:2;background:#fff}
html body #document #baseline-1>.content{height:297mm!important;padding-top:23mm!important;box-sizing:border-box!important}
html body #document #baseline-1 .cover-v01{padding:0!important;height:274mm;display:grid;grid-template-rows:115mm 45mm 71mm 40.5mm 2.5mm;background:#fff!important}
html body #document #baseline-1 .cover-hero{padding:9mm 17mm 0!important;background:#fff!important}
html body #document #baseline-1 .cover-kicker{font-size:9pt!important;line-height:1.3!important;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:#087abd!important;margin:0 0 5mm!important}
html body #document #baseline-1 .cover-v01 h1{color:#087abd!important;font-size:54pt!important;line-height:1.05!important;letter-spacing:-.04em!important;margin:0 0 6mm!important}
html body #document #baseline-1 .cover-v01 h1 span{display:block;color:#103f59!important;font-size:32pt!important;line-height:1.14!important;letter-spacing:-.025em!important;margin-top:3mm}
html body #document #baseline-1 .cover-v01 .cover-explain{color:#345a70!important;font-size:12pt!important;line-height:1.5!important;margin:0!important;max-width:none}
html body #document #baseline-1 .cover-path{margin:0 17mm;padding:5mm 6mm;background:#103f59;color:#fff;align-self:start}
html body #document #baseline-1 .cover-path>p{font-size:9pt!important;line-height:1.3!important;color:#a3e3df!important;margin:0 0 5mm!important}
html body #document #baseline-1 .cover-path ol{display:grid;grid-template-columns:1fr 1.1fr .8fr;gap:7mm;list-style:none;margin:0!important;padding:0!important}
html body #document #baseline-1 .cover-path li{display:flex;align-items:center;gap:3mm;position:relative;margin:0!important;padding:0!important}
html body #document #baseline-1 .cover-path li:not(:last-child):after{content:'→';position:absolute;right:-5mm;top:2mm;color:#79d9d1;font-size:16pt}
html body #document #baseline-1 .cover-path li>span{display:flex;align-items:center;justify-content:center;width:8mm;height:8mm;flex-shrink:0;border:1px solid #79d9d1;border-radius:50%;color:#79d9d1;font-size:9pt}
html body #document #baseline-1 .cover-path b{font-size:12pt!important;line-height:1.25!important;font-weight:650;color:#fff}
html body #document #baseline-1 .cover-validation{background:#fff;border:0;border-top:1mm solid #168a87;padding:6mm 0 0!important;margin:0 17mm!important}
html body #document #baseline-1 .cover-validation h2{color:#103f59!important;font-size:16pt!important;line-height:1.25!important;margin:0 0 4mm!important}
html body #document #baseline-1 .cover-validation p{color:#345a70!important;font-size:12pt!important;line-height:1.5!important;margin:0 0 4mm!important}
html body #document #baseline-1 .cover-meta{display:grid;grid-template-columns:.8fr 1.15fr 1.15fr 1.25fr;padding:7mm 17mm!important;background:#fff}
html body #document #baseline-1 .cover-meta>div{padding:0 4mm;border-left:1px solid #cbdde7}
html body #document #baseline-1 .cover-meta>div:first-child{padding-left:0;border-left:0}
html body #document #baseline-1 .cover-meta span{display:block;color:#57778b;font-size:9pt!important;text-transform:uppercase;line-height:1.4!important;margin-bottom:2mm}
html body #document #baseline-1 .cover-meta b{display:block;color:#103f59;font-size:11pt!important;line-height:1.45!important}
html body #document #baseline-1 .cover-stripe{display:grid;grid-template-columns:65% 23% 12%}
.cover-stripe i:nth-child(1){background:#087abd}.cover-stripe i:nth-child(2){background:#25b4ac}.cover-stripe i:nth-child(3){background:#a0c854}
html body #document>.page:not(#baseline-1)::after{content:"";position:absolute;left:0;right:0;bottom:0;height:2.5mm;background:linear-gradient(90deg,#087abd 0% 65%,#25b4ac 65% 88%,#a0c854 88% 100%);pointer-events:none;z-index:2;print-color-adjust:exact;-webkit-print-color-adjust:exact}
'''

for source_name in ['AIAE_Regional_Platform_Blueprint_V0.0.html', 'AIAE_Blueprint_V0.0_Executive_Summary.html']:
    original = (SOURCE / source_name).read_text()
    document = html.fromstring(original.replace('V0.0', 'V0.1').replace('Version 0.0', 'Version 0.1').replace('v0.0 · this edition', 'v0.1 · this edition'))
    is_blueprint = source_name.startswith('AIAE_Regional')
    document.xpath('//title')[0].text = 'AIAE Lead Management Platform · ' + ('Blueprint · Version 0.1' if is_blueprint else 'Executive Summary · Version 0.1')
    if is_blueprint:
        cover = document.get_element_by_id('baseline-1')
        body = cover.xpath('./div[contains(@class,"content")]')[0]
        body.clear()
        body.set('class', 'content regional-copy')
        body.append(html.fromstring(COVER))
        header = cover.xpath('./header')[0]
        label = html.Element('span')
        header.insert(1, label)
        update_schedule(document)
    update_executive(document)
    update_stakeholder(document, is_blueprint)
    if not is_blueprint:
        document.get_element_by_id('baseline-3').xpath('.//p[@class="story-kicker"]')[0].text = 'Executive summary · Version 0.1 · 10 November 2026'
    style = html.Element('style')
    style.text = "@font-face{font-family:Inter;src:url('assets/InterVariable.woff2') format('woff2');font-weight:100 900;font-style:normal;font-display:block;}\n" + CSS + EXECUTIVE_CSS + STAKEHOLDER_CSS + EDITORIAL_CSS
    document.xpath('//body')[0].append(style)
    for script in document.xpath('//script'):
        if script.text and 'const target = targetFor(id);' in script.text:
            script.text = script.text.replace('const target = targetFor(id);', "const anchor = targetFor(id);\n    const target = anchor?.classList.contains('reference-anchor') ? anchor.closest('section.page') : anchor;")
    # Keep cited files with the publication so links do not depend on this Mac's
    # workspace path. Source originals are copied byte-for-byte, never edited.
    for link in document.xpath('//a[@href]'):
        url = urlsplit(link.get('href'))
        if url.scheme or not url.path:
            continue
        source_file = (OUT / unquote(url.path)).resolve()
        if source_file.is_file() and not source_file.is_relative_to(OUT):
            destination = OUT / 'references' / source_file.name
            destination.parent.mkdir(exist_ok=True)
            digest = hashlib.sha256(source_file.read_bytes()).hexdigest()
            if destination.name in reference_files:
                assert reference_files[destination.name]['sha256'] == digest
            shutil.copy2(source_file, destination)
            link.set('href', 'references/' + destination.name + ('#' + url.fragment if url.fragment else ''))
            reference_files[destination.name] = {'source': str(source_file.relative_to(ROOT)), 'copy': str(destination.relative_to(OUT)), 'sha256': digest}
    (OUT / source_name.replace('V0.0', 'V0.1')).write_text(html.tostring(document, encoding='unicode', doctype='<!doctype html>'))

shutil.copytree(SOURCE / 'assets', OUT / 'assets', dirs_exist_ok=True)
# Keep the linked vector architecture consistent with the current POC boundary.
architecture = OUT / 'assets/AIAE_Regional_Architecture_Detail.svg'
diagram = etree.parse(str(architecture))
labels = {
    'AIAE Lead Nurturing Platform': 'AIAE Lead Management Platform',
    'Each market builds locally · separate regional AIAE instances': 'Reusable platform · one approved regional pilot installation',
    'By stage: source intake → context acceptance → BRD approval → design/build → POC acceptance': 'Source intake → approved requirements → design/build → handoff → MetLife acceptance',
    'METLIFE ENTERPRISE DELIVERY · OUTSIDE AIAE': 'METLIFE TEST AND RELEASE AUTHORITY',
    'MetLife owns pipeline configuration, credentials, approvals, deployment and operations.': 'MetLife owns test access and approvals. Production activation is separately authorized.',
    'METLIFE-LED SIT, UAT & ACCEPTANCE · SEPARATE ENVIRONMENT': 'METLIFE FORMAL QA/UAT & ACCEPTANCE · APPROVED TEST ENVIRONMENT',
    'Connect test systems': 'Prepare mock contracts',
    'SIT + security': 'Technical QA + security',
    'Interfaces + enterprise controls': 'Platform services + mock interfaces',
    'MetLife owns test systems, credentials and acceptance.': 'MetLife owns formal testing and acceptance; live market integration requires separate scope.',
    'Context first; approved basis': 'Accept context first;',
    'then BRD + requirements.': 'then BRD + rules.',
}
for element in diagram.xpath('//*[local-name()="text"]'):
    if element.text in labels:
        element.text = labels[element.text]
    element.set('font-family', 'Inter,Arial,sans-serif')
# Explicit enterprise trust boundaries supplement the existing engineering lanes.
svg = diagram.getroot()
svg.set('height', '1860')
svg.set('viewBox', '0 0 3000 1860')
svg.set('aria-label', 'Regional AIAE engineering and MetLife validation with explicit APIM enterprise API and CyberArk privileged QA/PROD trust boundaries')
ns = '{http://www.w3.org/2000/svg}'
for y, color, fill, lines in [
    (1610, '#087abd', '#edf6fa', [
        'DEV ENTERPRISE API TRUST BOUNDARY · Entra ID and approved functional access',
        'Authenticated developer → AIAE → approved route → APIM → approved MetLife APIs. No direct-call bypass where APIM is required.',
        'GitHub / JFrog / ticketing routes and dedicated/delegated AIAE identity remain open; these services are not assumed behind APIM.',
    ]),
    (1720, '#d99722', '#fffaf0', [
        'QA / PROD PRIVILEGED ACCESS TRUST BOUNDARY · MetLife approval and CyberArk PAM',
        'Approved change + evidence → MetLife approval → CyberArk → controlled remote execution / jump environment.',
        'No permanent developer access or assumed CyberArk API. AIAE automation requires approval; production remains separate scope.',
    ]),
]:
    group = etree.SubElement(svg, ns + 'g', {'data-enterprise-boundary': 'APIM' if y == 1610 else 'CyberArk'})
    etree.SubElement(group, ns + 'rect', x='42', y=str(y), width='2916', height='94', rx='8', fill=fill, stroke=color, **{'stroke-width': '2'})
    for i, line in enumerate(lines):
        text = etree.SubElement(group, ns + 'text', x='68', y=str(y + 26 + i * 28), fill='#103f59', **{'font-family': 'Inter,Arial,sans-serif', 'font-size': '22', 'font-weight': '700' if i == 0 else '400'})
        text.text = line
audit_note = etree.SubElement(svg, ns + 'text', x='68', y='1844', fill='#103f59', **{'font-family': 'Inter,Arial,sans-serif', 'font-size': '21'})
audit_note.text = 'Required audit linkage: run / task → developer → executing identity → API / system action → approval → PAM session where applicable. Correlation design remains open.'
font_data = base64.b64encode((OUT / 'assets/InterVariable.woff2').read_bytes()).decode()
font_style = etree.SubElement(diagram.getroot().find('{http://www.w3.org/2000/svg}defs'), '{http://www.w3.org/2000/svg}style')
font_style.text = "@font-face{font-family:Inter;src:url('data:font/woff2;base64," + font_data + "') format('woff2');font-weight:100 900;}"
architecture.write_bytes(etree.tostring(diagram, encoding='utf-8', xml_declaration=True))
shutil.copy2(SOURCE / 'AIAE_Agent_Guardrails_and_Evaluation_Guide.html', OUT)
manifest = json.loads((SOURCE / 'source_manifest.json').read_text())
manifest['edition'] = '0.1'
manifest['publication_review_date'] = '2026-11-10'
manifest['navigation'] = 'Executive summary on page 3, before three grouped contents pages generated from actual section headings: business/development, controls/delivery and appendices. All primary sections and parent headings are indexed, with the 28 roles covered by Appendix A’s role index. Stable anchors retained after renumbering.'
manifest['revision'] = '10 November 2026 content and navigation review: approved business-context cover wording; executive summary connects MetLife’s regional business objective to the planned AIAE engineering workflow; Japan validation shown as AIAE recreates, MetLife evaluates and MetLife decides, with handover explicitly for review; human oversight, formal validation and production exclusions retained; clarified MetLife process, stakeholder uploads and Context Package, Japan test examples and coding-tool responsibilities across pages 7–14; aligned the companion summary; three grouped contents pages generated from exact headings; sequential section numbering and stable anchors retained. Whole-document editorial finish applies the accepted executive design typography and palette across 150 pages, including a white cover with a requirements-to-engineering-to-Japan-POC flow; repeated continuation introductions removed; clearer purpose headings, readable tables, agent purpose panels, spacing-only compression for dense pages, corrected development/main merge wording and an alphabetical glossary. Two packages, Japan J0/J1, source integrity, controls and technical contracts retained.'
manifest['enterprise_access_constraints'] = {'source': 'references/' + constraint_name, 'sha256': reference_files[constraint_name]['sha256'], 'status': 'Confirmed supplied MetLife constraints; integration and implementation evidence not implied.', 'open_decisions': ['IAM-01', 'IAM-02', 'API-01', 'AUD-01', 'PAM-01', 'OPS-01']}
manifest['executive_summary'] = 'Six-page summary with the business problem, AIAE delivery and reviewed improvement, then ownership and acceptance, business journey, approved context, example and validation. Detailed material follows its relevant chapter in the main blueprint; future-only sections remain explicitly labelled.'
manifest['approval_status'] = 'Review draft; named approvals, Japan baseline, staffing, approved estimate and execution evidence remain open until supplied by their owners.'
manifest['section_review'] = 'Executive summary moved to page 3 ahead of contents. Lifecycle stages separate required work from decision owners and outputs. Evidence-led proposals reuse the controlled-change route. Development testing, candidate transfer and formal validation have distinct purposes. Appendix E now runs continuously from E.1 to E.16 with updated cross-references. Review effort appears once in E.11; Section 7.1 retains approval windows and escalation. Guardrail reading tables pair each control with its enforcement point. Required controls, stages and evidence status are retained.'
manifest['business_source_files'] = [{ 'file': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'approval': 'Source owner must confirm authoritative version before baseline use' } for p in ROOT.glob('*v0.6*AG.docx')]
manifest['schedule'] = {'status_date': '2026-11-10', 'blueprint_status': 'in progress', 'approximate_aiae_handoff': '2027-02-15', 'intermediate_windows': 'proposed; owner confirmation required', 'milestones': [{'name': r[0], 'start': r[1], 'finish': r[2], 'evidence': r[5]} for r in SCHEDULE]}
manifest['previous_edition'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCE.glob('*.html')}
manifest['publication_assets'] = {'font': 'InterVariable.woff2', 'source': 'https://github.com/rsms/inter', 'license': 'assets/Inter-LICENSE.txt', 'sha256': hashlib.sha256((OUT / 'assets/InterVariable.woff2').read_bytes()).hexdigest()}
manifest['bundled_references'] = list(reference_files.values())
(OUT / 'source_manifest.json').write_text(json.dumps(manifest, indent=2))
subprocess.run(['node', str(ROOT / 'scripts/balance_blueprint_layout.cjs'), str(OUT)], check=True)
print(OUT)
