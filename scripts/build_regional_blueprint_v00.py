"""Publish a regional V0.0 from v2.4 without the removed market delivery."""
from pathlib import Path
from html import escape
import copy
import hashlib
import json
import re

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/aiae/blueprint/V0.0'
BASE = ROOT / 'docs/aiae/blueprint/V2.4'
SOURCE = next(BASE.glob('*Blueprint*.html'))
NAME = 'AIAE_Regional_Platform_Blueprint_V0.0'
tree = html.fromstring(SOURCE.read_text())
OUT.mkdir(parents=True, exist_ok=True)
removed = []


def plain(node):
    return ' '.join(' '.join(node.itertext()).split())


def table(head, rows):
    return '<table><thead><tr>' + ''.join('<th>' + x + '</th>' for x in head) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + x + '</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table>'


def note(title, body):
    return f'<div class="note"><b>{title}</b><p>{body}</p></div>'


def content(sid, body):
    section = tree.get_element_by_id(sid)
    target = section.xpath('./div[@class="content"]|./div[contains(concat(" ",@class," ")," content ")]')[0]
    target.clear()
    target.set('class', 'content regional-copy')
    for part in html.fragments_fromstring(body):
        target.append(part)
    section.set('class', 'page regional-edition')
    return section


def add_page(sid, chapter, body, after):
    section = html.fromstring(f'<section class="page regional-edition" id="{sid}"><header class="ph"><i class="logo a" role="img" aria-label="Addlly AI"></i><span>{chapter}</span><i class="logo m" role="img" aria-label="MetLife"></i></header><div class="content regional-copy">{body}</div><footer class="pf"><span>{chapter}</span><a href="#baseline-2">Contents</a><span>Page</span></footer></section>')
    tree.get_element_by_id(after).addnext(section)


for sid in ['india-scope-page', 'scope-india-limited-page', 'scope-india-out-page',
            'app-capabilities', 'india-journeys', 'baseline-20', 'india-architecture',
            'india-diagram-key-page', 'india-poc-validation-detail']:
    section = tree.get_element_by_id(sid)
    removed.append({'source_id': sid, 'heading': plain(section.xpath('.//h1|.//h2')[0])})
    section.getparent().remove(section)

# Shared pages are edited for the regional platform, rather than relabelling
# the deleted implementation as a new regional system commitment.
content('baseline-1', '''<div class="regional-cover"><p class="edition-label">MetLife Asia · Regional platform blueprint</p><h1>AIAE</h1><h2>AI-First Adaptive Engineering</h2><p class="cover-explain">From approved business requirements to a tested, reviewable proof of concept.</p><div class="cards"><div class="card"><h3>Validate the platform</h3><p>Recreate the agreed Japan POC. Compare the results with approved cases and record the decision.</p></div><div class="card"><h3>Hand off with evidence</h3><p>Provide the exact candidate, tests, review findings and open pull request for MetLife validation.</p></div></div><p>One reusable engineering platform. Separate regional installations, permissions, data and decisions.</p>''' + table(['Publication', 'Record'], [('Version', '0.0'), ('Source baseline', 'Blueprint v2.4 · regional platform content'), ('Date', '6 November 2026'), ('Prepared by', 'Addlly AI'), ('Prepared for', 'MetLife Asia'), ('Status', 'Stakeholder review draft')]) + '</div>')
content('document-version-record', '<h1>Document Version Record</h1><p>Version 0.0 is the regional edition of the v2.4 blueprint. It preserves the platform design, Japan validation, delivery controls and responsibility boundaries.</p>' + table(['Baseline', 'What it contributes'], [
    ('v1.0–v2.1', 'Platform purpose, engineering roles, human decisions, traceability, recovery and gap-closure requirements.'),
    ('v2.2–v2.3', 'Regional isolation, enterprise engineering dependencies, POC scope and MetLife-led formal validation.'),
    ('v2.4', 'Separate pipeline and application execution; federated pipeline identity; separate application and Terraform repositories; exact-version evidence.'),
    ('v0.0 · this edition', 'Regional platform scope, clearer executive narrative, evaluation model and coding approach. A separate market-specific system delivery is excluded.')]) + note('How to read status', 'This is a design and delivery blueprint. A specified control, proposed tool or defined test is not evidence that it has been implemented, executed or accepted. MetLife records those decisions against the exact version.') + '<p>The supporting evaluation guide and engineering notes are linked in Appendix G. Their design proposals do not activate tools or grant access.</p>')
content('baseline-3', '''<h1 id="s1">1 Executive Summary</h1><h2 id="s1-1">1.1 What AIAE does</h2><p>AIAE helps teams turn approved business inputs into a working proof of concept (POC). It coordinates clarification, requirements, design, code generation, review and testing. Every result links back to its sources and the version that was reviewed.</p><div class="cards"><div class="card"><h3>Regional platform</h3><p>Reusable engineering workflow, specialised roles, approved models and tools, audit records and human decisions.</p></div><div class="card"><h3>Generated POC</h3><p>A separate application candidate built from approved requirements and tested with synthetic data in an isolated development environment.</p></div></div><h2 id="s1-2">1.2 Validation and delivery</h2>''' + table(['Step', 'Result and decision'], [
    ('1 · Agree the baseline', 'Approve the context, POC requirements, design and protected test cases.'),
    ('2 · Validate with Japan', 'Recreate the agreed Japan POC; assess behavior, traceability, quality, recovery, time and cost.'),
    ('3 · Review and hand off', 'Provide the exact code/image, test results, defects, limits, knowledge transfer and an open, unmerged development-to-main pull request.')]) + note('MetLife retains acceptance authority', 'MetLife owns enterprise access, integration, formal SIT/QA/UAT and final POC acceptance. Production release is a separate decision. AIAE cannot approve its own work or treat a development test as final acceptance.') + '<p><b>Value to assess:</b> less manual engineering effort, clearer requirements, reproducible testing and a traceable handoff. These benefits must be measured; this blueprint does not claim a completed benchmark or live business improvement.</p>')
content('baseline-8', '<h1 id="japan-validation-sequence">2.10 Japan POC validates the AIAE pilot</h1><p>The existing Japan POC provides the reference case for testing AIAE’s engineering process. The reference must be agreed before comparison begins.</p>' + table(['Stage', 'Required output'], [
    ('Define', 'A versioned context package, agreed behavior, synthetic fixtures, expected results and exclusions.'),
    ('Generate', 'A candidate produced through approved requirements, architecture, plan and controlled code changes.'),
    ('Verify', 'Protected functional, negative, security, recovery and traceability cases, with expected and actual results.'),
    ('Decide', 'Japan Business and QA record the validation decision, unresolved differences and any required correction.'),
    ('Hand off', 'The exact candidate and evidence package for MetLife review and formal validation.')]) + note('Meaning of the result', 'Japan validation tests AIAE against the agreed reference. It does not approve another market’s rules, establish live business improvement or authorize production use. Any later use case requires its own scope and approvals.'))
content('baseline-16', '<h1 id="s3-7">4.8 Monitoring and Improvement</h1><p>AIAE can analyse approved evidence and propose a bounded change. A person reviews the proposal before it enters the normal requirements, design, build and test process.</p>' + table(['Evidence route', 'What it can establish'], [
    ('Synthetic test · current POC', 'Known fixtures test detection, explanation, guardrails and proposal routing. They do not prove a business improvement.'),
    ('Historical replay · separate permission', 'Permitted in-region history can test a proposed analysis method. Lock a later holdout and independently labelled expected results before evaluation.'),
    ('Live outcome study · future scope', 'An approved study can compare outcomes after MetLife validation and release. It needs its own charter, baseline, cohort, analysis method and safety stops.')]) + '<h2>4.8.1 Promote or Roll Back</h2><p>MetLife decides whether a tested proposal is released. Operations can pause an unsafe variant or restore the approved baseline. AIAE records evidence and may propose a correction; it cannot deploy itself.</p>' + note('Evidence and access', 'Without an approved evidence path, monitoring uses synthetic cases only. Keep data, model context and results inside the approved region. Proposed historical replay targets in Appendix E.8 require owner agreement before use.') + '<p>Record the state as Blocked, Ready for approved replay, Ready for an approved study, or Not pursued. Only executed results can be classified as positive, neutral, harmful or inconclusive.</p>')

# The former local metric catalogue and outcome mapping are replaced by the
# regional approval contract, without inheriting numeric or system defaults.
metric = tree.get_element_by_id('platform-success-detail').getnext()
assert '4.9.1' in plain(metric)
metric.set('id', 'regional-metric-catalogue')
content('regional-metric-catalogue', '<h1>4.9.1 Agree measures before claiming success</h1><p>Each measure needs an owner, definition and evidence. A draft measure becomes approved only when the named owners accept its inputs, target and method. It becomes measured only when actual results are attached.</p>' + table(['Measure', 'Definition and evidence to agree'], [
    ('POC behavior', 'Mandatory cases, expected result, approved reference version, tested candidate and defect disposition.'),
    ('Engineering quality', 'Required review, build, security and test checks; evidence of fixes and regression results.'),
    ('Traceability', 'Source-to-requirement-to-design-to-code-to-test links, with exact versions and approvers.'),
    ('Recovery and isolation', 'Permission denials, restart/retry, no-duplicate-action, region boundaries and evidence continuity.'),
    ('Time and effort', 'Comparable starting conditions; active engineering, human review, waiting and rework reported separately.'),
    ('Cost', 'Approved rates and measured model, tool and infrastructure usage, including retained resources.'),
    ('Future business outcome', 'Separately approved source, formula, baseline, population, target, attribution method, observation window and safety limits.')]) + note('No inherited business target', 'The current regional POC does not set a conversion uplift, contact rate or live observation window. Business, Data and Analytics owners must approve those values for any separately authorized outcome study.'))
content('outcome-contract', '<h1>4.10 Outcome Data Contract</h1><p>This is a reference contract for a separately approved future evidence feed. It creates no current live-system dependency.</p>' + table(['Contract area', 'What owners must approve'], [
    ('Purpose and source', 'Named business purpose, authoritative source, accountable owner and permitted use.'),
    ('Event structure', 'Source/schema version, unique event ID, approved subject key, event type, status, event time and receipt time. Add other fields only when permitted.'),
    ('Delivery', 'Approved interface, timing, freshness, duplicate handling, corrections, replay and support owner.'),
    ('Matching', 'An explicit deterministic key and rule version. Hold unmatched or conflicting records for Data Owner review.'),
    ('Access and retention', 'Least-privilege access through approved routes; in-region processing, redaction, retention and deletion.'),
    ('Interpretation', 'Outcome definition, late-event treatment, reporting window and approved comparison method.')]) + note('Attribution needs evidence', 'A last-contact timeline does not prove that a message caused a sale. An uplift claim requires an approved comparison method and mature, reconciled outcomes.') + '<p>MetLife IT owns live credentials and connections. Business and Data owners approve definitions and mappings. Synthetic development tests can validate the contract behavior; they cannot establish a live outcome.</p>')
content('runtime-controls', '<h1>4.17 System Guardrail Baseline</h1><p>G01–G19 govern AIAE’s engineering work. R01–R08 describe safety controls for an approved generated lead-nurturing POC. Test applicable behavior with synthetic records; the selected use case determines its approved rules.</p>' + table(['Control', 'Required behavior and market decision'], [
    ('R01 · Permission', 'Check current consent, purpose and channel permission before each contact. Owners define the source and expiry rules; missing permission holds the action.'),
    ('R02 · Contact limits', 'Apply approved customer-level limits and contact windows. Owners supply values and any shared-history contract; missing required history holds contact.'),
    ('R03 · Content', 'Treat generated wording as draft until the exact version is approved. Reject unsupported claims, missing disclosures and injected instructions.'),
    ('R04 · Data minimisation', 'Use only permitted fields, mask restricted identifiers and keep evidence in-region. Owners approve access and retention.'),
    ('R05 · Human decisions', 'Require the named approvals. A changed artifact invalidates an earlier approval. Any additional message-level gates need explicit approval.'),
    ('R06 · Identity and handoff', 'Hold ambiguous identity, maintain one accountable owner and prevent duplicate handoff. Owners define capacity, timing and brief fields.'),
    ('R07 · Safe retry', 'Use an operation key and reconcile uncertain results before retrying. Owners approve retry, hold and escalation behavior.'),
    ('R08 · Audit', 'Record the rule, content, permission and decision versions. Stop when required evidence cannot be saved; owners define alerts and support.')]) + note('Acceptance', 'Configuration cannot weaken a mandatory control. Run success, denial, boundary-time, duplicate, timeout and restart cases. MetLife runs formal SIT/QA/UAT against the handed-off version; failed mandatory cases block acceptance.') + '<p>No contact limit, quiet hour, local identifier, source system or optional review gate is a universal regional default.</p>')
content('baseline-23', '<h1>8 External MetLife UAT and Support</h1><h2>8.1 UAT Environment and Support</h2><p>MetLife controls the formal SIT, QA and UAT environments and execution. AIAE provides the development-tested candidate and draft cases. MetLife records actual results, requests corrections and decides final POC acceptance.</p>' + table(['Step', 'Responsibility'], [
    ('Prepare', 'MetLife confirms the test environment, authorized access, interfaces, testers and support owners.'),
    ('Load and test', 'Use the exact handed-off commit/image. Run approved cases and record expected and actual results.'),
    ('Correct', 'MetLife approves an applicable POC correction. AIAE fixes and checks it, then raises an updated PR. MetLife reruns affected formal tests.'),
    ('Recover', 'MetLife restores the prior version when needed and preserves test and approval records.')]) + '<h2>8.2 Incidents</h2><p>Operations owns incidents within agreed support arrangements. Stop affected agent use after a safety incident or material failure; investigate, retest and obtain renewed approval before resuming.</p><h2 id="delivery-personas">8.3 Operating Model and Delivery Ownership</h2>' + table(['Owner', 'Accountability'], [
    ('MetLife regional platform owner', 'Platform roadmap, regional activation, support and shared change control.'),
    ('Business / Product Owner', 'Context, priorities, approved behavior and business acceptance.'),
    ('Architecture, Data, Security and Compliance owners', 'Decisions within their assigned design, source-use and control authority.'),
    ('MetLife QA / UAT leads', 'Formal testing, defects, retests and acceptance evidence.'),
    ('Addlly delivery team', 'Implementation, development tests, evidence, corrections and knowledge transfer.')]) + '<p>Confirm named owners and deputies in the Gate Roster. Section 7 defines role authority; working assignments alone do not grant approval rights.</p>')
content('baseline-25', '<h1>10 Milestones</h1><h2>10.1 Regional delivery sequence</h2><p>Plan around evidence and readiness. Each phase begins when its own approved inputs and access are available; independent work can continue in parallel.</p>' + table(['Phase', 'Exit evidence'], [
    ('1 · Agree scope', 'Context basis, POC scope, named owners, acceptance method and dependency register.'),
    ('2 · Approve design', 'Requirements, protected tests, synthetic data, architecture, tool choices and delivery plan.'),
    ('3 · Build the platform', 'Workspace, saved state, approved model/tool access, task flow and traceability.'),
    ('4 · Prove the Japan reference', 'Generated candidate, protected cases, independent review and recorded validation decision.'),
    ('5 · Demonstrate controlled change', 'One approved change and a synthetic monitoring proposal; affected and regression checks.'),
    ('6 · Hand off and validate', 'Exact candidate, evidence, limitations, knowledge transfer and open handoff PR. MetLife leads formal testing and acceptance.')]) + note('Schedule status', 'The dates on the following pages are inherited regional planning dates from v2.4. They require owner confirmation and readiness evidence before commitment. No additional market-system build or handoff is scheduled in this edition.'))
content('baseline-26', '<h1>10.2 Regional planning baseline</h1><p>These source dates describe planning, not completed work. MetLife and Addlly must record each retained milestone as complete, delayed or replanned with evidence.</p>' + table(['Source date', 'Regional milestone / original ID'], [
    ('22 Sep–6 Oct 2026', 'Agree blueprint and scope · M1.1–1.7.'),
    ('28 Sep–9 Oct 2026', 'Prepare approved Japan POC inputs · M3.1.'),
    ('28 Sep–2 Oct 2026', 'Prepare the prototype · M3.2.'),
    ('12–23 Oct 2026', 'Approve platform design and build plan · M4.1–4.2; approve Japan POC tests · M6.1–6.2.'),
    ('26 Oct–6 Nov 2026', 'Build the workspace and saved progress · M7.1.'),
    ('9–20 Nov 2026', 'Connect approved requirements to controlled code changes · M8.1.'),
    ('23 Nov–4 Dec 2026', 'Prepare protected tests, development evidence and draft downstream cases · M9.1–9.4.')]) + '<h2>10.3 Conditions before commitment</h2><p>Verify access, model onboarding, accepted inputs, protected test coverage, named reviewers, budget and environment readiness. An open request or target date does not release the dependency.</p>' + note('December reviewer availability', 'The v2.4 baseline treats 15–31 December as unavailable unless the required primary or deputy is confirmed for each decision. The delivery lead must resolve this before committing affected dates.'))
content('baseline-27', '<h1>10.4 Platform and Japan validation dates</h1><p>Retained v2.4 planning dates require rebaselining against actual readiness and reviewer coverage.</p>' + table(['Source date', 'Milestone and acceptance evidence'], [
    ('7–14 Dec 2026', 'Collect platform validation results · M9.5. Record protected-case results and defects.'),
    ('15–18 Dec 2026', 'Fix and retest · M9.6. Subject to confirmed reviewer availability.'),
    ('21 Dec 2026', 'Platform validation decision · M9.7. Subject to confirmed reviewer availability and required passes.'),
    ('7–11 Dec 2026', 'Build and test Japan POC · M10.1–10.2. Compare the exact candidate with the approved baseline.'),
    ('14–18 Dec 2026', 'Test an approved change and synthetic monitoring proposal · M11.1–12.2. Subject to reviewer coverage.'),
    ('21 Dec 2026–1 Jan 2027', 'Japan validation decision · retained part of M13.1–13.2. Resolve blockers and record Business/QA acceptance; replan if coverage is unavailable.')]) + '<h2>10.5 Candidate handoff decision</h2><p>The regional candidate handoff and MetLife formal-test dates remain uncommitted until readiness, tester availability and scope are confirmed. The owner records Ready for MetLife validation, Return for correction, or Close against the exact candidate.</p>' + note('Completion rule', 'A planning date is not a pass. Final POC acceptance follows required MetLife testing. Production remains a separate decision.'))

# Summarise additions where they support the existing operating model.
add_page('regional-evaluation', '04 / Evaluation and assurance', '<h1>4.18 How agent quality is evaluated</h1><p>An evaluator checks a specific output, artifact or action and records why it passed, failed or could not be checked. It measures quality; it does not approve business scope or waive a policy.</p>' + table(['Check type', 'Plain-language purpose', 'Example'], [
    ('R · Rule', 'Check structure, permission, versions and policy with deterministic code.', 'Reject an approval for an older artifact version.'),
    ('E · Execution', 'Run the behavior and compare it with an independently defined expected result.', 'Interrupt and resume a task; confirm no duplicate write.'),
    ('J · LLM judge', 'Assess source grounding, meaning, completeness and uncertainty.', 'Find an invented rule or a missing exception in a generated requirement.')]) + '<h2>Decision standard</h2>' + table(['Result', 'Required action'], [
    ('PASS', 'Applicable mandatory checks succeeded for the exact candidate.'),
    ('FAIL', 'Correct the issue and rerun affected checks and regression.'),
    ('BLOCKED', 'Obtain missing permission, input, environment or evidence. An unrun mandatory check cannot pass.')]) + note('Independent authority', 'A judge cannot override a failed rule or execution test. Keep expected results independent of the generated output. Human approval remains required at the existing gates.') + '<p>For every result, save the check ID, applicability, expected/actual outcome, severity, evidence, candidate and evaluator versions, owner and correction. The proposed guide contains 317 unique evaluator IDs; these are controls, not 317 additional agents.</p><p><a href="AIAE_Agent_Guardrails_and_Evaluation_Guide.html">Open the complete evaluation specification</a>. It is a proposed specification, not proof that the checks have been implemented or passed.</p>', 'runtime-controls')
add_page('regional-evaluation-stages', '04 / Evaluation and assurance', '<h1>4.19 Fit evaluation to each delivery stage</h1>' + table(['Stage', 'What the evaluation must establish'], [
    ('Sources, clarification and understanding', 'Use permitted, current evidence. Ask only material unanswered questions. Preserve conflicts, exceptions and unknowns.'),
    ('Context and requirements', 'Use formal answers and the current approved baseline. Preserve scope and business meaning; link acceptance criteria to sources.'),
    ('Design and planning', 'Cover approved flows, data, boundaries, failure paths, dependencies and tests. Identify unresolved decisions explicitly.'),
    ('Code and independent review', 'Respect approved files and tool access. Run deterministic checks and independent review against the exact change.'),
    ('Development tests and handoff', 'Run locked cases, negative paths, isolation and recovery tests. Link results, defects and limitations to the candidate.'),
    ('Monitoring and change', 'Use only permitted signals. Detect weak evidence, drift and unsafe proposals; require renewed approval for changes.')]) + '<h2>Before an evaluator becomes mandatory</h2><p>Assign an owner, implementer, independent reviewer and escalation path. Define applicability, failure handling, evidence access and retention. Calibrate judge checks against human-reviewed cases and agree false-accept and false-reject targets.</p>' + note('Version changes require revalidation', 'Changing a source, answer, prompt, model, dataset, rule or candidate can invalidate earlier results. Recheck affected dependencies. Any permitted exception needs a named authority, limited scope and expiry; it cannot waive a mandatory safety control.') + '<p>D1–D6 cover clarification, understanding, context, chat, requirements and data flow. The guide also maps checks to the existing 28 engineering roles. This adds verification detail to the v2.4 workflow; it does not change approval ownership.</p>', 'regional-evaluation')
add_page('regional-coding-approach', '04 / Controlled coding approach', '<h1>4.4.3 Coding execution and recovery</h1><p>AIAE owns the coding workflow in its existing FastAPI and LangGraph platform. The engineering notes use OpenHands and Aider as design references for scoped tools, code context, precise edits and recovery. They propose no OpenHands runtime dependency.</p>' + table(['Step', 'AIAE design rule'], [
    ('1 · Bind the task', 'Use the approved context, requirement, plan and repository commit. Name permitted files, tools, checks and limits.'),
    ('2 · Isolate the work', 'Use a separate workspace for the run. A Git worktree separates edits; execution still needs approved runtime, network and credential controls.'),
    ('3 · Plan and edit', 'Select relevant files, explain the change and apply precise edits only within the approved scope.'),
    ('4 · Check and repair', 'Run approved checks, use actual failures as feedback and stop when repair, time or cost limits are reached.'),
    ('5 · Review independently', 'Give a separate reviewer the exact diff and evidence. A changed diff requires fresh review.'),
    ('6 · Save and resume', 'Persist ordered events and checkpoints. Recheck source versions and access before resuming; avoid repeated side effects.')]) + note('Implementation status', 'The notes describe a development-only local pilot and outstanding work. They do not establish that the complete regional lifecycle, container isolation, enterprise CI/PR integration or formal UAT has been delivered. The v2.4 protected pipeline and separate application-runtime design remains authoritative.') + '<p>The 28 roles describe responsibilities. Start only the roles needed by the task. Independent tasks may run together when their workspaces and edit scopes cannot collide; combine their outputs before reviewing one exact candidate.</p><p>See the <a href="../../AIAE_OpenHands_Aider_REA_Engineering_Approach.md">engineering approach</a> and <a href="../../AIAE_OpenHands_REA_Reverse_Engineering.md">pattern-extraction notes</a> for supporting detail.</p>', 'code-evidence-proof')

# Apply focused edits to shared narrative and generic examples.
replacements = {
    'Japan Business and QA acceptance is required before the India lead-nurturing system build begins.': 'Japan Business and QA record acceptance of the agreed reference validation before its result is used to justify further platform delivery.',
    'platform validation decision and closure of blocking defects precede AIAE creation of the India lead-nurturing system.': 'platform validation decision and closure of blocking defects are required evidence for assessing the regional pilot.',
    'the India lead-nurturing system is the product they help create.': 'the generated POC is a separate application candidate.',
    'Architecture: AIAE Platform and India': 'Regional AIAE Architecture',
    'India Business.': 'the relevant Business Owner.',
    'India Business + Analytics · before any outcome claim': 'Business + Analytics · before any outcome claim',
    '4.9.1 India measures: what success means': '4.9.1 Approved measures and evidence',
    'The India lead-nurturing system has a separate database and runtime.': 'The generated POC has a separate database and runtime.',
    'How a Future India Improvement Would Be Measured': 'How a Future Outcome Study Would Be Measured',
    'An approved India study uses its signed charter; the proposed default is a 95% uplift confidence interval above zero with no safety breach.': 'A future study uses its signed charter, including its approved success threshold and safety limits.',
    'India Business and Compliance owners approve market-specific rules and customer content.': 'The relevant Business and Compliance owners approve market-specific rules and customer content.',
    'India is ready for acceptance only after MetLife SIT and UAT.': 'Final POC acceptance follows the required MetLife testing and recorded decision.',
    'India provides source and consent contracts before SIT.': 'MetLife provides the approved interface and data contracts before dependent formal testing.',
    'The existing Japan POC is the validation case for AIAE before India lead-nurturing system generation. AIAE recreates it from the approved baseline and compares the generated result with agreed Japan cases. This validates AIAE’s POC-generation method; it does not establish production integration or an India business rule.': 'The existing Japan POC is the reference for validating AIAE. Recreate the approved baseline and compare the result with agreed cases. This tests the engineering method; it does not approve live integration or another market’s rules.',
    'Japan data, credentials, score policy and market decisions never become India defaults.': 'Data, credentials, score policy and market decisions stay within their approved region and are never inherited by another market.',
    'Japan POC validation and selective India reuse are in Section 1.6.': 'Japan POC validation and the data-free reuse rule are in Section 1.6.',
    'The India lead-nurturing system configuration is defined in Section 2.7.1.': 'Each selected POC needs its own approved configuration and acceptance pack.',
    'Add a Hindi email to the PSF follow-up journey': 'Add approved-language content to an agreed follow-up journey',
    'India requests a Hindi email for consented PSF leads and supplies approved product facts, disclaimer and audience rules.': 'The Business Owner requests a message for an approved audience and language, with approved facts, disclosures and permission rules.',
    'Draft the Hindi message, update the journey and email selection, test contact and hold rules, and submit a PR with evidence.': 'Draft the message, update the approved flow, test permission and hold rules, and submit a PR with evidence.',
    'India Business and Compliance approve the exact message and rules; MetLife QA and authorized business users run real-interface SIT, QA and UAT.': 'Business and Compliance approve the exact message and rules. MetLife QA and authorized users lead formal testing.',
    'Deploy AIAE separately in each approved market. India AIAE builds India lead-nurturing systems; Japan AIAE builds Japan POCs. A shared software release does not create cross-market access.': 'Deploy AIAE separately in each approved region. Each installation serves its approved projects using its own identity, data and evidence. A shared software release does not grant access across regions.',
    'The India lead-nurturing system and Japan validation remain lead nurturing only.': 'The Japan validation reference remains lead nurturing. A different solution type requires separate approval.',
    'Japan and India use separate regional packages; a document does not grant live-system access.': 'Each region uses its own context package; a document does not grant live-system access.',
    'Use the metric contract in 4.9.1.': 'Use the approval contract in 4.9.1.',
    'English/Hindi journeys': 'approved-language journeys',
    'India owners identify lead, consent, email, CRM, advisor and outcome systems.': 'The selected POC identifies its required interfaces and owners; MetLife authorizes and connects any formal test systems.',
    'India Business/Compliance owns market rules and customer wording.': 'The relevant Business and Compliance owners approve market rules and customer wording.',
    'India templates and campaign rules': 'Approved templates and campaign rules',
    'India Compliance + Campaign Owner': 'Compliance + Campaign Owner',
    'India integration and UAT': 'MetLife integration and UAT',
    'India IT test lead + Business UAT lead': 'MetLife IT test lead + Business UAT lead',
    'Example: an approved India nurture rule in a managed workflow.': 'Example: an approved business rule in a managed workflow.',
    'Example: a CRM adapter contract shared by India IT.': 'Example: an approved interface contract shared by MetLife IT.',
    'Japan Business + QA; Engineering · India coding': 'Japan Business + QA; Engineering · Japan validation decision',
    'D05 · What are India’s approved contact rules?': 'D05 · Are the selected POC rules approved?',
    'Signed parameter record for every row of 2.5, including G1/G2 policy, timing, band freshness, templates and advisor SLA.': 'Versioned rules, exceptions and expected results for the selected POC; named Business and Technical approval before dependent build or testing.',
    'India Business + Compliance + Data/Sales · affected build/test baseline': 'Business + Technical Lead + relevant control owners · affected build/test baseline',
    'Signed KPI Catalogue rows from 4.9.1 with formula, source fields, baseline, target, cohort/window and owner; plus approved peak, recovery and freshness limits and test method.': 'Approved measures under 4.9.1, including definitions, source, targets, owners and test method; peak, recovery and freshness limits where applicable.',
    'India Business + Analytics + IT/QA · test plan/outcome claim': 'Business + Analytics + IT/QA · test plan/outcome claim',
    'The examples follow one synthetic India request: an approved follow-up for eligible PSF leads with valid consent and no advisor handoff.': 'The examples follow one illustrative synthetic request: an approved follow-up for eligible leads with valid consent and no advisor handoff.',
    'Add the approved PSF follow-up to the India lead-nurturing system built and managed through AIAE Lead Nurturing.': 'Add the approved follow-up to the selected AIAE-managed POC.',
    'not part of India delivery by default': 'not part of the current POC by default',
    'Run applicable change-case patterns in each region using that region’s approved journeys, language and fixtures. PSF/BRV and Hindi examples below apply to India; Japan uses equivalent approved cases from its locked UAT sheet. Do not import India rules or content into Japan.': 'Run only applicable cases from the selected POC’s approved scope, language and synthetic fixtures. Japan validation uses its locked test sheet. Do not transfer market rules or content across regions.',
    'PSF/BRV and local rules are honored. Do not add demographic personas to India.': 'Preserve the approved source and rule contract. Do not invent additional cohorts or personas.',
    'Add approved Hindi email content.': 'Add approved-language email content.',
    'India handoff logs show delays after qualifying intent and valid consent.': 'Synthetic handoff logs show delays after qualifying intent and valid consent.',
    'For each Japan and India acceptance item': 'For each regional POC acceptance item',
    'System: PSF/BRV intake and dormant revival, duplicates, supplied priority, follow-up, conversion and advisor handoff, including failures and overrides.': 'Generated POC: the selected approved behavior, including relevant failures and overrides.',
    'Japan → India': 'Japan reference validation',
    'Actual interface SIT, India journey cases, defects, technical/business sign-off and accepted KT.': 'Applicable interface and journey cases, defects, technical/business sign-off and accepted knowledge transfer.',
    'India: English/Hindi. Japan: Japanese.': 'Japan validation: Japanese. Other source languages need an approved language pack.',
    'India: AIAE may draft English/Hindi content; only a specifically approved template and disclosure version may be activated. Japan validation: Japanese baseline content. Any other language is disabled until a market language pack is signed.': 'Japan validation uses the approved Japanese baseline content. Any other language requires a signed language pack and exact template/disclosure approval before activation.',
    'India covers English/Hindi PSF/BRV identity, permission, journey, handoff, outcome and failures. Japan covers Japanese baseline inputs, expected results, uncertainty, timeout, retry, recovery and rendering.': 'Japan fixtures cover approved inputs, expected results, uncertainty, timeout, retry, recovery and rendering. Any later language pack requires its own permission, identity, workflow and failure cases.',
    'India SIT and business UAT': 'MetLife SIT and business UAT',
    'at the Japan platform-validation decision, India build readiness and MetLife UAT acceptance.': 'at platform-validation, candidate handoff and MetLife UAT acceptance.',
    'India integration': 'MetLife integration',
    'India Business + Compliance': 'Business + Compliance',
    'India Data Owner': 'Regional Data Owner',
    'India IT': 'MetLife IT',
    'PSF leads': 'eligible leads',
    'PSF follow-up': 'approved follow-up',
    'PSF priority band': 'priority band',
    'existing PSF journey': 'existing approved journey',
}


def replace_text(value):
    for old, new in replacements.items():
        value = value.replace(old, new)
    return value


for node in tree.iter():
    if node.tag in ('style', 'script'):
        continue
    if node.text:
        node.text = replace_text(node.text)
    if node.tail:
        node.tail = replace_text(node.tail)

# Remove source-specific rows and panels, not just their geographic labels.
for sid in ['v22-terms-9', 'baseline-71']:
    for row in tree.get_element_by_id(sid).xpath('.//tr'):
        if re.search(r'\b(PMLI|PSF|BRV)\b|PNB MetLife', plain(row)):
            row.getparent().remove(row)
for panel in tree.get_element_by_id('gap-data').xpath('.//div[@class="privacy-market"]/div'):
    if 'India' in plain(panel):
        panel.getparent().remove(panel)
for row in tree.get_element_by_id('baseline-63').xpath('.//tbody/tr'):
    if plain(row).startswith(('U-03 ', 'U-04 ')):
        row.getparent().remove(row)
for e in tree.get_element_by_id('baseline-66').xpath('.//h2'):
    if plain(e).startswith('D.4'):
        following = e.getnext()
        e.getparent().remove(e)
        following.getparent().remove(following)
for sid in ['v23-checklist1', 'v23-checklist-summary-2']:
    for row in tree.get_element_by_id(sid).xpath('.//table//tr'):
        row.remove(row[2])

# Keep the future evidence-study method, with no inherited local target.
future = tree.get_element_by_id('readiness-outcomes')
for node in future.iter():
    if node.text:
        node.text = node.text.replace('How a Future India Improvement Would Be Measured', 'How a Future Outcome Study Would Be Measured')
        node.text = node.text.replace('An approved India study uses its signed charter; the proposed default is a 95% uplift confidence interval above zero with no safety breach.', 'A future study uses its signed charter, including the approved success threshold and safety limits.')

# Rebuild contents from surviving pages. Keep existing stable anchors, while
# closing section-number gaps left by the removed implementation chapters.
content('baseline-3', '''<p class="story-kicker">Business purpose → engineering evidence</p><h1 id="s1">1 Executive Summary</h1><h2 id="s1-1">1.1 The business problem</h2><p>MetLife’s Digital Hybrid lead-management process runs from digital interest to policy sale, then continues with prospects who do not convert and existing customers who need further support or nurturing.</p><p>The draft Asia BRD describes fragmented information, inconsistent qualification, unclear handoffs and limited feedback from outcomes. These are assumptions to validate. The business aim is a more connected journey, with clear ownership and permission at every step.</p><div class="ownership-rules"><article><b>Business context</b><span>Eleven stages explain the full journey and the decisions that may affect a selected use case.</span></article><article><b>AIAE responsibility</b><span>Understand the request, resolve relevant gaps, design, generate and test the scoped POC.</span></article><article><b>MetLife authority</b><span>Approve requirements and controls; validate the exact candidate and decide acceptance.</span></article></div><h2 id="s1-2">1.2 From business context to a tested POC</h2><div class="narrative-flow"><span>Business context</span><i>→</i><span>AIAE understanding</span><i>→</i><span>Approved requirements</span><i>→</i><span>Design + code</span><i>→</i><span>Tested candidate</span><i>→</i><span>MetLife handoff</span></div><p>AIAE uses supplied context, approved requirements and reference materials to produce engineering artifacts, generate the agreed POC, test its behavior and provide a traceable handoff. Japan provides the approved comparison baseline for this pilot.</p>''' + note('Scope remains authoritative', 'The scope tables in Chapter 2 determine what AIAE delivers. The eleven-stage business map provides context; it does not commit the POC to every stage, a new agent per stage or live market integrations.') + '<p><b>What success demonstrates:</b> correct understanding, preserved rules, working behavior, control and recovery results, traceability, and measured effort, time and cost. Conversion and cross-sell explain the business purpose; live improvement needs its own measurement.</p><p class="source-caption">Business reference: Asia Lead Management BRD, Draft v0.6, 4 November 2026. Market practice remains subject to validation.</p>')

business_stages = [
    ('01', 'Traffic generation and audience engagement', 'Attract digital interest through approved campaigns, content and channels.'),
    ('02', 'Traffic-to-lead conversion', 'Turn interest into an enquiry with contact details, source and permission.'),
    ('03', 'Capture, validation and identity resolution', 'Check the record, resolve duplicates and identify a new prospect or existing customer.'),
    ('04', 'Qualification, segmentation and scoring', 'Apply approved qualification and priority rules; preserve any supplied score and its source.'),
    ('05', 'Allocation and routing', 'Assign the appropriate advisor, digital path or nurture route with clear ownership.'),
    ('06', 'Initial contact and engagement', 'Use the permitted channel, timing and content; record the interaction.'),
    ('07', 'Needs discovery and advice', 'Understand needs and support the designated advisor or approved advice process.'),
    ('08', 'Proposal, application and policy sold', 'Track progress, a completed sale, or a stalled or lost case and its reason.'),
    ('09', 'Non-converted and dormant-lead nurturing', 'Re-engage, recycle to sales or retire a prospect under approved permission and trigger rules.'),
    ('10', 'Post-sale onboarding and customer nurturing', 'Support onboarding and permitted servicing, retention, up-sell or cross-sell needs.'),
    ('11', 'Measurement, attribution and learning', 'Reconcile outcomes and propose evidence-based improvements through the approved change process.'),
]
add_page('regional-business-process', '01 / Business context', '<p class="story-kicker">Context map · eleven business stages</p><h1>1.2a The Digital Hybrid journey</h1><p>Use this shared process map to understand the selected requirement. Each POC requirement must fit Chapter 2 scope and the approved Japan-reference baseline.</p>' + table(['Stage', 'Business activity', 'Meaning for the journey'], business_stages) + note('One process, different entry points', 'A digitally generated lead may arrive through organic, paid, agent-led or direct-to-consumer channels. An existing customer may enter later in the journey. Confirm the applicable entry point, identity and owner before defining behavior.') + '<p class="source-caption">Source: Asia Lead Management BRD, Draft v0.6, §§4–6. The map describes proposed regional context, not confirmed practice in every market.</p>', 'baseline-3')
add_page('regional-context-package', '01 / Understanding the business', '<p class="story-kicker">Understand → clarify → approve</p><h1>1.2b Make understanding reviewable</h1><p>AIAE records the relevant meaning of the sources in its existing Context Package. It asks only consequential, unanswered questions needed for the scoped work.</p>' + table(['Extract from the sources', 'What the Context Package records'], [
    ('Business objective and journey', 'The desired result and the specific stage or stages affected.'),
    ('Actors and owners', 'Who initiates, performs, approves, receives and owns the outcome.'),
    ('Entry, trigger and output', 'When the behavior starts, its prerequisites and the expected result.'),
    ('States and transitions', 'The lead/customer states and the permitted move between them.'),
    ('Rules and exceptions', 'Conditions, exclusions, stop rules and unresolved contradictions.'),
    ('Data and gaps', 'Available fields, permitted purpose, source quality and missing information.'),
    ('Human and communication controls', 'Decisions reserved for people; permission, content and contact controls.'),
    ('Outcomes and evidence', 'Observable acceptance criteria and the evidence required to test them.'),
    ('Source references', 'The document, passage or formal answer and its current version for every finding.')]) + '<div class="ownership-rules"><article><b>Dormant prospect</b><span>A non-converted lead. Re-contact depends on the approved prospect rules and current permission.</span></article><article><b>Lapsed policyholder</b><span>An existing-customer case with a distinct purpose, data and lifecycle context.</span></article><article><b>Agent-led lead</b><span>May already have a relationship owner. Confirm that owner before routing or handoff.</span></article></div>' + note('Approval sequence', 'The Business Product Owner accepts the versioned Context Package and scope basis before the formal POC BRD is generated. Named owners then approve requirements and protected cases. A blank response, draft suggestion or assumption is not a decision.') + '<p class="source-caption">The BRD supplies context. The Market Validation Approach and Request help identify material gaps; they do not add a market-validation programme to AIAE scope.</p>', 'regional-business-process')
add_page('regional-worked-example', '01 / Worked example · build', '<p class="story-kicker">Illustrative case · only if included in the approved reference</p><h1>1.2c From a nurture rule to tested code</h1><p>A non-converted prospect becomes eligible for re-engagement. This walkthrough applies only when that behavior belongs to the approved Japan baseline; otherwise it remains an example.</p><ol class="business-steps"><li><i>01</i><div><b>Read the source</b><p>The permitted source describes when a prospect may return to nurturing and the exceptions that prevent contact.</p></div></li><li><i>02</i><div><b>Identify the decision</b><p>AIAE extracts the trigger, lead state, required fields, permission rule, relationship owner and expected outcome. It records their source versions.</p></div></li><li><i>03</i><div><b>Clarify and approve</b><p>Resolve missing eligibility, timing, ownership and permission rules. Business and Technical owners approve the requirement; QA approves coverage and Business confirms expected results.</p></div></li><li><i>04</i><div><b>Design the behavior</b><p>Specify permitted state transitions, holds, stops, mock interfaces and duplicate/retry handling. Keep the application and platform stores separate.</p></div></li><li><i>05</i><div><b>Generate the implementation</b><p>Build the approved change on a controlled branch, with synthetic or approved sample fixtures within POC limits. Run required code, security and quality checks.</p></div></li></ol><h2>Illustrative state flow</h2><div class="state-flow"><span>Dormant</span><i>→</i><span>Review eligibility</span><i>→</i><span>Eligible</span><i>→</i><span>Queued</span><i>→</i><span>Simulated contact</span></div><div class="boundary-strip"><b>Hold / stop</b><span>Uncertain identity, missing data or withdrawn permission prevents the contact step. The approved rule defines the exact outcome and who reviews it.</span></div><p>No real customer send is required to demonstrate the behavior. The next page shows the tests and evidence presented for review.</p>', 'regional-context-package')
add_page('regional-worked-proof', '01 / Worked example · evidence', '<p class="story-kicker">Test → preserve evidence → human review</p><h1>1.2d Prove the behavior and its limits</h1><p>Continue the same re-engagement example with approved fixtures, independent expected results and mock interfaces.</p><h2>6 · Run the protected cases</h2>' + table(['Case', 'Expected behavior'], [
    ('Permitted re-engagement', 'The approved trigger, identity, owner, content and permission permit one simulated contact.'),
    ('Withdrawn permission', 'A withdrawal, including after queueing, blocks the contact.'),
    ('Missing information', 'Missing required data or unresolved identity produces the approved hold or review outcome.'),
    ('Duplicate event', 'The same event does not create a second state transition, contact or handoff.'),
    ('Retry after uncertainty', 'Reconcile the previous result before retrying; preserve at most one simulated action.'),
    ('Existing ownership', 'Preserve the relationship owner and prevent a duplicate advisor assignment.'),
    ('Purpose and content', 'Reject unapproved field use or unapproved wording. Advice and regulated decisions remain with the designated authority.')]) + '<h2>7 · Present the exact result for review</h2><div class="cards"><article class="card"><h3>AIAE evidence package</h3><p>Source and requirement IDs; approved design and rules; fixture version; candidate commit/image; expected and actual results; failures, fixes and regression; unresolved limits.</p></article><article class="card metlife-card"><h3>MetLife decision</h3><p>Review the evidence, return a correction or accept handoff readiness. MetLife leads formal testing and final POC acceptance. A failed mandatory case blocks acceptance.</p></article></div>' + note('What the POC proves', 'Correct interpretation and selected working behavior, control enforcement, recovery and traceability. Record human effort, elapsed time and cost separately. Synthetic results do not prove higher lead conversion or cross-sell.') + '<p>Suggested improvements follow the same approved requirements, design, build and review process. AIAE cannot change its own scope or release a live improvement.</p>', 'regional-worked-example')

content('platform-success-detail', '<h1 id="success-nfr">4.9 What successful AIAE delivery proves</h1><p>Review the exact candidate against the approved scope and Japan reference. A design, planned test or missing result cannot be counted as a pass.</p>' + table(['Acceptance question', 'Evidence required'], [
    ('Was the context understood correctly?', 'Source-linked facts, actors, states, exceptions and open items in the accepted Context Package.'),
    ('Were rules and scope preserved?', 'Requirements and acceptance criteria linked to approved rules, exclusions and formal answers.'),
    ('Does the POC work as designed?', 'Approved artifacts, working behavior and required functional cases with expected and actual results.'),
    ('Does it match the Japan reference?', 'Case-level comparison with the agreed baseline; explicit differences and the named reviewer’s decision.'),
    ('Did controls and recovery work?', 'Applicable G01–G19 and R01–R08 denial, failure, retry, restart and isolation cases; no bypass or duplicate action.'),
    ('Is each result traceable?', 'Requirement, design, code, fixture, candidate version, test result, defect and approver linked together.'),
    ('What effort, time and cost were needed?', 'Comparable tasks; active engineering, human effort, waiting, rework and model/tool/infrastructure usage reported separately.')]) + '<h2>Agree the operating limits before testing</h2><p>Owners approve capacity, response, recovery, access, usability, data freshness and budget targets where applicable. Missing targets or environments block the affected test. Required security and safety failures must be resolved.</p>' + note('Business purpose and POC evidence', 'Conversion, cross-sell and customer outcomes explain why the business matters. The POC demonstrates engineering performance and the correctness of the selected behavior. Live improvement requires an approved source, baseline, population, observation window and attribution method.') + '<p>Chapter 4.9.1 defines the measure record. Appendix E.16 identifies the evidence and owner for each acceptance decision.</p>')

controls = tree.get_element_by_id('runtime-controls').xpath('./div[contains(@class,"content")]')[0]
controls.append(html.fromstring(note('Business applicability', 'An unresolved identity match holds the action; missing or withdrawn permission blocks simulated contact. Use existing-customer records only for their permitted purpose, preserve the relationship owner and avoid duplicate handoff. Content requires the applicable approval; advice and regulated decisions remain with their designated authority.')))
controls.append(html.fromstring('<p class="source-caption">No bank-partner purpose or proposed contact-hour value is a universal MetLife rule. The draft Digital Hybrid BRD excludes partner/bancassurance sources; any reference exception must be explicitly approved. The selected baseline supplies contact limits and times.</p>'))

# Replace the missing timeline with one dated, regional-only planning view.
from datetime import date
gantt_start, gantt_end = date(2026, 9, 21), date(2027, 1, 4)
gantt_rows = [
    ('Scope and blueprint', '2026-09-22', '2026-10-06', 'aiae'),
    ('Japan inputs + prototype', '2026-09-28', '2026-10-09', 'aiae'),
    ('Design + protected cases', '2026-10-12', '2026-10-23', 'gate'),
    ('Workspace + saved progress', '2026-10-26', '2026-11-06', 'aiae'),
    ('Requirements → code', '2026-11-09', '2026-11-20', 'aiae'),
    ('Checks + development proof', '2026-11-23', '2026-12-04', 'aiae'),
    ('Japan POC build + tests', '2026-12-07', '2026-12-11', 'aiae'),
    ('Collect platform results', '2026-12-07', '2026-12-14', 'aiae'),
    ('Change demonstration + fixes', '2026-12-14', '2026-12-18', 'aiae'),
    ('Platform validation decision', '2026-12-21', '2026-12-21', 'gate'),
    ('Japan acceptance window', '2026-12-21', '2027-01-01', 'gate'),
]
chart = '<svg class="regional-gantt" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 560" role="img" aria-label="Regional planning Gantt from September 2026 to January 2027; dates are the inherited planning baseline and require confirmation"><title>Regional milestones · planning baseline</title>'
left, plot, top, row_height = 226, 456, 85, 35
def gx(day):
    return left + (day - gantt_start).days / (gantt_end - gantt_start).days * plot
for day, label in [(date(2026, 9, 21), 'Sep'), (date(2026, 10, 1), 'Oct 2026'), (date(2026, 11, 1), 'Nov'), (date(2026, 12, 1), 'Dec'), (date(2027, 1, 1), 'Jan')]:
    x = gx(day)
    chart += f'<text x="{x+3}" y="24" class="gantt-month">{label}</text><path d="M{x} 34V{top+len(gantt_rows)*row_height}" stroke="#cbdde7"/>'
for offset in range(0, 106, 7):
    from datetime import timedelta
    day = gantt_start + timedelta(days=offset)
    x = gx(day)
    chart += f'<text x="{x+2}" y="54" class="gantt-week">{day.day}</text>'
    if offset:
        chart += f'<path d="M{x} 64V{top+len(gantt_rows)*row_height}" stroke="#edf4f8"/>'
shade_x, shade_end = gx(date(2026, 12, 15)), gx(date(2027, 1, 1))
chart += f'<rect x="{shade_x}" y="65" width="{shade_end-shade_x}" height="{len(gantt_rows)*row_height+18}" fill="#fff0cf" opacity=".7"/>'
for index, (label, start, end, kind) in enumerate(gantt_rows):
    y = top + index * row_height
    x, end_x = gx(date.fromisoformat(start)), gx(date.fromisoformat(end))
    color = '#b77913' if kind == 'gate' else '#087abd'
    chart += f'<text x="0" y="{y+8}" class="gantt-label">{escape(label)}</text><path d="M0 {y+23}H685" stroke="#e1ebf0"/>'
    if start == end:
        chart += f'<path d="M{x} {y-6}l8 8-8 8-8-8Z" fill="{color}"/>'
    else:
        chart += f'<rect x="{x}" y="{y-5}" width="{max(6,end_x-x)}" height="15" rx="3" fill="{color}"/>'
    if index == 0:
        chart += f'<text x="{end_x+5}" y="{y+8}" class="gantt-week">6 Oct</text>'
today_x = gx(date(2026, 11, 6))
chart += f'<path d="M{today_x} 63V{top+len(gantt_rows)*row_height}" stroke="#103f59" stroke-dasharray="4 4"/><text x="{today_x-35}" y="505" class="gantt-week">Edition: 6 Nov</text>'
chart += '<rect x="0" y="530" width="13" height="10" rx="2" fill="#087abd"/><text x="20" y="540" class="gantt-week">Engineering work</text><rect x="185" y="530" width="13" height="10" rx="2" fill="#b77913"/><text x="205" y="540" class="gantt-week">Owner decision / approval</text><rect x="440" y="530" width="13" height="10" fill="#fff0cf"/><text x="460" y="540" class="gantt-week">Coverage must be confirmed</text></svg>'
content('baseline-25', '<p class="story-kicker">Regional delivery · dated planning view</p><h1>10 Milestones</h1><h2>10.1 Updated regional Gantt chart</h2><p>The chart retains the regional dates from v2.4 and removes the separate market-system delivery. It is a planning baseline, not a report of completed work.</p><figure class="gantt-publication">' + chart + '<figcaption>Blue: AIAE engineering. Amber: owner decisions. Shading: 15–31 December requires confirmed primary/deputy coverage. Bars show planned windows and overlap.</figcaption></figure><div class="ownership-rules"><article><b>Build readiness</b><span>Approved inputs, model/tool access, named owners, budget and working environments precede dependent tasks.</span></article><article><b>Validation decision</b><span>Required cases and defects determine the decision. A planned date cannot substitute for passing evidence.</span></article><article><b>Handoff + formal tests</b><span>MetLife confirms candidate handoff, SIT/QA/UAT dates and reviewer availability. Those dates remain uncommitted.</span></article></div>' + note('Rebaseline before commitment', 'Confirm actual completion or delay for elapsed tasks. Resolve the December coverage constraint and update affected dates. Sections 10.2–10.5 retain milestone IDs, owner decisions and readiness conditions.'))


number_map = {'2.7': '2.4', '2.8': '2.5', '2.9': '2.6', '2.10': '2.7', '2.11': '2.8',
              '3.3': '3.2', '3.4': '3.3', '3.5': '3.4'}
number_pattern = re.compile(r'(?<![\w.])(?:' + '|'.join(re.escape(x) for x in sorted(number_map, key=len, reverse=True)) + r')(?=\.|\b)')
for node in tree.iter():
    if node.tag in ('style', 'script'):
        continue
    if node.text:
        node.text = number_pattern.sub(lambda m: number_map[m[0]], node.text)
    if node.tail:
        node.tail = number_pattern.sub(lambda m: number_map[m[0]], node.tail)

sources = [
    (SOURCE, 'Primary architecture and delivery baseline; regional content retained.'),
    (ROOT / 'AIAE_Agent_Guardrails_and_Evaluation_Guide.html', 'Proposed verification specification, dated 4 November 2026. Not implementation evidence.'),
    (ROOT / 'docs/aiae/AIAE_OpenHands_Aider_REA_Engineering_Approach.md', 'Research and proposed AIAE-owned coding approach, including a development-only implementation update.'),
    (ROOT / 'docs/aiae/AIAE_OpenHands_REA_Reverse_Engineering.md', 'Supporting pattern-extraction notes. Design reference only.'),
    (ROOT / 'docs/aiae/D1_Clarification_Evaluators.html', 'Focused clarification-check reference; the complete guide supplies the integrated evaluator model.'),
]
add_page('regional-source-register', 'G / Supporting references', '<h1>G Sources and review status</h1><p>Use these sources for their stated purpose. The blueprint defines the proposed regional operating model; execution and acceptance require separate evidence.</p>' + table(['Source', 'Use and limitation'], [
    ('Blueprint v2.4', 'Baseline for regional architecture, 28 engineering roles, workflow, control IDs and enterprise responsibilities. Source publication is retained unchanged.'),
    ('<a href="AIAE_Agent_Guardrails_and_Evaluation_Guide.html">Agent Guardrails and Evaluation Guide</a>', 'Proposed rule, execution and judge checks. The complete companion retains all 317 unique evaluator IDs.'),
    ('<a href="../../AIAE_OpenHands_Aider_REA_Engineering_Approach.md">OpenHands / Aider engineering approach</a>', 'Design patterns for AIAE-owned coding, tools, review, recovery and evidence. Its implementation update describes a local pilot, not the full delivery lifecycle.'),
    ('<a href="../../AIAE_OpenHands_REA_Reverse_Engineering.md">Pattern-extraction notes</a>', 'Supporting runtime and tool concepts. No external runtime adoption is implied.'),
    ('<a href="../../D1_Clarification_Evaluators.html">Clarification evaluators</a>', 'Focused reference for meaningful, source-grounded questions; read alongside the complete evaluation guide.')]) + note('Stakeholder decisions still required', 'Confirm the Gate Roster, Japan reference and protected cases, enabled model/tool routes, environment/access evidence, budgets, service targets and revised delivery dates. None is treated as approved merely because it appears in this document.') + '<p>Sections 4.18–4.19 explain evaluation; Section 4.4.3 explains coding execution. These additions refine the retained platform workflow without changing MetLife approval authority.</p>', 'baseline-71')

# Keep source authority visible without importing a market-validation programme.
sources.extend([
    (ROOT / 'Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx', 'Draft regional business context: eleven stages, variants and outcomes; not AIAE delivery scope.'),
    (ROOT / 'Market_Validation_Approach_v0.6_5th Nov_AG.docx', 'Internal validation guidance; body version Draft v0.3. Relevant gap identification only.'),
    (ROOT / 'Market_Validation_Request_v0.6_5th Nov_AG.docx', 'Market questionnaire; body version Draft v0.3. Empty answer fields establish no facts.'),
])
source_body = tree.get_element_by_id('regional-source-register').xpath('./div[contains(@class,"content")]')[0]
source_body.insert(2, html.fromstring('<p><b>Business context:</b> <a href="../../../../Asia_Lead_Management_BRD_v0.6_5th%20Nov_AG.docx">Asia Lead Management BRD, Draft v0.6</a>, and its <a href="../../../../Market_Validation_Approach_v0.6_5th%20Nov_AG.docx">Validation Approach</a> and <a href="../../../../Market_Validation_Request_v0.6_5th%20Nov_AG.docx">Validation Request</a>. The latter two filenames say v0.6; their bodies say Draft v0.3. Market practice remains unconfirmed until supported by answers and evidence.</p>'))

# Headings and cross-references whose original targets were removed.
# Reflow dense legacy cards into one readable table pattern without removing
# their decisions, tests or limits.
def markup(node):
    return html.tostring(node, encoding='unicode')


def replace_node(old, new):
    old.getparent().replace(old, html.fromstring(new))


grid = tree.get_element_by_id('target-app-capabilities').xpath('.//div[@class="target-cap-grid"]')[0]
rows = []
for card in grid:
    paragraphs = card.xpath('./p')
    values = [plain(p).split(' · ', 1)[-1] for p in paragraphs]
    rows.append((plain(card.xpath('./h2')[0]), values[0], '<b>Decide:</b> ' + values[1] + '<br><b>Test:</b> ' + values[2]))
replace_node(grid, table(['Capability', 'Reusable behavior', 'Decision and evidence'], rows))

grid = tree.get_element_by_id('solution-extension').xpath('.//div[@class="ext-grid"]')[0]
replace_node(grid, table(['Extension family', 'Versioned contracts'], [(plain(c.xpath('./h3')[0]), ''.join(markup(p) for p in c.xpath('./p'))) for c in grid]))
for cls in ['scope-lanes', 'change-steps']:
    grid = tree.get_element_by_id('ownership-policy').xpath(f'.//div[@class="{cls}"]')[0]
    rows = []
    for card in grid:
        heading = card[0]
        rows.append((plain(heading), ''.join(markup(p) for p in list(card)[1:])))
    replace_node(grid, table(['Responsibility', 'Allowed action and evidence'], rows))

for sid, first_label, second_label in [
    ('baseline-24', 'Decision to close', 'Required evidence and accountable owner'),
    ('reference-toolchain-detail', 'Capability and proposed route', 'Activation evidence and restricted-mode rule'),
]:
    old = tree.get_element_by_id(sid).xpath('.//table')[0]
    rows = []
    for row in old.xpath('./tbody/tr'):
        a, b, c = row.xpath('./td')
        if sid == 'baseline-24':
            rows.append((plain(a), plain(b) + '<br><small><b>Owner / gate:</b> ' + plain(c) + '</small>'))
        else:
            rows.append((plain(a) + '<br><small>' + plain(b) + '</small>', plain(c)))
    replace_node(old, table([first_label, second_label], rows))

budget = tree.get_element_by_id('agent-task-budgets').xpath('.//div[@class="budget-columns"]')[0]
rows = []
for row in budget.xpath('.//tbody/tr'):
    cells = row.xpath('./td')
    rows.append((plain(cells[0].xpath('./b')[0]), plain(cells[0].xpath('./small')[0]), *(plain(c) for c in cells[1:])))
assert len(rows) == 28
replace_node(budget, table(['Agent role', 'Proposed route', 'Input / output', 'Latency', 'Spend cap'], rows))

# Place detailed follow-on material beside its related topic, filling sparse
# source pages and keeping each explanation in one place.
extension = tree.get_element_by_id('solution-extension').xpath('./div[@class="content"]')[0]
voice = tree.get_element_by_id('v22-voice').xpath('./div[contains(@class,"content")]')[0]
for node in list(extension)[-3:]:
    voice.append(node)
runtime = tree.get_element_by_id('baseline-11').xpath('.//div[@class="regional-runtime-flow"]')[0]
tree.get_element_by_id('regional-rollout-page').xpath('./div[contains(@class,"content")]')[0].append(runtime)
reference = tree.get_element_by_id('reference-toolchain-detail').xpath('./div[@class="content"]')[0]
handoff_heading = tree.get_element_by_id('readiness-release')
handoff_text = handoff_heading.getnext()
evidence = tree.get_element_by_id('readiness-evidence').xpath('./div[@class="content"]')[0]
evidence.insert(0, handoff_heading)
evidence.insert(1, handoff_text)
for sid in ['ownership-policy', 'operational-activation']:
    for node in tree.get_element_by_id(sid).xpath('.//div[@class="v23-scope-note"]'):
        node.getparent().remove(node)
for node in tree.get_element_by_id('ownership-policy').xpath('.//div[@class="change-example"]'):
    node.getparent().remove(node)
ownership_lead = tree.get_element_by_id('ownership-policy').xpath('.//p[@class="change-lead"]')[0]
ownership_lead.text = 'AIAE maintains only registered components in systems it built. Human-owned modules and external systems stay with their owners. AIAE may assess a visible external change through an approved interface.'
ownership_notes = tree.get_element_by_id('ownership-policy').xpath('.//div[@class="change-bottom"]//p')
ownership_notes[0].text = 'Record component owner, permitted changes, interface and approved commit; source, model, agent, tool, policy and package versions; and test results. Compare behavior and tests, not byte-for-byte AI output.'
ownership_notes[1].text = 'Model, prompt, agent or control changes need tests and approval. Critical controls may require app revalidation or a pause. Reuse only reviewed, data-free patterns with receiving-market approval. Customer data, memory and logs stay in-region.'
for node in tree.get_element_by_id('copilot-comparison-controls').xpath('.//p[@class="diff-lead"]'):
    node.getparent().remove(node)

# Keep the related monitoring guidance together without an almost empty page.
detection_page = tree.get_element_by_id('detection-signals-page')
detection_panel = tree.get_element_by_id('detection-signals')
detection_rows = [(p.xpath('./b')[0].text_content(), p.xpath('./b')[0].tail.strip())
                  for p in detection_panel.xpath('./div[@class="compact-pair"]/p')]
detection_rows.append(('Set the operating limits', detection_panel.xpath('./p[@class="compact-foot"]')[0].text_content()))
detection_section = html.fromstring('<section id="detection-signals-page" class="merged-section"><h3 id="detection-signals">4.8.2 Detection: events and schedules</h3><p><b>Future scope:</b> this reference design needs a separately approved outcome study. It does not establish current live monitoring or business uplift.</p>' + table(['Review route', 'Signal, owner and proposed timing'], detection_rows) + '</section>')
tree.get_element_by_id('baseline-16').xpath('./div[contains(@class,"content")]')[0].append(detection_section)
detection_page.getparent().remove(detection_page)

# Monitoring cases and Japan checks share one validation page.
source_page = tree.get_element_by_id('baseline-66')
target_body = tree.get_element_by_id('baseline-65').xpath('./div[@class="content"]')[0]
merged = html.Element('section', id='baseline-66', attrib={'class': 'merged-section'})
for node in list(source_page.xpath('./div[@class="content"]')[0]):
    merged.append(node)
target_body.append(merged)
source_page.getparent().remove(source_page)

# A portrait overview makes the architecture readable on the same A4 sheet.
# The full vector retains the complete v2.4 architecture details for zooming.
import base64
(OUT / 'assets').mkdir(exist_ok=True)
arch_image = tree.get_element_by_id('arch-img')
(OUT / 'assets/AIAE_Regional_Architecture_Detail.svg').write_bytes(base64.b64decode(arch_image.get('src').split(',')[1]))
content('baseline-9', '''<p class="story-kicker">Regional architecture · one controlled delivery path</p><h1 id="s2">3 Regional AIAE Architecture</h1><h2>3.1 Platform, execution and ownership</h2><p>Each region has its own platform instance, identity, data, model routes and evidence. The generated POC runs separately from the engineering services that create it.</p><figure class="architecture-overview"><div class="architecture-band metlife-band"><b>Named human decisions</b><span>Context → requirements → design and plan → candidate evidence → MetLife acceptance</span></div><div class="architecture-pair"><article><small>REQUEST AND REVIEW</small><h3>Browser workspace + FastAPI</h3><p>Sources, clarification, prototypes, plans, reviews and status. Entra identity checks user, project, role and region.</p></article><article><small>COORDINATE THE WORK</small><h3>LangGraph + approved models</h3><p>Assign the required engineering roles, manage dependencies and checkpoints, and use permitted MetIQ model routes.</p></article></div><div class="architecture-band policy-band"><b>Policy check → Tool Broker → permitted action</b><span>Open Policy Agent checks scope, access, approval, destination and budget. Record the action and result; recheck before retry.</span></div><div class="architecture-pair"><article><small>ENGINEERING EXECUTION</small><h3>Protected pipeline</h3><p>Checkout, code checks, build, scans and approved Terraform work. Separate application and infrastructure repositories; federated plan, apply and test identities.</p></article><article><small>APPLICATION EXECUTION</small><h3>Separate POC runtime</h3><p>Run the exact approved candidate with synthetic data and mock interfaces. Use its own identity and application store; never inherit the Terraform identity.</p></article></div><div class="architecture-band evidence-band"><b>Regional state and evidence</b><span>PostgreSQL, object storage and queues retain versioned context, checkpoints, artifacts, test results and audit records. Data, memory, logs and backups stay in-region.</span></div><div class="architecture-band metlife-band"><b>MetLife handoff and final validation</b><span>Exact candidate + evidence + limitations + open PR. MetLife controls enterprise access, integration, formal SIT/QA/UAT and the final acceptance decision.</span></div><figcaption>Figure 3. Blue: AIAE engineering. Navy: enforced control. Amber: human authority. The two execution environments use separate identities and responsibilities.</figcaption></figure><p><a href="assets/AIAE_Regional_Architecture_Detail.svg">Open the full architecture diagram</a> for the detailed baseline lanes and labels. The following key explains those components.</p>''')

for node in tree.iter():
    if node.tag in ('style', 'script'):
        continue
    for attr in ('text', 'tail'):
        value = getattr(node, attr)
        if value:
            value = value.replace('3 Architecture: AIAE Platform and India', '3 Regional AIAE Architecture')
            value = value.replace('Appendix D.4', 'Appendix D')
            setattr(node, attr, value)

# Fix relative links as the edition is one folder beside the original.
for link in tree.xpath('//a[@href]'):
    href = link.get('href')
    if href.startswith('AIAE%20Complete%20POC%20Generation%20and%20Handoff%20Lifecycle'):
        link.set('href', '#agent-handoffs-detail')
    elif href.startswith('assets/') and not (OUT / href).exists():
        link.set('href', '../V2.4/' + href)

content('baseline-2', '<h1>Contents</h1><p>Main chapters explain the regional platform. The appendices retain detailed roles, controls, cases and evidence requirements.</p><div class="regional-toc" id="regional-main-toc"></div>')
content('appendix-navigation', '<h1>Contents · Appendices</h1><p>Use the detailed registers to review implementation responsibilities and acceptance evidence.</p><div class="regional-toc" id="regional-appendix-toc"></div>')
main_toc = [
    ('baseline-3', '1 Executive summary'),
    ('regional-business-process', '1.2a Eleven-stage business context'), ('regional-context-package', '1.2b AIAE understanding'),
    ('regional-worked-example', '1.2c–d Worked example and proof'),
    ('v22-readiness', '1.3 Responsibility and acceptance'),
    ('human-gates-early', '1.4 Human decisions and governance'), ('baseline-70', '1.5 Coding tools and platform roles'),
    ('japan-india-reuse', '1.6 Japan validation and reuse'), ('scope-catalogue', '2 Scope and system design'),
    ('target-app-capabilities', '2.4 Reusable application capabilities'), ('baseline-4', '2.5 Controlled change'),
    ('baseline-6', '2.6 Platform components'), ('baseline-8', '2.7 Japan validation sequence'),
    ('japan-acceptance-evidence', '2.8 Japan evidence and decision'), ('baseline-9', '3 Regional architecture'),
    ('baseline-11', '3.2 Independent regional deployment'), ('regional-rollout-page', '3.3 Regional activation'),
    ('solution-extension', '3.4 Future extension design'), ('baseline-12', '4 Workflow and controls'),
    ('agent-handoffs-detail', '4.3 Complete generation and handoff lifecycle'), ('code-engine', '4.4 Coding and recovery'),
    ('regional-coding-approach', '4.4.3 Controlled coding approach'), ('baseline-15', '4.5 Approval gates'),
    ('saved-progress-memory', '4.6 Context, checkpoints and recovery'), ('aiae-development-environment-lifecycle', '4.7 Development proof and handoff'),
    ('baseline-16', '4.8 Monitoring and improvement'), ('platform-success-detail', '4.9 POC success measures'),
    ('outcome-contract', '4.10 Future outcome evidence contract'), ('baseline-17', '4.11–4.12 Data and delivery'),
    ('delivery-readiness', '4.13 MetLife continuation'), ('workflow-boundaries-page', '4.14–4.16 Integration and security'),
    ('runtime-controls', '4.17 Application guardrails'), ('regional-evaluation', '4.18–4.19 Evaluation model'),
    ('generated-stack', '5 Technology stack'), ('metlife-uat-kt-page', '6 Deliverables and knowledge transfer'),
    ('baseline-22', '7 Roles and responsibilities'), ('baseline-23', '8 MetLife UAT and support'),
    ('baseline-24', '9 Decision and evidence register'), ('baseline-25', '10 Milestones and planning status'),
]
appendix_toc = [('baseline-29', 'A Agent specifications · 28 engineering roles'), ('baseline-58', 'B Guardrails G01–G19'),
                ('baseline-60', 'C Change, negative and recovery scenarios'), ('baseline-63', 'D POC and Japan validation cases'),
                ('baseline-67', 'E Evidence and sign-off'), ('readiness-validation', 'E.7 Japan validation and benchmark'),
                ('readiness-outcomes', 'E.8 Future outcome-study method'), ('reference-toolchain-detail', 'E.9.1 Proposed toolchain register'),
                ('gap-language', 'E.13 Approved language and synthetic packs'), ('gap-data', 'E.14 Privacy and retention'),
                ('gap-success', 'E.16 Acceptance evidence index'), ('gap-agent-register1', 'E.19 Agent approval register'),
                ('agent-task-budgets', 'E.19.1 Per-role limits'), ('v23-checklist1', 'E.21 Enterprise readiness applicability'),
                ('v22-terms', 'E.22 Terms and abbreviations'), ('baseline-71', 'F Glossary'),
                ('regional-source-register', 'G Supporting sources and decisions')]
for container, entries in [('regional-main-toc', main_toc), ('regional-appendix-toc', appendix_toc)]:
    target = tree.get_element_by_id(container)
    for sid, label in entries:
        target.append(html.fromstring(f'<a class="toc-entry" href="#{sid}"><span>{label}</span><span class="toc-num"></span></a>'))

# No source-specific fact may survive in visible prose before identifiers/CSS
# are normalised. This catches accidental relabelling of a removed delivery.
visible = ' '.join(tree.xpath('//body//text()[not(ancestor::style) and not(ancestor::script)]'))
residual = re.findall(r'.{0,90}\b(?:India|PMLI|PSF|BRV|Hindi|Aadhaar|IFSC)\b.{0,100}', visible, re.I)
assert not residual, '\n'.join(residual)

tree.xpath('//title')[0].text = 'AIAE Regional Platform Blueprint V0.0'
tree.xpath('//meta[@name="description"]')[0].set('content', 'Regional AIAE platform blueprint: scope, Japan POC validation, architecture, delivery controls, evaluation and MetLife handoff.')

css = html.Element('style')
css.text = '''
/* Regional edition: retain baseline branding and readable source layouts. */
.regional-edition .content.regional-copy{font:10pt/1.48 "Segoe UI",Arial,sans-serif!important;overflow:visible!important;transform:none!important}
.regional-edition .regional-copy h1{font-size:23pt!important;line-height:1.17!important;margin:0 0 5mm!important;color:#103f59!important}
.regional-edition .regional-copy h2{font-size:13pt!important;margin:5mm 0 3mm!important}
.regional-edition .regional-copy h3{font-size:11pt!important}
.regional-edition .regional-copy p{font-size:10pt!important;line-height:1.48!important;margin:0 0 3.5mm!important}
.regional-edition .regional-copy table{table-layout:fixed!important;margin:4mm 0!important;font-size:9.3pt!important}
.regional-edition .regional-copy td,.regional-edition .regional-copy th{font-size:9.3pt!important;line-height:1.4!important;padding:2.4mm 2.8mm!important;overflow-wrap:break-word}
.regional-edition .regional-copy th:first-child,.regional-edition .regional-copy td:first-child{width:28%}
.regional-edition .note{margin:4mm 0!important;padding:3.5mm 4mm!important}
.regional-edition .note p{font-size:9.4pt!important;margin:0!important}
.regional-toc{display:grid;grid-template-columns:1fr 1fr;gap:0 6mm}
.regional-toc a{display:flex;justify-content:space-between;gap:2mm;padding:2.3mm 0;border-bottom:1px solid #cfdee7;font-size:8.5pt;line-height:1.35;text-decoration:none}
.regional-toc .toc-num{color:#087abd;font-weight:700;flex:none}
.regional-cover{padding-top:13mm}
.regional-cover .edition-label{color:#087abd;font-weight:700;text-transform:uppercase;letter-spacing:.08em}
.regional-cover h1{font-size:52pt!important;margin:6mm 0 1mm!important}
.regional-cover h2{font-size:20pt!important;margin:0 0 6mm!important}
.regional-cover .cover-explain{font-size:15pt!important;line-height:1.4!important;margin-bottom:8mm!important}
.regional-cover .cards{margin:6mm 0!important}.regional-cover .card{padding:4mm!important}
.readiness-card-page .summary-table tr{grid-template-columns:39mm 1fr 1.3fr!important}
.readiness-card-page .summary-table td:nth-child(3)::before{content:'Evidence gate'!important}
.reader-tools .reader-label{font-size:10pt}
/* Leave clear space above footers on three dense retained source pages. */
#code-engine .fr-note{margin-top:1mm!important;margin-bottom:1mm!important;padding-top:2mm!important;padding-bottom:2mm!important}
#baseline-59 .content>h2:not(:first-child){margin-top:3mm!important;padding-top:1.5mm!important}
#baseline-62 .content>.note{margin-top:2mm!important;margin-bottom:2mm!important;padding-top:2mm!important;padding-bottom:2mm!important}
'''
tree.xpath('//head')[0].append(css)
ready = html.Element('script')
ready.text = 'addEventListener("load", async()=>{await document.fonts.ready;window.blueprintReady=true;});'
tree.xpath('//body')[0].append(ready)
design = html.Element('style', id='regional-publication-design')
design.text = (ROOT / 'scripts/blueprint_regional_design.css').read_text()
tree.xpath('//body')[0].append(design)

# Remove stale links to deleted sections; retain their readable reference text.
ids = {node.get('id') for node in tree.xpath('//*[@id]')}
for link in tree.xpath('//a[starts-with(@href,"#")]'):
    if link.get('href')[1:] not in ids:
        link.drop_tag()

# Raw identifiers and inactive style selectors are not publication content.
# Reuse the same semantic palette in legacy CSS and every vector diagram.
palette = ['#ffffff', '#103f59', '#087abd', '#248567', '#b77913', '#254b60', '#486779', '#cbdde7', '#edf6fa', '#e5f1f7', '#f1f8f5', '#fffaf0', '#fff0cf', '#b54738']
def palette_color(match):
    value = match.group(0).lower().lstrip('#')
    if len(value) in (3, 4):
        value = ''.join(c * 2 for c in value)
    alpha = value[6:]
    rgb = tuple(int(value[n:n+2], 16) for n in (0, 2, 4))
    closest = min(palette, key=lambda col: sum((int(col[n+1:n+3], 16) - rgb[n//2]) ** 2 for n in (0, 2, 4)))
    return closest + alpha


color_pattern = re.compile(r'#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{4}\b|#[0-9a-fA-F]{3}\b')
for style in tree.xpath('//style'):
    if style.text:
        style.text = color_pattern.sub(palette_color, style.text)
for node in tree.xpath('//svg//*'):
    for attribute in ['fill', 'stroke', 'stop-color', 'style']:
        if node.get(attribute):
            node.set(attribute, color_pattern.sub(palette_color, node.get(attribute)))
    if node.get('font-family'):
        node.set('font-family', 'Inter, Segoe UI, Arial, sans-serif')
detail = OUT / 'assets/AIAE_Regional_Architecture_Detail.svg'
detail.write_text(color_pattern.sub(palette_color, detail.read_text()).replace('Segoe UI,Arial,sans-serif', 'Inter,Segoe UI,Arial,sans-serif'))

pages = tree.xpath('//main[@id="document"]/section[contains(concat(" ",@class," ")," page ")]')
page_numbers = {page: n for n, page in enumerate(pages, 1)}
for page, number in page_numbers.items():
    footer = page.xpath('./footer/span[last()]')
    if footer:
        footer[0].text = f'Page {number} of {len(pages)}'
for link in tree.xpath('//a[contains(concat(" ",@class," ")," toc-entry ")]'):
    target = tree.get_element_by_id(link.get('href')[1:])
    section = target if target in page_numbers else target.xpath('ancestor::section[contains(concat(" ",@class," ")," page ")]')[0]
    link.xpath('.//span[@class="toc-num"]')[0].text = str(page_numbers[section])
for node in tree.iter():
    if node.tag in ('style', 'script'):
        continue
    for attr in ('text', 'tail'):
        value = getattr(node, attr)
        if value:
            setattr(node, attr, value.replace('AIAE Lead Nurturing Pilot – POC Generation Blueprint v2.4', 'AIAE Regional Platform Blueprint V0.0'))
output = html.tostring(tree, encoding='unicode', doctype='<!doctype html>')
output = re.sub('india', 'regional', output, flags=re.I)
output = output.replace('v2.4 / Delivery and operating boundaries', 'V0.0 / Delivery and operating boundaries')
# The edition label changes; baseline product/version records remain explicit.
(OUT / (NAME + '.html')).write_text(output)
guide = ROOT / 'AIAE_Agent_Guardrails_and_Evaluation_Guide.html'
(OUT / guide.name).write_bytes(guide.read_bytes())

# A concise standalone entry point uses the same brand assets and style system.
summary = html.fromstring(output)
main = summary.get_element_by_id('document')
for child in list(main):
    main.remove(child)
summary_ids = ['baseline-3', 'regional-business-process', 'regional-context-package', 'regional-worked-example', 'regional-worked-proof', 'v22-readiness']
for sid in summary_ids:
    section = copy.deepcopy(tree.get_element_by_id(sid))
    for link in section.xpath('.//a[starts-with(@href,"#")]'):
        link.set('href', NAME + '.html' + link.get('href'))
    main.append(section)
main[0].xpath('.//p[@class="story-kicker"]')[0].text = 'Executive summary · Version 0.0 · 6 November 2026'
for e in summary.xpath('//nav[contains(@class,"reader-tools")]|//script'):
    e.getparent().remove(e)
for number, section in enumerate(main, 1):
    cells = section.xpath('.//footer/span[last()]')
    if cells:
        cells[0].text = f'Page {number} of {len(summary_ids)}'
summary.xpath('//title')[0].text = 'AIAE Blueprint V0.0 · Executive Summary'
(OUT / 'AIAE_Blueprint_V0.0_Executive_Summary.html').write_text(html.tostring(summary, encoding='unicode', doctype='<!doctype html>'))

source_records = [{'file': str(f.relative_to(ROOT)), 'sha256': hashlib.sha256(f.read_bytes()).hexdigest(), 'purpose': purpose} for f, purpose in sources]
(OUT / 'source_manifest.json').write_text(json.dumps({'edition': '0.0', 'baseline': '2.4', 'sources': source_records, 'removed_sections': removed}, indent=2))
print(json.dumps({'html': str(OUT / (NAME + '.html')), 'pages': len(tree.xpath('//section[contains(concat(" ",@class," ")," page ")]')), 'removed_sections': len(removed)}))
