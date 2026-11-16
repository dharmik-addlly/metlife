"""Publication-wide editorial and visual finish, using the executive-page palette."""
from lxml import html
from html import escape
from blueprint_flows_v01 import refine_flows, diagram, swap, set_text, CSS as FLOW_CSS


TITLES = {
    'Document Version Record': 'Document version record',
    'Lead-Nurturing System Capability Model': 'Generated POC capabilities',
    'How AIAE Handles Change': 'How AIAE handles change',
    'Platform Components': 'Platform components',
    'Regional AIAE Architecture': 'Regional AIAE architecture',
    'AIAE Regional Deployment': 'Regional AIAE deployment',
    'Deploying AIAE in a New Region': 'Deploying AIAE in a new region',
    'Regional Isolation and Activation Evidence': 'Regional isolation and activation evidence',
    'Platform Workflow and Controls': 'Platform workflow and controls',
    'Platform Workspace': 'Platform workspace',
    'Regional Runtime': 'Regional runtime',
    'How Tasks Form the Delivery Flow': 'How tasks form the delivery flow',
    'Monitoring and Improvement': 'Monitoring and improvement',
    'Promote or Roll Back': 'Approve a release or restore the baseline',
    'Platform Data': 'Platform data',
    'Data Rules': 'Data rules',
    'Code and Delivery': 'Code and delivery',
    'System Guardrail Baseline': 'Guardrails for the generated POC',
    'Approval Targets, Delegation and Change Classes': 'Approval timing, deputies and change types',
    'External MetLife Operational Activation Reference': 'Future production activation · MetLife evidence',
    'Change Ownership and AIAE Limits': 'Code ownership and AIAE boundaries',
    'Limited Adaptation Around Human Code': 'Adapting AIAE code around human-owned components',
    'Resuming After Human Development': 'Resuming after people change the code',
    'Agent Specifications': 'Agent specifications',
    'Guardrail List': 'Guardrail list',
    'Policy Decisions and Rule Changes': 'Policy decisions and rule changes',
    'Change Scenarios': 'Change scenarios',
    'Scenario List': 'Scenario list',
    'Failure Handling': 'Failure handling',
    'Scenario Diagrams': 'Scenario diagrams',
    'Extended Platform Scenarios — F8 to F12': 'Additional platform scenarios · F8–F12',
    'Negative and Edge-Case Scenarios': 'Negative and boundary cases',
    'Resilience and Recovery Scenarios': 'Failure and recovery cases',
    'Change Cases': 'Change cases',
    'Evidence and Sign-off': 'Evidence and sign-off',
    'Evidence Traceability Index': 'Evidence traceability index',
    'Agent Governance': 'Agent governance',
    'Responsible AI': 'Responsible AI',
    'Explainable AI': 'Explainable AI',
    'Technical Readiness': 'Technical readiness',
    'Business Acceptance': 'Business acceptance',
    'How a Future Outcome Study Would Be Measured': 'Measuring a future business-outcome study',
    'Operating Controls for Agents and Tools': 'Operating controls for agents and tools',
    'Market Data, Privacy and Retention': 'Market data, privacy and retention',
    'Audit Log and Approval Records': 'Audit logs and approval records',
    'Audit Storage, Retention and Evidence': 'Audit storage, retention and evidence',
    'Artifact Retention and Purge Authority': 'Artifact retention and deletion authority',
    'Dev Resource and Budget Approval Evidence': 'Development resources and budget evidence',
    'Agent Approval Register · Design and Build': 'Agent approval register · design and build',
    'Agent Approval Register · Review and Operations': 'Agent approval register · review and operations',
    'From source intake to approved POC test definition': 'Define the POC',
}


def refine_sections(document):
    if not document.xpath('//*[@id="lifecycle-define-design"]'):
        return

    def body(sid):
        return document.get_element_by_id(sid).xpath('./div[contains(@class,"content")]')[0]

    # Keep the lifecycle IDs and gates, but give work and the human decision their
    # own reading columns. These are gate records, not a false serial timeline.
    stages = {
        'lifecycle-define-design': [
            ('00', 'Record the source', 'Capture permitted documents, notes, transcripts and links. Run document checks; record owner, region, version, provenance and permission. Return rejected or unreadable material with its reason.', 'Record only · no business approval', 'Intake Record + Source Register + processing status → 01'),
            ('00a', 'Verify access in parallel', 'Start registration actions 01–05 and access requests. Verify existing model access before AI work. Resolve applicable IAM-01/02, API-01 and AUD-01 decisions; test permitted and denied routes with audit.', 'MetLife platform, repository, data and tool owners', 'Enabler Readiness Record: owner, scope, ticket, date, expiry, proof and architecture needs. Release only the verified activity.'),
            ('01', 'Confirm business context', 'Extract cited facts; resolve gaps and record skipped questions. Define objective, proposed scope, exclusions, assumptions and success measures.', 'Data/source owner + Business/Product Owner accept', 'Accepted Context Package + clarification register → 01c'),
            ('01c', 'Confirm the code baseline', 'Record repository, branch, commit, ownership, protected branches and read-only inspection scope. For new code, record an approved not-applicable reason.', 'Technical Lead + Repository Owner confirm', 'Verified Repository Baseline or approved N/A → 02'),
            ('02', 'Approve the POC BRD', 'Finalize objective, scope and success criteria. Record stable functional/non-functional IDs, citations, priorities, acceptance criteria and revision history.', 'Business Owner + Technical Lead approve formal scope', 'Approved POC BRD + requirement traceability → 02a'),
            ('02a', 'Lock expected test results', 'Checklist action 34: draft unit, SIT and UAT cases covering positive, negative, boundary, failure, consent, permission and recovery behavior. Link each case to its requirement and evidence.', 'MetLife QA Lead + Business Owner accept', 'Locked Test Specification; SIT/QA/UAT cases are draft and unexecuted → 03'),
        ],
        'lifecycle-build-handoff': [
            ('03', 'Prepare the Data Package', 'Define fields and valid values; create normal, missing, invalid and boundary synthetic samples. Include mock requests/responses, mappings, relationships, data flow, load/reset instructions, version, assumptions and limits.', 'Data + Business accept samples/rules; Solution Architect approves mapping, ER and data-flow diagrams', 'Versioned fields, samples, interface examples, diagrams and usage notes → 04'),
            ('04', 'Approve the design', 'Define components, APIs, agents, prompts, guardrails, evaluation and recovery. Specify library/tool versions, compute, storage, models, identities, both repositories and costs.', 'Technical + architecture reviewers accept; MetLife Solution Architect owns enterprise architecture', 'Design + dependencies, each linked to its first task. M1/M2 and 05 proceed when eligible.'),
            ('M1', 'Record MetLife approvals', 'Use early registration evidence. MetLife owns SAD/ARB documents, walkthroughs and approvals. AI ARB + DPC gate CAF intake; PEGA + AI ARB + synced groups gate MetIQ.', 'MetLife architect + control owners record external decisions', 'Approval evidence releases only linked activities; independent planning continues.'),
            ('M2', 'Verify working dependencies', 'Complete applicable MetIQ/CAF onboarding; verify libraries, tools, repositories and scanners. CAF maps application/Terraform repositories to workspace, state and pipelines.', 'MetLife service owners verify each grant: owner, ticket, scope, evidence and expiry', 'Verified dependencies release 06 and 06a independently.'),
            ('05', 'Approve the delivery plan', 'Map tasks to requirements, cases, agents, repositories, approvals and resources. Agree effort, cost, risks, retry limits and completion criteria.', 'Engineering Technical Lead + MetLife QA approve plan; Budget Owner approves cost; Cloud Owner confirms resources', 'Dependency-based plan. Coding 06 and environment 06a may run in parallel.'),
        ],
        'lifecycle-execution-handoff': [
            ('06', 'Code and check', 'Use approved libraries/tools. Write code and unit tests (33, 35), configure CI (40), pass checks and meet minimum 80% unit-test coverage. Missing agent/package access pauses only the affected job.', 'Technical Reviewer + branch policy', 'Passing, reviewed task PRs merge to development only. Code-ready commit → 06b'),
            ('06a', 'Prepare the environment', 'In parallel, use approved modules, write Terraform and plan/apply pipelines (28–29). Review the exact plan; apply through the authorized pipeline and verify resources (30–31).', 'MetLife CAF / Cloud Owner; workspace access (27), scoped identities and approvals required', 'Plan/apply + resource evidence. Environment-ready path → 06b'),
            ('06b', 'Join and start the candidate', 'Join passing code (06) and verified resources (06a). Containerize (39), scan/publish the exact digest and start (41) with synthetic data and approved mocks.', 'Technical Reviewer + environment owner verify health, model and runtime access', 'Commit + digest + pipeline + runtime identity → 07'),
            ('07', 'Run development validation', 'Run locked development cases. Save expected/actual results, commit, digest, coverage, Terraform plan hash, state key, identity evidence and limitations.', 'AIAE Technical Reviewer checks required results; formal QA/UAT remain MetLife-led', 'Development Test Report. Code fixes → 06; environment fixes → 06a; pass → 08'),
            ('08', 'Demonstrate the POC', 'Show scenarios, architecture, traceability, synthetic evidence and limitations. Classify feedback and affected artifacts; route corrections by impact.', 'Business/Product Owner + AIAE Technical Reviewer decide readiness', 'Feedback record + candidate ready to package → 09'),
            ('09', 'Hand over the exact version', 'Package commit, artifacts, draft cases, evidence, hashes, limits and correction history. Open or update the development-to-main PR.', 'Business/Product Owner + AIAE Technical Reviewer approve handoff', 'Handoff package + open, unmerged PR → M3. Only MetLife may merge to main.'),
        ],
    }
    for sid, rows in stages.items():
        page = body(sid)
        markup = '<div class="lifecycle-gates" aria-label="Lifecycle work, decisions and outputs">'
        for code, name, work, authority, output in rows:
            markup += (f'<article class="lifecycle-gate"><span class="lifecycle-code">{code}</span>'
                       f'<div class="lifecycle-work"><b>{name}</b><p>{work}</p></div>'
                       f'<aside><b>{authority}</b><p>{output}</p></aside></article>')
        swap(page.xpath('./table')[0], markup + '</div>')
        if sid == 'lifecycle-define-design':
            set_text(page.xpath('./p')[0], 'Source intake records material. Context acceptance establishes understanding; BRD approval fixes formal scope. Access checks (00a) run in parallel; a ticket alone never proves working access.')
        elif sid == 'lifecycle-build-handoff':
            page.remove(page.xpath('./div[@class="package-path"]')[0])
            set_text(page.xpath('./p')[0], 'AIAE prepares data, design and the delivery plan. MetLife approvals (M1) and access checks (M2) follow their own prerequisites; missing access pauses only dependent work.')

    # An evidence-led improvement enters the existing change route after approval.
    page = body('baseline-5')
    swap(page.xpath('./figure')[0], diagram('Evidence → proposal → human decision', [
        ('Check the evidence', 'Use approved regional events, outcomes, logs or KPIs for the agreed period. Compare with the baseline and record missing data and uncertainty.', 'AIAE'),
        ('Propose the change', 'Show the finding, likely cause, affected rule, expected effect and testable success measure.', 'AIAE'),
        ('Decide what happens next', 'Approve, request more evidence or reject. No live journey or code changes automatically.', 'Business Owner'),
    ], decision='Figure 2. An approved proposal enters the reviewed plan, build, test and handoff route in Section 2.5.1.'))
    page.append(html.fromstring('<p class="section-crossref"><a href="#baseline-4">Continue with Section 2.5.1</a> · Engineering Technical Lead + MetLife QA Lead approve the plan; MetLife controls main-branch review and formal QA/UAT.</p>'))

    # Three distinct chapters: dev testing, transfer of a candidate, formal validation.
    page = body('aiae-development-environment-lifecycle')
    set_text(page.xpath('./h1|./h2')[0], '4.7 Development testing and resource lifecycle')
    set_text(page.xpath('./p')[0], 'Keep the isolated development environment available through fixes and full testing. Preserve the tested version and its evidence before pausing approved resources.')
    swap(page.xpath('./figure')[0], diagram('Prepare → test → preserve → pause', [
        ('Prepare', 'Approved container limits, configuration and mocks; DB container or dedicated non-production database/schema. Synthetic data only; no customer records or live secrets.', ''),
        ('Test', 'Check each task, then the full candidate. Keep resources through all required checks and fixes.', ''),
        ('Preserve', 'Save exact-version results, artifacts and fixtures. Complete the evidence and handover capture before pausing.', ''),
        ('Pause safely', 'Pause only approved dedicated workloads. Record retained resources and evidence. Humans decide retention, resumption or deletion.', ''),
    ], decision='Failed tests → correct and retest. Unsafe, abandoned or expired work → stop, isolate and notify the owner.'))
    for note in page.xpath('./div[@class="review-note"]'):
        page.remove(note)
    for part in html.fragments_fromstring('''<div class="test-families"><div><b>Application behavior</b><p>Complete journeys, regression, API/contracts and schema changes.</p></div><div><b>Control behavior</b><p>Consent, access boundaries and security.</p></div><div><b>Operational behavior</b><p>Recovery, performance and reproducibility.</p></div></div>
<div class="review-note"><b>Hold handoff:</b> missing or failed required cases, changed candidate, unresolved blockers, incomplete knowledge transfer or an unreproducible package. Record the blocker and owner. Section 6.3 defines the full readiness decision.</div>
<p class="section-crossref">Next: <a href="#delivery-readiness">4.12 · Candidate handoff</a> → <a href="#baseline-23">8 · MetLife formal validation</a>. AIAE resumes only for a recorded, approved correction.</p>'''):
        page.append(part)
    document.get_element_by_id('aiae-development-environment-lifecycle').xpath('./footer/span[1]')[0].text = '4.7 · Development testing and resources'

    page = body('delivery-readiness')
    set_text(page.xpath('./h1|./h2')[0], '4.12 Hand over the tested candidate')
    set_text(page.xpath('./p[not(@class="story-kicker")][1]')[0], 'This is the package B transfer. Freeze what was tested, record the handoff decision and give MetLife a reproducible candidate. Package A has its own platform receipt decision.')
    swap(page.xpath('./figure')[0], diagram('AIAE evidence → MetLife receipt', [
        ('Freeze the candidate', 'Record the source commit, immutable image digest, configuration, approved baseline and test-case versions. A changed candidate needs new affected evidence.', 'Addlly engineering'),
        ('Review readiness', 'Confirm applicable governance/architecture decisions, verified service access and Section 6.3 criteria. QA independently reviews evidence; a ticket alone does not prove access.', 'Business Product Owner + Technical Reviewer decide'),
        ('Transfer the package', 'Supply the Section 6.2 manifest, code, evidence, setup/recovery guidance, draft formal cases, known limits and knowledge-transfer record. Open one unmerged development-to-main PR.', 'Addlly → named MetLife receiving team'),
        ('Record receipt', 'Link the received version, review decision, open findings, receiving owner and support arrangements. MetLife controls the PR review and merge.', 'MetLife'),
    ], decision='Missing mandatory evidence or a failed criterion → return for correction. Receipt starts formal validation; it is not final POC acceptance.'))
    swap(page.xpath('./div[@class="executive-band"]')[0], '<div class="handoff-records"><div><b>AIAE record</b><p>Candidate manifest, development evidence and approved correction tasks; permitted links to MetLife decisions.</p></div><div><b>MetLife record</b><p>Authoritative receipt, formal-test and acceptance decisions in MetLife systems.</p></div></div>')
    swap(page.xpath('./p[last()]')[0], '<p class="section-crossref"><a href="#baseline-23">Section 8 defines formal QA/UAT, correction and acceptance.</a> New CRM, channel, sales and outcome connections need separate scope, access, estimates and dates under 8.1; they do not gate the February POC handoff.</p>')
    document.get_element_by_id('delivery-readiness').xpath('./footer/span[1]')[0].text = '4.12 · Candidate handoff and receipt'
    formal = body('baseline-23').xpath('.//figure//li[2]//p')[0]
    swap(formal, '<p><strong>MetLife:</strong> run platform QA/UAT and Japan business UAT with approved mock interfaces; verify the approved platform services used by the tests.<br><strong>Addlly:</strong> explain and reproduce results on the approved development baseline.</p>')

    # Review windows belong to governance; effort estimates belong to the budget.
    page = body('approval-operations')
    effort = page.xpath('./div[@class="approval-cards"]')[0]
    effort.getparent().remove(effort)
    heading = page.xpath('./h3[last()]')[0]
    swap(heading, '<p class="section-crossref">Review windows are elapsed waiting time. <a href="#gap-engineering">E.15 lists proposed review effort in human hours</a>; confirm estimates from measured work.</p>')
    set_text(page.xpath('./h1|./h2')[0], '7.1 Approval timing and escalation')
    set_text(page.xpath('./div[@class="approval-note"]')[0], 'Only the named owner or authorized deputy may decide. Silence is not approval. Notify both when a proposed window is missed; escalate to the Sponsor after one further working day. Changed evidence renews affected reviews.')
    document.get_element_by_id('approval-operations').xpath('./footer/span[1]')[0].text = '7.1 · Approval timing and escalation'
    page = body('gap-engineering')
    set_text(page.xpath('./p')[0], 'Stage 05 estimates the approved task plan using current MetLife rates. Record assumptions, exclusions, human waiting time and retained-resource duration. This blueprint provides no fixed delivery or cloud price.')
    swap(page.xpath('./div[@class="cards three-col"]')[0], '<div class="resource-basis"><b>Resource basis</b><p>Start with an isolated temporary workload on existing approved AKS capacity after Cloud Operations confirms capacity, namespace isolation, limits, image source and support. A dedicated cluster or temporary VM needs separate design and approval.</p><p>Use synthetic data, mocks and approved non-production secrets; a DB container or approved isolated schema/database is allowed. Keep resources through full tests and handover capture. Then pause supported dedicated compute and retain only approved data/volumes; a named human decides keep, resume or delete. Project agents never stop shared services. See <a href="#aiae-development-environment-lifecycle">4.7</a>.</p></div>')
    page.insert(list(page).index(page.xpath('./div[@class="v22-note"]')[0]), html.fromstring('<h3>Proposed change-review effort</h3>'))
    page.insert(list(page).index(page.xpath('./div[@class="v22-note"]')[0]), effort)
    effort.set('class', 'effort-estimates')
    page.insert(list(page).index(page.xpath('./div[@class="v22-note"]')[0]), html.fromstring('<p class="source-caption">These human-hour ranges exclude waiting and integration build; confirm them from measured work. Review windows and escalation remain in Section 7.1.</p>'))
    budget_table = page.xpath('./table')[0]
    for colgroup in budget_table.xpath('./colgroup'):
        budget_table.remove(colgroup)
    budget_table.insert(0, html.fromstring('<colgroup><col style="width:22%"><col style="width:53%"><col style="width:25%"></colgroup>'))

    # Read control and enforcement together; give the actual behavior most width.
    for sid in ('baseline-58', 'baseline-59'):
        page = body(sid)
        old = page.xpath('./table[1]')[0]
        rows = []
        for row in old.xpath('./tbody/tr'):
            cells = [' '.join(' '.join(c.itertext()).split()) for c in row]
            cid, name, behavior, enforcement = map(escape, cells)
            rows.append(f'<tr><td><b>{cid} · {name}</b><small>{enforcement}</small></td><td>{behavior}</td></tr>')
        swap(old, '<table class="guardrail-reading"><colgroup><col style="width:31%"><col style="width:69%"></colgroup><thead><tr><th>Control · enforcement point</th><th>Required behavior</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table>')
    values = [
        'Tools validate content and code; review agents assess quality. Neither grants access.',
        'Use verified identity and approval records. AI output is not authority.',
        'Policy Owner proposes and tests; a separate reviewer approves; Operations Owner activates. Record the policy version per action. Project rules cannot weaken platform rules. Missing or conflicting rules stop affected work.',
        'Preserve evidence; retry within limits in the retained dev environment. Stop/isolate cancelled, unsafe or expired runs. A human decides retention/deletion; unresolved failures go to Operations.',
    ]
    for cell, value in zip(body('baseline-59').xpath('./table[2]/tbody/tr/td[2]'), values):
        set_text(cell, value)

    set_text(body('platform-readiness-register').xpath('./p[@class="story-kicker"]')[0], 'Readiness evidence reviewed · 10 November 2026')


def refine_document(document):
    refine_flows(document)
    refine_sections(document)
    pages = document.xpath('//main[@id="document"]/section')
    for page in pages:
        if page.get('id') == 'baseline-1':
            continue
        page.set('class', page.get('class', '') + ' editorial-page')
        content = page.xpath('./div[contains(@class,"content")]')[0]
        # Primary headings use the same semantic level and typography on every page.
        headings = content.xpath('./h1|./h2|./h3')
        if headings:
            first = headings[0]
            first.tag = 'h1'
            first.set('class', first.get('class', '') + ' editorial-title')
        for heading in content.xpath('.//h1|.//h2|.//h3|.//h4'):
            text = ' '.join(' '.join(heading.itertext()).split())
            for old, new in TITLES.items():
                if text == old or text.endswith(' ' + old):
                    revised = text[:-len(old)] + new
                    # Headings keep their stable IDs; numbered spans have no anchors.
                    if not heading.xpath('.//*[@id]'):
                        heading[:] = []
                        heading.text = revised
                    break
        # An agent's purpose is its main visual; preserve all facts and four steps.
        if content.xpath('./h1[contains(@class,"agent-name")]'):
            overview = html.Element('div', **{'class': 'agent-overview'})
            name = content.xpath('./h1[contains(@class,"agent-name")]')[0]
            lead = content.xpath('./p[@class="agent-lead"]')[0]
            content.insert(list(content).index(name), overview)
            overview.extend([name, lead])
        if page.get('id') in ('blended-applications', 'human-code-resume-detail'):
            # The same MetLife authority is already stated in the chapter and page body.
            for repeated in content.xpath('./div[@class="v23-scope-note"]'):
                content.remove(repeated)
            title = content.xpath('./h1')[0]
            content.remove(title)
            content.insert(0, title)
        if page.get('id') == 'guardrail-profile-execution':
            page.xpath('./header/span')[0].text = 'B / Guardrails'
            page.xpath('./footer/span[1]')[0].text = 'B.3 · Guardrails: execution and evidence'
        if page.get('id') in ('reference-toolchain-operations', 'agent-task-budgets-operations'):
            page.xpath('./header/span')[0].text = 'E / Evidence and decisions'
            page.xpath('./footer/span[1]')[0].text = (
                'E.9.1 · Toolchain: security and operations' if page.get('id') == 'reference-toolchain-operations'
                else 'E.19.1 · Agent ceilings: review and operations'
            )
        if page.get('id') in ('guardrail-profile-execution', 'reference-toolchain-operations'):
            # The preceding page carries the shared introduction; retain local controls.
            for repeated in content.xpath('./p[not(@class="story-kicker")][1]'):
                content.remove(repeated)
        if page.get('id') == 'agent-task-budgets-operations':
            content.xpath('./p[not(@class="story-kicker")][1]')[0].text = (
                'Continued ceilings: all retries share one request budget; stop at the first limit reached. '
                'Long tool-only tests need separately approved limits. Model routes require qualification.'
            )
        for label in page.xpath('./footer/span[1]'):
            for old, new in TITLES.items():
                if label.text and old in label.text:
                    label.text = label.text.replace(old, new)

        if page.get('id') == 'target-app-capabilities':
            for repeated in content.xpath('./h2[@class="target-cap-subhead"]'):
                content.remove(repeated)
        # Glossary entries read alphabetically down two independent columns.
        if page.get('id') == 'baseline-71':
            terms = content.xpath('./table/tbody')[0]
            terms[:] = sorted(terms, key=lambda row: row[0].text_content().casefold())

    replacements = {
        'Approves or rejects the change; authorises any repository merge.':
            'Approves or rejects the change; controls main-branch merge. Development merges follow approved policy.',
        'AIAE executes these cases with approved synthetic fixtures in the development environment. They validate only the generated POC. Any later formal SIT or UAT is planned and executed by MetLife outside AIAE.':
            'AIAE runs these cases with approved synthetic fixtures. The results check the generated POC and help validate AIAE’s engineering output. Platform controls are assessed separately under Section 6.3. MetLife leads formal validation and acceptance.',
        'Checked task PRs may auto-merge only into development; MetLife reviews any enterprise handover, runs integration/UAT and owns release.':
            'Checked task PRs may auto-merge only into development. MetLife reviews handover and leads formal QA/UAT within the POC scope. Real-interface integration and production need separate approval.',
        'each task prompt; The relevant': 'each task prompt. The relevant',
        'AIAE builds and tests the generated application. This catalogue describes that application’s capabilities; only behavior selected in the approved Japan baseline is included.':
            'These are generated application capabilities. Only behavior selected in the approved Japan baseline is included.',
        'Generate deterministic rule-based eligibility or priority logic only from approved business rules; read a supplied band or score when the market provides one. AIAE does not train, tune or host an ML propensity model.':
            'Apply approved eligibility and priority rules; use a market-supplied band or score. AIAE does not train, tune or host an ML propensity model.',
        'A LangGraph content step uses an approved model to draft from approved facts and templates; record both versions.':
            'Draft with an approved model, facts and templates in LangGraph; record their versions.',
        'Reconcile versioned outcomes for dashboards and raise a reviewable improvement proposal, never an automatic live change.':
            'Reconcile versioned outcomes for dashboards; propose improvements for review. No automatic live changes.',
        'Record owner, scope, ticket, date, expiry, evidence and architecture needs. A ticket is not working access.':
            'Record owner, scope, ticket, date, expiry, evidence and architecture needs.',
        'Source gate before merge; image gate before the development environment run':
            'Source gate before merge; image gate before development run',
        'AIAE previews, builds and development tests are isolated. MetLife SIT, QA and UAT environments are separate from AIAE and each other where required.':
            'Isolate AIAE previews, builds and development tests from MetLife SIT, QA and UAT, with separate MetLife environments where required.',
        'Terraform templates and checks are allowed. Reading cloud details for a plan needs separate permission. Agents cannot apply or destroy enterprise infrastructure; delegated dev pause and human-approved deletion follow 4.7.':
            'Allow Terraform templates and checks; cloud reads for planning need separate permission. No enterprise apply/destroy. Delegated dev pause and human-approved deletion follow 4.7.',
        'Each case uses sample monitoring data. It passes in POC validation when AIAE identifies the pattern, shows evidence and likely cause, proposes a bounded change and waits for Business Owner approval. A later authorized outcome study compares released results with the baseline under Section E.8; that comparison is not a prerequisite for these mock cases. Weak evidence is reported as inconclusive.':
            'Using sample monitoring data, AIAE must identify the pattern, evidence and likely cause, propose a bounded change and wait for Business Owner approval. Weak evidence is inconclusive. These mock cases do not require a live outcome comparison; a separately authorized study follows Section E.8.',
    }
    for node in document.xpath('//main//text()'):
        value = str(node)
        for old, new in replacements.items():
            value = value.replace(old, new)
        if value != str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text', value)


CSS = '''
/* One editorial scale: navy purpose, blue engineering, teal evidence, amber decisions. */
html body #document .editorial-page{--editorial-ink:#103f59;--editorial-text:#345a70;--editorial-line:#cbdde7}
html body #document .editorial-page .content>:is(.editorial-title,h1){font-family:Inter,Arial,sans-serif!important;font-size:22pt!important;line-height:1.18!important;font-weight:750!important;letter-spacing:-.025em!important;text-transform:none!important;color:#103f59!important;border:0!important;padding:0!important;margin:0 0 4mm!important}
html body #document .editorial-page .content>:is(.editorial-title,h1) span{font:inherit!important;color:inherit!important}
html body #document .editorial-page .content>h2,html body #document .editorial-page .merged-section>h2{font-size:12pt!important;line-height:1.3!important;color:#103f59!important;text-transform:none!important;margin:4mm 0 2.5mm!important}
html body #document .editorial-page .content>h3{font-size:11pt!important;line-height:1.3!important;color:#103f59!important;margin:3.5mm 0 2mm!important}
html body #document .editorial-page .content>p:not(.story-kicker):not(.source-caption){font-size:10.5pt!important;line-height:1.45!important;font-weight:450!important;color:#345a70!important;margin-bottom:3.5mm!important}
html body #document .editorial-page .content :is(.story-kicker,.summary-kicker,.change-eyebrow,.platform-eyebrow){font-size:8pt!important;line-height:1.3!important;letter-spacing:.08em!important;color:#087abd!important;margin-bottom:3mm!important}
html body #document .editorial-page .content table{box-shadow:none!important;border-collapse:collapse!important}
html body #document .editorial-page .content table :is(td,th){font-size:9.5pt!important;line-height:1.4!important;padding:1.4mm 2.2mm!important;vertical-align:top!important;border-bottom:1px solid #dbe7ed!important}
html body #document .editorial-page .content table th{background:#103f59!important;color:white!important;font-size:9pt!important;font-weight:650!important;letter-spacing:0!important;text-transform:none!important}
html body #document .editorial-page .content table td{color:#345a70!important;background:#fff!important}
html body #document .editorial-page .content table tbody tr:nth-child(even)>td{background:#f0f7f8!important}
html body #document .editorial-page .content table td:first-child{color:#103f59!important;font-weight:650!important}
html body #document .editorial-page .content table td :is(b,strong){color:#103f59!important;font-size:inherit!important;line-height:inherit!important}
html body #document .editorial-page .content :is(.fr-note,.review-note,.v22-note,.note,.wf-note,.lifecycle-boundary){box-shadow:none!important;border-radius:0!important;border:0!important;border-left:.8mm solid #087abd!important;background:#edf6fa!important;padding:3mm 4mm!important;color:#345a70!important;font-size:9.5pt!important;line-height:1.42!important}
html body #document .editorial-page .content :is(.fr-cards,.platform-grid,.audit-event-grid,.change-three,.blend-steps) p{font-size:10pt!important;line-height:1.42!important;color:#345a70!important}
html body #document .editorial-page .content :is(.fr-cards,.platform-grid,.audit-event-grid,.change-three,.blend-steps)>div{border-radius:0!important;box-shadow:none!important}
html body #document .editorial-page .content .source-caption{font-size:8.5pt!important;line-height:1.4!important}
/* Purpose-specific diagrams retain their topology and meaningful colour roles. */
html body #document #regional-business-process .story-journey-group{grid-template-columns:27mm 1fr;gap:3mm}
html body #document #regional-business-process .story-journey-group li{padding:4mm 2.5mm;min-height:43mm}
html body #document #regional-business-process .story-journey-group li span{font-size:10.5pt!important;line-height:1.45!important}
html body #document #regional-business-process .story-journey-group li b{font-size:10.5pt!important}
html body #document .editorial-page .change-flow :is(p,.step-copy){font-size:9.7pt!important;line-height:1.42!important}
html body #document .editorial-page .platform-grid p{font-size:10pt!important}
html body #document .editorial-page .lifecycle-table td:first-child{width:7%!important;color:#087abd!important;font-weight:750!important}
html body #document .editorial-page .lifecycle-table td b{display:block;margin-bottom:1mm}
html body #document #baseline-66 .uat :is(td,th):first-child{width:12%!important}
html body #document #baseline-66 .uat :is(td,th):last-child{width:88%!important}
/* Agent reference pages: one purpose header, numbered work, facts, then an example. */
html body #document .editorial-page .agent-kicker{font-size:8pt!important;color:#087abd!important;margin-bottom:3mm!important}
html body #document .editorial-page .agent-overview{padding:4mm 5mm;background:#103f59!important;color:white;margin-bottom:4mm;print-color-adjust:exact;-webkit-print-color-adjust:exact}
html body #document .editorial-page .agent-overview h1{font-size:20pt!important;line-height:1.2!important;font-weight:750!important;color:white!important;margin:0 0 2mm!important;border:0!important;letter-spacing:-.02em}
html body #document .editorial-page .agent-overview p{font-size:10.5pt!important;line-height:1.42!important;color:#e4eff5!important;margin:0!important}
html body #document .editorial-page .agent-meta{margin:0 0 4mm!important;gap:3mm}
html body #document .editorial-page .agent-meta>div{padding:3mm!important;font-size:10pt!important;line-height:1.42!important;background:#edf6fa!important;border:0!important;border-radius:0!important}
html body #document .editorial-page .agent-meta>div+div{background:#eff7f5!important}
html body #document .editorial-page .agent-meta b{font-size:8pt!important;letter-spacing:.06em;color:#087abd!important;margin-bottom:1mm}
html body #document .editorial-page .agent-steps{display:grid!important;grid-template-columns:1fr 1fr!important;gap:3mm 6mm!important;margin:3mm 0!important;padding:0!important}
html body #document .editorial-page .agent-steps>li{display:grid!important;grid-template-columns:8mm 1fr!important;align-items:start;gap:2.5mm!important;padding:2.3mm 0!important;border:0!important;border-top:1px solid #cbdde7!important;margin:0!important}
html body #document .editorial-page .agent-steps>li>span{display:flex!important;align-items:center;justify-content:center;background:#fff!important;border:1px solid #087abd!important;color:#087abd!important;width:8mm!important;height:8mm!important;border-radius:50%!important;font-size:9pt!important;line-height:1!important}
html body #document .editorial-page .agent-steps>li:last-child>span{background:#103f59!important;color:white!important;border-color:#103f59!important}
html body #document .editorial-page .agent-steps b{display:block;font-size:11pt!important;line-height:1.3!important;margin:0 0 1.5mm!important;color:#103f59!important}
html body #document .editorial-page .agent-steps p{font-size:10pt!important;line-height:1.45!important;margin:0!important;color:#345a70!important}
html body #document .editorial-page .agent-case{border:0!important;border-top:1mm solid #168a87!important;border-radius:0!important;background:#f0f8f7!important;padding:3mm 4mm!important;margin-top:4mm!important}
html body #document .editorial-page .case-title{font-size:11pt!important;color:#103f59!important}
html body #document .editorial-page .case-cols>div>b{font-size:8pt!important;color:#106d76!important;letter-spacing:.05em}
html body #document .editorial-page .case-cols p{font-size:9.7pt!important;line-height:1.42!important;margin:1.5mm 0 0!important;color:#345a70!important}
html body #document .editorial-page .agent-fig{margin:3mm 0!important}
/* Reference tables use stable alignment; labels stay attached to their definitions. */
html body #document .editorial-page :is(.registry-table,.gr) td:first-child{font-size:9pt!important}
html body #document .editorial-page .route-hint{font-size:8pt!important;line-height:1.35!important}
html body #document #baseline-71 table tbody{display:block!important;columns:2;column-gap:5mm}
html body #document #baseline-71 table tr{display:block!important;break-inside:avoid;border:0!important;border-radius:0!important;background:white!important;border-top:1px solid #cbdde7!important;padding:2mm 0!important}
html body #document #baseline-71 table :is(td,th){display:inline!important;width:auto!important;font-size:9.5pt!important;line-height:1.4!important;padding:0!important;border:0!important;background:white!important}
html body #document #baseline-71 table td:first-child{color:#087abd!important;margin:0!important;font-weight:700!important;background:white!important}
html body #document #baseline-71 table td:first-child:after{content:': '}
/* Keep the approved executive page and the contents' reading scale unchanged. */
html body #document #baseline-3 .executive-brief>p.executive-lead{margin:0 0 5mm!important}
html body #document #baseline-3 .executive-lead span{font-size:11pt!important}
html body #document #baseline-3 .exec-business-goal{margin:0 0 5mm!important}
html body #document :is(#baseline-2,#appendix-navigation,#appendix-contents) .content>:is(.editorial-title,h1){font-size:20pt!important}
'''

CSS += FLOW_CSS

CSS += '''
/* Lifecycle detail: task on the left; decision and resulting record on the right. */
html body #document .lifecycle-gates{border-top:1mm solid #103f59;margin:4mm 0}
html body #document .lifecycle-gate{display:grid;grid-template-columns:10mm 1.35fr 1fr;gap:3mm;align-items:start;padding:3mm 0;border-bottom:1px solid #cbdde7;break-inside:avoid}
html body #document .lifecycle-code{display:flex;align-items:center;justify-content:center;min-width:9mm;height:9mm;border:1px solid #087abd;border-radius:50%;font-size:9pt;font-weight:700;color:#087abd;background:white}
html body #document .lifecycle-gate:nth-child(even) .lifecycle-code{color:#106d76;border-color:#168a87}
html body #document .lifecycle-work>b{display:block;font-size:11pt;line-height:1.3;color:#103f59;margin-bottom:1.5mm}
html body #document .lifecycle-work>p{font-size:10pt!important;line-height:1.4!important;color:#345a70;margin:0!important}
html body #document .lifecycle-gate>aside{padding:2mm 3mm;border-left:.7mm solid #d7b36d;background:#fcf7eb}
html body #document .lifecycle-gate>aside>b{font-size:9.5pt;line-height:1.35;display:block;color:#805a1b}
html body #document .lifecycle-gate>aside>p{font-size:9.5pt!important;line-height:1.4!important;margin:2mm 0 0!important;color:#345a70}
html body #document .section-crossref{border-top:1px solid #cbdde7;padding:3mm 0 0;font-size:10pt!important;color:#345a70;line-height:1.45!important}
html body #document :is(.test-families,.handoff-records){display:grid;grid-template-columns:repeat(3,1fr);gap:3mm;margin:4mm 0}
html body #document .handoff-records{grid-template-columns:1fr 1fr}
html body #document :is(.test-families,.handoff-records)>div{border-top:.8mm solid #168a87;background:#f0f8f7;padding:3mm}
html body #document :is(.test-families,.handoff-records) b{font-size:11pt;line-height:1.3;color:#103f59}
html body #document :is(.test-families,.handoff-records) p{font-size:10pt!important;line-height:1.4!important;color:#345a70;margin:2mm 0 0!important}
html body #document .resource-basis{border-left:1mm solid #168a87;padding:3mm 4mm;background:#f0f8f7;margin:4mm 0}
html body #document .resource-basis>b{font-size:11pt;color:#103f59}
html body #document .resource-basis>p{font-size:10pt!important;line-height:1.4!important;color:#345a70;margin:2mm 0 0!important}
html body #document .effort-estimates{display:grid;grid-template-columns:1fr 1fr;gap:2mm;margin:3mm 0}
html body #document .effort-estimates>*{padding:2.5mm 3mm;border-top:.6mm solid #087abd;background:#f3f8fb}
html body #document .effort-estimates :is(b,h3){display:block;font-size:9.5pt!important;line-height:1.35!important;color:#103f59;margin:0 0 1mm!important}
html body #document .effort-estimates :is(span,p){font-size:9.5pt!important;line-height:1.4!important;color:#345a70;margin:0!important}
html body #document .guardrail-reading td{font-size:10pt!important;line-height:1.4!important}
html body #document .guardrail-reading td:first-child b{display:block;color:#103f59}
html body #document .guardrail-reading small{display:block;font-size:9pt!important;line-height:1.3!important;color:#106d76;font-weight:450!important;letter-spacing:0!important;margin-top:1mm}
html body #document #baseline-59 .guardrail-reading+ h2{margin-top:4mm!important}
'''
