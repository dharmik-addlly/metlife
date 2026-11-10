"""Readable process diagrams for the stakeholder edition; keep control registers intact."""
from html import escape
from lxml import html


def diagram(title, steps, *, horizontal=False, decision=None):
    """A real ordered flow, with short work descriptions and explicit decision owners."""
    items = ''.join(
        f'<li><span class="process-number">{n:02d}</span><div class="process-copy">'
        f'<b>{name}</b><p>{work}</p>'
        + (f'<small>{owner}</small>' if owner else '') + '</div></li>'
        for n, (name, work, owner) in enumerate(steps, 1)
    )
    gate = f'<figcaption class="process-decision">{decision}</figcaption>' if decision else ''
    return (f'<figure class="process-diagram {"across" if horizontal else "down"}" '
            f'aria-label="{escape(title, quote=True)}"><div class="process-heading">{title}</div>'
            f'<ol class="process-steps" style="--process-columns:{len(steps)}">{items}</ol>{gate}</figure>')


def swap(old, markup):
    new = html.fromstring(markup)
    # Older external bookmarks remain valid even when a table becomes a diagram.
    anchors = [old.get('id')] + old.xpath('.//@id')
    current = set(new.xpath('.//@id')) | {new.get('id')}
    for anchor in anchors:
        if anchor and anchor not in current:
            new.insert(0, html.Element('span', id=anchor, **{'class': 'reference-anchor'}))
    old.getparent().replace(old, new)
    return new


def set_text(element, text):
    element[:] = []
    element.text = text


def refine_flows(document):
    # The separate six-page executive summary keeps its already approved diagrams.
    if not document.xpath('//*[@id="regional-coding-approach"]'):
        return

    def content(sid):
        return document.get_element_by_id(sid).xpath('./div[contains(@class,"content")]')[0]

    def change(sid, selector, markup):
        page = content(sid)
        return swap(page.xpath(selector)[0], markup)

    change('baseline-4', './figure[@class="change-flow"]', diagram('From request to a reviewed candidate', [
        ('Describe the need', 'State the desired behavior and supply approved source material.', 'Business or technical requester'),
        ('Clarify the requirement', 'Check the current system, resolve missing rules and write testable requirements.', 'AIAE + business stakeholders'),
        ('Approve what to build', 'Business Owner + Technical Lead approve requirements. MetLife QA Lead approves draft cases; Business Owner confirms expected results.', 'Human decision'),
        ('Approve how to build', 'Review affected screens, data, controls, tests and dependencies.', 'Engineering Technical Lead + MetLife QA Lead'),
        ('Build and test', 'Create a task branch from development. After required checks, approved policy may auto-merge into development only. Test the candidate in isolated development.', 'AIAE'),
        ('Hand over for review', 'For the handoff-approved candidate, open one unmerged development-to-main PR. MetLife controls review or merge and leads formal QA/UAT.', 'AIAE → MetLife'),
    ], decision='Figure 1. Local steps shown here; build and handoff follow lifecycle stages 06–09.'))
    for p, copy in zip(content('baseline-4').xpath('.//div[@class="change-example-grid"]//p'), [
        'Business Owner supplies the approved audience, language, facts, disclosures and permission rules.',
        'Draft the message, update the flow, test permission and hold rules, and submit a PR with evidence.',
        'Business and Compliance approve the exact message and rules. MetLife QA and authorized users lead formal testing.',
    ]):
        set_text(p, copy)
    change('baseline-5', './figure[@class="change-flow"]', diagram('From evidence to an approved improvement', [
        ('Supply permitted evidence', 'Provide approved regional events, outcomes, logs or KPIs for the agreed review period.', 'MetLife'),
        ('Check the signal', 'Compare with the baseline. Record missing data, the observed pattern and uncertainty.', 'AIAE'),
        ('Propose a bounded change', 'Show likely cause, affected rule, expected effect and a testable success measure.', 'AIAE'),
        ('Decide whether to proceed', 'Approve, ask for more evidence or reject. A proposal never changes a live journey on its own.', 'Business Owner'),
        ('Approve, build and test', 'Engineering Technical Lead + MetLife QA Lead approve the plan. AIAE builds and supplies a PR, regression tests and comparison evidence.', 'Engineering + QA'),
        ('Hand over for review', 'Open one unmerged development-to-main PR for the handoff-ready candidate. MetLife controls review or merge and leads formal QA/UAT.', 'AIAE → MetLife'),
    ], decision='Figure 2. The same controlled build and handoff route follows either change trigger.'))
    set_text(content('baseline-5').xpath('./p')[0],
             'AIAE reviews only approved regional evidence. It proposes a change; a human decides whether work can begin.')

    change('regional-coding-approach', './table', diagram('One task · one traceable candidate', [
        ('Bind the task', 'Fix the approved context, requirement, plan and repository commit. Set permitted files, tools, checks and limits.', ''),
        ('Isolate the work', 'Use a separate workspace and Git worktree, within approved runtime, network and credential controls.', ''),
        ('Make scoped edits', 'Read the relevant code, explain the proposed change and edit only the permitted files.', ''),
        ('Run checks and repair', 'Use actual failures to guide repairs. Stop when the repair, time or cost limit is reached.', ''),
        ('Review the exact diff', 'An independent reviewer checks the candidate and its evidence. Any new diff requires a fresh review.', ''),
        ('Save and resume safely', 'Keep ordered events and checkpoints. Recheck versions and access on resume; do not repeat completed side effects.', ''),
    ], decision='Failed checks or exhausted limits → stop, preserve evidence and request the required decision.'))
    set_text(content('regional-coding-approach').xpath('./p')[0],
             'AIAE implements the coding workflow in FastAPI and LangGraph. OpenHands and Aider inform the design; no OpenHands runtime dependency is proposed.')

    change('aiae-development-environment-lifecycle', './div[@class="review-flow"]', diagram('Development evidence → handoff decision', [
        ('Prepare an isolated environment', 'Use approved container limits, configuration and mocks. Use a DB container or dedicated non-production database/schema. Synthetic data only; no customer records or live secrets.', 'AIAE · approved development boundary'),
        ('Test tasks, then the candidate', 'Run journeys, regression, API/contracts, schema, consent, access, security, recovery and performance checks. Keep resources until testing is complete; save exact-version evidence.', 'AIAE · approved test pack'),
        ('Decide handoff readiness', 'Require artifact approvals, passing mandatory cases, no blockers, a reproducible build, safe configuration and traceability. Technical Lead + QA review the evidence.', 'Business Product Owner + Technical Reviewer decide'),
        ('Transfer code and evidence', 'Open one unmerged development-to-main PR. Include commit, image digest, templates, setup/recovery, reports, limits, owners and draft downstream tests. MetLife prepares its UAT arrangements.', 'AIAE → MetLife receiving teams'),
        ('Pause development resources', 'After final testing and handover capture, pause approved dedicated workloads; retain fixtures, evidence and the pause/retention record. Humans authorize deletion.', 'Approved operator · after evidence capture'),
    ], decision='Failed tests → correct and retest. Unsafe, abandoned or expired work → stop, isolate and notify the owner.'))
    set_text(content('aiae-development-environment-lifecycle').xpath('./p')[0],
             'AIAE prepares the tested POC candidate and evidence. MetLife decides handoff readiness, leads formal QA/UAT and records final POC acceptance.')

    change('azure-boards', './div[@class="v22-flow"]', diagram('Azure Boards · visible work status', [
        ('In Progress', 'Move from To Do when coding is authorized.', ''),
        ('Testing', 'Run required checks; keep failures visible.', ''),
        ('Review', 'Attach passing checks and candidate evidence.', ''),
        ('Closed', 'Confirm the reviewed work is complete.', ''),
    ], horizontal=True, decision='AIAE records progress. Only an authorized human closes the work item.'))

    change('v22-developer', './div[@class="v22-flow"]', diagram('Protected source → checked development candidate', [
        ('Prepare the repository', 'Approve GitHub and the development branch. Protect main/release with CODEOWNERS and required checks.', 'MetLife'),
        ('Connect the delivery tools', 'Connect GitHub to Azure Pipelines and Boards. Verify identity, triggers, checks and audit before the first baseline.', 'MetLife'),
        ('Create a task branch', 'Branch from development. Link requirement → task → PR → commit → image → test evidence.', 'AIAE'),
        ('Check and merge to development', 'Only after required checks pass, the approved policy may auto-merge to development. Main/release remain under MetLife control.', 'Approved development policy'),
        ('Build the permitted candidate', 'Azure Pipelines runs PR checks, builds and scans, publishes the immutable digest to ACR and starts only the permitted development candidate.', 'Approved CI/CD identity'),
    ], decision='Enterprise handoff and release require their own MetLife review and authority.'))
    page = content('v22-developer')
    paragraphs = page.xpath('./h3/following-sibling::p')
    set_text(paragraphs[0], 'People continue using VS Code and GitHub through MetLife’s normal workflow. AIAE compares the approved development commit with its last accepted baseline, checks interfaces and ownership, and asks the owner about unclear intent or broken contracts.')
    set_text(paragraphs[1], 'Only registered AIAE-managed components may be adapted. Contract and regression tests protect human code. If no generated code changes, record the new baseline without a PR. Section 8.4.2 shows the resume flow.')

    page = content('delivery-readiness')
    page.remove(page.xpath('./div[@class="executive-route"]')[0])
    change('delivery-readiness', './table', diagram('Package B · from candidate to acceptance', [
        ('Confirm prerequisites', 'Control owners record applicable governance, architecture and working service access before dependent work. A ticket alone is not verified access.', 'MetLife control owners'),
        ('Receive the candidate', 'Addlly supplies the Section 6.2 manifest and open POC PR. Business/Technical owners decide Section 6.3 handoff readiness; QA independently reviews evidence.', 'Addlly → MetLife'),
        ('Run formal QA/UAT', 'Use the exact candidate, approved cases, mock market interfaces and named reviewers in MetLife test arrangements. Verify the platform services used in testing.', 'MetLife QA + business reviewers'),
        ('Correct and retest', 'MetLife records findings. Addlly makes approved in-scope corrections, reruns development checks and supplies updated evidence/PR. MetLife retests the replacement.', 'MetLife authorizes · Addlly corrects'),
        ('Record acceptance', 'Record the exact version, test result and limitations. This POC decision does not authorize production.', 'MetLife'),
    ], decision='Failed or missing mandatory evidence → return the candidate for correction.'))

    change('v22-metiq', './div[@class="v22-flow"]', diagram('MetIQ onboarding · five access checks', [
        ('Confirm registration', 'Complete PEGA registration and AI ARB approval. Create Read/Change groups and synchronize them to Azure.', ''),
        ('Register the consumer', 'Onboard the Use Case Key and its consumer application.', ''),
        ('Prepare the certificate', 'Create the Venafi folder, CSR and certificate.', ''),
        ('Grant scoped access', 'DevSecOps uploads the certificate; obtain producer API permission and the scoped token.', ''),
        ('Verify the route', 'Prove connectivity and least privilege before dependent work starts.', 'System Technical Lead + MetIQ owner'),
    ], decision='At M2, verify scope, expiry, Key Vault delivery and the approved route. Missing access blocks dependent work.'))
    page = content('v22-metiq')
    set_text(page.xpath('./p[last()]')[0], 'MetLife service owners provision scoped system credentials after onboarding. Keep the authoritative authorization in MetLife systems and only the permitted dependency record in AIAE. Platform and generated-system access remain separate; independent work can continue while a route is blocked.')

    page = content('agent-lifecycle-detail')
    rows = page.xpath('./table/tbody/tr')
    names = ['Record the baseline', 'Propose a change', 'Evaluate independently', 'Approve and activate', 'Observe and recover']
    steps = [(name, row[1].text_content(), row[2].text_content()) for name, row in zip(names, rows)]
    change('agent-lifecycle-detail', './table', diagram('A proposed change becomes a controlled release', steps))
    set_text(page.xpath('./p')[0], 'Version every prompt, model, tool and policy change; require independent evaluation and human approval. AIAE cannot approve or deploy its own platform changes.')
    page.xpath('./div[@class="fr-cards"]')[0].set('class', 'process-controls')
    for p, copy in zip(page.xpath('./div[@class="process-controls"]//p'), [
        'System Owner: shared framework. E.19 role owner: task prompt. Business/Compliance: market rules and customer wording.',
        'Count every attempt against signed task and project limits. Warn at the agreed threshold; pause at the first cap. Restart and fallback do not reset budgets.',
        'Use only an approved, region-compatible deployment. Record the switch and rerun affected checks. No qualified route means pause; never route across regions.',
        'Separate agent limits from pipeline/test duration and dev-environment lifetime. Checkpoint long jobs; enforce their approved timeout and resource ceiling.',
    ]):
        set_text(p, copy)

    change('approval-operations', './div[@class="approval-path"]', diagram('Every approval follows the same evidence trail', [
        ('Submit', 'Version, request, tests, risks and decision needed.', ''),
        ('Review', 'Named owner or authorized deputy checks the pack.', ''),
        ('Record', 'Approve, return or reject with a reason.', ''),
        ('Recheck', 'Changed scope or evidence reopens affected gates.', ''),
    ], horizontal=True))
    page = content('approval-operations')
    set_text(page.xpath('./p')[0], 'Before scheduling, MetLife confirms each owner, authorized deputy, authority, response window, absences and escalation route. Proposed review times start with a complete pack; missing authority holds the gate.')

    page = content('baseline-23')
    change('baseline-23', './table', diagram('Formal validation · MetLife leads each decision', [
        ('Prepare', '<strong>MetLife:</strong> approve cases, exact candidate, fixtures, reviewers and schedule; provide controlled QA access/CyberArk. No permanent dev or direct AIAE QA execution; automation needs approval.<br><strong>Addlly:</strong> provide manifest, setup, draft cases and development evidence.', ''),
        ('Validate', '<strong>MetLife:</strong> run platform QA/UAT and Japan business UAT with approved mock interfaces.<br><strong>Addlly:</strong> explain and reproduce results on the approved development baseline.', ''),
        ('Correct', '<strong>MetLife:</strong> log severity, authorize scope and retest the exact replacement.<br><strong>Addlly:</strong> correct in scope; update checks, manifest, evidence and PR.', ''),
        ('Accept and receive', '<strong>MetLife:</strong> record platform and final POC decisions, limits, receiving owners and support in authoritative systems.<br><strong>Addlly:</strong> complete training, transfer and evidence.', ''),
    ], decision='An unresolved mandatory finding returns to correction and retest before acceptance.'))

    page = content('human-code-resume-detail')
    change('human-code-resume-detail', './div[@class="blend-steps"]', diagram('Resume from the reviewed human change', [
        ('Synchronize', 'Fetch the approved protected-branch commit and PR history; compare with the accepted commit and ownership manifest.', ''),
        ('Rebuild context', 'Re-index files, symbols, screens, schema, interfaces, events, tests, dependencies and owners; mark moved, deleted and human-owned parts.', ''),
        ('Confirm intent', 'Show what changed, why and expected behavior. Unclear intent or a broken contract pauses affected work for owner review.', 'Human owner accepts the baseline'),
        ('Test the impact', 'Trace affected contracts and regression tests. Adapt only approved AIAE-managed code; never overwrite human-owned components.', ''),
    ], decision='No generated-code change → save baseline + evidence, no PR. Changed managed code → checks + reviewed PR.'))
    set_text(page.xpath('./p[@class="blend-end"]')[0], 'Both human requests and approved evidence-led proposals use this route. Development-only auto-merge follows approved policy; main-branch handoff and formal QA/UAT remain MetLife-controlled. These are required design controls, not evidence of completed implementation.')

    # Dates are windows, not a dependency chain: use a dated schedule without arrows.
    for sid, labels in [
        ('baseline-26', ['Agree scope', 'Confirm Japan inputs', 'Approve design', 'Verify platform access', 'Connect requirements to code', 'Prove platform controls']),
        ('baseline-27', ['Compare the Japan POC', 'Demonstrate controlled change', 'Review both packages', 'Close findings and transfer knowledge', 'Receive the handoff']),
    ]:
        page = content(sid)
        rows = page.xpath('./table/tbody/tr')
        if sid == 'baseline-26':
            for row, copy in zip(rows, [
                'Complete blueprint review; agree packages A/B, scope, acceptance method and named gate roster. Blueprint remains in progress.',
                'Confirm J0 manifest, synthetic fixtures, expected results and native reviewer. Requires source permission and agreed behavior.',
                'Approve design, protected cases, service targets, control applicability, staffing and budget after scope/baseline decisions.',
                'Establish platform foundation; verify regional model/tool, identity, repository and runtime routes. Each workstream needs its own prerequisites.',
                'Connect approved requirements to generated code, independent review and traceability. Requires design and verified platform enablers.',
                'Execute protected quality, safety, control and recovery tests. Retain exact-version platform evidence and defects.',
            ]):
                set_text(row[2], copy)
        entries = ''.join(f'<li><div class="schedule-date">{escape(row[0].text_content())}</div>'
                          f'<div><b>{label}</b><p>{escape(row[2].text_content())}</p>'
                          f'<small>{escape(row[1].text_content())}</small></div></li>'
                          for label, row in zip(labels, rows))
        change(sid, './table', '<ol class="milestone-schedule" aria-label="Proposed milestone windows">' + entries + '</ol>')

    page = content('gap-data')
    change('gap-data', './div[contains(@class,"privacy-flow")]', diagram('A permitted source must pass each control', [
        ('Identify', 'Detect identifiers with the approved regional detector pack.', ''),
        ('Check', 'Test difficult formats. Any false negative blocks source use.', ''),
        ('Minimize', 'Tokenize, pseudonymize or mask fields; block secrets before prompts.', ''),
        ('Retain / delete', 'Apply the approved retention, recovery and purge policy.', ''),
    ], horizontal=True, decision='Data and Privacy owners sign the pack. No signed pack → quarantine or deny processing.'))
    details = html.fromstring('<div class="process-detail"><b>Detector and handling rules</b><p>Use self-hosted Microsoft Presidio with checksum/format rules and custom MetLife recognizers. If unavailable or unapproved, use Azure AI Language PII through the approved regional service. Test exact, spaced, OCR, mixed-script, masked and near-miss cases; send false positives to the Data Owner.</p><p>Tokenize national, tax and bank IDs; pseudonymize names, contacts and addresses; mask or hash IDs in logs. Block keys and secrets before prompts.</p></div>')
    page.insert(list(page).index(page.xpath('./div[@class="privacy-market"]')[0]), details)
    swap(page.xpath('./div[@class="privacy-rule"]')[0], '<div class="privacy-rule"><b>Market Identifier Pattern Pack:</b> For lead, customer, system, policy, advisor, employee, branch and partner IDs, record the synthetic format, recognizer/checksum and display/log mask. Use the format tests above; mandatory cases allow zero false negatives. Data and Privacy owners sign the version and expiry.</div>')

    # Existing six-person sequence becomes a connected path. This describes a market's
    # broader responsibilities; its release step remains separately authorized.
    page = content('gap-people')
    people = page.xpath('./div[@class="persona-flow"]/div')
    steps = []
    for person in people:
        label = person.xpath('./b')[0].text_content()
        text = person.xpath('./p|./span[not(contains(@class,"num"))]')
        copy = ' '.join(e.text_content() for e in text if not e.text_content().strip().isdigit())
        steps.append((label, copy, ''))
    # Work from the actual source text, not CSS pseudo-labels.
    if len(steps) != 6 or any(not step[1] for step in steps):
        raise ValueError('Expected six populated human handoffs')
    change('gap-people', './div[@class="persona-flow"]', diagram('One work item · six human handoffs', steps))
    for duplicate in page.xpath('./h3[normalize-space()="One work item, six handoffs"]'):
        page.remove(duplicate)

    # Existing regional/research flows keep every field, owner and topology.
    page = content('regional-rollout-page')
    old = page.xpath('./div[@class="connected-rollout"]')[0]
    steps = [(e.xpath('./b')[0].text_content(), e.xpath('./span')[0].text_content(),
              e.xpath('./em')[0].text_content()) for e in old]
    swap(old, diagram('Four gates before a new region is activated', steps))
    replacement = diagram('Container lifecycle inside each region', [
        ('Pull the image', 'Regional pipeline pulls the signed digest from the approved registry.', ''),
        ('Run AIAE', 'Persistent services use regional identity, configuration and stores.', ''),
        ('Test in isolation', 'Temporary task container; approved tasks and synthetic pack. Retain through full tests.', ''),
        ('Save and pause', 'After final tests and handover capture, pause supported dev workloads; retain results in-region.', ''),
    ], horizontal=True, decision='Humans choose keep, resume or delete. The regional AIAE service keeps running.')
    change('regional-rollout-page', './div[@class="regional-runtime-flow"]', replacement)
    page.xpath('./figure[last()]')[0].set('class', 'process-diagram across secondary-process')
    page = content('readiness-outcomes')
    old = page.xpath('./div[@class="v-steps"]')[0]
    steps = [(e.xpath('./b')[0].text_content(), e.xpath('./p')[0].text_content(),
              e.xpath('./small')[0].text_content()) for e in old]
    swap(old, diagram('A separately authorized study · evidence before claims', steps))
    swap(page.xpath('./div[@class="v-decision"]')[0], '''<div class="outcome-evidence"><div><b>Japan replay · proposed criteria</b><p>Subject to owner approval: locked later holdout, ≥80% precision and recall on independently labelled episodes, full traceability and zero accepted unsafe proposals.</p></div><div><b>Future study · signed charter</b><p>Use its approved success threshold and safety limits. Synthetic cases prove workflow only. Cross-region reuse is data-free.</p></div></div>''')

    document.get_element_by_id('human-code-resume-detail').xpath('./footer/span[1]')[0].text = '8.4.2 · Resuming after human changes'
    document.get_element_by_id('edge-scenarios').xpath('./footer/span[1]')[0].text = 'C.4–C.5 · Extended and boundary cases'

    # The date is publication status; historical planning-window starts stay intact.
    for node in document.xpath('//*[@id="baseline-25"]//text()'):
        if 'Status: 6 Nov 2026' in str(node):
            setattr(node.getparent(), 'tail' if node.is_tail else 'text',
                    str(node).replace('Status: 6 Nov 2026', 'Status: 10 Nov 2026'))


CSS = '''
/* Page-six grammar: navy purpose, connected steps, teal evidence, amber decision. */
html body #document .process-diagram{margin:4mm 0!important;border:1px solid #cbdde7;background:#f3f8fb;break-inside:avoid;box-shadow:none!important}
html body #document .process-heading{background:#103f59;color:white;padding:3.5mm 4.5mm;font-size:11.5pt;line-height:1.3;font-weight:700}
html body #document .process-steps{list-style:none!important;margin:0!important;padding:4mm 4.5mm!important}
html body #document .process-steps>li{position:relative;display:grid;grid-template-columns:9mm 1fr;gap:3mm;padding:0 0 3.5mm;margin:0!important;break-inside:avoid}
html body #document .process-steps>li:last-child{padding-bottom:0}
html body #document .process-number{position:relative;z-index:1;display:flex;align-items:center;justify-content:center;width:9mm;height:9mm;border:1.5px solid #087abd;border-radius:50%;background:#fff;color:#087abd;font-size:10pt;font-weight:750;line-height:1}
html body #document .process-steps>li:nth-child(even) .process-number{border-color:#168a87;color:#168a87}
html body #document .process-steps>li:last-child .process-number{background:#103f59;color:white;border-color:#103f59}
html body #document .process-copy>b{display:block;color:#103f59;font-size:11pt;line-height:1.3;margin:0 0 1mm}
html body #document .process-copy>p{font-size:10pt!important;line-height:1.4!important;color:#345a70;margin:0!important}
html body #document .process-copy>small{display:block;color:#106d76;font-size:8.5pt;line-height:1.35;margin-top:1.2mm}
html body #document .down .process-copy{display:grid;grid-template-columns:33mm 1fr;gap:0 3mm;align-items:start}
html body #document .down .process-copy>b{grid-row:1 / span 2}
html body #document .down .process-copy>small{grid-column:2}
html body #document .down .process-steps>li:not(:last-child):before{content:'';position:absolute;left:4.5mm;top:9mm;bottom:0;border-left:1.5px solid #90bfc8}
html body #document .down .process-steps>li:not(:last-child):after{content:'';position:absolute;left:3.7mm;bottom:1mm;width:1.6mm;height:1.6mm;border-right:1.5px solid #168a87;border-bottom:1.5px solid #168a87;transform:rotate(45deg)}
html body #document .process-decision{background:#fcf7eb;color:#805a1b;border-top:1px solid #e6d7b6;padding:3mm 4.5mm;font-size:9.5pt!important;line-height:1.4!important;font-weight:600}
html body #document .across .process-steps{display:grid;grid-template-columns:repeat(var(--process-columns),1fr);gap:4mm;padding:6mm 4mm!important}
html body #document .across .process-steps>li{display:flex;flex-direction:column;align-items:center;text-align:center;gap:2.5mm;padding:0}
html body #document .across .process-steps>li:not(:last-child):before{content:'';position:absolute;left:calc(50% + 4.5mm);right:calc(-50% - 4mm);top:4.5mm;border-top:1.5px solid #90bfc8}
html body #document .across .process-steps>li:not(:last-child):after{content:'';position:absolute;right:-3mm;top:3.7mm;width:1.6mm;height:1.6mm;border-right:1.5px solid #168a87;border-top:1.5px solid #168a87;transform:rotate(45deg)}
html body #document .across .process-copy>b{margin-bottom:2mm}
html body #document .process-detail{border-left:1mm solid #168a87;padding:3mm 4mm;background:#f0f8f7;margin:4mm 0}
html body #document .process-detail>b{font-size:11pt;color:#103f59}
html body #document .process-detail p{font-size:10pt!important;line-height:1.42!important;margin:2mm 0 0!important;color:#345a70}
html body #document .process-controls{display:block;margin:3mm 0;border-top:1mm solid #168a87}
html body #document .process-controls>article{display:grid;grid-template-columns:33mm 1fr;gap:3mm;border:0;border-bottom:1px solid #cbdde7;padding:2mm 0}
html body #document .process-controls h3{font-size:10pt!important;line-height:1.35!important;color:#103f59;margin:0!important}
html body #document .process-controls p{font-size:10pt!important;line-height:1.4!important;color:#345a70;margin:0!important}
html body #document #readiness-outcomes .process-steps>li{padding-bottom:6mm}
html body #document #readiness-outcomes .process-copy>p{font-size:11pt!important;line-height:1.45!important}
html body #document #readiness-outcomes .process-copy>b{font-size:12pt}
html body #document .outcome-evidence{display:grid;grid-template-columns:1fr 1fr;gap:4mm;border-top:1mm solid #168a87;background:#f0f8f7;padding:4mm;margin:4mm 0}
html body #document .outcome-evidence b{font-size:11pt;color:#103f59;line-height:1.3}
html body #document .outcome-evidence p{font-size:10.5pt!important;line-height:1.45!important;color:#345a70;margin:2mm 0 0!important}
html body #document #gap-data .privacy-market{display:block!important}
html body #document #gap-data .privacy-market>div{display:grid!important;grid-template-columns:30mm 1fr;gap:4mm;padding:3mm 4mm!important}
html body #document #gap-data .privacy-market :is(p,span){font-size:10pt!important;line-height:1.4!important}
html body #document .secondary-process .process-heading{background:#106d76;padding:2.5mm 4mm}
html body #document .secondary-process.across .process-steps{padding:4mm 3mm!important;gap:3mm}
html body #document .secondary-process .process-copy>b{font-size:10.5pt}
html body #document .secondary-process .process-copy>p{font-size:9.5pt!important;line-height:1.4!important}
html body #document .milestone-schedule{list-style:none;padding:0;margin:4mm 0;border-top:1mm solid #103f59}
html body #document .milestone-schedule>li{display:grid;grid-template-columns:36mm 1fr;gap:4mm;padding:3.5mm 2mm;border-bottom:1px solid #cbdde7;break-inside:avoid}
html body #document .milestone-schedule>li:nth-child(even){background:#f0f8f7}
html body #document .schedule-date{color:#087abd;font-size:10pt;font-weight:700;line-height:1.4}
html body #document .milestone-schedule b{color:#103f59;font-size:11pt;line-height:1.3}
html body #document .milestone-schedule p{font-size:10pt!important;line-height:1.4!important;margin:1.2mm 0!important;color:#345a70}
html body #document .milestone-schedule small{font-size:8.5pt;color:#106d76;line-height:1.35}
html body #document :is(#baseline-4,#baseline-5) .change-example-grid{grid-template-columns:repeat(3,1fr)!important;gap:3mm!important}
html body #document :is(#baseline-4,#baseline-5) :is(.change-example,.change-examples){margin:3mm 0!important;padding:3mm 0!important}
html body #document :is(#baseline-4,#baseline-5) :is(.change-example-grid,.change-example-row) :is(p,span){font-size:9.5pt!important;line-height:1.4!important}
html body #document :is(#baseline-4,#baseline-5) .change-example-head h3{font-size:11pt!important;margin:1mm 0 3mm!important}
html body #document :is(#baseline-4,#baseline-5) .change-boundary{padding:2.5mm 3mm!important;margin:3mm 0!important}
html body #document #approval-operations .process-heading{padding:2.5mm 4mm;font-size:10.5pt}
html body #document #approval-operations .across .process-steps{padding:3mm!important;gap:3mm}
html body #document #approval-operations .across .process-steps>li{gap:1.5mm}
html body #document #approval-operations .across .process-copy>b{margin-bottom:1mm;font-size:10pt}
html body #document #approval-operations .process-copy>p{font-size:9.5pt!important;line-height:1.35!important}
html body #document #approval-operations .approval-cards{gap:2mm!important;margin:2mm 0!important}
html body #document #approval-operations .approval-cards>div{padding:2mm 3mm!important}
html body #document #approval-operations .approval-cards :is(p,span){font-size:9.5pt!important;line-height:1.4!important}
html body #document #baseline-26 .milestone-schedule>li{padding:2.5mm 2mm;gap:3mm}
/* Connect the retained four-step role details without duplicating their diagrams. */
html body #document .agent-profile.linear-role .agent-steps>li{position:relative;border-top:0!important;padding:2mm 0 3.5mm!important}
html body #document .agent-profile.linear-role .agent-steps>li>span{position:relative;z-index:1}
html body #document .agent-profile.linear-role .agent-steps>li:not(:last-child):before{content:'';position:absolute;left:4mm;top:10mm;bottom:-2mm;border-left:1.5px solid #90bfc8}
html body #document .agent-profile.linear-role .agent-steps>li:not(:last-child):after{content:'';position:absolute;left:3.2mm;bottom:0;width:1.6mm;height:1.6mm;border-right:1.5px solid #168a87;border-bottom:1.5px solid #168a87;transform:rotate(45deg)}
'''
