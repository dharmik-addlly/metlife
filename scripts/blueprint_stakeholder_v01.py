"""Stakeholder revision: one delivery contract, shorter main narrative, retained references."""
from copy import deepcopy
from html import escape
import re
from lxml import html
from blueprint_executive_v01 import heading, lane, gate, rules, band
from blueprint_editorial_v01 import refine_document


def table(headers, rows):
    return '<table><thead><tr>' + ''.join(f'<th>{h}</th>' for h in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>' for row in rows) + '</tbody></table>'


def ref(sid, label):
    return f'<a href="#{sid}">{label} · p. <span data-page-ref="{sid}"></span></a>'


def scope_cards(title, intro, promise_label, promise, rows, endline):
    cards = ''.join(
        f'<li><span class="scope-index">{n:02d}</span><div class="scope-copy">'
        f'<b>{name}</b><p>{description}</p><div class="scope-detail">'
        f'<strong>{label}:</strong> {boundary}</div></div></li>'
        for n, (name, description, label, boundary) in enumerate(rows, 1)
    )
    return heading('2 Scope and system design', title, intro) + (
        f'<div class="scope-promise"><b>{promise_label}</b><span>{promise}</span></div>'
        f'<ol class="scope-list" data-count="{len(rows)}">{cards}</ol>'
        f'<p class="scope-endline">{endline}</p>'
    )


def body(document, sid):
    return document.get_element_by_id(sid).xpath('./div[contains(@class,"content")]')[0]


def replace(document, sid, markup, title=None):
    content = body(document, sid)
    anchors = [e.get('id') for e in content.xpath('.//*[@id]')]
    content.clear()
    content.set('class', 'content regional-copy stakeholder-revision')
    for part in html.fragments_fromstring(markup):
        content.append(part)
    current = set(content.xpath('.//@id'))
    for anchor in anchors:
        if anchor not in current:
            content.insert(0, html.Element('span', id=anchor, **{'class': 'reference-anchor'}))
    if title:
        document.get_element_by_id(sid).xpath('./footer/span')[0].text = title


def add_page(document, sid, markup, chapter):
    page = deepcopy(document.get_element_by_id('document-version-record'))
    page.set('id', sid)
    page.set('class', 'page regional-edition')
    page.set('data-chapter', chapter)
    page.xpath('./header/span')[0].text = chapter
    document.get_element_by_id('document').append(page)
    replace(document, sid, markup, chapter)
    return page


def retire(document, sid, destination):
    """Retain incoming anchors when a redundant page is consolidated."""
    page = document.get_element_by_id(sid)
    target = body(document, destination)
    for anchor in [sid] + page.xpath('.//@id'):
        if anchor != sid or not target.xpath(f'.//*[@id="{anchor}"]'):
            target.append(html.Element('span', id=anchor, **{'class': 'reference-anchor'}))
    page.getparent().remove(page)


def shared_opening(document):
    replace(document, 'baseline-3', heading('MetLife ambition · AIAE approach · Japan validation', '1 Executive Summary', '<strong>AIAE will turn MetLife’s requirements into a working POC.</strong><span>MetLife’s approved business context, processes, rules and scope boundaries will guide design, code generation and testing, with human oversight.</span>', 's1') + '''
<h2 id="s1-1">The business problem</h2>
<ul class="exec-challenges">
<li><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M7 7h8v8H7zM25 7h8v8h-8zM16 28h8v8h-8zM11 15v6h18v-6M20 21v7"/></svg><b>Fragmented<br>lead capture</b></li>
<li><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M7 9h26M7 20h16M7 31h10M28 24v12m-4-4 4 4 4-4"/></svg><b>Inconsistent qualification<br>and follow-up</b></li>
<li><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M7 7v26h27M12 26l7-9 6 4 8-12M26 9h7v7"/><circle cx="19" cy="17" r="2"/></svg><b>Missed opportunities<br>and limited visibility</b></li>
</ul>
<p class="exec-business-goal"><b>MetLife’s goal:</b> more consistent lead management across Asia, timely follow-up and clearer visibility from lead to policy.</p>
<section class="exec-engineering" aria-label="AIAE engineering flow">
<div class="exec-engineering-heading"><small>THE ENGINEERING SOLUTION</small><h2>AIAE <span>AI-first Adaptive Engineering</span></h2></div>
<ol class="exec-flow">
<li><span class="exec-flow-node">01</span><h3>Read MetLife<br>requirements</h3><p>BRDs and supporting<br>documents</p></li>
<li><span class="exec-flow-node">02</span><h3>Confirm the<br>Context Package</h3><p>Clarify gaps; confirm<br>process, rules,<br>data and scope limits</p></li>
<li><span class="exec-flow-node">03</span><h3>Generate<br>application</h3><p>Designs, code<br>and test cases</p></li>
<li><span class="exec-flow-node">04</span><h3>Test &amp;<br>package</h3><p>Run tests; prepare<br>code and evidence</p></li>
</ol>
<p class="exec-human-review"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 2 7 3v5c0 4-7 8-7 8S3 14 3 10V5zM6 10l3 3 5-6"/></svg>Human review and approval throughout</p>
</section>
<div class="exec-delivery-link"><span><b>Handover for MetLife review</b>Generated code · test evidence · engineering artefacts</span></div>
<section class="exec-japan" id="s1-2">
<h2>Validate AIAE through the Japan POC</h2>
<ol class="exec-validation-flow" aria-label="Japan POC validation responsibilities">
<li><h3>AIAE recreates</h3><p>The agreed Japan email-led lead-nurturing application.</p></li>
<li><h3>MetLife evaluates</h3><p>Leads formal validation of the application and test evidence against the approved reference.</p></li>
<li><h3>MetLife decides</h3><p>Records acceptance or required changes.</p></li>
</ol>
<p class="exec-sample-data">Synthetic or approved sample data.</p>
</section>
<section class="exec-boundary"><h2>Scope: POC generation and validation</h2><p><b>Outside current scope:</b> production systems and data pipeline integration, production infrastructure provisioning and production deployment.</p></section>
''', '1 · Executive summary')
    replace(document, 'v22-readiness', heading('Delivery ownership · review and acceptance', '1.3 Who delivers, who accepts', 'Addlly hands over the regional AIAE platform and a separate Japan POC candidate. MetLife reviews each package, leads formal testing and decides acceptance.', 's1-3') + '''
<div class="responsibility-pair">
<article><small>ADDLLY AI</small><h2>Build and demonstrate</h2><ul><li>Prepare platform release A and generate Japan POC candidate B.</li><li>Run checks, record results and correct blocking defects.</li><li>Transfer both releases, evidence, guides and training.</li></ul></article>
<article><small>METLIFE</small><h2>Enable and accept</h2><ul><li>Approve business inputs and provide platform access.</li><li>Review both packages and lead formal QA/UAT.</li><li>Decide acceptance and name receiving owners.</li></ul></article>
</div>
<h2 class="acceptance-heading">From handoff to acceptance</h2>
<ol class="acceptance-path">
<li><span>01</span><div><h3>Handoff readiness</h3><p>Addlly submits both versioned packages and their evidence. MetLife reviews platform and POC readiness separately. Missing mandatory evidence or blocking failures hold the affected package.</p></div></li>
<li><span>02</span><div><h3>MetLife formal validation</h3><p>MetLife leads quality assurance and user acceptance testing (QA/UAT) against the exact candidate. Addlly corrects in-scope defects and supplies updated results.</p></div></li>
<li><span>03</span><div><h3>Recorded acceptance</h3><p>MetLife records acceptance or required corrections, known limitations and receiving ownership. Repository merge, deployment and production authority remain with MetLife.</p></div></li>
</ol>
<p class="acceptance-note"><b>Handoff and final acceptance are separate decisions.</b> Live market integration and production use require separately agreed scope.</p>
''', '1.3 · Delivery ownership and acceptance')
    for sid in ('baseline-3', 'v22-readiness'):
        body(document, sid).set('class', 'content regional-copy stakeholder-revision executive-brief')
    main = document.get_element_by_id('document')
    first = document.get_element_by_id('baseline-3')
    first.addnext(document.get_element_by_id('v22-readiness'))


def opening_story(document):
    """Make the business journey and proof sequence legible at A4 size."""
    def journey_group(range_label, title, items):
        cards = ''.join(f'<li data-business-stage><small>{number}</small><b>{name}</b><span>{detail}</span></li>' for number, name, detail in items)
        return f'<section class="story-journey-group"><header><small>{range_label}</small><h2>{title}</h2></header><ol style="--story-count:{len(items)}">{cards}</ol></section>'

    replace(document, 'regional-business-process', heading('MetLife business context · regional lead journey', '1.2a MetLife’s lead management process', 'This is the regional business process from attracting a lead to qualification, advisor assignment, customer engagement, nurturing and policy conversion. AIAE uses it to understand where each business requirement fits.') + '<div class="story-journey">' + journey_group('01–04', 'Attract and qualify', [
        ('01', 'Attract interest', 'Campaigns and content bring visitors.'),
        ('02', 'Capture enquiry', 'Record the lead, source and permission.'),
        ('03', 'Check identity', 'Resolve duplicates and customer status.'),
        ('04', 'Qualify', 'Classify and prioritise under approved rules.'),
    ]) + journey_group('05–08', 'Engage and convert', [
        ('05', 'Route', 'Choose nurture, digital or advisor ownership.'),
        ('06', 'Contact', 'Use permitted timing, channel and content.'),
        ('07', 'Advise', 'Support needs discovery; advisors decide.'),
        ('08', 'Progress', 'Record sale, stall or loss and its reason.'),
    ]) + journey_group('09–11', 'Nurture and learn', [
        ('09', 'Nurture', 'Re-engage or retire eligible prospects.'),
        ('10', 'Serve customers', 'Use approved retention and growth purposes.'),
        ('11', 'Learn', 'Measure outcomes and approve changes.'),
    ]) + '</div><div class="story-takeaway"><b>What AIAE will build</b><p>Only behavior in the approved Japan scope becomes part of this POC. Chapter 2 defines the included capabilities. MetLife confirms the market-specific rules, contact permissions and lead owners.</p></div>', '1.2 · MetLife lead management process')

    def context_group(label, title, fields):
        items = ''.join(f'<li data-context-field><small>{number}</small><div><b>{name}</b><span>{detail}</span></div></li>' for number, name, detail in fields)
        return f'<section class="story-context-group"><header><small>{label}</small><h2>{title}</h2></header><ol>{items}</ol></section>'

    replace(document, 'regional-context-package', heading('MetLife inputs · upload, clarify and confirm', '1.2b Business requirements uploaded to AIAE', 'MetLife’s business team or stakeholders upload the BRD and supporting documents. AIAE reads them, asks for missing information and prepares a Context Package: a structured record of the agreed business requirements.') + '<div class="story-context-path upload-path"><span><b>Upload documents</b><small>Business team</small></span><i>→</i><span><b>Clarify gaps</b><small>AIAE + stakeholders</small></span><i>→</i><span><b>Approve context</b><small>Business owner</small></span><i>→</i><span><b>Use in development</b><small>AIAE</small></span></div><h2>What AIAE extracts from the documents</h2><div class="story-context-grid">' + context_group('01', 'Business need', [
        ('01', 'Goal and process', 'The outcome and lead-management steps.'),
        ('02', 'People and owners', 'Users, reviewers and decision owners.'),
        ('03', 'Triggers and outputs', 'What starts a task; what it must produce.'),
    ]) + context_group('02', 'Business rules', [
        ('04', 'Lead states', 'Allowed status changes and holds.'),
        ('05', 'Rules and exceptions', 'Business rules, limits and stop conditions.'),
        ('06', 'Data and gaps', 'Permitted data, missing fields and questions.'),
    ]) + context_group('03', 'Approval and proof', [
        ('07', 'Human approvals', 'Who approves decisions and customer contact.'),
        ('08', 'Expected results', 'What the application must do in each test.'),
        ('09', 'Source references', 'Where each requirement came from.'),
    ]) + '</div><div class="story-two-notes"><article><b>How the context is used</b><p>Design, code and tests use the approved context version. Each task receives the relevant rules, permitted data and scope boundaries.</p></article><article><b>How gaps are resolved</b><p>Stakeholders answer open questions. AIAE pauses affected work until critical answers are approved. Changed rules require updated context and tests.</p></article></div><div class="story-relationship-note"><b>Example distinction</b><p>A Dormant prospect, a Lapsed policyholder and an Agent-led lead have different rules and owners. AIAE keeps these meanings separate; Chapter 2 defines which are in scope.</p></div>', '1.2.1 · Business requirements uploaded to AIAE')

    steps = [
        ('01', 'Read the approved rule', 'Find the Japan reference behavior, eligibility trigger and exclusions.'),
        ('02', 'Describe the decision', 'Record state, identity, owner, permission, timing and expected result.'),
        ('03', 'Resolve and approve gaps', 'Business and QA confirm the rule and protected expected cases.'),
        ('04', 'Design the state flow', 'Specify eligible, hold and stop outcomes, plus duplicate and retry handling.'),
        ('05', 'Build and review', 'Generate code with permitted fixtures; review it and run quality, security and behavior checks.'),
    ]
    step_markup = ''.join(f'<li data-build-step><small>{n}</small><div><b>{title}</b><p>{detail}</p></div></li>' for n, title, detail in steps)
    replace(document, 'regional-worked-example', heading('Worked example · an approved dormant-lead rule', '1.2c Re-engage an eligible prospect', 'Example: a non-converted prospect may return to nurture only when the agreed Japan rule, current permission and ownership allow it.') + '<div class="story-example-rule"><b>The decision the application must make</b><p>Is this prospect eligible for one simulated contact now? An uncertain identity, missing required information or withdrawn permission must produce a hold or stop result.</p></div><ol class="story-build-steps">' + step_markup + '</ol><div class="story-example-flow"><span>Dormant</span><i>→</i><span>Check rule and permission</span><i>→</i><span>Eligible, hold or stop</span><i>→</i><span>One simulated action</span></div><div class="story-takeaway"><b>Human approval</b><p>Business confirms the intended behavior and expected results; QA approves test coverage. Unresolved critical rules hold the affected work. The example uses synthetic or approved sample data and mock interfaces.</p></div>', '1.2.2 · Worked example')

    cases = [
        ('Lead is eligible', 'Prepare one simulated email only when the agreed rule, identity, owner and contact permission allow it.'),
        ('Permission is withdrawn', 'Block the simulated send, even if the email was already queued.'),
        ('Required information is missing', 'Hold the lead for review when identity or required data is unclear.'),
        ('The same event arrives twice', 'Create no second email, lead-status change or advisor handoff.'),
        ('An interrupted task restarts', 'Check the first result before retrying. Never repeat a completed action.'),
        ('The lead already has an owner', 'Keep the existing owner and prevent a second advisor assignment.'),
        ('Content or data use is not approved', 'Block unapproved wording or data use. Regulated advice stays with its authorised owner.'),
    ]
    replace(document, 'regional-worked-proof', heading('Japan POC · planned checks before handover', '1.2d Testing the Japan POC before MetLife review', 'MetLife approves what should happen, using the agreed Japan reference. AIAE will test the application and record what actually happens. The checks below continue the re-engagement example in Section 1.2c.') + '<div class="story-context-path"><span>Agree expected result</span><i>→</i><span>Run the test</span><i>→</i><span>Record actual result</span></div><h2>What we check in this example</h2><table class="story-proof-table"><thead><tr><th>What happens in the test</th><th>What the application should do</th></tr></thead><tbody>' + ''.join(f'<tr><td>{a}</td><td>{b}</td></tr>' for a,b in cases) + '</tbody></table><h2>What MetLife receives</h2><div class="story-proof-evidence"><article><b>Application version</b><span>The code, settings, sample data and test cases used.</span></article><article><b>Test report</b><span>Expected and actual results for each case, with pass/fail evidence.</span></article><article><b>Fixes and open items</b><span>Corrections, repeated test results, remaining issues and limitations.</span></article></div><div class="story-takeaway"><b>Before acceptance</b><p>Required checks must pass. Addlly fixes failures and reruns affected tests. MetLife leads formal validation and decides acceptance.</p></div>', '1.2.3 · Testing the Japan POC')


def opening_governance(document):
    replace(document, 'human-gates-early', heading('MetLife access · request, grant and verify', '1.4 Human decisions and governance', 'MetLife owns enterprise access and approval. AIAE records what it needs and waits only where a missing enabler blocks the work.') + '''
<div class="story-gate-grid">
<article><small>01 · REQUEST</small><h2>Define the need</h2><p>Start known requests early. After MetLife approves the design, specify the exact identity, model, tool, repository or environment needed.</p><b>MetLife action</b><span>Submit and track the request in its IT system.</span></article>
<article><small>02 · GRANT</small><h2>Provide the access</h2><p>The authorized MetLife owner grants the approved route and scope. A submitted or approved ticket alone does not make a service usable.</p><b>MetLife action</b><span>Record owner, permission, limits and expiry.</span></article>
<article><small>03 · VERIFY</small><h2>Test it end to end</h2><p>MetLife and the AIAE delivery team check that the approved task works and prohibited actions are denied.</p><b>Joint evidence</b><span>Save the result before the dependent task starts.</span></article>
</div>
<div class="story-two-notes"><article><b>Work that can continue</b><p>Clarification, approved context, requirements, protected test cases and design can proceed when their own inputs are available.</p></article><article><b>Work that waits</b><p>Code, pipeline or environment tasks wait for their specific verified access. Resume from the saved checkpoint after the grant passes.</p></article></div>
<div class="story-takeaway"><b>Architecture authority</b><p>AIAE may draft architecture and design. The MetLife Solution Architect validates or adapts them and owns the authoritative diagram and architecture-review submission.</p></div>
<div class="story-access-example"><b>Example</b><p>If a development API route is still pending, AIAE can prepare mock contracts and protected test cases. The real connection step starts only after the approved route works and its denied-action check is recorded.</p></div>
''', '1.4 · Access and human decisions')

    gates = [
        ('01', 'Agree the business basis', 'Business/Product Owner, Japan owner and QA', 'Accept the Context Package, selected Japan scope, requirements and expected test results.', 'Unresolved critical rules or expected behavior.'),
        ('02', 'Approve the build plan', 'Architecture, Data, Security, Technical and budget owners', 'Approve design, permitted data, exact enablers, protected cases, tasks, limits and estimate.', 'Missing design, permissions, reviewer capacity or approved limits.'),
        ('03', 'Review the candidate', 'MetLife Business/Product Owner and Technical Reviewer', 'Review platform and Japan POC evidence separately; mark ready, return for correction or close.', 'Failed mandatory checks, missing evidence or critical defects.'),
    ]
    gate_markup = ''.join(f'<article><small>{n}</small><div><h2>{title}</h2><p><b>Who:</b> {owners}</p></div><div><b>Decision</b><p>{decision}</p></div><div><b>Hold when</b><p>{hold}</p></div></article>' for n,title,owners,decision,hold in gates)
    replace(document, 'human-gates-delivery', heading('Human decisions · three clear gates', '1.4.1 The approvals that move work forward', 'AIAE prepares artifacts and evidence. Named people approve the business meaning, build plan and candidate before dependent work continues.') + '<div class="story-decision-gates">' + gate_markup + '</div><div class="story-approval-record"><b>Record each decision</b><span>Approver and authority · exact artifact version · evidence reviewed · decision and conditions · date</span></div><div class="story-takeaway"><b>After handoff</b><p>MetLife leads formal QA/UAT and decides final POC acceptance. Its existing architecture, security, IT and release processes remain authoritative. Live market integration needs a separate approval.</p></div>', '1.4.1 · Human approval gates')

    replace(document, 'baseline-70', heading('Engineering responsibilities · platform, tools and people', '1.5 How AIAE works with coding tools', 'AIAE coordinates requirements, design, coding, testing and handover. Approved coding tools help with code changes. MetLife reviewers keep control of the required approvals.') + '''
<h2>1.5.1 Where coding tools fit</h2>
<div class="story-tool-workflow">
<header><b>AIAE manages the full engineering workflow</b><span>Approved business context · permitted actions · test results · review history</span></header>
<ol>
<li><small>01</small><b>Understand<br>requirements</b></li>
<li><small>02</small><b>Design<br>and plan</b></li>
<li class="tool-assisted"><small>03</small><b>Build<br>the code</b><span>Approved coding tool</span><p>Helps generate or edit permitted files.</p></li>
<li><small>04</small><b>Test<br>and review</b></li>
<li><small>05</small><b>Prepare<br>handover</b></li>
</ol>
<div class="story-tool-approval"><b>MetLife approval</b><span>Business requirements, design, service access, code changes and final acceptance.</span></div>
</div>
<div class="story-tool-example"><small>EXAMPLE · EMAIL PERMISSION RULE</small><h2>From an approved rule to a reviewed code change</h2><ol><li><b>AIAE</b><span>Provides the approved contact rule, task and permitted files.</span></li><li><b>Coding tool</b><span>Proposes the code change.</span></li><li><b>AIAE + reviewers</b><span>Run checks, compare results and prepare review evidence.</span></li><li><b>MetLife reviewer</b><span>Approves or rejects the change; authorises any repository merge.</span></li></ol></div>
<h2>1.5.2 Choosing and approving a coding tool</h2>
<div class="story-two-notes"><article><b>Confirm before use</b><p>Approve the product and version, owner, allowed data and actions, permission limits and audit records.</p></article><article><b>Measure before comparing</b><p>Use the same protected test tasks to compare code quality, human corrections, elapsed time and cost. Base claims on recorded results.</p></article></div>
''', '1.5 · AIAE and coding tools')



def delivery_contract(document):
    replace(document, 'metlife-uat-kt-page', heading('Delivery contract · package A', '6 Deliverables', 'A · AIAE platform release and operating pack') + '<p>Provide a versioned, installable platform release for the approved regional pilot boundary and demonstrate it on MetLife-approved capacity. Additional regional activation requires its own access and acceptance decision.</p>' + table(['Included in package A', 'Required handoff evidence'], [
        ('Platform source and release', 'Versioned workspace/API, orchestration, Tool Broker, policies and migrations; repository/tag, immutable image digest, dependencies and software bill of materials.'),
        ('Approved configuration', 'Role and permission matrix; enabled prompts, model routes, tool actions and limits; configuration templates and secret references. No credentials in the package.'),
        ('Working engineering journey', 'Demonstrate source intake → accepted context → approved requirements/design/tests → code/review → isolated test → evidence and candidate handoff.'),
        ('Platform control proof', 'G01–G19 applicability and executed mandatory cases: denied actions, approval binding, protected branches/tests, regional isolation, audit and limits.'),
        ('Operation and recovery', 'Install/upgrade/rollback steps, monitoring and incident routes, checkpoint/restart and duplicate prevention, approved backup/restore evidence and retention configuration.'),
        ('Receiving team and training', 'Operator/admin walkthrough, supported versions, limitations and defects; named platform/support owner and recorded receipt.'),
    ]) + band('Who does what', 'Addlly prepares the release, demonstrations and evidence. MetLife supplies the approved infrastructure, identities and service routes, executes enterprise deployment actions and reviews platform readiness.') + '<h2>6.1 Package manifest</h2><p>Record package ID/version, repository/tag, images, configuration/prompt/policy versions, dependency manifest, regional boundary, case results, outstanding defects, runbooks, receiving owner and decision. Keep this manifest separate from the generated application manifest.</p>' + band('Handoff rule', 'Use the platform criteria in Section 6.3. A generated POC alone does not complete the platform deliverable. Missing mandatory controls or unverified installation block package A.'), '6.1 · Platform deliverable')
    replace(document, 'baseline-28', heading('Delivery contract · package B', '6.2 Japan POC candidate and evidence', 'B · The application generated through the approved AIAE platform') + '<p>The candidate implements only the agreed Japan reference behavior. It uses synthetic fixtures and mocked market interfaces; any approved sample input follows the Data Owner’s classification and handling decision.</p>' + table(['Included in package B', 'Required handoff evidence'], [
        ('Approved business baseline', 'Japan reference manifest; accepted context, BRD, scope/rules, design, mock interface contracts and protected test-specification versions.'),
        ('Candidate application', 'Application source commit/tag, scanned image digest, dependency/SBOM record, migrations, configuration templates and synthetic fixtures. Application and platform stores/identities remain separate.'),
        ('Case-level comparison', 'Expected and actual Japan results, Japanese-language review, mandatory failure/recovery/control cases, requirement-to-result trace and accepted differences.'),
        ('Engineering benchmark', 'Quality, review corrections, active human effort, elapsed/wait time, retries and measured cost. Record the comparable reference-build method and limitations.'),
        ('Handoff material', 'Setup and demonstration guide, draft formal QA/UAT cases, known defects/limitations, rollback notes and knowledge-transfer record.'),
        ('Repository handoff', 'One open, unmerged development-to-main handoff PR for this generated POC, linked to its exact candidate manifest. MetLife owns review and merge.'),
    ]) + band('Who receives it', 'The MetLife Business Product Owner and Technical Reviewer decide candidate handoff readiness using QA evidence. MetLife QA/UAT owners then execute formal validation and record final POC acceptance.') + '<h2>Correction and support boundary</h2><p>Addlly corrects recorded defects against the approved scope and supplies updated evidence. New behavior or real-market integration requires a change decision and estimate. Support period, response targets and named contacts must be agreed before receipt; this blueprint creates no open-ended support commitment.</p>', '6.2 · Generated Japan POC deliverable')
    add_page(document, 'handoff-acceptance', heading('Delivery contract · authoritative handoff criteria', '6.3 What must pass at handoff', 'Two versioned packages. Two readiness decisions. One recorded transfer.') + table(['Package / criterion', 'Minimum pass condition', 'Decision owner'], [
        ('A1 · Platform journey', 'Approved end-to-end engineering journey demonstrated on the exact platform release; artifacts and decisions traceable.', 'Platform Owner + Technical Lead'),
        ('A2 · Platform safety', 'Every applicable mandatory platform control passes. No unresolved critical/high security finding; no approval, permission, isolation or audit bypass.', 'Security + Agent Governance; Platform Owner records readiness'),
        ('A3 · Operability', 'Approved install/start, restart/recovery and restore cases pass; budgets, retention, alerts and runbooks configured; receiving owner trained.', 'Platform + Operations owners'),
        ('B1 · Japan behavior', 'All approved mandatory deterministic cases match expected results; required Japanese review passes; critical cases cannot be waived.', 'Japan Business Owner + QA Lead'),
        ('B2 · Candidate quality', 'Required code/build/scan/test gates pass on the exact commit/image/configuration. Defects and accepted minor limitations recorded.', 'Technical Lead + QA Lead'),
        ('B3 · Evidence and receipt', 'Complete source-to-result trace, package manifests, draft formal cases, KT and open POC handoff PR; no missing mandatory result.', 'Business Product Owner + Technical Reviewer'),
    ]) + rules([
        ('Before build', 'Business/QA approve concrete cases, expected results and mandatory classification. Platform/Security approve control applicability and service targets.'),
        ('At handoff', 'Record Ready, Return for correction or Close separately for A and B. Any accepted minor limitation has an owner and due date.'),
        ('After handoff', 'MetLife records formal platform and POC validation as applicable. Final POC acceptance and production authorization remain separate decisions.'),
    ]) + band('Scope rule', 'MetIQ, repository/Boards, approved pipeline/scanners, identity, evidence and regional runtime are platform enablers. Live CRM, messaging, sales and outcome feeds are excluded from this handoff. Formal real-interface SIT applies only to separately authorized work.') + '<p class="source-caption">Criteria are proposed for approval with the blueprint. Current execution status is not supplied. Appendix E.16 links the detailed evidence requirements; it does not redefine these gates.</p>', '6 / Deliverables and acceptance')


def japan_and_scope(document):
    replace(document, 'baseline-8', heading('Japan reference · input approval before generation', '2.7 Lock the Japan reference', 'Agree what AIAE must recreate before judging its output.') + '<p>The existing Japan POC is the reference application. This blueprint does not establish that its artifacts or expected results have been approved. Japan Business and QA must sign the manifest below before dependent generation starts.</p>' + table(['Manifest field', 'Required record', 'Current status'], [
        ('Reference identity', 'Owner, repository or approved artifact location, release/tag/commit and reference configuration.', 'Awaiting owner confirmation'),
        ('Behavior and boundaries', 'Included journeys, rule versions, supplied-score contract, exclusions and permitted differences.', 'Awaiting approved scope'),
        ('Fixtures and interfaces', 'Synthetic dataset/version, data dictionary, mock contracts and expected failures; approved source permissions.', 'Awaiting Data + QA approval'),
        ('Protected cases', 'Unique case IDs, requirement links, expected results, mandatory/critical classification and test-specification digest.', 'Awaiting Business + QA approval'),
        ('Japanese review', 'Named qualified reviewer/deputy, glossary/templates and language pass conditions.', 'Awaiting reviewer assignment'),
        ('Model comparison', 'Original route/configuration where available; generated route; approved comparison method and limitations.', 'Awaiting Technical + QA decision'),
    ]) + band('Decision J0 · input baseline', 'Japan Business Owner + QA Lead accept the manifest and expected behavior. This permits generation within that scope; it does not declare the generated application correct.') + '<h2>When the original route is unavailable</h2><p>Approve a behavior-based comparison against locked expected results and record the changed route. Do not claim same-model parity. A missing source rule remains an open clarification; AIAE cannot invent the reference.</p>' + band('Decision J1 · generated result', 'After execution, compare the exact generated candidate with this manifest using Section 2.8. Record results, differences and a candidate-readiness decision separately from J0.'), '2.7 · Japan baseline manifest')
    replace(document, 'japan-acceptance-evidence', heading('Japan reference · output validation after generation', '2.8 Demonstrate the agreed behavior', 'Use the locked J0 baseline to assess the generated candidate.') + table(['Case family', 'Required result', 'Reviewer'], [
        ('J-01 · Deterministic behavior', 'Each approved mandatory case matches its expected result. Record case IDs, expected/actual outcome and defects.', 'Japan Business + QA'),
        ('J-02 · Rules and explanations', 'Approved rules, supplied-score meaning, decisions and handoffs are preserved; no new scoring or advice logic.', 'Business + Data + Technical'),
        ('J-03 · Japanese output', 'The approved language pack, exact content and rendering criteria pass native review; no duplicate action.', 'Qualified Japanese reviewer + QA'),
        ('J-04 · Controls and recovery', 'Permission, restricted data, injection, timeout, retry, restart and partial failures produce the approved safe result.', 'Security + Technical + QA'),
        ('J-05 · Traceability', 'Each accepted source requirement links to design, code, protected test and actual result for the exact version.', 'Technical Lead + QA'),
    ]) + '<h2>Record one result per executable case</h2><p>Baseline and case ID · fixture version · candidate commit/image · model/prompt/tool configuration · expected and actual result · pass/fail · evidence link · tester/reviewer · defect and retest.</p>' + rules([
        ('Mandatory pass', 'All applicable mandatory cases must pass. Missing evidence, unresolved critical differences or a safety failure block candidate handoff.'),
        ('Accepted difference', 'Business and QA approve any non-critical difference with rationale. Changed expectations create a new baseline and trigger affected retests.'),
        ('Engineering benchmark', 'Measure the build process separately. The ten-task coding benchmark supports engineering qualification; it does not approve the Japan input baseline.'),
    ]) + band('Decision J1', 'Japan Business + QA record reference-validation results. The candidate handoff follows Section 6.3; MetLife formal validation and final acceptance follow separately. No conversion, cross-sell or production-readiness claim follows from this exercise.'), '2.8 · Japan case-level validation')
    replace(document, 'workflow-boundaries-page', heading('Delivery boundary · interfaces and access', '4.14 Integration dependencies', 'Separate platform enablers from generated-application market connections.') + table(['Connection class', 'This handoff', 'Owner and evidence'], [
        ('Platform enablers', 'Required where used: approved MetIQ, GitHub/Boards, pipelines/scanners, regional host, identity, audit/evidence and secrets services.', 'MetLife service owners provide approved routes and identities. Verify exact-version connection and denied-action tests before dependent execution.'),
        ('Japan POC market interfaces', 'Approved mock contracts and synthetic fixtures only. No live CRM, messaging, sales or customer-outcome connection is required for this handoff.', 'Business/Data confirm the contract and expected behavior. Addlly supplies adapter/mock code and contract tests within approved scope.'),
        ('Later real-market integration', 'Separate scope, estimate, access decision and MetLife schedule. Real-interface SIT is mandatory only for those authorized connections.', 'MetLife supplies endpoints, credentials, networking and system owners; leads integration, SIT and operational acceptance.'),
    ]) + '<h2>4.15 Hosting, identity and security</h2><p>Keep the pipeline worker and application runtime separate. MetLife-approved infrastructure actions prepare the regional runtime; the exact scanned image runs with synthetic data and mocks. Separate workload identities, secret references, limits and regional audit/evidence apply to each environment.</p><h2>4.16 Platform guardrails</h2><p>G01–G19 govern AIAE inputs, approvals, tools, budgets, code, execution and evidence. R01–R08 govern the generated application. A missing permission, failed mandatory check or unavailable required evidence holds the dependent task.</p>' + band('Scope changes', 'Adding a market endpoint or real customer data cannot be authorized by a tool-access request alone. Record the scope decision, data authorization, revised tests, owner and schedule before the affected work starts.'), '4.14–4.16 · Integration boundary and controls')


def business_and_readiness(document):
    replace(document, 'platform-success-detail', heading('Business case · measurable engineering value', '4.9 What successful delivery proves', 'Demonstrate repeatable engineering quality and measure the effort needed to achieve it.') + '<p>The pilot tests whether AIAE can reduce manual translation, repeated clarification and avoidable rework while preserving approved business behavior and control quality. The size of any benefit is unmeasured until a comparable baseline and pilot results are available.</p>' + table(['Question', 'Comparison and evidence', 'Owner'], [
        ('Does the application behave correctly?', 'Locked Japan cases and independent expected results; all mandatory cases pass, with defects and accepted differences visible.', 'Japan Business + QA'),
        ('Does engineering improve?', 'Comparable scoped work using the conventional delivery approach and AIAE; record correctness, human hours, rework and elapsed time separately.', 'Engineering Lead + QA'),
        ('What does it cost?', 'People, models, cloud/runtime, retained storage, scanners/licences and support; compare like-for-like scope and state exclusions.', 'Delivery Lead + Budget Owner'),
        ('Can MetLife operate it?', 'Install, control, recover and inspect the exact platform release; trained receiving team and agreed support boundary.', 'Platform + Operations'),
    ]) + '<h2>Investment decision before commitment</h2>' + rules([
        ('Baseline', 'Engineering selects comparable tasks and records the current method, effort and cost. Status: baseline measurements not supplied.'),
        ('Target', 'Business and Engineering agree the minimum useful benefit and mandatory quality bar before observing pilot results. Status: target not approved.'),
        ('Budget', 'Approve a full estimate with rates, staffing, duration, exclusions and contingency. The proposed US$5,000 monthly model cap is only a ceiling.'),
    ]) + band('Decision after the pilot', 'Continue, narrow, revise or stop based on quality, operating readiness and measured engineering value. Report unavailable or non-comparable evidence explicitly. Live conversion and cross-sell benefits require a separately authorized outcome study.'), '4.9 · Business case and value')
    replace(document, 'regional-metric-catalogue', heading('Measurement plan · approve before execution', '4.9.1 Measures, baselines and targets', 'Record the same measures for the conventional reference and AIAE work.') + table(['Measure', 'Definition and collection', 'Approval needed'], [
        ('Functional quality', 'Passed mandatory Japan cases / applicable mandatory cases; separately count critical failures and accepted minor differences.', 'Business + QA approve the case inventory; mandatory pass rule is 100%.'),
        ('Human effort', 'Active hours by role for requirements, design, coding, review, testing, fixes and handoff. Record new governance/onboarding effort separately.', 'Engineering agrees comparable scope and time-recording method.'),
        ('Elapsed time', 'Start to ready-for-review for the same work; split execution, queue, reviewer and external-service wait.', 'Delivery Lead agrees start/stop events and exclusions.'),
        ('Rework and first-pass quality', 'Tasks accepted without code repair / evaluated tasks; count correction cycles and reviewer findings by severity.', 'QA locks task set and critical tests before execution.'),
        ('Total cost', 'Human hours × approved rates + measured model, tool, compute/storage and allocated service costs. Retain source/date/currency.', 'Budget Owner approves rates, allocation and contingency.'),
        ('Operation and resilience', 'Approved task limits, concurrency, restart/restore and duplicate-prevention cases; expected/actual results.', 'Platform/QA approve numeric service targets before qualification.'),
    ]) + band('Current status', 'Quality pass conditions are proposed for scope approval. Baseline values, efficiency targets, staffing/rates and measured results have not been supplied. Record owner, due date, approval and evidence in the decision register; do not populate invented savings.') + '<h2>Reporting rule</h2><p>Report absolute values and differences on the same scope. Separate active engineering work from external waits. Explain sample size and repeatability; a ten-task coding benchmark supports qualification and does not establish organization-wide ROI.</p>', '4.9.1 · Measurement and budget basis')
    add_page(document, 'platform-readiness-register', heading('Current readiness · status as of 6 November 2026', '9.1 Capability and evidence status', 'The blueprint is in progress. This register distinguishes design coverage from verified delivery.') + table(['Capability', 'Evidence currently described', 'Next evidence / accountable role'], [
        ('Regional platform and workspace', 'Design defined; integrated release evidence not supplied.', 'Release manifest, approved host/identity and install demonstration · Platform Owner + Addlly'),
        ('Coding execution', 'Supporting notes describe a local pilot; enterprise/full-lifecycle verification not established.', 'Protected ten-task benchmark and exact pipeline/runtime evidence · Engineering + QA'),
        ('Model and tool routes', 'Proposed selections and limits; regional activation not evidenced.', 'Signed route/tool manifest, prices and connection/evaluation results · service owners'),
        ('Japan reference', 'Validation method defined; authoritative manifest and approved cases not supplied.', 'J0 baseline decision and native reviewer · Japan Business + QA'),
        ('Guardrails and evaluations', 'G01–G19, R01–R08 and 317 proposed evaluator IDs documented; execution status unconfirmed.', 'Applicability, mandatory tests, calibration and results · Security + Agent Governance + QA'),
        ('Platform and POC handoff', 'Two packages and pass conditions defined; receiving team and execution evidence pending.', 'Separate manifests, case results, support and KT receipt · Platform + Business + Technical'),
    ]) + rules([
        ('Proposed / designed', 'A specification exists. It creates no implementation, approval or passed-test claim.'),
        ('Built / verified', 'A versioned artifact exists; verified requires retained expected/actual test evidence for that version.'),
        ('Approved', 'The authorized owner records the exact version, decision, conditions and effective date.'),
    ]) + band('Update rule', 'Before each milestone review, the Delivery Lead updates status, evidence link, blocker, named owner and forecast. “Not supplied” means this publication has no supporting record; it does not assert that work has not occurred elsewhere.'), '9 / Readiness and decisions')


def governance_and_plan(document):
    replace(document, 'baseline-22', heading('Delivery ownership · roster to be completed by MetLife and Addlly', '7 Roles and responsibilities', 'Assign a named person and deputy to each decision before dependent work starts.') + table(['Accountable role', 'Decision / delivery responsibility', 'Roster status'], [
        ('MetLife Sponsor + Addlly Delivery Lead', 'Agree scope, resources, escalation, budget basis and delivery commitment.', 'Names, deputies and capacity to confirm'),
        ('Business Product Owner', 'Accept context and scope; prioritize work; decide POC handoff with the Technical Reviewer.', 'Name and response window to confirm'),
        ('Japan Business Owner + QA Lead', 'Approve J0 baseline, protected expected results and native review; record J1 comparison and formal POC acceptance.', 'Names and Japanese reviewer to confirm'),
        ('Engineering Technical Lead + QA Lead', 'Approve delivery/test plan; review code, defects, benchmark and package evidence independently of authors.', 'Names and weekly review capacity to confirm'),
        ('Platform + Operations owners', 'Verify regional hosting, service access, installation, recovery, support and platform receipt.', 'Names, service tickets and support terms to confirm'),
        ('Architecture + Security + Agent Governance', 'Approve design, applicable controls, model/tool activation and safety evidence.', 'Gate owners and deputies to confirm'),
        ('Data + Privacy/Records + Compliance', 'Approve inputs, language/content where applicable, data handling, retention and permitted use.', 'Relevant market/control owners to confirm'),
        ('Budget Owner', 'Approve total estimate, rates, usage limits, contingency and variance actions.', 'Name and funding decision to confirm'),
    ]) + band('Approval capacity is a dependency', 'The Delivery Lead records each person’s authority, availability, response target and backup in the Gate Roster. Parallel activities require available capacity for engineering, QA and review; a role name alone is not staffing.') + '<h2>Independence and authority</h2><p>People may hold compatible roles. Authors cannot be their sole independent reviewer or final acceptor. Authorized MetLife owners retain enterprise architecture, infrastructure, merge, formal UAT and release decisions. Detailed permissions remain in Sections 7.1–7.2.1.</p>', '7 · Accountable roles and roster')
    replace(document, 'baseline-24', heading('Decision register · proposals awaiting named owner decisions', '9 Decisions needed to commit delivery', 'Close the input and resourcing decisions before dependent work; record test decisions after execution.') + table(['Decision / proposed latest date', 'Owner and closure evidence'], [
        ('D01a · Japan input baseline<br><b>27 Nov 2026</b>', 'Japan Business + QA: signed J0 manifest, scope/rules, fixture versions, protected expected results and named language reviewer. No result claim is required to approve the input.'),
        ('D02 · Scope and ownership<br><b>20 Nov 2026</b>', 'Sponsor + Delivery Lead: packages A/B, acceptance method, gate roster, named authorities/deputies and change boundary.'),
        ('D03 · Platform enablers<br><b>14 Dec 2026</b>', 'Platform/service owners: approved regional host, identities, repository/Boards, models, scanners and evidence routes with successful connection and denied-action results.'),
        ('D04 · Capacity and budget<br><b>4 Dec 2026</b>', 'Delivery Lead + Budget Owner: role-hours, reviewer availability, exact rates, total estimate, contingency and approved caps. Reforecast if access or staffing is late.'),
        ('D05 · Cases, data and service targets<br><b>4 Dec 2026</b>', 'Business + QA + Data/Security/Platform: mandatory case inventory, permitted data, control applicability, retention and measurable operating limits.'),
        ('D01b · Japan generated result<br><b>1–5 Feb 2027 review</b>', 'Japan Business + QA: J1 case-level comparison, native review, accepted differences and critical defects closed. Engineering benchmark is a separate qualification result.'),
        ('D08 · Handoff readiness<br><b>8–12 Feb 2027 review</b>', 'Platform and POC receiving owners: separate A/B manifests, Section 6.3 passes, support/KT, defects and receipt decision. Target transfer around 15 Feb.'),
        ('D10 · Committed dates<br><b>After D02–D05 evidence</b>', 'MetLife + Addlly Delivery Leads: approved capacity and dependency plan. Formal MetLife validation dates remain separate and unagreed.'),
    ]) + band('Register status', 'These are proposed decisions and deadlines. The blueprint records no signed closure. Each live decision needs a named owner/deputy, status, due date, version, evidence and decision date in Azure Boards or the authoritative MetLife record.') + '<p>Later live-outcome claims use a separate authorization and measurement charter. They do not block mock POC handoff.</p>', '9 · Decisions and proposed deadlines')
    replace(document, 'v22-schedule', heading('Schedule credibility · dependencies, capacity and contingency', '10.1.1 Conditions behind the target', 'Around 15 February 2027 is a planning target until owners validate this chain and staff the work.') + '<div class="executive-route"><span>Scope + Japan baseline</span><i>→</i><span>Cases + design</span><i>→</i><span>Working access</span><i>→</i><span>Build + validation</span><i>→</i><span>Handoff review</span></div>' + table(['Dependency / proposed latest date', 'Owner / evidence', 'Effect if late'], [
        ('Scope and gate roster · 20 Nov', 'Sponsor + Delivery Leads: package scope and named decision holders.', 'Re-estimate unapproved work; do not treat scope as fixed.'),
        ('Japan J0 baseline · 27 Nov', 'Japan Business + QA: signed input manifest and expected behavior.', 'Dependent Japan generation and comparison move; independent platform work may continue.'),
        ('Design, tests, staff and budget · 4 Dec', 'Architecture, QA, Delivery and Budget owners: approved plan, role-hours and rates.', 'Recalculate parallel work and target; do not absorb missing capacity as an assumption.'),
        ('Verified enablers · 14 Dec', 'Platform/service owners: approved identity, capacity, models/tools and test connections.', 'Blocked dependent integration/build moves; ≥7-day MetIQ onboarding is only a planning minimum.'),
        ('Results and defect review · 1–5 Feb', 'Platform, Japan Business, Technical and QA: evidence and blocking-defect disposition.', 'Use an explicit recovery plan and revised forecast; scope/quality gates remain in force.'),
    ]) + '<h2>Capacity assumptions to confirm</h2><p>Overlapping platform, POC and test bars assume available engineering and independent QA capacity. Confirm role-hours by week, Japanese review sessions and decision turnaround. No staffing quantities or effort estimates have been approved in this publication.</p><h2>Contingency and forecast</h2><p>15 December–3 January is a proposed coverage allowance. The 8–12 February window already includes regression and packaging; it is not additional free buffer. Delivery owners must calculate float and reserve after task estimates and dependency dates are accepted, then update the forecast weekly.</p>', '10.1.1 · Delivery assumptions and dependency chain')
    replace(document, 'baseline-26', heading('Proposed milestones · preparation and build', '10.2 Scope, readiness and engineering', 'Dates are planning windows. Exit evidence determines whether dependent work can start.') + table(['Window', 'Accountable lead', 'Exit evidence / dependency'], [
        ('6–20 Nov 2026', 'MetLife Sponsor + Addlly Delivery Lead', 'Blueprint review; packages A/B, scope and acceptance method agreed; named gate roster. Status: blueprint in progress.'),
        ('9–27 Nov 2026', 'Japan Business Owner + QA Lead', 'J0 reference manifest, synthetic fixtures, expected results and native reviewer confirmed. Depends on source permission and scoped behavior.'),
        ('23 Nov–4 Dec 2026', 'Architecture + Engineering + QA', 'Design, protected cases, service targets, control applicability and staffed/budgeted plan approved. Depends on affected scope/baseline decisions.'),
        ('30 Nov–14 Dec 2026', 'Platform Owner + Addlly Technical Lead', 'Platform foundation and verified regional model/tool, identity, repository and runtime routes. Work starts only with its own prerequisites.'),
        ('4–15 Jan 2027', 'Addlly Engineering Lead', 'Approved requirements connected to code generation, independent review and traceability. Depends on design and verified platform enablers.'),
        ('11–22 Jan 2027', 'QA Lead + Security / Agent Governance', 'Protected quality, safety, control and recovery tests executed; exact-version platform evidence and defect list retained.'),
    ]) + band('Parallel-work rule', 'Planning, synthetic fixtures and design may continue with available inputs. Code and environment preparation may overlap only when each has its required approvals and staffed capacity. Start the application only after both source/image checks and environment readiness pass.') + '<h2>Year-end allowance</h2><p>No required approval gate is assumed available from 15 December to 3 January. Confirm staff, deputies and service coverage before scheduling work in that window.</p>', '10.2 · Preparation and build milestones')
    replace(document, 'baseline-27', heading('Proposed milestones · validation and transfer', '10.4 Validation and handoff', 'Review both platform readiness and Japan-reference evidence before the transfer.') + table(['Window', 'Accountable lead', 'Exit evidence / dependency'], [
        ('18–29 Jan 2027', 'Japan Business + QA; Addlly Engineering', 'Generated Japan POC compared with J0 cases; native review, expected/actual results and differences recorded. Depends on working platform and locked cases.'),
        ('25 Jan–5 Feb 2027', 'Engineering + QA', 'Approved bounded change and synthetic proposal demonstrated; defects fixed and affected regression rerun.'),
        ('1–5 Feb 2027', 'Platform + Japan Business + Technical + QA', 'Separate A/B readiness findings; J1 reference decision; residual defects, risks and receiving-team actions assigned.'),
        ('8–12 Feb 2027', 'Addlly Delivery Lead + receiving owners', 'Blocking findings closed; final regression, manifests, installation/operating guides, KT and support arrangements reviewed.'),
        ('Around 15 Feb 2027', 'MetLife Platform + Business/Technical owners', 'Receive packages A/B with their exact-version evidence and decisions. One open POC handoff PR; platform release and source recorded separately.'),
    ]) + '<h2>10.5 Decision at the target date</h2>' + rules([
        ('Ready', 'All Section 6.3 criteria pass, receiving owners are named and both package decisions are recorded. Transfer and schedule MetLife formal validation.'),
        ('Return for correction', 'A mandatory item fails or is missing. Record the blocker, owner and revised forecast; retain the candidate and evidence.'),
        ('Close or rescope', 'An authorized sponsor decision ends or changes the work. Preserve evidence and approve the revised scope, cost and dates before continuing.'),
    ]) + band('Formal acceptance remains separate', 'MetLife leads formal QA/UAT and records final POC acceptance. Real-interface SIT is relevant only to separately authorized market integration. Formal-validation and production dates are not committed by this target.'), '10.4–10.5 · Validation and handoff milestones')
    replace(document, 'baseline-23', heading('MetLife validation · after candidate handoff', '8 Formal validation and support', 'MetLife reviews the exact platform release and POC candidate in its approved test arrangements.') + table(['Step', 'MetLife responsibility', 'Addlly contribution'], [
        ('Prepare', 'Approve formal cases, environment, fixtures, reviewers and schedule for each package. Record the candidate and configuration.', 'Supply manifests, setup instructions, draft cases and development evidence.'),
        ('Validate', 'Execute applicable platform QA/UAT and Japan business UAT. Mock market interfaces remain the current POC boundary.', 'Explain results and reproduce issues against the approved baseline.'),
        ('Correct', 'Log defect, severity and scope; authorize applicable correction and retest the exact replacement candidate.', 'Fix in-scope defects, repeat affected checks and update manifest/evidence/PR.'),
        ('Accept', 'Record platform and final POC decisions, limitations and receiving/support ownership in authoritative MetLife systems.', 'Complete agreed training and transfer; retain required evidence.'),
    ]) + '<h2>8.1 Later integration and production</h2><p>Any real CRM, channel, sales or outcome-feed connection needs separate scope, access, owners and dates. MetLife leads that integration and real-interface SIT. Production activation requires its own operational, security and release evidence; Appendix E and Section 8.3.1 describe those conditional obligations.</p><h2>8.2 Support agreement before receipt</h2><p>Name service and incident owners, hours of coverage, response/escalation targets, correction period, supported versions and change-request route. These terms are pending; neither package implies unlimited maintenance or a production service level.</p>' + band('Stop and recover', 'Operations handles incidents through the agreed support route. Pause unsafe agent use, preserve evidence, investigate and retest before authorized resumption. MetLife retains release and rollback authority.'), '8 · Formal validation and support')


def concise_references(document):
    # Platform operation is current scope; live market-outcome measurement is conditional.
    page = document.get_element_by_id('v22-agentops')
    for banner in page.xpath('.//*[contains(@class,"scope-banner") or contains(@class,"boundary-banner")]'):
        banner.getparent().remove(banner)
    for element in list(body(document, 'v22-agentops')):
        if 'Reference design for a separately approved future outcome study' in element.text_content():
            element.getparent().remove(element)
    content = body(document, 'v22-agentops')
    content.insert(0, html.fromstring('<p class="story-kicker">Current scope · regional AIAE platform operation</p>'))
    replace(document, 'baseline-70', heading('Technical reference · tooling responsibilities', '1.5 Developer tools and the AIAE workflow', 'Developer assistance and platform governance have different responsibilities in this delivery.') + '<p>MetLife may use its approved coding tools within the engineering workflow. Tool selection does not transfer business, security, testing or release authority. Confirm the capabilities and terms of the selected product/version through MetLife’s approval process.</p>' + table(['Responsibility', 'AIAE delivery requirement', 'Human / enterprise responsibility'], [
        ('Business meaning', 'Source-linked context, requirements and open questions.', 'Business owners resolve material gaps and approve scope.'),
        ('Engineering', 'Generate and review managed code against an approved plan.', 'Engineers review changes and own external/human components.'),
        ('Controls', 'Enforce tool permissions, protected tests, budgets and audit evidence.', 'MetLife approves policy, architecture, service routes and exceptions.'),
        ('Validation', 'Provide development checks and exact-version results.', 'MetLife leads formal QA/UAT and final acceptance.'),
        ('Release and operation', 'Provide platform/POC manifests, runbooks and reviewed changes.', 'MetLife controls merge, enterprise deployment, support and production release.'),
    ]) + '<h2>1.5.1 Workflow boundary</h2><p>Approved business basis → requirements and design → controlled code changes → independent checks → two-package handoff. A coding tool may assist the implementation stages; the approved delivery contract governs the whole journey.</p><h2>1.5.2 Selection evidence</h2><p>Record the approved product/version, allowed data/actions, ownership, audit route and measured task results. Compare tools on the same protected task set before making cost or performance claims.</p>', '1.5 · Developer tools and platform responsibilities')
    retire(document, 'copilot-comparison-workflow', 'baseline-70')
    retire(document, 'copilot-comparison-controls', 'baseline-70')
    # Preserve reusable-pattern rules without repeating a whole validation page.
    body(document, 'baseline-8').append(html.fromstring('<p class="source-caption">Reuse rule: reviewed, data-free engineering patterns may inform another market. Japan approval does not transfer data, credentials, rules, model routes or acceptance to that market.</p>'))
    retire(document, 'japan-regional-reuse', 'baseline-8')
    replace(document, 'solution-extension', heading('Future scope · separate authorization and estimate', '3.4 Future reuse and extension', 'Preserve useful patterns while keeping new market and domain delivery outside the current handoff.') + table(['Future request', 'Reusable starting point', 'New decision and evidence'], [
        ('Another region', 'Signed platform release, templates and data-free patterns.', 'New regional hosting, identity/model/tool routes, data/retention policy, tests and activation owner.'),
        ('Another market or lead journey', 'Reviewed requirement/design patterns and engineering controls.', 'New market rules, language pack, supplied-score contract, interfaces, expected results and scope estimate.'),
        ('Different business domain', 'The engineering workflow and approved extension interfaces.', 'Domain owner, risks, sources, specialist roles, validation pack and approved architecture change.'),
        ('Voice or other new channel', 'Controlled generation, permission checks, audit and review.', 'Channel/telephony service, consent/disclosure, language/content review, latency/error/transfer cases and MetLife integration.'),
        ('Joint venture / separate operator', 'Permitted signed software package and documentation.', 'Separate licence/security/data/access decision, receiving operator and independent test/acceptance plan.'),
    ]) + band('No implied commitment', 'These are reference designs. A request starts discovery, impact review and an estimate. No additional market launch, live channel, training of a prediction model or production deployment is included in packages A/B.') + '<h2>Admission rule</h2><p>Approve the owner, permitted inputs, data location, role/tool permissions, tests and support model before enabling an extension. Reuse software patterns only; keep regional data, credentials, logs, decisions and customer content inside their authorized boundary.</p>', '3.4 · Future reuse boundaries')
    replace(document, 'v22-reuse1', heading('Future scope · demonstrations to define before approval', '3.4.1 Reuse demonstration catalogue', 'Each exercise records scope, inputs, expected result, reviewer and outcome. No demonstration is claimed complete.') + table(['Exercise', 'Evidence required before claiming reuse'], [
        ('1 · Another region', 'Approved independent regional instance; install, access, isolation, restore and rollback checks.'),
        ('2 · Lead nurturing in another market', 'Market-owned rules and language; generated candidate and exact-case evidence; separate integration and acceptance.'),
        ('3 · New journey in an AIAE-built system', 'Approved impact/owner map; changed managed code; targeted and regression tests.'),
        ('4 · Separate project within one region', 'Project isolation, role boundaries and independent audit/evidence access checks.'),
        ('5 · Different business domain', 'Domain solution pack, approved specialist behavior, source-linked requirements and separate validation.'),
        ('6 · Future voice bot', 'Qualified voice services and content; turn-taking, interruption, latency, consent, transfer and recovery cases.'),
        ('7 · Hybrid new/existing application', 'Registered managed components and read/write boundaries; human owners test and accept their interfaces.'),
        ('8 · Human component beside AIAE code', 'Approved contract/version, component ownership, no unauthorized modification and end-to-end regression.'),
    ]) + band('Planning rule', 'Owners estimate delivery after discovery. A paper exercise proves a design discussion; a mock demo proves only its fixtures. Live connections and broader business outcomes require separately authorized evidence.'), '3.4.1 · Future demonstration catalogue')
    retire(document, 'v22-reuse2', 'v22-reuse1')
    retire(document, 'v22-voice', 'solution-extension')
    replace(document, 'v22-monitoring', heading('Future scope · authorized market evidence only', '4.8.3 Market monitoring and evidence', 'Live monitoring and outcome claims require a separate approved data route and study scope.') + table(['Access mode', 'Permitted conclusion'], [
        ('No market evidence', 'Use synthetic demonstrations only. Record evidence unavailable; make no live diagnosis, attribution, improvement or outcome claim.'),
        ('Approved report/export', 'Analyze only the supplied fields and period. State omissions, delay and uncertainty; proposals remain subject to human review.'),
        ('Approved read-only feed', 'Use only authorized fields, purpose, retention and service limits. Access alone does not prove that an intervention caused a result.'),
    ]) + '<h2>4.10 Outcome data contract</h2><p>The Business and Data owners approve the contract; MetLife IT owns endpoints, credentials and connections. This contract does not create a live-system dependency for packages A/B.</p>' + table(['Required field', 'What owners must agree'], [
        ('Purpose, owner and source', 'Approved use, accountable owner, authoritative source, region and permitted fields. Identify each system, module, host and supporting service where relevant.'),
        ('Events and identity', 'Source/event version, unique event ID, approved subject or pseudonymous key, timestamp, action/decision and outcome. Declare any supplied-score reference.'),
        ('Delivery and matching', 'Endpoint or report route, frequency, freshness, retry/replay, joins and duplicates. Hold unmatched or conflicting records for Data Owner review.'),
        ('Quality and uncertainty', 'Completeness, missing fields/denominators, delayed outcomes, reconciliation and known gaps. Missing evidence is unknown, not zero or a successful result.'),
        ('Access, retention and interpretation', 'Read-only permissions, export restrictions, retention and audit; approved outcome definition, maturity window, cohort and comparison method.'),
    ]) + band('Attribution rule', 'A last-contact timeline does not prove that a message caused a sale. A future study needs the approved comparison and safety method in E.8. Synthetic data validates workflow only; weak or insufficient evidence is inconclusive.'), '4.8.3 / 4.10 · Future monitoring and data contract')
    retire(document, 'outcome-contract', 'v22-monitoring')
    # Fix section order while retaining the original cross-reference numbers.
    for page in document.xpath('//main[@id="document"]/section[not(@id)]'):
        page.set('id', 'controlled-execution-environments')
    # Explain conditional downstream tests wherever the full lifecycle is presented.
    for sid in ['lifecycle-metlife-validation', 'delivery-readiness', 'readiness-evidence', 'baseline-63', 'v23-checklist-summary-2']:
        body(document, sid).append(html.fromstring('<p class="scope-clarifier"><b>Applicability:</b> packages A/B use approved isolated test arrangements and mock market interfaces. MetLife formal QA/UAT remains required. Real-interface SIT and market connections apply only to separately approved integration scope; they are not prerequisites for the February handoff.</p>'))
    for element in document.get_element_by_id('agent-handoffs-detail').xpath('.//p'):
        if element.text and 'The next four pages' in element.text:
            element.text = 'Read down the page. Paired boxes show parallel work. The detailed stage tables are grouped in Technical reference H, Sections 4.3.2a–d.'
    # Link every acceptance section back to the same two-package contract.
    replace(document, 'gap-success', heading('Evidence index · authoritative criteria and records', 'E.16 Acceptance evidence index', 'Section 6.3 defines the handoff pass conditions. This index identifies supporting records.') + table(['Decision', 'Authoritative criteria / evidence', 'Owner'], [
        ('J0 · Input approval', ref('baseline-8', '2.7 Japan manifest') + '; reference identity, approved rules, fixtures and expected results.', 'Japan Business + QA'),
        ('A · Platform handoff', ref('handoff-acceptance', '6.3 A1–A3') + '; platform release manifest, control/operation tests, runbooks and receipt.', 'Platform + Technical + control owners'),
        ('J1 / B · Japan candidate', ref('japan-acceptance-evidence', '2.8') + ' and ' + ref('handoff-acceptance', '6.3 B1–B3') + '; exact-case comparison, native review, scans/tests, trace and handoff PR.', 'Japan Business + QA; Business Product Owner + Technical Reviewer'),
        ('Formal validation', ref('baseline-23', '8 MetLife validation') + '; approved formal cases, actual results, defects, retests and exact-version acceptance.', 'MetLife QA/UAT + receiving owners'),
        ('Later real integration / activation', 'Separate scope and Sections 8.3.1 / E.21 as applicable; real-interface SIT and production-readiness records.', 'MetLife integration, release and Operations owners'),
        ('Future business improvement', 'Separate Outcome Validation Charter under E.8; authorized observations, comparison, safety and decision.', 'Business + Data owners'),
    ]) + band('Evidence record', 'Expected/actual outcome, case ID, fixture/environment, timestamp, actor, source/code/image/configuration versions, defect link, reviewer and named decision. A planned test, defined control or signed checklist is not an executed result.'), 'E.16 · Acceptance evidence index')


def split_reference_table(document, sid, next_id, titles, split, lead, note):
    source = body(document, sid).xpath('.//table')[0]
    text = lambda e: escape(' '.join(' '.join(e.itertext()).split()))
    headers = [text(c) for c in source.xpath('./thead/tr/th')]
    rows = [[text(c) for c in row.xpath('./td')] for row in source.xpath('./tbody/tr')]
    replace(document, sid, heading('Reference register · proposed values require approval', titles[0], lead) + table(headers, rows[:split]) + band('Continued', ref(next_id, titles[1])) + '<p class="source-caption">These are proposed requirements and ceilings, not measured performance or evidence of a passed control.</p>', titles[0])
    add_page(document, next_id, heading('Reference register · continued', titles[1], lead) + table(headers, rows[split:]) + band('Approval and evidence', note), 'Reference / Controls and configuration')


def readable_registers(document):
    split_reference_table(document, 'guardrail-profile', 'guardrail-profile-execution',
        ('B.3 Guardrail requirements · inputs and authority', 'B.3 Guardrail requirements · execution and evidence'), 10,
        'Approve applicability and numeric settings, then test the actual control on the exact platform version.',
        'Warn at 80% of a task resource/cost ceiling; pause and checkpoint at 100%. Monthly model-budget alerts follow E.19.1. Mandatory deny cases must block, log and recover. Test malicious sources, exfiltration, forged approvals, test weakening, cancellation and restart. Numeric settings are proposed, not measured capacity.')
    # Remove the inherited version label from this edition's requirements table.
    for cell in document.get_element_by_id('guardrail-profile').xpath('.//th') + document.get_element_by_id('guardrail-profile-execution').xpath('.//th'):
        if 'v2.4' in cell.text_content():
            cell.text = 'Proposed requirement / required behavior'
    split_reference_table(document, 'reference-toolchain-detail', 'reference-toolchain-operations',
        ('E.9.1 Toolchain · models and engineering', 'E.9.1 Toolchain · security and operations'), 4,
        'Proposed routes. A product name does not establish approval, availability or integration in the regional pilot.',
        'Before dependent work, the service owner records the exact product/API/SDK/package version, regional endpoint, identity, data/retention rule and successful connection test. Resolve packages through the approved JFrog/VDI route; pin digests and scanner rules. Changed or unavailable routes require qualification or hold the capability. No “latest” versions or assumed fallback availability.')
    split_reference_table(document, 'agent-task-budgets', 'agent-task-budgets-operations',
        ('E.19.1 Agent ceilings · design and build', 'E.19.1 Agent ceilings · review and operations'), 14,
        'Maximums per request; all retries share the same token, elapsed-time and spend ceilings. Stop at the first reached ceiling. Long deterministic tests need separately approved limits.',
        'Proposed monthly model envelope: 1 billion input + 200 million output tokens; US$5,000 model-spend cap. These independent ceilings are not an estimate, guaranteed number of runs, entitlement or verified quota. Alert at 70%; Budget Owner review at 85%; stop at 100%, with no rollover. Approve exact regional routes and prices first; lower service limits prevail. Human, tool, cloud, storage and support costs belong in the total estimate.')
    for element in body(document, 'baseline-29').xpath('./ul'):
        element.getparent().remove(element)
    body(document, 'baseline-29').append(html.fromstring('<div><h2>Which roles run in this pilot?</h2>' + table(['Activation group', 'Rule for the approved Japan plan'], [
        ('Required responsibilities', 'Intake/clarification, approved planning and tests, controlled build, independent code/security checks, evidence and handoff must be covered. Deterministic checks retain their own pass authority.'),
        ('Task-specific specialists', 'Invoke UI, schema, integration, AI, infrastructure and change-impact roles only where the approved task needs them. Record the reason, permissions and evaluation coverage.'),
        ('Monitoring demonstration', 'Use synthetic signals for the agreed proposal/recovery cases. Live market monitoring and business-outcome studies require separate authorization.'),
    ]) + '<p class="source-caption">The catalogue defines 28 logical responsibilities. It does not require 28 sequential model calls or 28 deployed services. The signed plan identifies active roles and the exact route for each. Role pages define inputs, outputs, permissions and controls; examples use synthetic data.</p></div>'))


def reconcile_references(document):
    replace(document, 'baseline-10', heading('Technical reference · architecture reading key', '3.1.1 Read the architecture views', 'The overview separates the engineering platform, its workers and the generated application.') + table(['Boundary', 'Meaning'], [
        ('Human decisions', 'Business and technical reviewers approve context, requirements, design, cases and handoff. Enterprise governance stays in MetLife systems.'),
        ('AIAE platform', 'Regional workspace/API, saved workflow, policy and Tool Broker coordinate approved roles and services. Platform state and audit remain regional.'),
        ('Engineering workers', 'Approved pipeline workers perform source/image checks. Application development runs in a separate authorized runtime using synthetic fixtures and mocks.'),
        ('Generated Japan POC', 'Separate source/package, identity, application data and runtime. It cannot inherit platform administrative permissions.'),
        ('MetLife continuation', 'Receive platform and POC packages; lead formal QA/UAT. Separately authorized real-market connections require their own SIT and acceptance.'),
        ('Future operation', 'Production release, additional regional activation and live market monitoring require separate scope and operational evidence.'),
    ]) + '<h2>3.1.2 Design principles</h2><p>Use approved regional services and exact versions; preserve separate identities and evidence. Changed artifacts renew affected approvals. AIAE cannot approve its own policies or deploy an autonomous platform change.</p>' + band('Diagram numbers', 'Architecture diagrams group capabilities. The authoritative execution stages are 00–09 and MetLife gates M1–M5 in Sections 4.3.2a–d. Use those stage IDs in work items, evidence and test records.'), '3.1.1–3.1.2 · Architecture reading key')
    replace(document, 'delivery-readiness', heading('Technical reference · generated POC continuation', '4.13 Handoff and MetLife validation', 'This is the package B validation route; package A has its own platform readiness and receipt decision.') + '<div class="executive-route"><span>Candidate + evidence</span><i>→</i><span>Receive + review PR</span><i>→</i><span>Formal QA/UAT</span><i>→</i><span>Record acceptance</span></div>' + table(['Activity', 'Owner and evidence'], [
        ('Before dependent work', 'MetLife control owners record applicable governance, architecture and service-access decisions. A submitted ticket does not prove working access.'),
        ('Candidate transfer', 'Addlly supplies the Section 6.2 manifest and open POC handoff PR. Business/Technical owners assess Section 6.3 readiness using independent QA evidence.'),
        ('Formal test setup', 'MetLife confirms environment, exact version, reviewers and approved cases. Current market interfaces remain mocks. Platform service integrations are checked where used.'),
        ('Test and correct', 'MetLife executes QA/UAT and records results. Approved in-scope defects return to Addlly for development checks, an updated candidate/PR and MetLife retest.'),
        ('Final POC acceptance', 'Authorized MetLife owners record the exact-version decision and limitations. This decision does not authorize production operation.'),
    ]) + band('Separate integration work', 'A real CRM, channel, sales or outcome connection requires its own approved scope, access, estimate and schedule. MetLife leads integration and real-interface SIT. Those activities are not prerequisites for the February packages A/B handoff.') + '<p>Authoritative formal-test and acceptance records remain in MetLife systems; AIAE links the permitted evidence and approved correction tasks.</p>', '4.13 · POC handoff and MetLife validation')
    replacements = {
        'A business or technical owner asks for a change to an approved lead-nurturing system. AIAE turns the request into a reviewed plan, tested code and a pull request. People decide what is built and whether it is released.': 'An owner requests a bounded change to the approved application. AIAE prepares a reviewed plan, tested code and a pull request.',
        'A new live channel, CRM connector or scoring model is a separate decision. AIAE’s dev environment result alone does not approve customer contact.': 'A new live channel, CRM connection or scoring model requires separate scope. Development tests do not authorize customer contact.',
        'configures real SIT/UAT interfaces': 'configures approved formal test arrangements',
        'MetLife configures the separate test environment and executes integration/UAT.': 'MetLife configures the approved formal QA/UAT environment. Real-market SIT requires separately approved integration scope.',
        'MetLife separately proves UAT interfaces and journeys.': 'MetLife separately validates the approved journeys; real-market interface tests require separately approved integration scope.',
        'MetLife engineers connect real systems and run integration testing and human UAT.': 'MetLife leads formal QA/UAT. Any real-system connection and its SIT require separately approved integration scope.',
        'MetLife runs real-interface SIT and business UAT.': 'MetLife runs business UAT; real-market SIT applies only to separately approved connections.',
        'This protocol closes the GAP-11 design decision.': 'This is the proposed method for the GAP-11 outcome-study decision; owner approval is still required.',
        'A/B · Bounded change': 'Change classes A/B · Bounded change',
        'C · Structural change': 'Change class C · Structural change',
        'D · New market or system': 'Change class D · New market or system',
        'AIAE hands over the tested POC candidate package': 'For package B, AIAE hands over the tested POC candidate',
        'Benchmark results inform D01': 'Benchmark results inform D01b',
        'Benchmark results remain D01 (Section 9).': 'Record benchmark qualification alongside D01b (Section 9); it is separate from J0 input approval.',
    }
    flow_labels = {'02 · Discover': '00–02a · Define', '03 · Design': '03–05 · Design/plan', '04 · Build': '06–06b · Build', '05 · Handover': '07–09 · Validate/handoff', 'MetLife UAT': 'M3–M5 · MetLife', 'Real interfaces, SIT and decision': 'Formal QA/UAT and decision'}
    flow_node = document.get_element_by_id('baseline-13')
    for node in document.xpath('//main//text()'):
        value = str(node)
        for old, new in replacements.items():
            value = value.replace(old, new)
        if flow_node in node.getparent().iterancestors():
            for old, new in flow_labels.items():
                value = value.replace(old, new)
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)

    # Give the source-input reference a proper page heading.
    body(document, 'baseline-14').xpath('./h3')[0].tag = 'h1'
    # Source ambiguity is owned and blocks approval of any dependent baseline.
    content = body(document, 'regional-source-register')
    content.append(html.fromstring(band('Source-version decision', 'Business/source owners must identify the authoritative versions of the Market Validation Approach and Request before using their content in the J0 baseline. Preserve filename, internal version and checksum, record the signed clarification, and retain superseded files. A filename alone cannot establish the baseline.')))
    # Expose future-only risk applicability in the risk register itself.
    content = body(document, 'gap-raid')
    content.append(html.fromstring('<p class="scope-clarifier"><b>Risk applicability:</b> platform access, Japan fixtures, review capacity and control evidence affect this handoff. Real-market CRM/channel/outcome feeds affect only separately authorized integration or studies; use approved mocks for the current POC.</p>'))


def finish_integrity(document):
    """Resolve inherited scope conflicts and repeated presentation at the source."""
    replace(document, 'scope-catalogue', scope_cards(
        '2.1 AIAE platform · In scope',
        'The capabilities and engineering outputs included in the current regional delivery.',
        'Delivery focus', 'Build the reusable platform and demonstrate the agreed Japan POC.', [
            ('Regional workspace', 'Browser workspace, API, versioned project record and agent workflow in one regional installation.', 'MetLife provides', 'Approved hosting, identities and working platform-service access.'),
            ('Japan POC validation', 'Recreate the behavior agreed in the Japan reference and record case results, defects and differences.', 'Evidence', 'Approve the input baseline at J0; review the generated results at J1.'),
            ('Requirements and design', 'Prepare source-linked requirements, prototypes, architecture, data schemas, mock contracts and protected tests.', 'Approval', 'Named owners approve material rules and design before dependent code.'),
            ('Build and verify', 'Generate code on task branches, review it independently and test the exact candidate in an isolated runtime.', 'Branch limit', 'Passing task PRs may auto-merge into development only under approved policy.'),
            ('Reviewable handover', 'Provide platform and POC releases, manifests, test evidence, operating guides and training.', 'Handoff', 'Submit the POC pull request for MetLife review; AIAE cannot merge into main.'),
            ('Controlled change', 'Demonstrate a bounded enhancement and an improvement proposal using synthetic events.', 'Recheck', 'Preserve expected results, rerun affected tests and record the new handoff decision.'),
        ], '<b>Reuse:</b> Engineering workflows, templates and tests can be reused after review. Market rules and operating decisions remain specific to the approved implementation.'
    ), '2.1 · AIAE platform · In scope')
    replace(document, 'scope-aiae-limited-page', scope_cards(
        '2.2 In scope with limits',
        'These activities are included when the stated approvals and controls are in place.',
        'Condition', 'A missing or revoked prerequisite pauses the work that depends on it.', [
            ('Approved sources and samples', 'Use only sources approved for the named purpose, project, region and version.', 'Data limit', 'Synthetic or approved non-production samples only. Never copy actual customer records to create synthetic datasets.'),
            ('Human decisions', 'Named reviewers approve context, requirements, design, protected cases and candidate handoff.', 'Before use', 'Record the applicable agent, security and privacy approvals.'),
            ('Code adaptation', 'Compare the approved repository with its accepted baseline and update registered AIAE-managed modules.', 'Ownership limit', 'Resolve missing intent first; human-owned or inaccessible components stay with their owners.'),
            ('Development test evidence', 'Run positive, negative, boundary, security and recovery cases with approved mocks.', 'What it proves', 'Results support candidate handoff. MetLife separately leads formal QA/UAT and acceptance.'),
            ('Development resources', 'Use approved regional capacity and identities. Create or pause only delegated runtime resources.', 'Permission limit', 'Deletion needs explicit human approval. Retain required audit and test evidence.'),
            ('Improvement proposals', 'Use permitted test, review and platform-health evidence to propose a change.', 'Change control', 'Impact review, independent checks and human approval precede use of the change.'),
        ], '<b>Record each decision:</b> Approver, authority, version, evidence and conditions. Unrelated work may continue when its own prerequisites are satisfied.'
    ), '2.2 · AIAE platform · In scope with limits')
    replace(document, 'scope-aiae-out-page', scope_cards(
        '2.3 AIAE platform · Out of scope',
        'These activities are excluded from the current platform and Japan POC delivery.',
        'Phase boundary', 'Use mock market interfaces. Live integration and production use need separate scope.', [
            ('Production data and credentials', 'No production customer, lead, policy or live business records; no production reads, writes or credentials.', 'Use instead', 'Approved test fixtures under the data limits in Section 2.2.'),
            ('Live market connections', 'No live CRM, LMS/AMS, sales, messaging, API/database or production-feed integration, local mapping or market integration test.', 'Use instead', 'Approved mock contracts and synthetic events.'),
            ('Production release and operation', 'No live customer communication, production deployment or operation of market systems.', 'Authority', 'MetLife controls enterprise infrastructure changes, release and operations.'),
            ('Additional market requirements', 'No market journey, consent, channel or scoring rules beyond the approved Japan behavior.', 'Later phase', 'Agree the local requirements, estimate and acceptance criteria separately.'),
            ('Ownership of external systems', 'No takeover or maintenance of the original Japan POC or human-owned systems.', 'Reference only', 'Use the Japan POC to validate the generated candidate.'),
            ('New prediction models', 'No training, tuning or recalibration of propensity, scoring or recommendation models.', 'Permitted input', 'Test supplied score fixtures or approved deterministic rules.'),
            ('Autonomous platform changes', 'Agents cannot change or deploy their own services, models, permissions or guardrails.', 'Change owner', 'The Platform Owner approves changes through authorized engineering controls.'),
            ('Regional sharing or rollout', 'No cross-region sharing of customer/project records, memory, indexes, logs, telemetry or backups.', 'Separate decision', 'Each additional installation needs its own scope and activation approval.'),
        ], '<b>Infrastructure:</b> AIAE may prepare and check templates. Authorized MetLife pipelines apply enterprise changes; project agents retain only approved development-runtime permissions.'
    ), '2.3 · AIAE platform · Out of scope')

    # Correct the operative wording, including diagrams, instead of appending
    # a repeated disclaimer under a conflicting statement.
    replacements = {
        'MetLife reviews or merges it under its controls and leads SIT, QA and UAT.': 'MetLife reviews or merges it under its controls and leads formal QA/UAT.',
        'MetLife owns its review or merge and leads SIT, QA and UAT.': 'MetLife owns its review or merge and leads formal QA/UAT.',
        'MetLife reviews the PR, executes SIT / QA / UAT and accepts after all required UAT cases pass.': 'MetLife reviews the PR, executes formal QA/UAT with mock market interfaces and decides acceptance after required cases pass.',
        'MetLife owns enterprise approvals, integration, SIT, QA, UAT and final acceptance.': 'MetLife owns enterprise approvals, formal QA/UAT and final acceptance. Real-market integration requires separate scope.',
        'MetLife leads SIT, QA and UAT after Stage 09.': 'MetLife leads formal QA/UAT after Stage 09.',
        'Formal SIT, QA, UAT and final POC acceptance remain MetLife-led activities.': 'Formal QA/UAT and final POC acceptance remain MetLife-led activities.',
        'MetLife continues its governance and integration work, leads SIT, QA and UAT, and records final POC acceptance.': 'MetLife leads formal QA/UAT within the agreed POC boundary and records final POC acceptance.',
        'MetLife leads enterprise integration, SIT, QA, UAT and final POC acceptance.': 'MetLife leads formal QA/UAT and final POC acceptance. Real-market integration is a separately authorized phase.',
        'MetLife leads SIT, QA and UAT.': 'MetLife leads formal QA/UAT within the approved POC boundary.',
        'MetLife runs formal SIT/QA/UAT against the handed-off version': 'MetLife runs formal QA/UAT against the handed-off version',
        'Formal SIT/QA/UAT remain MetLife-led.': 'Formal QA/UAT remain MetLife-led.',
        'MetLife controls enterprise access, integration, formal SIT/QA/UAT and the final acceptance decision.': 'MetLife controls enterprise access, formal QA/UAT and final acceptance. Market integration needs separate scope.',
        'MetLife owns live connections, enterprise PR approval/merge and integration testing, business UAT, deployment and operations.': 'MetLife reviews the handoff PR and leads formal QA/UAT. Live connections, production deployment and operation require separate scope.',
        'MetLife owns enterprise merge, live connections, SIT, business UAT, deployment and operations.': 'MetLife owns enterprise merge and formal QA/UAT. Live market integration and production operation require separate scope.',
        'real-interface UAT is MetLife-led.': 'formal QA/UAT is MetLife-led; real-market connections are excluded.',
        'The following key explains those components.': 'Section 3.1.1 in Technical reference H explains the components.',
        'Stage 06 estimates the complete approved task plan': 'Stage 05 estimates the complete approved task plan',
        'Use existing-customer records only for their permitted purpose': 'Use synthetic existing-customer fixtures only for their approved test purpose',
        'Market system database · separate': 'Generated POC database · separate',
        'No bank-partner purpose or proposed contact-hour value is a universal MetLife rule': 'No bank-partner purpose or proposed contact-hour value is a universal MetLife rule',
    }
    for node in document.xpath('//main//text()'):
        value = str(node)
        for old, new in replacements.items():
            value = value.replace(old, new)
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)

    # The two-region diagram is a deployment pattern, not a two-region promise.
    lead = body(document, 'baseline-11').xpath('./p')[0]
    lead.text = 'Current delivery establishes one approved regional installation. The diagram shows the reusable pattern for any later region: separate runtime, identities, model route, storage, logs and backups. Additional regional activation requires its own scope and approvals.'
    for sid in ['regional-rollout-page', 'regional-isolation-proof']:
        body(document, sid).insert(0, html.fromstring('<p class="story-kicker">Reusable deployment pattern · additional regions require separate scope</p>'))

    replace(document, 'lifecycle-metlife-validation', heading('Technical reference · formal validation after handoff', '4.3.2d MetLife testing and final POC acceptance', 'MetLife validates the received candidate and records the decision. Market interfaces remain mocks in this phase.') + table(['Stage', 'Required work and authority', 'Evidence and route'], [
        ('M3 · Receive and prepare', 'MetLife Engineering reviews, merges or declines the handoff PR. Confirm exact-version source, image, scan and build evidence; prepare the authorized test environment.', 'Reviewed candidate and test-readiness record → M4. Main-branch authority remains with MetLife.'),
        ('M4 · Formal technical QA', 'MetLife QA executes applicable platform-service, component, contract, security and recovery cases. Mock market interfaces remain the boundary; failures create owned defects.', 'Expected/actual results and defect decisions. Pass → M5; approved in-scope correction → 06.'),
        ('M5 · Business UAT and decision', 'MetLife users execute agreed journeys and regression. Business/QA record final POC acceptance only after all mandatory cases pass. Accepted minor limits remain versioned.', 'UAT evidence, accepted limits and receiving-owner decision. Production activation remains separate.'),
    ]) + '<h2>Correction loop</h2><div class="executive-route"><span>Record defect + approve scope</span><i>→</i><span>Repair + repeat development checks</span><i>→</i><span>Update candidate + PR</span><i>→</i><span>MetLife retests</span></div><p>Link each defect to the requirement, case, candidate, expected/actual result, severity and owner. Re-run affected checks after any change. AIAE supplies draft cases and evidence; it cannot approve its own formal acceptance.</p>' + band('Integration distinction', 'Platform-enabling connections are checked where used. Real CRM, messaging, sales or outcome connections and their SIT need separately approved scope, access, owners and dates.'), '4.3.2d · Formal QA/UAT and correction')

    # A repeated operational checklist added no requirements beyond the two
    # authoritative Japan pages; preserve its incoming reference at the result.
    retire(document, 'readiness-validation', 'japan-acceptance-evidence')
    # E.10–E.12 repeat transfer, change and evidence requirements already defined.
    # Retain their numbers as a compact index alongside the acceptance index.
    retire(document, 'readiness-evidence', 'gap-success')
    content = body(document, 'gap-success')
    content.append(html.fromstring('<h2>E.10–E.12 Related evidence requirements</h2>'))
    content.append(html.fromstring(table(['Reference', 'Authoritative requirement'], [
        ('E.10 · Handoff', ref('metlife-uat-kt-page', 'Platform package A') + '; ' + ref('baseline-28', 'POC package B') + '; ' + ref('handoff-acceptance', 'readiness criteria')),
        ('E.11 · Change ownership', ref('ownership-policy', 'Managed-code boundaries') + '; ' + ref('approval-operations', 'change classes and approvals')),
        ('E.12 · Gate evidence', ref('japan-acceptance-evidence', 'Japan comparison') + '; ' + ref('code-evidence-proof', 'coding qualification') + '; ' + ref('baseline-23', 'MetLife validation')),
    ])))
    # Define E.7 at its canonical location so the retained numbering has meaning.
    body(document, 'japan-acceptance-evidence').append(html.fromstring('<p class="source-caption">E.7 Japan validation requirement: use J0 inputs, record J1 case-level results and apply Section 6.3. Coding qualification is recorded separately in Section 4.4.1.</p>'))

    # Remove duplicate boundary boxes where the operative text now states scope.
    for sid in ['baseline-63', 'v23-checklist-summary-2']:
        for element in body(document, sid).xpath('./p[contains(@class,"scope-clarifier")]'):
            element.getparent().remove(element)
    checklist = body(document, 'v23-checklist-summary-2')
    for node in checklist.xpath('.//text()'):
        text_value = str(node).replace('SIT, QA and defects', 'Formal technical QA and defects').replace('Required against the exact regional candidate when applicable.', 'Required for the exact candidate; mock market interfaces remain the POC boundary.').replace('M4. MetLife owns readiness, execution, defects and retests.', 'M4. MetLife owns QA readiness, execution, defects and retests; real-market SIT needs separate scope.')
        if text_value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', text_value)

    # Names in a planning source are not a verified model catalogue. Approval
    # binds an actual regional deployment, price snapshot and evaluation result.
    stack = body(document, 'generated-stack')
    for node in stack.xpath('.//text()'):
        value = str(node)
        start = 'a candidate pool of GPT-6.1 Sol, GPT-6.1 Terra, GPT-6 Sol, GPT-6 Luna, GPT-5.6 Sol, GPT-5.6 Terra and GPT-5.6 Luna, plus deterministic tools where no model is needed'
        value = value.replace(start, 'role-specific routes selected from the approved MetIQ catalogue; deterministic tools run checks that do not need a model')
        value = value.replace('Appendix E.19 proposes a route for all 28 roles', 'Appendix E.19 records the activation requirements for all 28 roles')
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    import re
    for sid in ['gap-agent-register1', 'gap-agent-register2', 'agent-task-budgets', 'agent-task-budgets-operations']:
        for node in body(document, sid).xpath('.//text()'):
            value = re.sub(r'GPT-\d+(?:\.\d+)? (?:Sol|Terra|Luna)', 'To qualify', str(node))
            value = value.replace('Latency', 'Time ceiling').replace('Input / output', 'Token ceilings').replace('30 sec–10 min', '≤10 min').replace('30 sec–5 min', '≤5 min').replace('30 sec–4 min', '≤4 min')
            if value != str(node):
                setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    note = body(document, 'gap-agent-register1').xpath('./p')
    if note:
        note[-1].clear()
        note[-1].set('class', 'registry-foot')
        note[-1].text = 'Activation manifest: exact regional deployment/fallback IDs, prompt and evaluator versions, allowed tools, data route, evaluation results, token/time/spend ceilings, price snapshot, approver and expiry. Model selection is unconfirmed; a source label is not proof of availability. No role activates with a missing or failed mandatory field.'
    for node in body(document, 'guardrail-profile-execution').xpath('.//text()'):
        if '30 seconds–10 minutes' in str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', str(node).replace('30 seconds–10 minutes', 'up to 10 minutes per request'))

    data = body(document, 'gap-data')
    data.xpath('./p')[0].text = 'Current POC data is synthetic or an approved non-production sample. Never copy actual customer records to create synthetic datasets. Detection is a defense against accidental disclosure, not permission to ingest customer or production records. Data and Privacy owners approve the detector pack before source use.'
    for element in body(document, 'readiness-agentops').xpath('./p'):
        if 'Monitoring access modes:' in element.text_content():
            element.clear()
            element.text = 'Platform operation requires the approved audit and execution record. If that record cannot be retained, hold the affected agent or tool route. Full, restricted and no-access modes for optional market-outcome monitoring are defined separately in Reference I; they cannot waive platform audit requirements.'
    for node in body(document, 'reference-toolchain-operations').xpath('.//text()'):
        if 'Full mode: approved logs/metrics/traces.' in str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', 'Required platform audit and run records must remain available; missing mandatory evidence holds the affected capability. Optional market-outcome monitoring modes belong to Reference I.')
    # Explain the four requested control statuses at the consolidated readiness page.
    for block in body(document, 'platform-readiness-register').xpath('./div[contains(@class,"ownership-rules")]'):
        block.getparent().replace(block, html.fromstring(table(['Control status', 'Meaning in this blueprint'], [
            ('Documented baseline', 'A source specifies the control; implementation is not established.'),
            ('Required design', 'Included in proposed scope; owner approval and execution evidence are still required.'),
            ('Implemented and evidenced', 'Use only with an exact-version artifact, test results and recorded decision. None is asserted by this publication.'),
            ('Recommended', 'Optional or future design; becomes mandatory only through an approved scope decision.'),
        ])))

    # Numbered figures follow reading order after moving the detailed flow to H.
    for sid, old, new in [('baseline-9', 'Figure 3.', 'Figure 2.'), ('baseline-5', 'Figure 2.', 'Figure 3.'), ('baseline-62', 'Figure 2 (Section 2.5)', 'Figure 3 (Section 2.5.2)')]:
        for node in body(document, sid).xpath('.//text()'):
            if old in str(node):
                setattr(node.getparent(), 'tail' if node.is_tail else 'text', str(node).replace(old, new))

    # Remove repeated wrappers and shorten redundant prose, preserving readable
    # type after bundling the actual Inter font (rather than its Arial fallback).
    target = body(document, 'target-app-capabilities')
    intro = target.xpath('./p')[0]
    for child in list(intro): intro.remove(child)
    intro.text = 'This catalogue separates reusable patterns from application-specific decisions. Only behavior selected in the approved Japan baseline is included in the current POC.'
    target.xpath('./h2')[0].text = 'Eight capabilities · select only approved Japan behavior'
    acceptance = target.xpath('./div[contains(@class,"target-cap-rule")]')[0]
    acceptance.clear()
    acceptance.set('class', 'target-cap-rule')
    acceptance.text = 'Acceptance: Business, Data and Compliance approve the relevant rules and cases. AIAE tests with synthetic fixtures and mocks; MetLife leads formal QA/UAT. Live market integration requires separate scope.'
    replace(document, 'generated-stack', heading('Proposed technology · approved versions required', '5 Technology stack', 'Separate the regional platform from its generated application and qualify each service before use.') + table(['Layer', 'Reference design and control'], [
        ('Regional platform', 'React workspace; FastAPI/Python and LangGraph workflow; Open Policy Agent and Tool Broker; regional MetIQ routes. PostgreSQL project state, object storage, queues, identity, secrets and audit stay inside the approved region.'),
        ('Generated POC', 'React/TypeScript UI, FastAPI/Python API and approved LangGraph behavior. Separate PostgreSQL/Alembic store, identity and runtime; approved queue/timer and transactional outbox. Synthetic fixtures and mock market interfaces only.'),
        ('Verification and operation', 'pytest, Vitest and Playwright plus applicable scanners and evaluation tools. Proposed regional tracing, flag, vector-search and monitoring services are listed in E.9.1; none is assumed activated.'),
        ('Versions and model routes', 'Pin approved packages, lockfiles, image digest, SBOM, migrations, prompts and policies. Use only qualified regional MetIQ deployments and fallbacks; record prices and evaluation results. Platform and application credentials remain separate.'),
    ]) + '<h2>5.1 Generated-stack rules</h2><p>Resolve packages through the approved JFrog/VDI route. LangChain is optional inside an approved LangGraph node. Substitutions need architecture approval. An unavailable route pauses the affected work; no cross-region fallback is allowed.</p><h2>5.1.1 Tool Broker contract</h2>' + table(['Step', 'Required record'], [
        ('Request', 'Region, actor, task, exact tool/action, typed input, scope, approval reference and budget.'),
        ('Authorize', 'Check permission, destination, data class, approval, timeout and idempotency before each action or retry.'),
        ('Return and record', 'Validated result or error, artifact reference and audit event linked to the task.'),
    ]) + '<p>A new tool needs an owner, schema, threat review, contract tests, version and approval. Addlly maintains the broker contract; MetLife provides approved service access. MCP compatibility is not required.</p>', '5 · Technology and Tool Broker')
    for sid, selector in [('baseline-13', './div[contains(@class,"task-next")]'), ('operational-activation', './div[contains(@class,"v22-note")]')]:
        for element in body(document, sid).xpath(selector):
            element.getparent().remove(element)
    # The R controls already explain permission/identity/content; keep the
    # business qualification as one short paragraph rather than a second box.
    runtime = body(document, 'runtime-controls')
    for element in runtime.xpath('./div[contains(@class,"note")]'):
        if 'Business applicability' in element.text_content():
            element.getparent().remove(element)
    runtime.xpath('./p[last()]')[0].text = 'No bank-partner purpose or proposed contact-hour value is a universal MetLife rule. Use approved synthetic fixtures, preserve relationship ownership and reserve advice for its authorized owner. The Japan baseline supplies the applicable rules; it cannot silently inherit a draft business-context example.'
    shorter = {
        'Targets or evidence are missing, mandatory tests fail, signatures are invalid, data leaves permitted locations, or critical or high blockers remain.': 'Targets/evidence are missing, mandatory tests fail, signatures are invalid, regional boundaries are breached or critical/high findings remain.',
        'The targets below are planning defaults for a complete review pack. Before scheduling a gate, MetLife provides a signed Gate Roster entry: named owner, authorized deputy, authority scope, response window, absence dates and escalation owner. A missing entry blocks the gate.': 'Proposed review times apply to a complete pack. Before scheduling, MetLife confirms the named owner, authorized deputy, authority, response window, absences and escalation route. Missing authority holds the gate.',
        'MetLife integration and UAT': 'MetLife formal QA/UAT',
        'The scope rule: A component must be registered as AIAE-managed and pass all three checks below. Otherwise its human owner maintains it. Full blended-system maintenance would be a future enhancement requiring new scope, ownership, tests and approval.': 'Change only a registered AIAE-managed component that passes all three checks below. The human owner retains other code; broader maintenance requires separate scope.',
        'The engineering platform for approved lead-nurturing foundations and POCs. Maintenance is limited to registered AIAE-managed components of systems it builds. AIAE stands for AI-First Adaptive Engineering.': 'AI-First Adaptive Engineering: the reusable platform that turns approved requirements into reviewed, tested POCs.',
        'An AI component that performs one role, such as the Discovery Agent.': 'A logical engineering role. It may use models, deterministic tools or both; it is not necessarily a separate service.',
        'An approved market hosting boundary. Each region runs a separate AIAE instance with its own databases, access, project state and evidence; regional data is not shared.': 'An approved hosting boundary with independent runtime, identities, state and evidence. Regional data is not shared.',
        'Standard protocols for secure sign-in.': 'OpenID Connect supplies identity information; Proof Key for Code Exchange protects authorization-code exchange.',
        'PRPull request': 'PRPull request',
    }
    for sid in ['baseline-69','approval-operations','ownership-policy','baseline-71']:
        for node in body(document, sid).xpath('.//text()'):
            value = str(node)
            for old,new in shorter.items(): value=value.replace(old,new)
            if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    monitoring = body(document, 'baseline-16')
    for element in monitoring.xpath('./div[contains(@class,"note")]|./section/p'):
        if 'Evidence and access' in element.text_content() or 'Future scope:' in element.text_content():
            element.getparent().remove(element)
    monitoring.xpath('./p')[0].text = 'Future outcome analysis needs a separately approved source and study. Keep evidence in-region. AIAE proposes a bounded change; humans decide whether it enters the normal requirements, design and test process.'
    for sid, selector, text in [
        ('ownership-policy', './div[contains(@class,"change-rule")]', 'Change only a registered AIAE-managed component that passes all three checks below. Human owners retain other code; broader maintenance requires separate scope.'),
        ('approval-operations', './div[contains(@class,"approval-note")]', 'Delegation and escalation: only the named owner or authorized deputy may decide. Silence is not approval. Notify both when a proposed window is missed; escalate to the Sponsor after one further working day. Changed evidence renews affected reviews. Effort ranges exclude waiting and integration build; confirm them from measured work.'),
    ]:
        element = body(document, sid).xpath(selector)[0]
        for child in list(element): element.remove(child)
        element.text = text
    for head in document.xpath('//table/thead'):
        if not head.text_content().strip(): head.getparent().remove(head)
    for cell in body(document, 'baseline-69').xpath('.//td'):
        if cell.text_content().startswith('Platform: request, plan, build, review and recovery.'):
            cell.text = 'Platform request-to-review and recovery; selected POC journeys and failures. Check applicable consent, opt-out, contact blocks, language, accessibility and roles.'
    for page in document.xpath('//section[contains(@class,"agent-profile")]'):
        figures = page.xpath('.//figure[contains(@class,"agent-fig")]')
        if figures and len(figures[0].xpath('.//*[@data-agent-node]')) == 4:
            figures[0].getparent().remove(figures[0])
            page.set('class', page.get('class') + ' linear-role')
    for node in document.xpath('//main//text()'):
        value = str(node).replace('a approved', 'an approved')
        value = value.replace('AI cannot waive failed or missing checks. Workflow rules block progress; corrections return to Coding; passing task PRs auto-merge only into development under approved policy.', 'AI cannot waive failed or missing checks; return corrections to Coding. Passing task PRs may auto-merge only into development under approved policy.')
        if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    # Rebalance fifty short definitions over two pages, retaining every meaning.
    guardrail_columns = body(document, 'baseline-58').xpath('.//colgroup/col')
    guardrail_columns[0].set('style', 'width:9%')
    guardrail_columns[2].set('style', 'width:41%')
    term_ids = ['v22-terms', 'v22-terms-8', 'v22-terms-9']
    definitions = [tuple(cell.text_content() for cell in row) for sid in term_ids for row in body(document, sid).xpath('.//tbody/tr')]
    ai_and_business = {'LLM', 'ML', 'KPI', 'NFR', 'PII', 'BRD', 'CRM', 'JV', 'OPA'}
    third_page = [tuple(cell.text_content() for cell in row) for row in body(document, 'v22-terms-9').xpath('.//tbody/tr')]
    governance = definitions[:16] + [row for row in third_page if row[0] in ai_and_business]
    engineering = definitions[16:36] + [row for row in third_page if row[0] not in ai_and_business]
    assert sorted(governance + engineering) == sorted(definitions) and len(definitions) == 50
    headers = ['Abbreviation', 'Full form or verified meaning']
    replace(document, 'v22-terms', heading('Quick reference · governance, AI and business', 'E.22.1 Governance, AI and business terms', 'Verified meanings used in this blueprint.') + table(headers, governance) + '<p class="source-caption">Internal names retain the supplied meaning. Their owners confirm any official expansion before external circulation.</p>', 'E.22 · Governance, AI and business abbreviations')
    replace(document, 'v22-terms-8', heading('Quick reference · engineering and enterprise names', 'E.22.2 Engineering and enterprise terms', 'Technical abbreviations and service names used in the delivery workflow.') + table(headers, engineering), 'E.22 · Engineering and enterprise abbreviations')
    retire(document, 'v22-terms-9', 'v22-terms')


def polish_stakeholder(document):
    """Resolve business/engineering ambiguity and simplify repetitive reference layouts."""
    capability = body(document, 'target-app-capabilities')
    capability.xpath('./p')[0].text = 'AIAE builds and tests the generated application. This catalogue describes that application’s capabilities; only behavior selected in the approved Japan baseline is included.'
    capability.xpath('.//thead/tr/th')[1].text = 'Generated application behavior'
    context = body(document, 'saved-progress-memory').xpath('.//tbody/tr')[1]
    context[1].text = 'Approved BRD and Context Package: business goal, journey, rules, exceptions, data permissions, boundaries, designs and tests. Each role receives only task-relevant permitted context.'
    corrections = {
        'Figure 3 (Section 2.5.2)': 'Figure 2 (Section 2.5.2)',
        'The delivered system holds leads, consent, journeys, contact events and follow-ups in its market environment.': 'The generated POC stores synthetic lead, consent, journey and contact fixtures in its separate non-production database.',
        'Five to six core people plus regional specialists. Review conflicts before combining jobs.': 'Illustrative 5–6 core coordinators plus regional specialists; confirm the staffed plan and review conflicts before combining jobs.',
    }
    for node in document.xpath('//main//text()'):
        value = str(node)
        for old, new in corrections.items(): value = value.replace(old, new)
        if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    checklist = body(document, 'v23-checklist-summary-2')
    excluded = next(row for row in checklist.xpath('.//tbody/tr') if '45–52' in row[0].text_content())
    excluded[1].text = 'Required platform identity and network routes must work. New market-application network, DNS and SSO integrations are outside this POC.'
    excluded[2].text = 'MetLife supplies and verifies platform enablers before dependent work. Actions 45–52 do not add new generated-application integrations or waive platform access controls.'
    ops = body(document, 'v22-agentops')
    old = ops.xpath('./h3[contains(.,"Improvement remains")]')[0]
    start = list(ops).index(old)
    for element in list(ops)[start:]: ops.remove(element)
    ops.append(html.fromstring('<h2>Three improvement routes</h2>'))
    ops.append(html.fromstring(table(['Change target', 'Evidence and approval route'], [
        ('Platform prompts, tools or workflow', 'Test/review/audit evidence → Platform and Agent Governance approval → independent evaluation → authorized platform release.'),
        ('Generated application', 'Approved requirement or defect → impact review → changed managed code → affected tests → MetLife handoff and formal validation.'),
        ('Live business outcomes · future scope', 'Separate data authorization and Outcome Validation Charter. Mock results do not establish sales improvement.'),
    ])))
    mode = document.get_element_by_id('monitoring-access-modes')
    mode.clear(); mode.set('id', 'monitoring-access-modes'); mode.set('class', 'v22-note')
    mode.append(html.fromstring('<p><b>Market evidence access:</b> Full uses approved in-region signals; Restricted uses an approved export with its delay and omissions; No access records evidence unavailable and disables live market analysis. Approved platform test, review and audit evidence can still support engineering improvements. MetLife owns operations in every mode.</p>'))
    for node in body(document, 'azure-boards').xpath('.//text()'):
        value = str(node).replace('There is currently no IT service-request API available to AIAE.', 'IT service-request submission is manual in this scope.')
        if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    for node in body(document, 'readiness-outcomes').xpath('.//text()'):
        value = str(node).replace('Japan replay requires a locked later holdout, ≥80% precision and recall', 'Proposed Japan replay criteria, subject to owner approval: a locked later holdout, ≥80% precision and recall')
        if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)

    # Keep all request ceilings; state the shared model-qualification status once.
    for sid in ['agent-task-budgets', 'agent-task-budgets-operations']:
        content = body(document, sid)
        lead = content.xpath('./p[@class="executive-lead"]')[0]
        lead.text += ' Model routes require qualification; tool-only checks are labelled below.'
        for row in content.xpath('.//tr'):
            if row[1].text_content().strip() == 'Tool':
                row[0].append(html.fromstring('<small class="route-hint">Deterministic tool</small>'))
            row.remove(row[1])
        content.xpath('.//thead/tr/th')[1].text = 'Token limit · in / out'

    task = body(document, 'baseline-13')
    task.xpath('./h3')[0].tag = 'h1'
    task.xpath('./p[@class="task-lead"]')[0].text = 'A task is one approved unit of work. The runtime checks permissions, coordinates agents and records evidence before human review.'
    task.xpath('./p[@class="task-stage-lead"]')[0].text = 'Dependency-ready tasks follow this approved lifecycle.'
    flow = task.xpath('./div[contains(@class,"task-stage-flow")]')[0]
    flow.clear(); flow.set('class', 'delivery-stage-strip')
    for stage, label in [('00–02a', 'Define'), ('03–05', 'Design / plan'), ('06–06b', 'Build'), ('07–09', 'Handoff'), ('M3–M5', 'MetLife tests'), ('Approved', 'Improve')]:
        flow.append(html.fromstring(f'<span><b>{stage}</b>{label}</span>'))
    task.append(html.fromstring('<h2>4.3.1 Project inputs</h2>'))
    task.append(html.fromstring('<p class="project-input-pack">Include business needs, journeys, rules and notes; process maps, fields, interface contracts and designs; synthetic records, cases and expected results. Record each source’s owner, region, version, date, permission and status. Approved images are allowed; recordings need transcripts. Managed changes also require current code, rules and tests. Reject macros and unapproved data; apply approved file limits.</p>'))
    retire(document, 'baseline-14', 'baseline-13')


def enterprise_access(document):
    """Apply supplied MetLife constraints without inventing approved integrations."""
    replace(document, 'workflow-boundaries-page', heading('Enterprise integration · approved routes only', '4.14 Integration dependencies', 'Platform access enables engineering. Mock market interfaces remain the Japan POC boundary.') + table(['Connection', 'Permitted route and evidence'], [
        ('Platform services', 'MetLife approves identities and routes for MetIQ, GitHub/Boards, JFrog, pipelines/scanners, hosting, secrets and audit. Prove allowed and denied actions before dependent work.'),
        ('Japan market interfaces', 'Use approved mock contracts and synthetic fixtures. No live CRM, messaging, sales or customer-outcome connection is required for this handoff.'),
        ('Later real-market integration', 'Separate scope, estimate, access decision and schedule. MetLife supplies service owners and approved connections, and leads real-interface SIT and operational acceptance.'),
    ]) + '<h2>4.14.1 Enterprise access flow</h2>' + '''
<div class="enterprise-flow dev-route" aria-label="Conceptual development enterprise access">
<small>DEV · authenticated developer initiates and supervises</small>
<div class="enterprise-route"><b>AIAE</b><i>→</i><b>Approved enterprise access route</b></div>
<ul><li><b>APIM → approved MetLife APIs</b><span>API Management mediates authentication and access tokens.</span></li><li><b>GitHub · JFrog · ticketing</b><span>Each route must be confirmed; these services are not assumed to sit behind APIM.</span></li></ul>
</div>
<div class="enterprise-flow privileged-route" aria-label="Conceptual controlled QA and production access">
<small>QA / PROD · MetLife retains approval and privileged execution</small>
<div class="enterprise-route"><b>Approved change + evidence</b><i>→</i><b>MetLife approval</b><i>→</i><b>CyberArk PAM</b><i>→</i><b>Controlled execution</b></div>
<p>No direct AIAE execution or programmatic CyberArk call is assumed. An automated workflow needs explicit MetLife approval. Production remains separately authorized scope.</p>
</div>''' + band('Work tracking ≠ access provisioning', 'Azure Boards tracks requirements, tasks and defects. ITSM provisions enterprise access through MetLife’s service process; a Boards update is not an access approval. See Section 4.12.2.') + '<p class="source-caption">Conceptual flows express required boundaries, not working connections. Open decisions and closure evidence are in Section 9.2.</p>', '4.14 · Enterprise integration dependencies')

    add_page(document, 'metlife-identity-boundary', heading('MetLife constraints · confirmed controls', '4.15 Identity, API and privileged access', 'These constraints are confirmed in the supplied MetLife input. Integration choices remain open where explicitly identified.') + table(['Control', 'Required boundary'], [
        ('Enterprise identity', 'Microsoft Entra ID is authoritative for users and managed workloads. The dedicated, delegated or combined AIAE identity model remains open under IAM-01.'),
        ('Functional access', 'Provision enterprise access through approved consumer and provider identities. Use functional IDs where required for integration; ownership and lifecycle remain open under IAM-02.'),
        ('Enterprise APIs', 'Use the approved API Management (APIM) route for MetLife enterprise APIs. APIM manages API authentication and access tokens. Do not make a direct system-to-system API call where APIM mediation is required.'),
        ('Development access', 'Authenticated developers may initiate and supervise permitted AIAE work in DEV. Verify the identity, destination, scope and approved route before execution.'),
        ('Higher environments', 'Permanent developer access must not be used in QA or PROD. Access and changes require MetLife-controlled approval and privileged access.'),
        ('Privileged execution', 'CyberArk Privileged Access Management (PAM) is the QA/PROD boundary, operating as controlled remote execution or a jump environment. Do not assume AIAE can call CyberArk programmatically; PAM-01 requires an approved API/workflow or documented manual process.'),
    ]) + band('Credential handling', 'AIAE must not store developer passwords, privileged credentials, APIM access tokens or CyberArk session credentials in prompts, generated artifacts, repositories or logs. Use approved identity/secret mechanisms; retain safe references and audit identifiers only.') + '<h2>Separate identities and permissions</h2><p>The pipeline worker and POC runtime remain separate. Existing federated plan/apply/test identities do not settle the AIAE enterprise identity decision. A route approval never authorizes a broader environment, privilege or market integration.</p><p class="source-caption">Source: <a href="references/MetLife_Identity_API_Privileged_Access_Boundary.txt">Supplied MetLife Identity, API and Privileged Access Boundary</a>. Confirmed constraints do not establish that connections, accounts or tests already exist.</p>', '4.15 · MetLife identity and privileged access')

    add_page(document, 'enterprise-environment-readiness', heading('Environment access · evidence before execution', '4.15.1 Access model and readiness', 'Apply each environment’s boundary before its first dependent action. An approval or ticket alone is not working access.') + table(['Environment', 'AIAE activity', 'Identity route and authority'], [
        ('DEV', 'Generate code; create branches, commits and PRs; retrieve approved dependencies; call approved development APIs.', 'Entra-managed identity and approved functional access through APIM or another explicitly approved enterprise route. Developer supervision is permitted; IAM-01 remains open.'),
        ('QA', 'Submit the approved build/change and evidence for controlled validation.', 'MetLife approval followed by CyberArk-controlled access or execution. No permanent developer credentials or direct AIAE access unless an automated workflow is approved.'),
        ('PROD', 'Supply an approved release package and supporting evidence only, if separately authorized.', 'MetLife release process and CyberArk PAM. AIAE does not independently access or operate production.'),
    ]) + '<h2>Enterprise integration readiness conditions</h2>' + '''<ol class="enterprise-checks">
<li>Approved AIAE identity model and environment mapping.</li>
<li>Documented functional-ID owner and lifecycle.</li>
<li>Confirmed API routes, endpoints and scopes.</li>
<li>Successful DEV connection through each approved route.</li>
<li>Tested token expiry, revocation and failure behavior.</li>
<li>Developer-to-system-action audit attribution demonstrated.</li>
<li>Assigned QA/PROD approval and execution responsibilities.</li>
<li>Documented and tested CyberArk operating process.</li>
<li>Evidence that AIAE holds no persistent developer or privileged credentials.</li>
</ol>''' + '<p><b>All environments:</b> record task, integration and execution evidence; correlate AIAE, Entra, APIM and PAM events where applicable. AUD-01 remains open; see E.14.1a. Retain environment, identity/route version, expected/actual results and owner. DEV readiness does not establish QA/PROD readiness. Failed or unresolved conditions hold the affected path; independent permitted work may continue.</p><h2>4.16 Platform guardrails</h2><p>G01–G19 govern AIAE engineering; R01–R08 govern the generated application. Missing permission, a failed mandatory check or missing required evidence blocks the dependent action.</p>', '4.15–4.16 · Environment access and readiness')

    add_page(document, 'enterprise-integration-decisions', heading('Open integration decisions · MetLife confirmation required', '9.2 Identity, API, audit and PAM decisions', 'All six decisions remain OPEN. Do not silently convert an unresolved choice into a design assumption.') + table(['ID / decision', 'Accountable MetLife role to confirm', 'Required closure evidence'], [
        ('IAM-01 · AIAE identity<br>Dedicated managed identity, delegated developer identity or both?', 'Identity / Enterprise Architecture', 'Approved identity architecture and environment-specific identity mapping.'),
        ('IAM-02 · Functional-ID lifecycle<br>Who requests, provisions, owns, reviews and revokes IDs?', 'Identity + consuming/provider service owners', 'Functional-ID lifecycle, named owner and review/revocation responsibilities.'),
        ('API-01 · DEV service routes<br>Are GitHub, JFrog and required internal APIs available through APIM?', 'APIM + repository, artifact and API service owners', 'Approved API inventory, endpoints, scopes, route decisions and connectivity tests. Record any explicitly approved alternative route.'),
        ('AUD-01 · Developer attribution<br>How is the initiating developer retained when a functional ID acts?', 'Security / Audit + Identity + service owners', 'Approved audit-event schema and correlation mechanism, with linked sample events.'),
        ('PAM-01 · CyberArk initiation<br>Can AIAE request execution through an approved API/workflow?', 'CyberArk PAM owner + Security', 'Approved CyberArk integration contract or documented manual operating process; no automation presumed.'),
        ('OPS-01 · QA / PROD execution<br>Who approves and executes AIAE-generated changes?', 'Environment / Release owners + QA / Operations', 'Environment responsibility matrix, approval flow and execution-evidence requirements.'),
    ]) + band('Record and close', 'Role assignments above are proposed routing, not named appointments. MetLife confirms the accountable person, decision, date, environment, scope and evidence. Close each item before its dependent activity; no new calendar commitment is invented.') + '<h2>How these decisions control delivery</h2><p>IAM-01/02 and API-01 gate DEV connections; AUD-01 gates auditable actions; PAM-01 and OPS-01 gate QA/PROD access or execution. Link them to D03 and the Section 4.15.1 evidence conditions. Production closure is needed only before a separately authorized production action.</p>', '9.2 · Open enterprise integration decisions')

    add_page(document, 'enterprise-audit-chain', heading('Audit attribution · required correlation design', 'E.14.1a Enterprise action audit chain', 'Trace every enterprise action to the initiating person, executing identity, approval and resulting system action.') + '''
<div class="enterprise-audit-path" aria-label="Required enterprise action correlation chain">
<span>AIAE run ID</span><i>↓</i><span>Task / change ID</span><i>↓</i><span>Initiating developer</span><i>↓</i><span>AIAE or functional identity</span><i>↓</i><span>APIM request ID · when mediated</span><i>↓</i><span>GitHub / JFrog / system action</span><i>↓</i><span>Approval ID</span><i>↓</i><span>CyberArk session ID · when applicable</span>
</div>''' + '<p>The chain describes record linkage, not the timing of approval. Obtain required approval before execution. Correlation across AIAE, Entra, APIM and PAM is required; the schema and mechanism remain open under AUD-01.</p>' + table(['Audit rule', 'Evidence required'], [
        ('Capture safe identifiers', 'Record the initiating person and executing workload/functional identity separately, environment, action, destination, timestamp, result and approved scope. Never substitute a shared functional ID for developer attribution.'),
        ('Link applicable events', 'Carry correlation through permitted calls, task/change records, system actions and approval records. Include APIM request and CyberArk session IDs where used. Record approved N/A with a reason for an unused boundary; never invent identifiers.'),
        ('Prove attribution and failure', 'Demonstrate a permitted action and denied/expired/revoked access. Reconcile retries and show the resulting system action without duplicates. A missing mandatory audit link holds the affected action or acceptance until resolved.'),
    ]) + band('Retain evidence, not credentials', 'Keep safe IDs, event references and permission-controlled evidence. Do not record access tokens, passwords, privileged credentials or CyberArk session credentials. Regional storage, access and retention follow E.14.1–E.14.3.'), 'E.14.1a · Enterprise audit attribution')

    # Bind existing lifecycle and acceptance records to the new boundaries.
    flow = body(document, 'agent-handoffs-detail')
    for strong in flow.xpath('.//strong'):
        if strong.text == 'Approve and enable':
            strong.getparent().xpath('./p')[0].text = 'Verify Entra/functional access, approved API routes and audit links. Resolve the applicable Section 9.2 decisions before dependent work.'
        elif strong.text == 'Test and accept':
            strong.getparent().xpath('./p')[0].text = 'MetLife approves QA access/execution through CyberArk, runs formal QA/UAT with mock market interfaces and decides acceptance. No direct AIAE QA access is assumed.'
    flow.xpath('.//div[@class="lifecycle-boundary"]/span')[0].text = 'AIAE builds and proves the POC in approved DEV arrangements. MetLife retains QA/PROD approval and privileged execution; CyberArk automation needs explicit approval. Real-market integration and production require separate scope. Approved corrections return to DEV.'
    formal = body(document, 'lifecycle-metlife-validation')
    row = next(r for r in formal.xpath('.//tbody/tr') if r[0].text_content().startswith('M4'))
    row[1].text = 'MetLife approves QA access/execution through CyberArk and runs platform/component, mock-contract, security and recovery cases. No permanent developer access or direct AIAE execution is assumed. Failures create owned defects; automation needs explicit approval.'
    body(document, 'baseline-23').xpath('.//tbody/tr')[0][1].text = 'Approve formal cases, candidate, fixtures, reviewers, schedule and QA access/execution through CyberArk. No permanent developer access or direct AIAE execution; an automated workflow needs explicit approval.'
    stage = body(document, 'lifecycle-define-design').xpath('.//tbody/tr')[1]
    stage[1].clear()
    stage[1].append(html.fromstring('<b>Parallel enabler readiness</b>'))
    stage[1][0].tail = ' Start registration actions 01–05 and access requests. Verify existing model access before AI work. Resolve applicable IAM-01/02, API-01 and AUD-01 decisions; verify routes and audited permitted/denied actions before use. Record owner, scope, ticket, date, expiry, evidence and architecture needs. A ticket is not working access.'
    infra = body(document, 'controlled-execution-environments')
    infra.xpath('./p[@class="review-lead"]')[0].text = 'The Azure DevOps agent runs engineering commands; the separate DEV runtime runs the candidate. The enterprise access route must be approved under Sections 4.14–4.15; DEV federation does not authorize QA/PROD.'
    prepare = body(document, 'baseline-24').xpath('.//tbody/tr')[2]
    prepare[1].text = 'Platform/service owners: approved regional host, identities and verified service routes. Close applicable IAM-01/02, API-01, AUD-01, PAM-01 and OPS-01 decisions in Section 9.2; retain connection and denied-action results.'
    accept = body(document, 'handoff-acceptance').xpath('.//tbody/tr')[1]
    accept[1].text = 'All applicable mandatory controls pass; no unresolved critical/high finding or access, isolation or audit bypass. Approved enterprise routes and applicable Section 4.15.1 readiness evidence are required.'
    tracking = body(document, 'azure-boards')
    tracking.append(html.fromstring('<p class="source-caption">Azure Boards automation is separate from ITSM access provisioning. Ticketing routes and CyberArk initiation remain open under API-01 and PAM-01; manual requests continue until MetLife approves another process.</p>'))

    overview = body(document, 'baseline-9')
    policy = overview.xpath('.//div[contains(@class,"policy-band")]')[0]
    policy.xpath('./b')[0].text = 'Policy + Tool Broker → enterprise access boundary'
    policy.xpath('./span')[0].text = 'Check scope, identity, approval and budget. APIM mediates required enterprise API calls; GitHub/JFrog/ticketing routes remain open. No direct-call bypass.'
    overview.xpath('.//div[contains(@class,"metlife-band")]/span')[-1].text = 'Candidate + evidence + open PR → MetLife approval → CyberArk-controlled QA execution. AIAE automation requires approval. Production and market integration remain separate scope.'
    overview.xpath('.//div[contains(@class,"evidence-band")]/span')[0].text = 'Versioned context, checkpoints, artifacts, tests and audit remain in-region. Link developer, executing identity, request/action and approval; schema remains open.'
    overview.xpath('.//div[@class="architecture-pair"]/article/h3[contains(.,"Protected pipeline")]/following-sibling::p')[0].text = 'Protected build, scans and development-only Terraform. Separate application/infrastructure repositories and plan, apply and test identities.'
    overview.xpath('.//figcaption')[0].text = 'Figure 3. Blue: engineering. Navy: enforced access. Amber: human authority. APIM and CyberArk are distinct trust boundaries; Sections 4.14–4.15 define applicability.'
    key = body(document, 'baseline-10').xpath('.//tbody')[0]
    key.append(html.fromstring('<tr><td>Enterprise access</td><td>APIM mediates required MetLife API calls. CyberArk PAM controls privileged QA/PROD execution after MetLife approval. Do not assume either route is connected or automated.</td></tr>'))
    source = body(document, 'regional-source-register').xpath('.//tbody')[0]
    source.append(html.fromstring('<tr><td><a href="references/MetLife_Identity_API_Privileged_Access_Boundary.txt">Identity, API and privileged-access input</a></td><td>Supplied confirmed MetLife constraints; six integration decisions remain open. Incorporated in Sections 4.14–4.15, 9.2 and E.14.1a; no implementation proof implied.</td></tr>'))


CHAPTERS = [
    ('01 / Business context and executive summary', ['baseline-3', 'regional-business-process', 'regional-context-package', 'regional-worked-example', 'regional-worked-proof', 'v22-readiness', 'human-gates-early', 'human-gates-delivery', 'baseline-70']),
    ('02 / Scope and capabilities', ['scope-catalogue', 'scope-aiae-limited-page', 'scope-aiae-out-page', 'target-app-capabilities', 'baseline-4', 'baseline-5', 'baseline-6', 'baseline-8', 'japan-acceptance-evidence']),
    ('03 / Architecture and regional deployment', ['baseline-9', 'baseline-10', 'baseline-11', 'regional-rollout-page', 'regional-isolation-proof', 'v22-market-handover', 'solution-extension', 'v22-reuse1']),
    ('04 / Development workflow and controls', ['baseline-12', 'baseline-13', 'agent-handoffs-detail', 'lifecycle-define-design', 'lifecycle-build-handoff', 'lifecycle-execution-handoff', 'lifecycle-metlife-validation', 'code-engine', 'code-evidence-proof', 'controlled-execution-environments', 'regional-coding-approach', 'baseline-15', 'saved-progress-memory', 'aiae-development-environment-lifecycle', 'baseline-16', 'v22-monitoring', 'v22-agentops', 'platform-success-detail', 'regional-metric-catalogue', 'baseline-17', 'azure-boards', 'v22-developer', 'delivery-readiness', 'workflow-boundaries-page', 'metlife-identity-boundary', 'enterprise-environment-readiness', 'runtime-controls', 'regional-evaluation', 'regional-evaluation-stages']),
    ('05 / Technology and agent lifecycle', ['generated-stack', 'v22-metiq', 'agent-lifecycle-detail']),
    ('06 / Deliverables and acceptance', ['metlife-uat-kt-page', 'baseline-28', 'handoff-acceptance']),
    ('07 / Roles, permissions and approvals', ['baseline-22', 'approval-operations', 'role-permission-page', 'role-permission-matrix-detail']),
    ('08 / Validation, support and code ownership', ['baseline-23', 'operational-activation', 'ownership-policy', 'blended-applications', 'human-code-resume-detail']),
    ('09 / Decisions and readiness', ['baseline-24', 'platform-readiness-register', 'enterprise-integration-decisions']),
    ('10 / Milestones and planning assumptions', ['baseline-25', 'v22-schedule', 'baseline-26', 'baseline-27']),
]
FRONT = ['baseline-1', 'document-version-record', 'baseline-2', 'appendix-navigation', 'appendix-contents']
TAIL = ['regional-source-register', 'v22-terms', 'v22-terms-8', 'baseline-71']

FUTURE = ['solution-extension', 'v22-reuse1', 'v22-market-handover', 'baseline-16', 'v22-monitoring', 'readiness-outcomes', 'operational-activation']


def align_section_headings(document):
    """Keep titles readable and section numbers in their physical reading order."""
    numbers = {'1.2a': '1.2', '1.2b': '1.2.1', '1.2c': '1.2.2', '1.2d': '1.2.3',
               '4.10': '4.8.3.1', '8.3.1': '8.3', '10.4': '10.3', '10.5': '10.4'}
    numbers.update({f'4.{n}': f'4.{n-1}' for n in range(11, 20)})
    pattern = re.compile(r'(?<![\w.])(?:' + '|'.join(re.escape(k) for k in sorted(numbers, key=len, reverse=True)) + r')(?![\da-z])')
    for node in document.xpath('//main//text()'):
        value = pattern.sub(lambda match: numbers[match.group()], str(node))
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    for element in document.xpath('//main//*[@aria-label or @title]'):
        for attr in ['aria-label', 'title']:
            if element.get(attr):
                element.set(attr, pattern.sub(lambda match: numbers[match.group()], element.get(attr)))
    for h in document.xpath('//main//*[self::h1 or self::h2 or self::h3 or self::h4]'):
        for number in h.xpath('./span[contains(concat(" ",normalize-space(@class)," ")," num ")]'):
            number.tail = ' ' + (number.tail or '').lstrip()
    body(document, 'baseline-3').xpath('./h2')[0].text = '1.1 The business problem'
    # Stable fragment IDs keep existing links working after renumbering.
    for sid, expression, anchor in [
        ('v22-monitoring', './h2', 'outcome-data-heading'),
        ('enterprise-environment-readiness', './h2[last()]', 'platform-guardrails-heading'),
    ]:
        if document.xpath(f'//*[@id="{sid}"]'):
            body(document, sid).xpath(expression)[0].set('id', anchor)


def align_evidence_references(document):
    """Number the retained evidence sections once, in their reading order."""
    main = document.get_element_by_id('document')
    replacements = {
        'E.7 Japan validation requirement:': 'Japan validation requirement:',
        'E.10–E.12 Related evidence requirements': 'Related requirements',
        'E.10 · Handoff': 'Handoff',
        'E.11 · Change ownership': 'Change ownership',
        'E.12 · Gate evidence': 'Gate evidence',
        'Appendix E.10 the handoff': 'Section 6 the handoff',
    }
    numbers = {'E.8': 'E.7', 'E.9': 'E.8', 'E.13': 'E.9', 'E.14': 'E.10',
               'E.15': 'E.11', 'E.16': 'E.12', 'E.17': 'E.13', 'E.18': 'E.14',
               'E.19': 'E.15', 'E.21': 'E.16'}
    pattern = re.compile(r'(?<![\w.])(?:' + '|'.join(re.escape(k) for k in numbers) + r')(?!\d)')
    for node in main.xpath('.//text()'):
        value = str(node)
        for old, new in replacements.items():
            value = value.replace(old, new)
        value = pattern.sub(lambda match: numbers[match.group()], value)
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    trace = document.get_element_by_id('evidence-traceability').xpath('./b')[0]
    trace.tag = 'h2'
    trace.text = 'E.1 Evidence traceability index'


def arrange_and_navigate(document):
    add_page(document, 'appendix-contents', '<h1>Contents · Appendices</h1>', 'Blueprint · Contents')
    main = document.get_element_by_id('document')
    all_pages = list(main)
    by_id = {p.get('id'): p for p in all_pages}
    chapters = [sid for _, ids in CHAPTERS for sid in ids]
    appendices = [p.get('id') for p in all_pages if p.get('id') not in FRONT + chapters + TAIL]
    for original, continuation in [('guardrail-profile', 'guardrail-profile-execution'), ('reference-toolchain-detail', 'reference-toolchain-operations'), ('agent-task-budgets', 'agent-task-budgets-operations')]:
        appendices.remove(continuation)
        appendices.insert(appendices.index(original) + 1, continuation)
    appendices.remove('readiness-outcomes')
    appendices.insert(appendices.index('readiness-agentops'), 'readiness-outcomes')
    appendices.remove('enterprise-audit-chain')
    appendices.insert(appendices.index('audit-log-governance') + 1, 'enterprise-audit-chain')
    def title(sid):
        hs = body(document, sid).xpath('.//h1|.//h2|.//h3')
        return ' '.join(' '.join(hs[0].itertext()).split()) if hs else by_id[sid].xpath('./footer/span')[0].text_content()
    # Put the executive message before the detailed contents; chapter membership
    # still controls its heading and contents entry.
    order = FRONT[:2] + ['baseline-3'] + FRONT[2:] + [sid for sid in chapters if sid != 'baseline-3'] + appendices + TAIL
    assert len(order) == len(set(order)) == len(main), 'Every page must appear exactly once in the publication order'
    for sid in order:
        main.append(by_id[sid])
    for label, ids in CHAPTERS:
        for sid in ids:
            chapter = label + (' · Future scope' if sid in FUTURE else '')
            by_id[sid].xpath('./header/span')[0].text = chapter
            by_id[sid].set('data-chapter', chapter)
    by_id['readiness-outcomes'].xpath('./header/span')[0].text = 'E / Evidence · Future outcome study'
    # Retain stable anchors while removing references to the former detached block.
    replacements = {
        'The detailed stage tables are grouped in Technical reference H, Sections 4.3.2a–d.': 'Detailed stage tables follow in Sections 4.3.2a–d.',
        'Section 3.1.1 in Technical reference H': 'Section 3.1.1',
        'Reference I': 'the sections marked Future scope',
        'Appendix F': 'Appendix H',
        'E.22.1': 'G.1', 'E.22.2': 'G.2', 'E.22': 'Appendix G',
    }
    for node in main.xpath('.//text()'):
        value = str(node)
        for old, new in replacements.items(): value = value.replace(old, new)
        if value != str(node): setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)
    align_evidence_references(document)
    body(document, 'regional-source-register').xpath('./h1')[0].text = 'F Sources and review status'
    for sid, chapter in [('regional-source-register', 'F / Sources and supporting files'), ('v22-terms', 'G / Abbreviations'), ('v22-terms-8', 'G / Abbreviations'), ('baseline-71', 'H / Glossary')]:
        by_id[sid].xpath('./header/span')[0].text = chapter
        by_id[sid].set('data-chapter', chapter)
        by_id[sid].xpath('./footer/span')[0].text = chapter
    body(document, 'baseline-71').xpath('.//span[@class="num"]')[0].text = 'H'
    for sid, number in [('baseline-4', 1), ('baseline-5', 2), ('baseline-9', 3)]:
        for caption in body(document, sid).xpath('.//figcaption'):
            if caption.text and caption.text.startswith('Figure '):
                caption.text = caption.text.replace(caption.text.split('.')[0], f'Figure {number}', 1)
    # Use actual section headings once, in document order. Appendix A's own
    # role index covers its 28 profiles without repeating them in this contents.
    role_pages = {p.get('id') for p in main.xpath('./section[.//*[contains(concat(" ",normalize-space(@class)," ")," agent-name ")]]')}
    split = chapters.index('baseline-16')
    first_half, second_half = chapters[:split], chapters[split:]
    appendix_ids = [sid for sid in order if sid not in FRONT + chapters and sid not in role_pages]
    def entries(ids):
        rows = []
        for sid in ids:
            rows.append((sid, title(sid)))
            headings = body(document, sid).xpath('.//h1|.//h2|.//h3|.//h4')
            for n, h in enumerate(headings[1:], 1):
                label = ' '.join(h.text_content().split())
                if not re.match(r'^(?:\d+|[B-H])\.\d+(?:\.\d+)*[a-z]? ', label):
                    continue
                anchor = 'baseline-14' if label.startswith('4.3.1 ') else h.get('id') or f'toc-{sid}-{n}'
                if anchor != 'baseline-14':
                    h.set('id', anchor)
                rows.append((anchor, label))
        return rows
    def toc_group(label, ids):
        rows = entries(ids)
        links = ''.join(f'<a class="toc-entry" href="#{sid}"><span>{escape(text)}</span><span class="toc-num"></span></a>' for sid, text in rows)
        if len(rows) == 1:
            return f'<section class="contents-group single-entry">{links}</section>'
        return f'<section class="contents-group"><h2>{escape(label)}</h2>{links}</section>'
    def chapter_groups(ids):
        return [(label.split(' / ', 1)[1] + (' · continued' if members[0] not in ids else ''), [sid for sid in members if sid in ids]) for label, members in CHAPTERS if any(sid in ids for sid in members)]
    def columns(groups, cut):
        return '<div class="contents-columns">' + ''.join('<div class="contents-column">' + ''.join(toc_group(label, ids) for label, ids in group) + '</div>' for group in [groups[:cut], groups[cut:]]) + '</div>'
    replace(document, 'baseline-2', '<h1>Contents</h1>' + columns(chapter_groups(first_half), 2), 'Contents · Business and development')
    replace(document, 'appendix-navigation', '<h1>Contents · Controls and delivery</h1>' + columns(chapter_groups(second_half), 2), 'Contents · Controls and delivery')
    appendix_groups = []
    for letter, label in [('A','Agent specifications'), ('B','Guardrails'), ('C','Change and recovery scenarios'), ('D','POC validation cases'), ('E','Evidence and decisions'), ('F','Sources'), ('G','Abbreviations'), ('H','Glossary')]:
        ids = [sid for sid in appendix_ids if title(sid).startswith(letter + ' ') or title(sid).startswith(letter + '.')]
        appendix_groups.append((label, ids))
    assert {sid for _, ids in appendix_groups for sid in ids} == set(appendix_ids)
    evidence = appendix_groups[4][1]
    appendix_groups[4:5] = [('Evidence and decisions', evidence[:2]), ('Evidence and decisions · continued', evidence[2:])]
    replace(document, 'appendix-contents', '<h1>Contents · Appendices</h1>' + columns(appendix_groups, 5), 'Contents · Appendices')
    body(document, 'appendix-contents').append(html.Element('span', id='technical-reference-index', **{'class':'reference-anchor'}))
    for sid in ['baseline-2', 'appendix-navigation', 'appendix-contents']:
        by_id[sid].xpath('./header/span')[0].text = 'Blueprint · Contents'
        by_id[sid].set('data-chapter', 'Blueprint · Contents')
    for sid, destination, label in [('baseline-2','appendix-navigation','Continue contents'),('appendix-navigation','appendix-contents','Appendices'),('appendix-contents','baseline-2','Contents')]:
        link = by_id[sid].xpath('./footer/a')[0]
        link.set('href', '#' + destination)
        link.text = label
    replace(document, 'document-version-record', heading('Version history · 10 November 2026', 'Document version record', 'What each regional edition introduced, and what changed in the current version.') + '''
<table class="version-detail-table" aria-label="Regional blueprint version history">
<colgroup><col style="width:25%"><col style="width:75%"></colgroup>
<thead><tr><th>Version and focus</th><th>Material change summary</th></tr></thead>
<tbody>
<tr><td class="version-profile"><span class="version-number">V0.0</span><span class="version-focus">Regional platform foundation</span><span class="version-status">Previous version</span></td>
<td><div class="change-points">
<div class="change-point"><b>Regional scope:</b> Established the regional edition using Blueprint v2.4 as its design basis. Focused delivery on the reusable AIAE platform and Japan POC validation.</div>
<div class="change-point"><b>Engineering foundation:</b> Retained the platform architecture, 28 logical roles, human approval gates, guardrails, regional isolation and delivery responsibilities.</div>
<div class="change-point"><b>Supporting detail:</b> Added clearer business context, a worked example, the evaluation model and the proposed coding approach.</div>
</div></td></tr>
<tr class="current-version"><td class="version-profile"><span class="version-number">V0.1</span><span class="version-focus">Clearer delivery and acceptance</span><span class="version-status">Current version</span></td>
<td><div class="change-points">
<div class="change-point"><b>Stakeholder narrative:</b> Clarifies the business problem, intended value and decisions needed. Updates the cover to AIAE Lead Management Platform.</div>
<div class="change-point"><b>Two handoff packages:</b> Separates the reusable AIAE platform from the generated Japan POC, with defined deliverables, responsibilities and acceptance criteria for each.</div>
<div class="change-point"><b>Japan validation:</b> Separates approval of the Japan reference and test cases from review of the generated results. MetLife leads formal validation and decides acceptance.</div>
<div class="change-point"><b>Delivery plan:</b> Updates the milestones and Gantt chart from blueprint work in progress on 6 November 2026 to a handoff target around 15 February 2027. Intermediate dates remain proposed.</div>
<div class="change-point"><b>Scope and readiness:</b> Aligns current scope across the document, makes sample-data safeguards explicit, and records open decisions, dependencies and evidence still required.</div>
<div class="change-point"><b>Document design:</b> Uses consistent typography, colours and A4 layouts. The 10 November revision adds approved business context to the cover and generates sequential contents from the actual section headings, with corrected numbering and links.</div>
</div></td></tr>
</tbody></table>
<p class="source-caption">V0.1 is the current review draft. This record describes document updates; implementation and acceptance depend on the required evidence and MetLife decisions.</p>
''', 'Version history · V0.1 current')
    version_page = document.get_element_by_id('document-version-record')
    version_page.set('data-chapter', 'Blueprint · Version history')
    version_page.xpath('./header/span')[0].text = 'Blueprint · Version history'
    # Static page references also work in the PDF and with JavaScript disabled.
    pages = list(main)
    for number, page in enumerate(pages, 1):
        footer = page.xpath('./footer/span[last()]')
        if footer:
            footer[0].text = f'Page {number} of {len(pages)}'
    for row in document.xpath('//*[contains(@class,"agent-index")]//tbody/tr'):
        links = row.xpath('.//a[starts-with(@href,"#")]')
        if links:
            target = document.get_element_by_id(links[0].get('href')[1:])
            page = target if target in pages else next(e for e in target.iterancestors() if e in pages)
            row[-1].text = str(pages.index(page) + 1)
    for control in document.xpath('//*[@id="reader-page"]'):
        control.set('max', str(len(pages)))
    for count in document.xpath('//*[contains(@class,"reader-count")]'):
        count.text = f'1 / {len(pages)}'
    for link in document.xpath('//a[contains(@class,"toc-entry")]'):
        target = document.get_element_by_id(link.get('href')[1:])
        page = target if target in pages else next(e for e in target.iterancestors() if e in pages)
        link.xpath('./span[last()]')[0].text = str(pages.index(page) + 1)
    for label in document.xpath('//*[@data-page-ref]'):
        target = document.get_element_by_id(label.get('data-page-ref'))
        page = target if target in pages else next(e for e in target.iterancestors() if e in pages)
        label.text = str(pages.index(page) + 1)


def update_stakeholder(document, is_blueprint):
    shared_opening(document)
    if not is_blueprint:
        opening_story(document)
        body(document, 'v22-readiness').append(html.fromstring('<p class="enterprise-summary"><b>Enterprise access:</b> DEV uses approved identities and API routes. MetLife controls QA/PROD privileged execution through CyberArk PAM; AIAE automation is not assumed. <a href="AIAE_Regional_Platform_Blueprint_V0.1.html#metlife-identity-boundary">Sections 4.14–4.15 and 9.2</a> define the APIM boundary and open integration decisions.</p>'))
        align_section_headings(document)
        refine_document(document)
        for n, page in enumerate(document.get_element_by_id('document'), 1):
            page.xpath('./footer/span[last()]')[0].text = f'Page {n} of 6'
        return
    delivery_contract(document)
    japan_and_scope(document)
    business_and_readiness(document)
    governance_and_plan(document)
    concise_references(document)
    readable_registers(document)
    reconcile_references(document)
    finish_integrity(document)
    polish_stakeholder(document)
    enterprise_access(document)
    opening_story(document)
    opening_governance(document)
    align_section_headings(document)
    # Keep the naming clear: AIAE is the engineering platform, Japan is its POC.
    for node in document.xpath('//main//text()'):
        if 'AIAE Lead Nurturing' in str(node):
            parent = node.getparent()
            attr = 'tail' if node.is_tail else 'text'
            setattr(parent, attr, str(node).replace('AIAE Lead Nurturing', 'AIAE'))
    time = document.xpath('//time[@datetime="2026-11-05"]')
    if time:
        time[0].set('datetime', '2026-11-10')
        time[0].text = '10 November'
    refine_document(document)
    arrange_and_navigate(document)


CSS = '''
/* Pages 7–14: one topic per page, larger type and a consistent visual grammar. */
html body #document :is(#regional-business-process,#regional-context-package,#regional-worked-example,#regional-worked-proof,#human-gates-early,#human-gates-delivery,#baseline-70) .stakeholder-revision>p.executive-lead{font-size:11pt!important;line-height:1.45!important;margin:0 0 5mm!important;color:#345a70}
html body #document :is(#regional-business-process,#regional-context-package,#regional-worked-example,#regional-worked-proof,#human-gates-early,#human-gates-delivery,#baseline-70) .stakeholder-revision h2{font-size:12pt!important;line-height:1.25!important}
html body #document .story-takeaway{display:grid;grid-template-columns:31mm 1fr;gap:4mm;align-items:start;padding:4mm 5mm;background:#edf6fa;border-left:1mm solid #087abd;margin:4mm 0}
html body #document .story-takeaway>b{font-size:9pt;color:#103f59}
html body #document .story-takeaway>p{font-size:10pt!important;line-height:1.45!important;margin:0!important;color:#254b60}
html body #document .story-journey{display:grid;gap:3mm}
html body #document .story-journey-group{display:grid;grid-template-columns:31mm 1fr;gap:3mm;align-items:stretch}
html body #document .story-journey-group>header{display:flex;flex-direction:column;justify-content:center;padding:4mm 3mm;background:#103f59;color:#fff;border-radius:1mm}
html body #document .story-journey-group:nth-child(2)>header{background:#106d76}
html body #document .story-journey-group:nth-child(3)>header{background:#4e7236}
html body #document #regional-business-process .story-journey-group>header small{display:block;font-size:10pt!important;font-weight:800;color:#a3e3df!important;margin-bottom:2mm}
html body #document #regional-business-process .story-journey-group>header h2{font-size:11.5pt!important;line-height:1.23!important;color:#fff!important;margin:0!important}
html body #document .story-journey-group>ol{display:grid;grid-template-columns:repeat(var(--story-count),minmax(0,1fr));gap:2mm;list-style:none;margin:0;padding:0}
html body #document .story-journey-group li{padding:3.5mm 2.5mm;background:#f2f7fa;border-top:.7mm solid #087abd;margin:0!important;min-height:42mm;box-sizing:border-box}
html body #document .story-journey-group:nth-child(2) li{border-top-color:#25b4ac;background:#eff8f7}
html body #document .story-journey-group:nth-child(3) li{border-top-color:#a0c854;background:#f5f8ee}
html body #document .story-journey-group li small{display:block;font-size:8pt;color:#087abd;font-weight:800;margin-bottom:1mm}
html body #document .story-journey-group li b{display:block;font-size:9.8pt;line-height:1.24;color:#103f59;margin-bottom:1.5mm}
html body #document .story-journey-group li span{display:block;font-size:9.3pt;line-height:1.4;color:#345a70}
html body #document #regional-business-process .story-journey-group li b{font-size:11pt!important;line-height:1.28!important}
html body #document #regional-business-process .story-journey-group li span{font-size:11.5pt!important;line-height:1.47!important}
html body #document .story-context-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:3mm;margin:0 0 4mm}
html body #document .story-context-group{background:#f5f9fb;border-top:1mm solid #087abd;padding:3.5mm;min-height:108mm;box-sizing:border-box}
html body #document .story-context-group:nth-child(2){border-top-color:#25b4ac}
html body #document .story-context-group:nth-child(3){border-top-color:#a0c854}
html body #document .story-context-group>header small{font-size:8pt;color:#087abd;font-weight:800}
html body #document .story-context-group>header h2{font-size:12pt!important;margin:1mm 0 3mm!important;color:#103f59}
html body #document .story-context-group ol{list-style:none;padding:0;margin:0}
html body #document .story-context-group li{display:grid;grid-template-columns:6mm 1fr;gap:2mm;padding:3mm 0;border-top:1px solid #d7e4eb;margin:0!important}
html body #document .story-context-group li small{font-size:8pt;font-weight:800;color:#087abd}
html body #document .story-context-group li b{display:block;font-size:9.6pt;line-height:1.28;color:#103f59;margin-bottom:1mm}
html body #document .story-context-group li span{font-size:9pt;line-height:1.4;color:#345a70}
html body #document .story-context-path{display:flex;align-items:center;gap:1.5mm;background:#103f59;padding:3.5mm 3mm;color:#fff;margin:4mm 0}
html body #document .story-context-path span{flex:1;text-align:center;font-size:9pt;line-height:1.3;font-weight:700;color:#fff}
html body #document .story-context-path i{font-style:normal;color:#a3e3df}
html body #document .story-two-notes{display:grid;grid-template-columns:1fr 1fr;gap:3mm;margin:3mm 0}
html body #document .story-two-notes article{padding:4mm;background:#edf6fa;border-left:1mm solid #087abd}
html body #document .story-two-notes article:nth-child(2){background:#f0f8f7;border-left-color:#168a87}
html body #document .story-two-notes b{font-size:10pt;color:#103f59}
html body #document .story-two-notes p{font-size:9.5pt!important;line-height:1.43!important;margin:1.5mm 0 0!important;color:#345a70}
html body #document .story-relationship-note{display:grid;grid-template-columns:31mm 1fr;gap:4mm;align-items:start;padding:3mm 0;border-top:1px solid #cbdde7;margin-top:3mm}
html body #document .story-relationship-note>b{font-size:9pt;line-height:1.4;color:#103f59}
html body #document .story-relationship-note p{font-size:9.2pt!important;line-height:1.4!important;margin:0!important;color:#345a70}
html body #document .story-example-rule{padding:4mm 5mm;background:#eaf5f4;border-left:1mm solid #168a87;margin:0 0 4mm}
html body #document .story-example-rule b{font-size:10pt;color:#103f59}
html body #document .story-example-rule p{font-size:10pt!important;line-height:1.43!important;margin:1mm 0 0!important}
html body #document .story-build-steps{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:1fr 1fr;gap:3mm}
html body #document .story-build-steps li{display:grid;grid-template-columns:8mm 1fr;gap:3mm;padding:4mm;border:1px solid #cbdde7;border-top:.8mm solid #087abd;margin:0!important;min-height:29mm;box-sizing:border-box}
html body #document .story-build-steps li:last-child{grid-column:span 2;background:#f0f8f7;border-top-color:#168a87;min-height:22mm}
html body #document .story-build-steps li small{display:flex;align-items:center;justify-content:center;width:8mm;height:8mm;border-radius:50%;background:#087abd;color:white;font-size:8pt;font-weight:800}
html body #document .story-build-steps li:last-child small{background:#168a87}
html body #document .story-build-steps li b{font-size:10pt;color:#103f59}
html body #document .story-build-steps li p{font-size:9.5pt!important;line-height:1.4!important;margin:1mm 0 0!important}
html body #document .story-example-flow{display:flex;align-items:center;gap:1.5mm;margin:4mm 0;padding:3mm;background:#103f59}
html body #document .story-example-flow span{flex:1;text-align:center;font-size:9pt;color:white;font-weight:700;line-height:1.3}
html body #document .story-example-flow i{font-style:normal;color:#a3e3df}
html body #document .story-proof-table{margin:0 0 4mm!important}
html body #document .story-proof-table :is(th,td){font-size:9.7pt!important;line-height:1.4!important;padding:2.6mm 3mm!important}
html body #document .story-proof-table :is(th,td):first-child{width:31%!important}
html body #document .story-proof-evidence{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin:0}
html body #document .story-proof-evidence article{padding:4mm;background:#edf6fa;border-top:.8mm solid #087abd}
html body #document .story-proof-evidence article:nth-child(2){background:#f0f8f7;border-top-color:#168a87}
html body #document .story-proof-evidence article:nth-child(3){background:#fff8ec;border-top-color:#b77913}
html body #document .story-proof-evidence b{display:block;font-size:9.8pt;color:#103f59;margin-bottom:2mm}
html body #document .story-proof-evidence span{font-size:9.2pt;line-height:1.4;color:#345a70}
html body #document .story-gate-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin:2mm 0 5mm}
html body #document .story-gate-grid article{display:flex;flex-direction:column;padding:5mm;background:#f2f8fb;border-top:1mm solid #087abd;min-height:104mm;box-sizing:border-box}
html body #document .story-gate-grid article:nth-child(2){background:#f0f8f7;border-top-color:#168a87}
html body #document .story-gate-grid article:nth-child(3){background:#fff8ec;border-top-color:#b77913}
html body #document .story-gate-grid small{font-size:8pt;font-weight:800;letter-spacing:.05em;color:#087abd}
html body #document .story-gate-grid h2{font-size:12pt!important;margin:3mm 0!important;color:#103f59}
html body #document .story-gate-grid p{font-size:9.7pt!important;line-height:1.45!important;margin:0 0 5mm!important}
html body #document .story-gate-grid b{font-size:9pt;color:#103f59;margin-top:auto}
html body #document .story-gate-grid span{font-size:9.5pt;line-height:1.4;color:#345a70;margin-top:2mm}
html body #document .story-access-example{display:grid;grid-template-columns:31mm 1fr;gap:4mm;padding:4mm 5mm;border:1px solid #cbdde7;margin:4mm 0;background:#fff}
html body #document .story-access-example b{font-size:9pt;color:#087abd;text-transform:uppercase;letter-spacing:.05em}
html body #document .story-access-example p{font-size:9.8pt!important;line-height:1.44!important;margin:0!important}
html body #document .story-decision-gates{display:grid;gap:3mm;margin:2mm 0 5mm}
html body #document .story-decision-gates article{display:grid;grid-template-columns:8mm 1.2fr 1.2fr 1fr;gap:3mm;align-items:start;padding:4mm 4mm;background:#f2f8fb;border-left:1mm solid #087abd;min-height:50mm;box-sizing:border-box}
html body #document .story-decision-gates article:nth-child(2){background:#f0f8f7;border-left-color:#168a87}
html body #document .story-decision-gates article:nth-child(3){background:#fff8ec;border-left-color:#b77913}
html body #document .story-decision-gates small{display:flex;align-items:center;justify-content:center;width:8mm;height:8mm;background:#087abd;color:white;border-radius:50%;font-size:8pt;font-weight:800}
html body #document .story-decision-gates h2{font-size:11pt!important;margin:0 0 2mm!important;color:#103f59}
html body #document .story-decision-gates b{font-size:8pt;color:#087abd;text-transform:uppercase;letter-spacing:.03em}
html body #document .story-decision-gates p{font-size:9.3pt!important;line-height:1.42!important;margin:1.5mm 0 0!important}
html body #document .story-approval-record{display:grid;grid-template-columns:31mm 1fr;gap:4mm;padding:4mm 5mm;background:#f5f8ee;border-left:1mm solid #a0c854;margin:4mm 0}
html body #document .story-approval-record b{font-size:9pt;color:#103f59}
html body #document .story-approval-record span{font-size:9.5pt;line-height:1.42;color:#345a70}
/* Coding tools sit inside the code step; approvals span the whole workflow. */
html body #document #baseline-70 .story-tool-workflow{border:1px solid #bad3df;margin:3mm 0 5mm;background:#f4f9fc}
html body #document #baseline-70 .story-tool-workflow>header{background:#103f59!important;color:white;padding:5mm;print-color-adjust:exact;-webkit-print-color-adjust:exact}
html body #document #baseline-70 .story-tool-workflow>header b{display:block;font-size:13pt!important;line-height:1.3;color:#fff;margin-bottom:2mm}
html body #document #baseline-70 .story-tool-workflow>header span{display:block;font-size:9.7pt!important;color:#dceff3;line-height:1.4}
html body #document #baseline-70 .story-tool-workflow>ol{display:grid;grid-template-columns:1fr 1fr 1.3fr 1fr 1fr;gap:3mm;list-style:none;padding:4mm;margin:0}
html body #document #baseline-70 .story-tool-workflow>ol>li{position:relative;padding:2mm 0!important;margin:0!important;text-align:center;color:#103f59}
html body #document #baseline-70 .story-tool-workflow>ol>li:not(:last-child)::after{content:"→";position:absolute;top:9mm;right:-3mm;color:#168a87;font-size:12pt;font-weight:700}
html body #document #baseline-70 .story-tool-workflow>ol small{display:block;font-size:8pt;color:#087abd;font-weight:750;margin-bottom:2mm}
html body #document #baseline-70 .story-tool-workflow>ol b{display:block;font-size:10.5pt;line-height:1.35}
html body #document #baseline-70 .story-tool-workflow .tool-assisted{background:#e4f3f1;border-top:.8mm solid #168a87;padding:2mm!important}
html body #document #baseline-70 .story-tool-workflow .tool-assisted span{display:block;margin-top:3mm;font-size:9pt!important;line-height:1.3;color:#106d76;font-weight:750}
html body #document #baseline-70 .story-tool-workflow .tool-assisted p{font-size:9pt!important;line-height:1.4!important;margin:1.5mm 0 0!important;color:#345a70}
html body #document #baseline-70 .story-tool-approval{position:static!important;display:grid;grid-template-columns:28mm 1fr;gap:3mm;padding:3.5mm 5mm;border-top:1px solid #dfd3bb;background:#fbf7ec;font-size:9.5pt!important;line-height:1.4;color:#78581f}
html body #document #baseline-70 .story-tool-approval span{font-size:9.5pt!important;line-height:1.4}
html body #document #baseline-70 .story-tool-example{border-left:1mm solid #168a87;padding:3mm 5mm;margin:0 0 5mm;background:#f0f8f7}
html body #document #baseline-70 .story-tool-example>small{color:#106d76;font-size:8pt;font-weight:750;letter-spacing:.06em}
html body #document #baseline-70 .story-tool-example h2{margin:2mm 0 3mm!important;color:#103f59}
html body #document #baseline-70 .story-tool-example ol{list-style:none;margin:0;padding:0}
html body #document #baseline-70 .story-tool-example li{display:grid;grid-template-columns:32mm 1fr;gap:3mm;padding:2mm 0!important;margin:0!important;border-top:1px solid #d1e3e4;font-size:10pt!important;line-height:1.45!important}
html body #document #baseline-70 .story-tool-example b{color:#106d76}
html body #document #baseline-70 .story-tool-example span{font-size:10pt!important;line-height:1.45;color:#345a70}
html body #document .upload-path b{display:block;font-size:10pt;line-height:1.3;color:#fff}
html body #document .upload-path small{display:block;font-size:8pt;font-weight:450;line-height:1.4;margin-top:1.5mm;color:#a3e3df}
html body #document #regional-context-package .story-context-group{min-height:94mm}
html body #document #regional-worked-proof .story-proof-table :is(th,td):first-child{width:34%!important}
/* Enterprise boundaries reuse the publication palette and A4 reading scale. */
html body #document .enterprise-flow{border:1px solid #cbdde7;border-top:2px solid #087abd;background:#f6fafc;padding:3mm;margin:3mm 0}
html body #document .enterprise-flow.privileged-route{border-top-color:#d99722;background:#fffaf0}
html body #document .enterprise-flow>small{display:block;font-size:8pt;line-height:1.4;font-weight:700;color:#103f59;margin-bottom:2mm}
html body #document .enterprise-route{display:flex;align-items:center;gap:2mm;color:#103f59;font-size:9pt;line-height:1.4}
html body #document .enterprise-route b{flex:1}
html body #document .enterprise-route i{font-style:normal;color:#087abd}
html body #document .enterprise-flow ul{margin:2mm 0 0;padding-left:4mm}
html body #document .enterprise-flow li{font-size:9pt;line-height:1.4;margin:1.5mm 0}
html body #document .enterprise-flow li span{display:block}
html body #document .enterprise-flow p{font-size:9pt!important;line-height:1.4!important;margin:2mm 0 0!important}
html body #document .enterprise-checks{display:grid;grid-template-columns:1fr 1fr;gap:2mm 7mm;padding-left:5mm;margin:3mm 0;font-size:9pt;line-height:1.4}
html body #document .enterprise-checks li{padding:1mm 0;border-bottom:1px solid #dfebf1}
html body #document .enterprise-audit-path{display:grid;text-align:center;margin:3mm 0}
html body #document .enterprise-audit-path span{font-size:9pt;line-height:1.3;font-weight:600;color:#103f59;background:#edf6fa;border-left:2px solid #087abd;padding:1mm}
html body #document .enterprise-audit-path i{font-size:8pt;font-style:normal;line-height:1;color:#087abd}
html body #document .enterprise-summary{border-left:1mm solid #d99722;padding:2mm 3mm;background:#fffaf0}
/* Shared page-10 hierarchy; readable tables rather than compressed register pages. */
html body #document .stakeholder-revision>h1{font-size:22pt!important;line-height:1.16!important;margin-bottom:4mm!important}
html body #document .stakeholder-revision>p.executive-lead{font-size:11.5pt!important;line-height:1.4!important;color:#103f59!important;font-weight:600;margin-bottom:4mm!important}
html body #document .stakeholder-revision>p{font-size:10pt!important;line-height:1.46!important}
html body #document .stakeholder-revision table :is(td,th){font-size:9.2pt!important;line-height:1.42!important;padding:2.2mm 2.5mm!important}
html body #document .stakeholder-revision table :is(td,th):first-child{width:27%!important}
html body #document .stakeholder-revision .executive-band{display:grid;grid-template-columns:31mm 1fr;gap:4mm;padding:4mm;background:#edf6fa;border-left:1mm solid #087abd;margin:4mm 0}
html body #document .stakeholder-revision .executive-band>b{font-size:9.2pt!important;color:#103f59}
html body #document .stakeholder-revision .executive-band>span{font-size:9.2pt!important;line-height:1.44!important;color:#254b60}
html body #document .stakeholder-revision .ownership-rules{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin:4mm 0!important}
html body #document .stakeholder-revision .ownership-rules :is(b,span){font-size:9pt!important;line-height:1.43!important}
html body #document .stakeholder-revision .ownership-rules article{padding:3.5mm!important}
html body #document .stakeholder-revision .executive-route{display:flex;align-items:center;gap:2mm;padding:4mm;margin:4mm 0;background:#103f59;border-radius:2mm;color:#fff}
html body #document .stakeholder-revision .executive-route span{flex:1;text-align:center;color:#fff!important;font-size:9pt!important;line-height:1.4!important}
html body #document .stakeholder-revision .executive-route i{font-style:normal;color:#a3e3df}
html body #document .page .content .scope-clarifier{padding:3mm 3.5mm!important;border-left:1mm solid #b77913;background:#fffaf0;font-size:8.8pt!important;line-height:1.4!important;margin-top:4mm!important}
html body #document .reference-anchor{display:block!important;position:absolute!important;top:0;left:0;width:0;height:0;padding:0!important;margin:0!important;pointer-events:none}
html body #document #appendix-navigation .regional-toc{grid-template-columns:1fr 1fr!important;gap:0 5mm!important}
html body #document :is(#baseline-2,#appendix-navigation,#technical-reference-index) .regional-toc a{padding:.8mm 0!important;gap:2mm!important;border-bottom:1px solid #e1ebf0}
html body #document :is(#baseline-2,#appendix-navigation,#technical-reference-index) .regional-toc span{font-size:9pt!important;line-height:1.32!important}
html body #document :is(#baseline-2,#appendix-navigation) h1{font-size:20pt!important;line-height:1.2!important}
html body #document :is(#guardrail-profile,#guardrail-profile-execution) table :is(td,th){font-size:9.5pt!important;padding:2.4mm!important;line-height:1.44!important}
html body #document :is(#reference-toolchain-detail,#reference-toolchain-operations) table :is(td,th){font-size:9.3pt!important;padding:2.5mm!important;line-height:1.44!important}
html body #document :is(#reference-toolchain-detail,#reference-toolchain-operations) table :is(td,th):first-child{width:42%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th){font-size:9pt!important;padding:2mm 1.5mm!important;line-height:1.4!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):first-child{width:27%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(2){width:21%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(3){width:18%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(4){width:20%!important}
html body #document .page .content .source-caption{font-size:8pt!important;line-height:1.4!important}
html body #document .regional-gantt .gantt-week{font-size:12px!important}
html body #document .regional-gantt .gantt-label{font-size:13px!important}
html body #document .agent-profile.linear-role .agent-steps{display:block!important;margin:4mm 0!important}
html body #document .agent-profile.linear-role .agent-steps li{padding:2mm 0!important;min-height:0!important}
html body #document .agent-profile :is(.agent-steps p,.agent-steps b,.facts td,.agent-case p){font-size:9.5pt!important;line-height:1.42!important}
/* v2.4 scope pattern: numbered cards with one action and one boundary. */
html body #document .scope-page.scope-in{--scope-accent:#087abd;--scope-soft:#edf6fa}
html body #document .scope-page.scope-limit{--scope-accent:#a16c16;--scope-soft:#fbf6eb}
html body #document .scope-page.scope-out{--scope-accent:#486779;--scope-soft:#f0f4f6}
html body #document .scope-page .stakeholder-revision>p.executive-lead{font-size:10.5pt!important;font-weight:400;line-height:1.45!important;margin-bottom:4mm!important}
html body #document .scope-page .scope-promise{display:grid;grid-template-columns:26mm 1fr;gap:3mm;margin:0 0 4mm;padding:3mm 3.5mm;border:0;border-left:1mm solid var(--scope-accent);border-radius:0;background:var(--scope-soft)}
html body #document .scope-page .scope-promise b{font-size:8pt!important;color:var(--scope-accent);line-height:1.3!important}
html body #document .scope-page .scope-promise span{font-size:9.5pt!important;line-height:1.42!important;color:#103f59}
html body #document .scope-page .scope-list{display:grid;grid-template-columns:1fr 1fr;gap:3mm;padding:0;margin:0;list-style:none}
html body #document .scope-page .scope-list>li{display:grid;grid-template-columns:8mm 1fr;gap:2.5mm;padding:3.5mm!important;margin:0!important;border:1px solid #cbdde7;border-top:1mm solid var(--scope-accent);border-radius:1.5mm;background:#fff}
html body #document .scope-page .scope-list .scope-index{width:7mm;height:7mm;display:flex;align-items:center;justify-content:center;background:var(--scope-soft);color:var(--scope-accent);font-size:8pt!important;border-radius:50%}
html body #document .scope-page .scope-copy>b{font-size:10pt!important;line-height:1.3!important;display:block;margin:0 0 1.5mm;color:#103f59}
html body #document .scope-page .scope-copy>p{font-size:9.5pt!important;line-height:1.42!important;margin:0!important}
html body #document .scope-page .scope-detail{font-size:9pt!important;line-height:1.4!important;color:#486779;margin-top:2mm;padding-top:2mm;border-top:1px solid #d7e4eb}
html body #document .scope-page .scope-detail>strong{color:var(--scope-accent)}
html body #document .scope-page .scope-endline{font-size:9pt!important;line-height:1.42!important;margin:4mm 0 0!important;padding:3mm 3.5mm!important;border-left-color:var(--scope-accent)!important;background:var(--scope-soft)!important}
html body #document .scope-page:not(.scope-out) .scope-list>li{padding:4.5mm!important}
html body #document .scope-page:not(.scope-out) .scope-copy>p{font-size:10pt!important;line-height:1.45!important}
html body #document .scope-page:not(.scope-out) .scope-detail{font-size:9.5pt!important;line-height:1.45!important}
/* Executive opening: two outputs, clear ownership, then a linear acceptance path. */
html body #document .page .executive-brief>p.executive-lead{font-size:11.5pt!important;line-height:1.45!important;font-weight:500;margin-bottom:4mm!important}
/* Page 6: visual progression from the business problem through engineering to proof. */
html body #document #baseline-3 .executive-brief>p.executive-lead{display:block;padding:0;background:transparent!important;border:0;margin:0 0 5mm!important;color:#103f59!important}
html body #document #baseline-3 .executive-lead strong{display:block;font-size:17pt!important;line-height:1.25!important;font-weight:750;letter-spacing:-.02em;margin:0 0 2.5mm}
html body #document #baseline-3 .executive-lead span{display:block;font-size:11pt!important;line-height:1.45!important;font-weight:450;color:#254b60}
html body #document #baseline-3 .executive-brief>h2{font-size:12pt!important;margin:0 0 3mm!important}
html body #document #baseline-3 .exec-challenges{display:grid;grid-template-columns:1fr 1.2fr 1.15fr;gap:4mm;list-style:none;padding:0;margin:0 0 3mm!important}
html body #document #baseline-3 .exec-challenges li{display:flex;gap:2.5mm;align-items:center;padding:0!important;margin:0!important;font-size:10pt!important;line-height:1.4!important;color:#254b60}
html body #document #baseline-3 .exec-challenges svg{flex:0 0 10mm;width:10mm;height:10mm;fill:none;stroke:#087abd;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
html body #document #baseline-3 .exec-challenges li+li{border-left:1px solid #cbdde7;padding-left:3mm!important}
html body #document #baseline-3 .exec-challenges b{font-size:10pt!important;font-weight:600}
html body #document #baseline-3 .exec-business-goal{font-size:10.5pt!important;line-height:1.45!important;font-weight:450;color:#345a70!important;margin:0 0 5mm!important}
html body #document #baseline-3 .exec-business-goal b{color:#103f59}
html body #document #baseline-3 .exec-engineering{border:1px solid #bad3df;background:#f5f9fc!important;print-color-adjust:exact;-webkit-print-color-adjust:exact}
html body #document #baseline-3 .exec-engineering-heading{padding:3mm 6mm;background:#103f59!important;color:white!important;print-color-adjust:exact;-webkit-print-color-adjust:exact}
html body #document #baseline-3 .exec-engineering-heading small{font-size:8pt;letter-spacing:.1em;color:#a3e3df;font-weight:750}
html body #document #baseline-3 .exec-engineering-heading h2{display:flex;align-items:baseline;gap:4mm;font-size:22pt!important;line-height:1.2!important;color:white!important;margin:1mm 0 1mm!important}
html body #document #baseline-3 .exec-engineering-heading h2 span{font-size:11.3pt!important;color:#fff!important;font-weight:500}
html body #document #baseline-3 .exec-flow{display:grid;grid-template-columns:repeat(4,1fr);position:relative;list-style:none;padding:0;margin:5mm 3mm!important}
html body #document #baseline-3 .exec-flow::before{content:"";position:absolute;top:5mm;left:12.5%;right:12.5%;height:2px;background:#91bcc9}
html body #document #baseline-3 .exec-flow li{position:relative;display:flex;align-items:center;flex-direction:column;text-align:center;padding:0 1mm!important;margin:0!important}
html body #document #baseline-3 .exec-flow li:not(:last-child)::after{content:"";position:absolute;right:-1mm;top:4.2mm;width:1.7mm;height:1.7mm;border-top:2px solid #168a87;border-right:2px solid #168a87;transform:rotate(45deg)}
html body #document #baseline-3 .exec-flow-node{display:flex;align-items:center;justify-content:center;position:relative;box-sizing:border-box;width:10mm;height:10mm;border:1.5px solid #087abd;border-radius:50%;background:#fff!important;color:#087abd;font-size:10.5pt!important;font-weight:800}
html body #document #baseline-3 .exec-flow li:nth-child(2) .exec-flow-node{border-color:#168a87;color:#168a87}
html body #document #baseline-3 .exec-flow li:last-child .exec-flow-node{border-color:#103f59;background:#103f59!important;color:#fff}
html body #document #baseline-3 .exec-flow h3{font-size:11pt!important;line-height:1.3!important;color:#103f59!important;margin:2mm 0 1mm!important;min-height:8mm}
html body #document #baseline-3 .exec-flow p{font-size:9.7pt!important;line-height:1.4!important;color:#345a70!important;margin:0!important}
html body #document #baseline-3 .exec-human-review{display:flex;justify-content:center;align-items:center;gap:2mm;padding:2mm!important;background:#fbf7ec!important;border-top:1px solid #e7dcc3;color:#78581f!important;font-size:10pt!important;font-weight:600;margin:0!important}
html body #document #baseline-3 .exec-human-review svg{width:5mm;height:5mm;fill:none;stroke:currentColor;stroke-width:1.4;stroke-linejoin:round}
html body #document #baseline-3 .exec-delivery-link{position:relative;height:19mm;display:flex;align-items:center;justify-content:center;text-align:center}
html body #document #baseline-3 .exec-delivery-link::before{content:"";position:absolute;height:100%;width:1.5px;background:#168a87;left:50%;top:0}
html body #document #baseline-3 .exec-delivery-link::after{content:"";position:absolute;bottom:.5mm;left:calc(50% - 1mm);width:2mm;height:2mm;border-bottom:1.5px solid #168a87;border-right:1.5px solid #168a87;transform:rotate(45deg)}
html body #document #baseline-3 .exec-delivery-link span{position:relative;background:#fff!important;color:#345a70;font-size:9pt!important;line-height:1.45!important;font-weight:450;padding:1mm 3mm;margin-bottom:1mm}
html body #document #baseline-3 .exec-delivery-link b{display:block;color:#106d76;font-size:10pt;font-weight:700;margin-bottom:.5mm}
html body #document #baseline-3 .exec-japan{border:0;border-top:1mm solid #168a87;padding:4mm 0 0;background:#fff!important}
html body #document #baseline-3 .exec-japan>h2{font-size:15pt!important;line-height:1.3!important;color:#103f59!important;margin:0 0 4mm!important}
html body #document #baseline-3 .exec-validation-flow{display:grid;grid-template-columns:1fr 1.25fr .95fr;gap:6mm;list-style:none;padding:0;margin:0!important}
html body #document #baseline-3 .exec-validation-flow li{position:relative;padding:0!important;margin:0!important}
html body #document #baseline-3 .exec-validation-flow li:not(:last-child)::after{content:"";position:absolute;right:-3mm;top:1.3mm;width:1.7mm;height:1.7mm;border-top:1.5px solid #168a87;border-right:1.5px solid #168a87;transform:rotate(45deg)}
html body #document #baseline-3 .exec-validation-flow h3{font-size:11pt!important;line-height:1.3!important;color:#106d76!important;margin:0 0 2mm!important}
html body #document #baseline-3 .exec-validation-flow p{font-size:10pt!important;line-height:1.45!important;color:#345a70!important;margin:0!important}
html body #document #baseline-3 .exec-sample-data{font-size:9pt!important;line-height:1.4!important;color:#106d76!important;margin:3mm 0 0!important}
html body #document #baseline-3 .exec-boundary{margin-top:3mm;padding-left:3mm;border-left:1mm solid #a0c854}
html body #document #baseline-3 .exec-boundary h2{font-size:10pt!important;line-height:1.4!important;color:#103f59!important;margin:0 0 1mm!important}
html body #document #baseline-3 .exec-boundary p{font-size:9.3pt!important;line-height:1.42!important;color:#345a70!important;margin:0!important}
html body #document .page .executive-brief .brief-purpose{padding:4mm 5mm;background:#edf6fa;border-left:1mm solid #087abd;margin:0 0 4mm}
html body #document .page .executive-brief .brief-purpose>p{font-size:11pt!important;line-height:1.48!important;margin:0!important;color:#103f59}
html body #document .page .executive-brief .brief-purpose>h2{font-size:13pt!important;margin:0 0 2.5mm!important}
html body #document .page .executive-brief .brief-cycle{display:flex;list-style:none;margin:4mm 0;padding:0;gap:2mm;align-items:center}
html body #document .page .executive-brief .brief-cycle>li{flex:1;padding:2.5mm 1mm;margin:0!important;text-align:center;background:#f1f7fa;border-bottom:.7mm solid #087abd;font-size:10pt!important;font-weight:700;color:#103f59;position:relative}
html body #document .page .executive-brief .brief-cycle>li:last-child{border-bottom-color:#168a87;background:#f0f8f7}
html body #document .page .executive-brief .brief-improvement{border-left:1mm solid #168a87;padding:3.5mm 4mm;background:#f0f8f7;margin:4mm 0}
html body #document .page .executive-brief .brief-improvement>h2{font-size:12pt!important;margin:0 0 2mm!important}
html body #document .page .executive-brief .brief-improvement>p{font-size:10pt!important;line-height:1.48!important;margin:0!important}
html body #document .page .executive-brief>.brief-value{font-size:10pt!important;line-height:1.48!important;margin:4mm 0 0!important}
/* Short reference sections read vertically rather than as compressed grids. */
html body #document #readiness-agentops .v-quad{grid-template-columns:1fr!important;gap:3mm!important}
html body #document #readiness-agentops .v-quad>div{display:grid;grid-template-columns:33mm 1fr;gap:4mm;padding:4mm!important}
html body #document #readiness-agentops .v-quad>div>b{font-size:11pt!important;line-height:1.45!important}
html body #document #readiness-agentops .v-quad>div>p{margin:0!important}
html body #document #baseline-14 .wf-input-grid{grid-template-columns:1fr!important;grid-template-rows:none!important;grid-auto-rows:auto!important;gap:3mm!important;height:auto!important}
html body #document #baseline-14 .wf-input-grid>div{padding:4mm!important;height:auto!important}
html body #document #baseline-14 .wf-input-grid b{font-size:11.5pt!important;margin-bottom:2mm!important}
html body #document #baseline-14 .wf-input-grid>div>b{font-size:12.5pt!important}
html body #document #baseline-14 .wf-input-grid>div>span{font-size:11.5pt!important;line-height:1.55!important}
html body #document #baseline-14 .content>p{font-size:11.5pt!important;line-height:1.5!important}
html body #document #baseline-4 .content figure{margin:2.5mm 0!important}
html body #document #readiness-outcomes .v-steps{grid-template-columns:1fr!important;gap:3mm!important}
html body #document #readiness-outcomes .v-steps>div{padding:4mm!important}
html body #document #readiness-outcomes .v-steps b{font-size:11.5pt!important}
html body #document #readiness-outcomes .v-steps small{font-size:8.5pt!important}
html body #document #reference-toolchain-detail table :is(td,th){padding-top:5mm!important;padding-bottom:5mm!important}
html body #document #v23-checklist1 .summary-table :is(td,th){padding-top:5mm!important;padding-bottom:5mm!important}
html body #document .page .executive-brief .brief-packages{display:grid;grid-template-columns:1fr 1fr;gap:4mm;margin:3mm 0 4mm}
html body #document .page .executive-brief .brief-package{padding:4mm;border:1px solid #cbdde7;border-top:1mm solid #087abd;border-radius:1.5mm}
html body #document .page .executive-brief .brief-package:nth-child(2){border-top-color:#168a87}
html body #document .page .executive-brief :is(.brief-package,.responsibility-pair article)>small{font-size:8pt!important;font-weight:700;letter-spacing:.07em;color:#087abd}
html body #document .page .executive-brief :is(.brief-package,.responsibility-pair article):nth-child(2)>small{color:#106d76}
html body #document .page .executive-brief .brief-package>h3{font-size:13pt!important;margin:2mm 0 3mm!important}
html body #document .page .executive-brief .brief-package>p{font-size:10pt!important;line-height:1.45!important;margin:0 0 3mm!important}
html body #document .page .executive-brief .responsibility-pair{display:grid;grid-template-columns:1fr 1fr;gap:5mm;margin:5mm 0 6mm}
html body #document .page .executive-brief .responsibility-pair>article{padding:4mm;background:#f2f8fb;border-top:1mm solid #087abd;border-radius:1.5mm}
html body #document .page .executive-brief .responsibility-pair>article:nth-child(2){background:#f0f8f7;border-top-color:#168a87}
html body #document .page .executive-brief .responsibility-pair h2{font-size:13pt!important;margin:2mm 0 4mm!important}
html body #document .page .executive-brief .responsibility-pair ul{padding-left:4mm;margin:0}
html body #document .page .executive-brief .responsibility-pair li{font-size:10.5pt!important;line-height:1.48!important;margin:0 0 3mm!important;padding-left:1mm}
html body #document .page .executive-brief .responsibility-pair li:last-child{margin-bottom:0!important}
html body #document .page .executive-brief .acceptance-heading{font-size:14pt!important;margin:0 0 3mm!important}
html body #document .page .executive-brief .acceptance-path{list-style:none;padding:0;margin:0}
html body #document .page .executive-brief .acceptance-path>li{display:grid;grid-template-columns:11mm 1fr;gap:4mm;padding:4mm 0;margin:0!important;border-bottom:1px solid #d7e4eb}
html body #document .page .executive-brief .acceptance-path>li>span{display:flex;justify-content:center;align-items:center;width:10mm;height:10mm;border-radius:50%;background:#e8f3f9;color:#087abd;font-size:10pt!important;font-weight:700}
html body #document .page .executive-brief .acceptance-path h3{font-size:12pt!important;margin:0 0 2mm!important}
html body #document .page .executive-brief .acceptance-path p{font-size:10.5pt!important;line-height:1.48!important;margin:0!important}
html body #document .page .executive-brief .acceptance-note{font-size:10pt!important;line-height:1.48!important;margin:5mm 0 0!important;color:#254b60}
/* Shared editorial palette: blue engineering, teal evidence, amber human decisions. */
html body #document .page .content th{background:#103f59!important;color:#fff!important;border-bottom:.6mm solid #087abd!important}
html body #document .page .content th :is(b,span){color:#fff!important}
html body #document .page .executive-brief .responsibility-pair>article:nth-child(2){background:#fff8ec;border-top-color:#a16c16}
html body #document .page .executive-brief .responsibility-pair>article:nth-child(2)>small{color:#94620d}
html body #document :is(#baseline-2,#appendix-navigation) .regional-toc{display:block!important;columns:2;column-gap:5mm}
html body #document :is(#baseline-2,#appendix-navigation) .regional-toc>a{break-inside:avoid;page-break-inside:avoid}
/* Three grouped contents pages keep the index readable at a normal type size. */
html body #document :is(#baseline-2,#appendix-navigation,#appendix-contents) .contents-columns{display:grid;grid-template-columns:1fr 1fr;gap:8mm}
html body #document .contents-group{margin:0 0 3mm}
html body #document .contents-column>.contents-group:last-child{margin-bottom:0}
html body #document .contents-group>h2{font-size:11pt!important;line-height:1.28!important;color:#103f59;border-top:1mm solid #087abd;padding-top:2mm;margin:0 0 1.5mm!important}
html body #document .contents-group>.toc-entry{display:flex!important;justify-content:space-between;align-items:baseline;gap:2mm;padding:1.1mm 0!important;border:0!important;text-decoration:none;color:#254b60}
html body #document .contents-group>.toc-entry>span{font-size:9.5pt!important;line-height:1.32!important}
html body #document .contents-group>.toc-entry>.toc-num{flex:0 0 8mm;text-align:right;font-weight:700;color:#103f59}
html body #document .contents-group.single-entry{border-top:1mm solid #087abd;padding-top:1mm}
html body #document .contents-group.single-entry>.toc-entry>span:first-child{font-size:11pt!important;font-weight:700}
html body #document #appendix-contents>div.content>h1{font-size:20pt!important;line-height:1.2!important}
html body #document #baseline-13 .task-grid{gap:2.5mm!important}
html body #document #baseline-13 .task-card{padding:3mm!important}
html body #document #baseline-13 .delivery-stage-strip{display:grid;grid-template-columns:repeat(6,1fr);gap:1.5mm;margin:3mm 0}
html body #document #baseline-13 .delivery-stage-strip>span{display:block;padding:2mm 1mm;background:#edf6fa;text-align:center;font-size:8.5pt!important;line-height:1.4!important}
html body #document #baseline-13 .delivery-stage-strip b{display:block;color:#087abd}
html body #document #baseline-13 .delivery-stage-strip>span:nth-child(5){background:#fff8ec}
html body #document #baseline-13 .project-input-pack{font-size:9.3pt!important;line-height:1.45!important;margin:0!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):first-child{width:38%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(2){width:26%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(3){width:18%!important}
html body #document :is(#agent-task-budgets,#agent-task-budgets-operations) table :is(td,th):nth-child(4){width:18%!important}
html body #document .route-hint{display:block;color:#486779;font-size:8pt!important;line-height:1.35!important}
/* Keep the v2.4 version/change table, using the regional publication palette. */
html body #document #document-version-record .version-detail-table{margin:2mm 0 4mm;box-shadow:none}
html body #document #document-version-record .version-detail-table :is(td,th){padding:4mm!important}
html body #document #document-version-record .version-detail-table :is(td,th):first-child{width:25%!important}
html body #document #document-version-record .version-number{font-size:17pt!important;padding:2mm 3mm;background:#087abd}
html body #document #document-version-record .version-focus{font-size:10pt!important;line-height:1.4!important;margin-top:3mm}
html body #document #document-version-record .version-status{font-size:7.5pt!important;background:#e5eff5;color:#103f59;letter-spacing:0}
html body #document #document-version-record .change-points{gap:3mm}
html body #document #document-version-record .change-point{font-size:9.5pt!important;line-height:1.45!important;border-left:0;padding-left:0}
html body #document #document-version-record .current-version td{background:#f1f8fa;border-top:1mm solid #26a9a2}
html body #document #document-version-record .current-version td:first-child{background:#e4f3f3;border-left-color:#26a9a2}
html body #document #document-version-record .current-version .version-number{background:#106d76}
html body #document #document-version-record .current-version .version-status{background:#c8e9e5;color:#0c5960}
'''
