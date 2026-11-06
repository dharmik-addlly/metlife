"""Build the page-preserving V0.1 HTML edition of the AIAE blueprint.

The original fixed-layout design is retained as selectable SVG on each page.
V0.1 business-context material is authored as HTML in unused page space, so
the established scope tables, section numbers, contents and footer numbers stay
on their original pages.
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/aiae/blueprint/V0/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Deduplicated.pdf"
OUTPUT = ROOT / "docs/aiae/blueprint/V0.1/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0.1.html"
SUMMARY_SOURCE = ROOT / "docs/aiae/blueprint/V0/AIAE_Blueprint_V0_Executive_Summary.html"
SUMMARY_OUTPUT = ROOT / "docs/aiae/blueprint/V0.1/AIAE_Blueprint_V0.1_Executive_Summary.html"
PAGE_HEIGHT = 841.92


def panel(title: str, body: str, *, kind: str = "") -> str:
    return f'<aside class="update-panel {kind}"><h3>{title}</h3>{body}</aside>'


UPDATES: dict[int, tuple[float, str]] = {
    2: (455, panel("Version 0.1 · business-context alignment", """
      <p>The draft Asia Digital Hybrid business-process view describes the wider lead-management journey. V0.1 connects that context to AIAE's existing discovery, generation, test and handoff work. It does not extend the current POC scope, authorize live integration or claim an implemented capability.</p>
      <p class="fine">Market practice, data access, channel rules and local variations remain assumptions until the relevant MetLife owners validate and approve them.</p>
    """)),
    4: (550, panel("V0.1 reading path", """
      <div class="link-grid">
        <a href="#page-5">Business purpose · 5</a><a href="#page-20">Eleven-stage reference · 20</a>
        <a href="#page-16">Scope interpretation · 16</a><a href="#page-45">Context Package · 45</a>
        <a href="#page-48">Input roles · 48</a><a href="#page-60">What the POC proves · 60</a>
        <a href="#page-87">Agents and capabilities · 87</a><a href="#page-127">Worked example · 127</a>
      </div>
      <p class="fine">The original section, appendix and page numbering remains valid. These additions explain business context inside the established delivery boundary.</p>
    """)),
    5: (570, panel("The business purpose behind this engineering pilot", """
      <div class="two-col">
        <div><strong>Draft Asia business journey</strong><p>Digital interest becomes an identified lead, progresses through engagement and advice to policy sale, and continues through nurture for non-converted prospects and existing customers.</p></div>
        <div><strong>AIAE responsibility</strong><p>Understand the supplied context, clarify gaps relevant to the approved use case, generate and test the scoped POC, then hand the exact candidate and evidence to MetLife.</p></div>
      </div>
      <p class="fine">The eleven business stages are a reference for interpreting requirements. Section 2 remains the authority for what this pilot delivers.</p>
    """)),
    16: (390, panel("Scope interpretation for the Asia process", """
      <div class="three-col">
        <div><strong>Business context</strong><p>Use the Asia journey to identify the actor, state, trigger, decision and intended outcome of the selected behavior.</p></div>
        <div><strong>Current POC</strong><p>Implement only approved behavior inside the Japan-reference baseline and the Section 2 scope tables.</p></div>
        <div><strong>Later market work</strong><p>Local channels, systems, data and operating rules need separate validation, approval and integration.</p></div>
      </div>
      <p class="fine">A process stage in the draft regional view is not, by itself, a POC feature request or a claim that AIAE has implemented it.</p>
    """)),
    20: (445, panel("Eleven-stage business reference · interpretation, not build scope", """
      <div class="stage-grid">
        <div><b>01</b><span><strong>Traffic and audience</strong> Source, campaign context, approved content.</span></div>
        <div><b>02</b><span><strong>Traffic to lead</strong> Identity capture and consent point.</span></div>
        <div><b>03</b><span><strong>Capture and identity</strong> Fields, duplicates, uncertainty, new or existing.</span></div>
        <div><b>04</b><span><strong>Qualification</strong> Approved status, priority and any supplied score.</span></div>
        <div><b>05</b><span><strong>Allocation</strong> Relationship owner, digital path, handoff and response.</span></div>
        <div><b>06</b><span><strong>Engagement</strong> Channel, timing, permission, content and history.</span></div>
        <div><b>07</b><span><strong>Needs and advice</strong> Advisor context; regulated decisions stay with their owner.</span></div>
        <div><b>08</b><span><strong>Proposal to sale</strong> Progression, stalled states and successful outcome.</span></div>
        <div><b>09</b><span><strong>Non-converted nurture</strong> Consent, re-entry, recycling and retirement.</span></div>
        <div><b>10</b><span><strong>Post-sale nurture</strong> Purpose-limited customer data and lifecycle triggers.</span></div>
        <div><b>11</b><span><strong>Measure and learn</strong> Attribution, outcome evidence and approved change.</span></div>
      </div>
      <p class="fine">The Asia view is draft and market-dependent. One stage can yield multiple requirements; many stages may be outside the selected POC behavior.</p>
    """, kind="stage-panel")),
    42: (590, panel("A business rule becomes a controlled task", """
      <p>Before scheduling code, bind the task to a source finding and approved requirement. Record the lead state and trigger, actor or owner, permitted action, expected result, exception path and linked test. A missing answer about an unrelated Asia stage does not stop an independent approved task.</p>
      <p class="fine">The task may proceed only within the existing source, policy, environment and approval gates shown above.</p>
    """)),
    45: (595, panel("What AIAE extracts into the Context Package", """
      <div class="field-grid">
        <span>Business objective and relevant journey</span><span>Actors and accountable owners</span><span>Entry conditions, triggers and outputs</span>
        <span>Lead/customer states and transitions</span><span>Rules, exceptions and exclusions</span><span>Available data and missing facts</span>
        <span>Human decisions and contact controls</span><span>Expected outcomes and acceptance evidence</span><span>Source and version for every finding</span>
      </div>
      <p class="fine">Keep an assumption marked as an assumption. Clarify only gaps that affect scoped requirements or tests.</p>
    """)),
    48: (560, panel("How the business inputs feed the existing workflow", """
      <table class="mini-table"><tbody>
        <tr><th>Regional process context</th><td>Draft process terms, stages, actors, capability intent and assumed outcomes; not confirmed market practice.</td></tr>
        <tr><th>Market Validation Approach</th><td>Explains which regional assumptions need market confirmation and how material variations are identified.</td></tr>
        <tr><th>Market Validation Request</th><td>Provides relevant clarification topics and, only when returned, completed market answers.</td></tr>
        <tr><th>Japan reference</th><td>Approved, version-locked behavior, synthetic fixtures and expected results for the selected POC validation.</td></tr>
        <tr><th>This blueprint</th><td>Delivery scope, engineering workflow, controls, evidence and MetLife decision authority.</td></tr>
      </tbody></table>
      <p class="fine">The validation documents do not create a questionnaire product or require AIAE to run a five-market validation programme.</p>
    """)),
    60: (610, panel("Engineering proof and business outcomes are different measures", """
      <p><strong>Current POC evidence:</strong> correct source interpretation, approved rules and scope, working candidate behavior, Japan-reference comparison, negative and recovery tests, traceability, human effort, elapsed time and cost.</p>
      <p><strong>Later business evidence:</strong> conversion, cross-sell and other uplift claims require an approved outcome source, population, baseline, observation window and attribution method. A synthetic pass cannot establish live improvement.</p>
    """)),
    74: (620, panel("Trace one approved behavior through the handoff", """
      <div class="trace"><span>Source finding</span><i>→</i><span>Requirement ID</span><i>→</i><span>Design and state rule</span><i>→</i><span>Task and commit</span><i>→</i><span>Case and actual result</span><i>→</i><span>Candidate hash and human decision</span></div>
      <p class="fine">The package identifies the source version and any unresolved limitation. A missing link prevents a claim that the exact candidate satisfies that rule.</p>
    """)),
    84: (505, panel("What a successful AIAE delivery demonstrates", """
      <div class="check-grid">
        <span>Correct understanding of relevant supplied context</span><span>Preservation of approved business rules and scope</span>
        <span>Design and working POC behavior for the selected use case</span><span>Match to locked Japan-reference expectations</span>
        <span>Passed required control, failure and recovery cases</span><span>Requirement-to-result traceability for the exact version</span>
        <span>Recorded human effort, elapsed time and cost</span><span>Named MetLife decision on candidate handoff</span>
      </div>
      <p class="fine">This is engineering and selected-behavior evidence. It does not prove market conversion, cross-sell uplift or production readiness.</p>
    """)),
    87: (600, panel("Business capability is not an AIAE agent", """
      <p>Scoring, routing, nurture and advisor support are possible <strong>application capabilities</strong>. Source Intake, Discovery, Design, Coding, Review and Test are <strong>engineering roles</strong> that build only the approved subset.</p>
      <div class="role-line"><span>Discover · preserve owners and rules</span><span>Design · express states and contracts</span><span>Build · implement scoped behavior</span><span>Test · verify results and failures</span></div>
      <p class="fine">The eleven-stage business process does not imply eleven new agents or eleven current POC features.</p>
    """)),
    90: (685, panel("Business distinctions to preserve", """
      <p>A dormant prospect and a lapsed policyholder may have different data, purpose and re-contact rules. An agent-led lead may already have a relationship owner. Record these as separate facts or open questions before mapping fields or handoff logic.</p>
    """, kind="small-panel")),
    93: (700, panel("Test-design input", """
      <p>Use the approved trigger, state, owner, permission and expected outcome to define positive, denied, ambiguous, duplicate and retry cases. Keep each case linked to its source and requirement.</p>
    """, kind="small-panel")),
    96: (675, panel("State and ownership design", """
      <p>Represent a prospect, an existing customer and an unresolved identity distinctly where the approved use case needs them. Preserve source, permission and owner versions; do not merge people or assign an advisor by inference.</p>
    """, kind="small-panel")),
    100: (675, panel("Backend implementation boundary", """
      <p>Enforce only approved transitions and route decisions. Recheck permission before simulated contact, hold ambiguous identity, preserve one handoff owner, and make retries idempotent.</p>
    """, kind="small-panel")),
    105: (685, panel("Purpose-limited data use", """
      <p>Existing-customer policy or servicing fields are available to a generated flow only when the approved purpose and test fixture allow them. Denied fields and unapproved routes must fail safely.</p>
    """, kind="small-panel")),
    118: (555, panel("Applicability of reference examples", """
      <p>The bank-partner wording in R01 and the contact-hour and weekly-cap examples in R02 are not universal MetLife rules. Apply a value or source only when the selected reference and named owners approve it.</p>
      <p class="fine">The draft regional Digital Hybrid view excludes partner and bancassurance sources. Whether the India BRV bank-referral route is an approved specific exception remains a clarification, not an assumption to code.</p>
    """)),
    127: (600, panel("Worked example · a non-converted lead becomes eligible again", """
      <div class="step-grid">
        <span><b>01 Understand</b> Source states trigger, lead state, permission, owner and intended outcome.</span>
        <span><b>02 Clarify</b> Resolve the relevant gaps and approve the exact requirement and acceptance rule.</span>
        <span><b>03 Design</b> Specify hold, eligible, queued and contacted transitions with mock interfaces.</span>
        <span><b>04 Build</b> Generate only the approved behavior on a controlled branch.</span>
      </div>
      <p class="fine">Use this pattern only if the approved Japan-reference baseline includes the behavior; otherwise it remains an illustrative later case.</p>
    """)),
    128: (635, panel("Worked example · prove the behavior with cases", """
      <p>Run synthetic cases for permitted re-engagement, withdrawn consent, missing information, duplicate events and retry after uncertain delivery. Save expected and actual outcomes, the requirement ID, fixture and candidate version. Any denied case that contacts a lead is a failure.</p>
      <p class="fine">The named human reviews the exact evidence and limitation; AIAE cannot self-accept a failed or unrun case.</p>
    """)),
    132: (550, panel("Candidate-level validation questions", """
      <div class="check-grid">
        <span>Was the relevant source read correctly?</span><span>Are the approved rules and exceptions preserved?</span>
        <span>Does the generated result match locked cases?</span><span>Did permission, identity and handoff denials hold?</span>
        <span>Do retries and recovery avoid duplicate action?</span><span>Can every result be traced to the exact candidate?</span>
      </div>
      <p class="fine">Record measured time, human effort and cost separately. Japan validation proves the platform on this baseline, not live business uplift or a five-market operating model.</p>
    """)),
    153: (465, panel("Business terms used by the V0.1 context map", """
      <table class="mini-table"><tbody>
        <tr><th>Digital Hybrid</th><td>Digital lead generation with self-service or advisor-supported sales paths, subject to market confirmation.</td></tr>
        <tr><th>Agent-led lead</th><td>Lead entering through an agent-shared digital route; ownership and attribution require confirmation.</td></tr>
        <tr><th>Dormant prospect</th><td>Non-converted lead whose re-contact conditions depend on approved permission and journey rules.</td></tr>
        <tr><th>Lapsed policyholder</th><td>Existing-customer case with a distinct data-purpose and lifecycle context.</td></tr>
        <tr><th>Market assumption</th><td>A proposed Asia-wide description that is not a confirmed local requirement until validated.</td></tr>
      </tbody></table>
    """)),
}


CSS = r"""
:root{--navy:#103f59;--blue:#087abd;--line:#bed8e8;--pale:#eaf4f9;--muted:#456678;--green:#238267}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;padding-top:48px;background:#dce6eb;color:var(--navy);font-family:"Segoe UI",Arial,sans-serif}
.toolbar{position:fixed;top:0;left:0;right:0;z-index:10;height:48px;background:#103f59;color:#fff;display:flex;align-items:center;gap:14px;padding:0 18px;box-shadow:0 3px 12px #1235;font-size:13px}
.toolbar strong{white-space:nowrap}.toolbar a,.toolbar button{color:#fff;text-decoration:none}.toolbar a:hover{text-decoration:underline}.toolbar input{width:56px;border:1px solid #a9cbdc;border-radius:3px;padding:4px}.toolbar button{border:1px solid #83bcd8;background:#087abd;border-radius:3px;padding:5px 9px;cursor:pointer}.toolbar .spacer{flex:1}.toolbar .status{font-size:11px;color:#d6eaf4;max-width:230px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sheet{position:relative;width:210mm;height:297mm;margin:12mm auto;background:#fff;box-shadow:0 6px 24px #1235;overflow:hidden;content-visibility:auto;contain-intrinsic-size:210mm 297mm;scroll-margin-top:60px}
.sheet>svg{display:block;width:100%;height:100%}.contents-jump,.page-link{position:absolute;z-index:2;display:block}.contents-jump{left:74.1%;top:95.2%;width:9%;height:2.9%}
.update-panel{position:relative;width:100%;padding:8px 11px;background:#f3f8fb;border:1px solid var(--line);border-left:4px solid var(--blue);border-radius:4px;box-shadow:0 2px 8px #1232;color:var(--navy);font-size:8.15pt;line-height:1.27;z-index:1}
.update-panel h3{font-size:10pt;line-height:1.18;margin:0 0 6px;font-weight:750;color:var(--navy)}.update-panel p{margin:0 0 5px}.update-panel p:last-child{margin-bottom:0}.update-panel .fine{font-size:7.3pt;color:var(--muted)}.update-panel strong{font-weight:750}
.two-col,.three-col{display:grid;gap:10px}.two-col{grid-template-columns:1fr 1fr}.three-col{grid-template-columns:repeat(3,1fr)}.two-col>div,.three-col>div{border-top:2px solid var(--blue);padding-top:4px}.three-col p{margin-top:3px}
.link-grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px;margin-bottom:7px}.link-grid a{display:block;border-bottom:1px solid #cbdde8;padding:3px 0;color:#006da9;text-decoration:none;font-weight:650}.link-grid a:hover{text-decoration:underline}
.stage-panel{font-size:8pt;padding:8px 10px}.stage-panel h3{font-size:10pt;margin-bottom:6px}.stage-grid{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:repeat(6,auto);grid-auto-flow:column;gap:4px 9px;margin-bottom:6px}.stage-grid>div{display:flex;gap:4px;border-bottom:1px solid #d5e5ee;padding:3px 0;min-height:34px}.stage-grid b{color:var(--blue);flex:none}.stage-grid strong{display:inline}
.field-grid,.check-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:4px 8px;margin-bottom:6px}.field-grid span,.check-grid span{border-left:2px solid var(--green);padding:2px 4px;background:#fff}.check-grid{grid-template-columns:repeat(2,1fr)}
.mini-table{width:100%;border-collapse:collapse;font-size:7.2pt;line-height:1.16;margin-bottom:5px}.mini-table th{width:27%;text-align:left;color:var(--navy);font-weight:750}.mini-table th,.mini-table td{padding:3px 5px;border-bottom:1px solid #cbdde8;vertical-align:top}.mini-table tr:nth-child(even){background:#eaf4f9}
.trace{display:flex;flex-wrap:wrap;align-items:center;gap:3px;margin:3px 0 7px}.trace span{background:#fff;border:1px solid var(--line);padding:3px 5px;border-radius:3px;font-size:7.1pt}.trace i{color:var(--blue);font-style:normal;font-weight:800}.role-line{display:grid;grid-template-columns:repeat(2,1fr);gap:3px 8px;margin:6px 0}.role-line span{background:#fff;border-left:2px solid var(--green);padding:3px 5px}
.small-panel{font-size:7.4pt;padding:6px 9px}.small-panel h3{font-size:8.7pt;margin-bottom:3px}.step-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:4px 8px;margin-bottom:5px}.step-grid span{border-left:2px solid var(--blue);padding:2px 5px;background:#fff}.step-grid b{display:block;color:#006da9}
body.single{padding-top:0}body.single .toolbar{display:none}body.single .sheet{display:none;margin:0;box-shadow:none;content-visibility:visible}body.single .sheet.is-selected{display:block}
@page{size:A4;margin:0}@media print{body{padding:0;background:#fff}.toolbar{display:none}.sheet{margin:0;box-shadow:none;content-visibility:visible;break-after:page;page-break-after:always}.sheet:last-child{break-after:auto;page-break-after:auto}}
@media screen and (max-width:850px){body{overflow-x:auto}.toolbar{min-width:790px}.sheet{margin:10px auto}}
"""


def update_version(svg: str, number: int) -> str:
    if number == 1:
        before = '<tspan y="1011" x="105.8125">0</tspan>'
        if svg.count(before) != 1:
            raise ValueError("Cover version text was not found")
        svg = svg.replace(before, '<tspan y="1011" x="105.8125">0.1</tspan>')
        svg = svg.replace('>4 November</tspan>', '>5 November</tspan>', 1)
    elif number == 2:
        if svg.count('Blueprint v0') != 1:
            raise ValueError("Document-control subtitle was not found")
        svg = svg.replace('Blueprint v0', 'Blueprint v0.1', 1)
        pattern = r'<tspan y="1350" x="([^"]+)">Version 0 definition</tspan>'
        match = re.search(pattern, svg)
        if not match:
            raise ValueError("Document-control table header was not found")
        xs = [float(value) for value in match.group(1).split()]
        if len(xs) != len("Version 0 definition"):
            raise ValueError("Unexpected positioned-text format")
        new_xs = xs[:9] + [xs[9], xs[9] + 3.2] + [value + 10 for value in xs[9:]]
        replacement = '<tspan y="1350" x="' + ' '.join(f'{value:.5f}' for value in new_xs) + '">Version 0.1 definition</tspan>'
        svg = svg[:match.start()] + replacement + svg[match.end():]
    return svg


def isolate_svg_ids(svg: str, number: int) -> str:
    for old in set(re.findall(r'\bid="([^"]+)"', svg)):
        new = f"p{number}_{old}"
        svg = svg.replace(f'id="{old}"', f'id="{new}"')
        svg = svg.replace(f'url(#{old})', f'url(#{new})')
        svg = svg.replace(f'href="#{old}"', f'href="#{new}"')
    return svg


def page_links(page: pymupdf.Page) -> str:
    """Recreate PDF page/web links; omit legacy links to local source files."""
    anchors = []
    for link in page.get_links():
        if link['kind'] == pymupdf.LINK_NAMED and 0 <= link.get('page', -1) < 192:
            target = link['page'] + 1
            href = f'#page-{target}'
            label = f'Go to page {target}'
            extra = ''
        elif link['kind'] == pymupdf.LINK_URI and link.get('uri', '').startswith(('https://', 'http://')):
            href = link['uri']
            label = 'Open referenced web documentation'
            extra = ' target="_blank" rel="noopener noreferrer"'
        else:
            continue
        rect = link['from']
        left = rect.x0 / page.rect.width * 100
        top = rect.y0 / page.rect.height * 100
        width = rect.width / page.rect.width * 100
        height = rect.height / page.rect.height * 100
        anchors.append(
            f'<a class="page-link" href="{escape(href, quote=True)}" aria-label="{label}"{extra} '
            f'style="left:{left:.4f}%;top:{top:.4f}%;width:{width:.4f}%;height:{height:.4f}%"></a>'
        )
    return ''.join(anchors)


def build() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = pymupdf.open(SOURCE)
    if len(document) != 192:
        raise ValueError("Expected the 192-page styled deduplicated PDF")
    parts = [f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Lead Nurturing Pilot · POC Generation Blueprint V0.1</title><style>{CSS}</style></head><body>
<nav class="toolbar" aria-label="Blueprint navigation"><strong>Blueprint V0.1</strong><a href="#page-1">Cover</a><a href="#page-3">Contents</a><a href="#page-5">Executive</a><a href="#page-13">Scope</a><a href="#page-41">Workflow</a><a href="#page-87">Agents</a><a href="#page-124">Cases</a><a href="#page-155">Evaluators</a><span class="spacer"></span><label for="page-number">Page</label><input id="page-number" type="number" min="1" max="192" value="1"><button id="go-page">Go</button><button onclick="window.print()">Print</button><span class="status" id="search-status">192 pages · original pagination retained</span></nav>''']
    page_texts: list[str] = []
    for index, page in enumerate(document):
        number = index + 1
        svg = isolate_svg_ids(update_version(page.get_svg_image(text_as_path=False), number), number)
        title = ' '.join(line.strip() for line in page.get_text().splitlines()[:3])[:140]
        parts.append(f'<section class="sheet" id="page-{number}" aria-label="Page {number}: {escape(title, quote=True)}">{svg}')
        if number in UPDATES:
            top, markup = UPDATES[number]
            parts.append(f'<div class="revision" style="position:absolute;top:{top / PAGE_HEIGHT * 100:.4f}%;left:8.6%;width:82.8%" data-page="{number}">{markup}</div>')
        parts.append(page_links(page))
        if number > 1:
            parts.append('<a class="contents-jump" href="#page-3" aria-label="Go to contents"></a>')
        parts.append('</section>')
        page_texts.append(page.get_text())
    document.close()
    script = r'''
const pages = document.querySelectorAll('.sheet');
const requested = Number(new URLSearchParams(location.search).get('page'));
if (requested >= 1 && requested <= pages.length) {
  document.body.classList.add('single');
  document.getElementById('page-' + requested).classList.add('is-selected');
}
document.getElementById('go-page').addEventListener('click', () => {
  const n = Number(document.getElementById('page-number').value);
  if (n >= 1 && n <= pages.length) document.getElementById('page-' + n).scrollIntoView();
});
document.getElementById('page-number').addEventListener('keydown', event => {
  if (event.key === 'Enter') document.getElementById('go-page').click();
});
const params = new URLSearchParams(location.search);
if (params.has('qa')) {
  const findings = [...document.querySelectorAll('.revision')].map(box => {
    const page = box.closest('.sheet');
    const bottom = box.getBoundingClientRect().bottom - page.getBoundingClientRect().top;
    const limit = page.getBoundingClientRect().height * .94;
    return bottom > limit ? `${box.dataset.page}:${Math.round(bottom)}>${Math.round(limit)}` : null;
  }).filter(Boolean);
  document.getElementById('search-status').textContent = findings.length ? 'OVERFLOW ' + findings.join(',') : 'All revision panels clear the footer';
  document.body.dataset.qa = findings.join(',') || 'pass';
}
'''
    parts.append(f'<script>{script}</script></body></html>')
    OUTPUT.write_text(''.join(parts), encoding='utf-8')
    print(f"Created {OUTPUT} ({OUTPUT.stat().st_size:,} bytes, {len(page_texts)} pages, {len(UPDATES)} updated pages)")


def build_summary() -> None:
    """Carry the same business-context story into the six-page reader aid."""
    summary = SUMMARY_SOURCE.read_text(encoding='utf-8')

    def change(old: str, new: str) -> None:
        nonlocal summary
        if summary.count(old) != 1:
            raise ValueError(f"Expected one summary passage: {old[:70]!r}")
        summary = summary.replace(old, new, 1)

    change('Blueprint V0 Executive Summary</title>', 'Blueprint V0.1 Executive Summary</title>')
    change('<span>Version</span><strong>0</strong>', '<span>Version</span><strong>0.1</strong>')
    change('<strong>4 November 2026</strong>', '<strong>5 November 2026</strong>')
    change(
        'AIAE turns MetLife approved business context into a traceable, reviewable lead nurturing POC. It guides intake, requirements, design, code, independent review, testing and handoff through recorded human decisions.',
        'The draft Asia Digital Hybrid model spans digital interest, lead identification and engagement through policy sale, then continues nurturing non-converted leads and existing customers. AIAE interprets the relevant approved context, generates and tests the scoped POC, and hands the exact candidate and evidence to MetLife.'
    )
    change(
        'AIAE prepares and tests the candidate. MetLife approves scope and design, controls enterprise integration and protected branches, performs formal validation, and decides release and production operation.</p>',
        'AIAE prepares and tests the candidate. MetLife approves scope and design, controls enterprise integration and protected branches, performs formal validation, and decides release and production operation.</p>\n      <div class="callout green"><strong>Business process, engineering boundary:</strong> the draft eleven-stage Asia journey is context for the selected requirement. The current POC builds only approved Japan-reference behavior inside the full blueprint’s scope tables.</div>'
    )
    change(
        'Source linked Context Package; gaps, conflicts and questions.',
        'Source-linked objective, actors, states, triggers, rules, owners, outcomes and relevant gaps.'
    )
    change(
        'POC BRD, requirements and acceptance criteria.',
        'Scoped POC rules, exclusions, requirements and acceptance criteria.'
    )
    change(
        'Architecture, interfaces, UX, data, agent and test designs.',
        'Application flow, state transitions, synthetic data, mock contracts, UI and test designs.'
    )
    change(
        'Permission before sending, contact limits, approved content, minimum data, human decisions, safe handoff, idempotent retries, audit and monitoring protect the later running system.',
        'Missing permission blocks simulated contact; uncertain identity is held; existing-customer data stays purpose-limited; approved content, one handoff owner, human advice gates, safe retries and audit remain required.'
    )
    change(
        'This summary is a reader aid. The full Blueprint V0 defines the detailed roles, tests, controls, evaluator checks, evidence and acceptance criteria.',
        'This summary is a reader aid. The full Blueprint V0.1 defines detailed roles, tests, controls, evaluator checks, evidence and acceptance criteria.'
    )
    SUMMARY_OUTPUT.write_text(summary, encoding='utf-8')
    print(f"Created {SUMMARY_OUTPUT} ({SUMMARY_OUTPUT.stat().st_size:,} bytes, 6 pages)")


if __name__ == '__main__':
    build()
    build_summary()
