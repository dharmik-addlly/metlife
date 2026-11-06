"""Build the editable, page-aligned V0.1 HTML edition of the AIAE blueprint."""

from __future__ import annotations

import base64
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/aiae/blueprint/V0.1/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0.1.html"
SUMMARY_SOURCE = ROOT / "docs/aiae/blueprint/V0/AIAE_Blueprint_V0_Executive_Summary.html"
SUMMARY_OUTPUT = ROOT / "docs/aiae/blueprint/V0.1/AIAE_Blueprint_V0.1_Executive_Summary.html"


def cover_markup() -> str:
    def logo(name: str) -> str:
        data = (ROOT / "docs/aiae/BRD" / name).read_bytes()
        return "data:image/png;base64," + base64.b64encode(data).decode("ascii")

    return f'''<section class="sheet cover-sheet" id="page-1" aria-labelledby="cover-title">
  <div class="cover-content">
    <header class="cover-brands">
      <img class="cover-addlly" src="{logo('addlly-logo.png')}" alt="Addlly AI">
      <img class="cover-metlife" src="{logo('metlife-logo.png')}" alt="MetLife">
    </header>
    <div class="cover-hero">
      <p class="cover-subtitle">Blueprint · Version 0.1</p>
      <h1 id="cover-title"><span>AIAE</span> Lead Management Platform</h1>
      <p class="cover-intro">Turns approved MetLife business requirements into a working POC through design, code generation, review and testing, with human oversight.</p>
    </div>
    <section class="cover-validation" aria-labelledby="cover-validation-title">
      <h2 id="cover-validation-title">Validation using the Japan POC</h2>
      <p>AIAE will recreate the agreed Japan lead-nurturing POC and test it against the approved reference using synthetic or approved sample data.</p>
      <p>MetLife will review the application and test evidence, lead formal validation and decide acceptance.</p>
    </section>
    <footer class="cover-meta">
      <div><span>Version</span><strong>0.1</strong></div>
      <div><span>Date</span><time datetime="2026-11-05">5 November<br>2026</time></div>
      <div><span>Prepared by</span><strong>Addlly AI</strong></div>
      <div><span>Prepared for</span><strong>MetLife Asia</strong></div>
    </footer>
  </div>
</section>'''


def panel(title: str, body: str, *, kind: str = "") -> str:
    return f'<aside class="update-panel {kind}"><h3>{title}</h3>{body}</aside>'


UPDATES: dict[int, tuple[float, str]] = {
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
.cover-sheet{background:linear-gradient(155deg,#fff 55%,#eff6f8);font-family:Arial,Helvetica,sans-serif;print-color-adjust:exact;-webkit-print-color-adjust:exact}.cover-sheet::after{content:"";position:absolute;bottom:0;left:0;right:0;height:9px;background:linear-gradient(90deg,#087abd 0 65%,#24b5aa 65% 88%,#a4c85b 88%)}
.cover-content{height:100%;display:flex;flex-direction:column}
.cover-brands{display:flex;align-items:center;justify-content:space-between;min-height:120px;padding:34px 64px;background:#fff}.cover-brands img{display:block;object-fit:contain}.cover-addlly{width:120px;height:auto}.cover-metlife{width:159px;height:auto}
.cover-hero{position:relative;isolation:isolate;overflow:hidden;flex:1.45;display:flex;flex-direction:column;justify-content:center;padding:48px 64px;background:linear-gradient(118deg,#082c45 8%,#104b64 75%,#166d7b);color:#fff}.cover-hero::before{content:"";position:absolute;z-index:-1;width:560px;height:560px;right:-325px;top:-125px;border:80px solid #67d6cc1c;border-radius:50%}.cover-hero::after{content:"";position:absolute;z-index:-1;width:420px;height:420px;right:-185px;bottom:-240px;border:42px solid #81dfd21a;border-radius:50%}
.cover-subtitle{margin:0 0 32px;color:#a6e5df;font-size:10pt;line-height:1.4;font-weight:700;letter-spacing:2px;text-transform:uppercase}.cover-hero h1{max-width:560px;margin:0;color:#fff;font-size:38pt;line-height:1.12;font-weight:700;letter-spacing:-1.2px}.cover-hero h1 span{display:block;margin-bottom:16px;color:#7cddd2;font-size:66pt;line-height:1;letter-spacing:-3px}
.cover-intro{max-width:515px;margin:25px 0 0;font-size:11.5pt;line-height:1.7;color:#dcecf1}
.cover-validation{flex:1;display:flex;flex-direction:column;justify-content:center;margin:0;padding:32px 64px;background:#edf5f8;border:0;border-left:9px solid #24aa9f}.cover-validation h2{font-size:15pt;line-height:1.3;margin:0 0 16px;font-weight:700;color:#103f59}.cover-validation p{font-size:11.5pt;line-height:1.7;color:#36576b;margin:0;max-width:620px}.cover-validation p+p{margin-top:14px}
.cover-meta{display:grid;grid-template-columns:.7fr 1fr 1fr 1.05fr;gap:0;margin:0;padding:28px 64px 32px;background:#fff}.cover-meta div{padding:0 16px;border-right:1px solid #d7e3e9}.cover-meta div:first-child{padding-left:0}.cover-meta div:last-child{padding-right:0;border-right:0}.cover-meta span{display:block;color:#5b7787;font-size:7.5pt;text-transform:uppercase;letter-spacing:.8px;margin-bottom:8px}.cover-meta strong,.cover-meta time{display:block;color:#103f59;font-size:10pt;font-weight:600;line-height:1.5}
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


def build() -> None:
    from blueprint_layout import build_document

    build_document(ROOT, OUTPUT, CSS, cover_markup(), UPDATES)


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
