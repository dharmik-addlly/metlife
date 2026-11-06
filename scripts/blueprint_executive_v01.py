"""Shared stakeholder narrative for the blueprint and its six-page summary."""
from html import escape
from lxml import html


def lane(kicker, title, rows, tone='aiae', attribute=''):
    items = ''.join(f'<li {attribute}><i>{number}</i><div><b>{heading}</b><span>{body}</span></div></li>' for number, heading, body in rows)
    return f'<article class="ownership-lane {tone}-lane"><div class="lane-title"><small>{kicker}</small><h3>{title}</h3></div><ol>{items}</ol></article>'


def gate(kicker, title, body, foot):
    return f'<div class="handoff-gate"><small>{kicker}</small><b>{title}</b><span>{body}</span><em>{foot}</em><strong aria-hidden="true">→</strong></div>'


def rules(rows):
    return '<div class="ownership-rules">'+''.join(f'<article><b>{title}</b><span>{body}</span></article>' for title, body in rows)+'</div>'


def band(title, body):
    return f'<div class="executive-band"><b>{title}</b><span>{body}</span></div>'


def heading(kicker, title, lead, anchor=''):
    return f'<p class="story-kicker">{kicker}</p><h1'+(f' id="{anchor}"' if anchor else '')+f'>{title}</h1><p class="executive-lead">{lead}</p>'


def build_pages():
    pages = {}
    pages['baseline-3'] = heading('Executive summary · purpose, proof and decision', '1 Executive Summary', 'Validate a reusable engineering platform with the Japan POC.', 's1') + '''
<p>AIAE turns approved MetLife business requirements into a working proof of concept (POC) through design, code generation, review and testing, with human oversight.</p>
<h2 id="s1-1">1.1 Why this matters</h2>
<p>MetLife’s Digital Hybrid journey runs from digital interest to policy sale, followed by continued nurturing of prospects and existing customers. The draft Asia business requirements document (BRD) highlights fragmented information, unclear handoffs and inconsistent follow-up. Market owners still need to validate these findings.</p>
<h2 id="s1-2">1.2 What this pilot delivers</h2><div class="ownership-map">''' + lane('METLIFE INPUTS', 'Approved business basis', [
        ('01', 'Purpose and scope', 'The selected use case, rules, owners and expected outcomes.'),
        ('02', 'Japan reference', 'The agreed POC behavior and cases used for comparison.'),
        ('03', 'Permitted data', 'Synthetic or approved sample data in an isolated environment.'),
    ], 'metlife') + gate('REUSABLE PLATFORM', 'AIAE', 'Understand → design → generate code → review → test', 'People approve the requirements, design and candidate.') + lane('PILOT OUTPUT', 'Working POC + evidence', [
        ('01', 'Scoped application', 'A separate POC generated through the regional platform.'),
        ('02', 'Results to review', 'Expected and actual behavior, control tests, defects and limitations.'),
        ('03', 'MetLife decision', 'Review the candidate, lead formal validation and decide acceptance.'),
    ]) + '</div>' + rules([
        ('Reusable across markets', 'The engineering workflow is reusable. Each market approves its own rules, data, integrations and operation.'),
        ('Value to demonstrate', 'Correct behavior, traceability and measured engineering effort, elapsed time and cost.'),
        ('Current delivery boundary', 'Chapter 2 defines the POC scope. Production use, live customer data and market integrations are excluded.'),
    ]) + band('Delivery target', '<b>Around 15 February 2027:</b> AIAE handoff. Blueprint work is in progress; intermediate dates are proposed. MetLife’s formal validation and final acceptance dates remain to be agreed.') + '<p class="source-caption">Japan validates the agreed POC behavior. Live conversion or cross-sell improvement requires separate business measurement. Business context: Asia Lead Management BRD, Draft v0.6, 4 November 2026.</p>'

    pages['regional-business-process'] = heading('Business context · a shared view of the journey', '1.2a From digital interest to ongoing nurture', 'The eleven stages explain the business context. The approved scope determines which behavior the POC will demonstrate.') + '<div class="executive-three journey-map">' + lane('STAGES 01–04', 'Attract and qualify', [
        ('01', 'Attract interest', 'Use approved campaigns, content and channels to engage the audience.'),
        ('02', 'Convert to an enquiry', 'Capture contact details, source and permission when someone responds.'),
        ('03', 'Validate identity', 'Check the record, resolve duplicates and distinguish prospects from existing customers.'),
        ('04', 'Qualify and prioritise', 'Apply approved segmentation and priority rules; retain the source of any score.'),
    ], attribute='data-business-stage') + lane('STAGES 05–08', 'Engage and convert', [
        ('05', 'Route to an owner', 'Assign the advisor, digital path or nurture route with clear accountability.'),
        ('06', 'Make initial contact', 'Use permitted timing, channels and content; record the interaction.'),
        ('07', 'Understand needs', 'Support needs discovery. Advice stays with the designated authority.'),
        ('08', 'Progress to a policy', 'Track proposal, application and sale, or a stalled or lost case and its reason.'),
    ], attribute='data-business-stage') + lane('STAGES 09–11', 'Nurture and learn', [
        ('09', 'Nurture unconverted leads', 'Re-engage, recycle to sales or retire prospects under approved triggers and permission.'),
        ('10', 'Support existing customers', 'Use approved purposes for onboarding, servicing, retention, up-sell or cross-sell.'),
        ('11', 'Measure and improve', 'Reconcile outcomes and route evidence-based improvements through approval.'),
    ], 'metlife', 'data-business-stage') + '</div><div class="executive-route"><span>Digital interest</span><i>→</i><span>Policy sale or continued nurture</span><i>→</i><span>Evidence for approved change</span></div>' + rules([
        ('Different entry points', 'Leads may enter through organic, paid, agent-led or direct channels. Customers may enter later in the journey.'),
        ('One selected POC scope', 'A business stage is context, not an automatic feature commitment. Every requirement must fit the approved Japan reference.'),
        ('Local decisions stay local', 'Confirm the relationship owner, permission, purpose and applicable market rules before designing behavior.'),
    ]) + band('Business source', 'This is the draft Asia process view, not confirmed practice in every market. The eleven stages do not extend the delivery scope in Chapter 2.') + '<p class="source-caption">Source: Asia Lead Management BRD, Draft v0.6, §§4–6. The Market Validation Approach and Request support clarification of material gaps.</p>'

    pages['regional-context-package'] = heading('Understanding · make business meaning reviewable', '1.2b Agree the meaning before the build', 'AIAE prepares a Context Package: a source-linked record of what the requested use case means. People resolve material gaps before requirements are approved.') + '<div class="executive-three">' + lane('BUSINESS INTENT', 'What must happen?', [
        ('01', 'Objective and journey', 'The intended result and the business stage or stages affected.'),
        ('02', 'Actors and owners', 'Who initiates, performs, approves, receives and owns the result.'),
        ('03', 'Trigger and output', 'Entry conditions, prerequisites and the observable expected outcome.'),
    ], attribute='data-context-field') + lane('BUSINESS LOGIC', 'Under which conditions?', [
        ('04', 'States and transitions', 'The lead/customer state and the permitted next state.'),
        ('05', 'Rules and exceptions', 'Conditions, exclusions, stop rules and conflicting instructions.'),
        ('06', 'Data and gaps', 'Available fields, permitted purpose, source quality and missing facts.'),
    ], attribute='data-context-field') + lane('CONTROL AND PROOF', 'Who decides and checks?', [
        ('07', 'Human and contact controls', 'Required human decisions, permissions, content approvals and contact limits.'),
        ('08', 'Outcomes and evidence', 'Acceptance criteria and the evidence needed to test them.'),
        ('09', 'Source references', 'The document, passage or approved answer and version behind each finding.'),
    ], 'metlife', 'data-context-field') + '</div><h2>Different relationships need different handling</h2>' + rules([
        ('Dormant prospect', 'A non-converted lead. Re-contact depends on approved prospect rules and current permission.'),
        ('Lapsed policyholder', 'An existing-customer case with a distinct purpose, data and policy lifecycle.'),
        ('Agent-led lead', 'A relationship owner may already exist. Preserve that ownership during routing and handoff.'),
    ]) + '<div class="executive-route"><span>Source findings</span><i>→</i><span>Clarify material gaps</span><i>→</i><span>Accept context</span><i>→</i><span>Approve requirements + tests</span></div>' + band('Context during development', 'Each task uses the approved BRD and Context Package version: objective, journey, actors, rules, exceptions, permitted data, scope boundaries and acceptance cases. This context guides design, code, review and tests.') + '<p class="source-caption">The Business Product Owner accepts context before the formal BRD. Missing answers stay open; agents cannot invent rules. Approved rule changes update the context and trigger affected checks again.</p>'

    pages['regional-worked-example'] = heading('Worked example · from an approved rule to a candidate', '1.2c Re-engage an eligible prospect', 'A non-converted prospect becomes eligible for re-engagement. Use this example only if the behavior belongs to the approved Japan baseline.') + '<div class="ownership-map example-map">' + lane('UNDERSTAND THE REQUEST', 'Establish the rule', [
        ('01', 'Read the source', 'Identify when a prospect may return to nurturing and which exceptions prevent contact.'),
        ('02', 'Extract the decision', 'Record the trigger, state, inputs, permission, relationship owner and expected result, with source versions.'),
        ('03', 'Resolve the gaps', 'Clarify eligibility, timing, ownership and permission. Keep unknowns visible.'),
    ], attribute='data-build-step') + gate('HUMAN APPROVAL', 'Agree the behavior', 'Business and Technical owners approve the requirement. QA approves coverage; Business confirms expected results.', 'Unresolved critical rules hold the affected work.') + lane('DESIGN AND IMPLEMENT', 'Build the scoped behavior', [
        ('04', 'Design the states', 'Specify transitions, holds, stops, mock interfaces and duplicate/retry handling. Keep platform and application stores separate.'),
        ('05', 'Generate and review code', 'Implement on a controlled branch using approved synthetic/sample fixtures. Run required code, security and quality checks.'),
    ], attribute='data-build-step') + '</div><h2>The application follows the approved state flow</h2><div class="executive-route"><span>Dormant</span><i>→</i><span>Check eligibility</span><i>→</i><span>Eligible</span><i>→</i><span>Queued</span><i>→</i><span>Simulated contact</span></div>' + rules([
        ('Hold for review', 'Uncertain identity or required missing data produces the approved hold or review outcome.'),
        ('Block contact', 'Missing or withdrawn permission prevents the applicable simulated contact, including after queueing.'),
        ('Preserve ownership', 'Keep the relationship owner and prevent duplicate actions, contact or advisor assignment.'),
    ]) + band('What comes next', 'Code generation alone does not establish correctness. Test the exact candidate against independent expected results and retain the evidence for human review.') + '<p class="source-caption">Demonstrate the behavior with synthetic or approved sample data and mock interfaces. No real customer send is needed. The next page shows the cases and evidence.</p>'

    cases = [
        ('Permitted re-engagement', 'The approved trigger, identity, owner, content and permission allow one simulated contact.'),
        ('Withdrawn permission', 'Withdrawal blocks the contact, including when the record is already queued.'),
        ('Missing information', 'Unresolved identity or required missing data produces the approved hold or review outcome.'),
        ('Duplicate event', 'Repeating the event creates no second transition, contact or handoff.'),
        ('Retry after uncertainty', 'Reconcile the previous result before retrying; preserve at most one simulated action.'),
        ('Existing ownership', 'Preserve the relationship owner and prevent duplicate advisor assignment.'),
        ('Purpose and content', 'Reject unapproved field use or wording. Advice and regulated decisions stay with the designated authority.'),
    ]
    cases_table = '<table class="executive-cases"><thead><tr><th>Case</th><th>Expected behavior</th></tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{escape(c)}</td>' for c in row)+'</tr>' for row in cases)+'</tbody></table>'
    pages['regional-worked-proof'] = heading('Validation · demonstrate behavior and its limits', '1.2d Prove the POC is ready for review', 'Continue the same re-engagement example. Test approved fixtures against independent expected results and record the exact candidate version.') + '<h2>6 · Run the protected cases</h2>'+cases_table+'<h2>7 · Present the exact result for review</h2>'+rules([
        ('Trace the requirement', 'Source and requirement IDs, approved rules/design, fixture version and candidate commit/image.'),
        ('Show the result', 'Expected and actual outcomes, control tests, defects, corrections, regression and unresolved limits.'),
        ('Record the decision', 'MetLife reviews readiness, requests corrections or proceeds to formal testing and final POC acceptance.'),
    ]) + band('What successful delivery proves', 'Correct understanding; preserved scope and rules; working POC behavior; agreement with the Japan reference; passing control and recovery cases; and traceable results.') + '<p class="executive-measure"><b>Measure engineering performance:</b> record human effort, elapsed time, rework and cost. Synthetic POC results do not prove higher conversion or cross-sell.</p><p class="source-caption">A failed mandatory case blocks acceptance. Suggested improvements follow the approved requirements, design, build and review process; AIAE cannot expand its own scope or release a live improvement.</p>'

    pages['v22-readiness'] = heading('Responsibility · handoff and decisions', '1.3 Who delivers, who decides', 'AIAE generates and checks the candidate. MetLife provides the approved enablers, leads formal validation and decides final acceptance.', 's1-3') + '<div class="ownership-map">'+lane('AIAE DELIVERY', 'Generate and prove', [
        ('01', 'Understand', 'Register permitted sources, clarify material gaps and prepare context for approval.'),
        ('02', 'Define', 'Prepare requirements, tests, sample data and architecture for named human reviewers.'),
        ('03', 'Build', 'Generate controlled code changes and pass required quality, security and test checks.'),
        ('04', 'Prove', 'Run the exact candidate; preserve results, fixes, defects and limitations.'),
    ])+gate('CONTROLLED HANDOFF', 'Candidate + evidence', 'Code, configuration, test results, draft cases, risks, documentation and knowledge transfer.', 'Around 15 February 2027 · target, subject to readiness.')+lane('METLIFE AUTHORITY', 'Enable and validate', [
        ('01', 'Enable', 'Provide approved inputs and verify required access, tools and test environments.'),
        ('02', 'Review', 'Assess the package and open pull request through existing engineering controls.'),
        ('03', 'Test', 'Lead formal system integration testing (SIT), quality assurance (QA) and user acceptance testing (UAT).'),
        ('04', 'Decide', 'Accept, request correction or close. Production use needs separate authority.'),
    ], 'metlife')+'</div><h2>Decisions to confirm now</h2>'+rules([
        ('Approve the reference', 'Agree the Japan POC scope, expected behavior, protected cases and acceptance method.'),
        ('Name owners and enablers', 'Confirm approvers, deputies, verified model/tool access, environment readiness and budget.'),
        ('Confirm delivery readiness', 'Review the proposed windows and February handoff target. Agree MetLife’s formal validation dates separately.'),
    ])+band('Acceptance boundary', 'Handoff means ready for MetLife validation. Final POC acceptance follows the required formal tests. Blocking findings return to AIAE for approved correction and retest.')+'<p class="source-caption">Blueprint work is in progress. The handoff target is approximate. AIAE records review decisions and evidence; existing MetLife governance remains authoritative.</p>'
    return pages


TITLES = {
    'baseline-3': '1 Executive Summary',
    'regional-business-process': '1.2a From digital interest to ongoing nurture',
    'regional-context-package': '1.2b Agree the meaning before the build',
    'regional-worked-example': '1.2c Re-engage an eligible prospect',
    'regional-worked-proof': '1.2d Prove the POC is ready for review',
    'v22-readiness': '1.3 Who delivers, who decides',
}


def update_executive(document):
    for sid, markup in build_pages().items():
        page = document.get_element_by_id(sid)
        body = page.xpath('./div[contains(@class,"content")]')[0]
        body.clear()
        body.set('class', 'content regional-copy executive-v01')
        for part in html.fragments_fromstring(markup):
            body.append(part)
        page.xpath('./footer/span')[0].text = TITLES[sid]
        page.xpath('./header/span')[0].text = '01 / Executive summary'
        for link in document.xpath(f'//a[@href="#{sid}"][contains(@class,"toc-entry")]/span[1]'):
            link.text = TITLES[sid]


CSS = '''
/* Page 10's ownership lanes, controlled handoff and three concise takeaways. */
html body #document .executive-v01>p.executive-lead{font-size:12pt!important;line-height:1.4!important;color:#103f59!important;margin:0 0 4mm!important;font-weight:600}
html body #document .executive-v01>h1{font-size:22pt!important;line-height:1.16!important;margin-bottom:4mm!important}
html body #document .executive-v01>p{font-size:10.2pt!important;line-height:1.47!important;margin-bottom:3mm!important}
html body #document .executive-v01>h2{font-size:12pt!important;margin:4mm 0 3mm!important;border:0!important}
html body #document .executive-v01 .ownership-map{grid-template-columns:1fr 40mm 1fr!important;gap:3mm!important;margin:4mm 0!important}
html body #document .executive-v01 .ownership-lane{padding:3.5mm!important;border-radius:2mm!important}
html body #document .executive-v01 .ownership-lane ol{gap:3mm!important}
html body #document .executive-v01 .ownership-lane li{grid-template-columns:7mm 1fr!important;gap:2mm!important;margin:0!important}
html body #document .executive-v01 .ownership-lane li b{font-size:9.2pt!important;line-height:1.3!important}
html body #document .executive-v01 .ownership-lane li span{font-size:9pt!important;line-height:1.43!important}
html body #document .executive-v01 .ownership-lane li i{font-size:7pt!important}
html body #document .executive-v01 .lane-title h3{font-size:12pt!important;line-height:1.2!important}
html body #document .executive-v01 .handoff-gate span{font-size:8.7pt!important;line-height:1.45!important}
html body #document .executive-v01 .handoff-gate em{font-size:8pt!important;line-height:1.4!important}
html body #document .executive-v01 .ownership-rules{margin:4mm 0!important;gap:3mm!important;grid-template-columns:repeat(3,1fr)!important}
html body #document .executive-v01 .ownership-rules b{font-size:9pt!important;line-height:1.35!important}
html body #document .executive-v01 .ownership-rules span{font-size:8.8pt!important;line-height:1.43!important}
html body #document .executive-v01 .ownership-rules article{padding:3.5mm!important}
html body #document .executive-v01 .executive-three{display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin:5mm 0}
html body #document .executive-v01 .executive-band{display:grid;grid-template-columns:33mm 1fr;gap:4mm;padding:4mm;background:#edf6fa;border-left:1mm solid #087abd;margin:4mm 0}
html body #document .executive-v01 .executive-band>b{font-size:9.2pt!important;color:#103f59}
html body #document .executive-v01 .executive-band>span{font-size:9.2pt!important;line-height:1.43!important;color:#254b60}
html body #document .executive-v01 .executive-route{display:flex!important;align-items:center;justify-content:space-between;gap:2mm;padding:4mm!important;margin:5mm 0!important;background:#103f59!important;border:0!important;color:white!important;border-radius:2mm}
html body #document .executive-v01 .executive-route span{font-size:9pt!important;line-height:1.4!important;flex:1;text-align:center;color:white!important;font-weight:600}
html body #document .executive-v01 .executive-route i{color:#a3e3df!important;font-style:normal}
html body #document .executive-v01 .executive-cases :is(td,th){font-size:9.1pt!important;line-height:1.4!important;padding:2.2mm 2.5mm!important}
html body #document .executive-v01 .executive-cases :is(td,th):first-child{width:31%!important}
html body #document .executive-v01 .source-caption{font-size:7.8pt!important;line-height:1.4!important;margin:3mm 0 0!important}
html body #document .executive-v01 .example-map{margin:5mm 0!important}
html body #document .executive-v01 .example-map .ownership-lane li span{font-size:9.6pt!important;line-height:1.5!important}
html body #document .executive-v01 .example-map .ownership-lane ol{gap:5mm!important}
'''
