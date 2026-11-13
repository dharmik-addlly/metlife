"""Refine the current approved-scope publication; never rebuild historic content.

Run once against the current master, then enterprise_content_flow.cjs and
finalize_balanced_master.py. External decisions deliberately remain unrecorded.
"""
from copy import deepcopy
from html import escape
from pathlib import Path
import json
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / 'AIAE_Master_Sign_Off.html'


def table(headers, rows):
    return '<table class="suite-table enterprise-table"><thead><tr>' + ''.join(
        '<th scope="col">'+escape(h)+'</th>' for h in headers
    ) + '</tr></thead><tbody>' + ''.join(
        '<tr><th scope="row">'+row[0]+'</th>'+''.join('<td>'+v+'</td>' for v in row[1:])+'</tr>' for row in rows
    ) + '</tbody></table>'


def note(title, text, tone='blue'):
    return f'<aside class="enterprise-note enterprise-{tone}"><strong>{title}</strong><p>{text}</p></aside>'


def flow(steps, label):
    return '<ol class="enterprise-flow" aria-label="'+label+'">'+''.join(
        f'<li><b>{i:02}</b><div><h2>{title}</h2><p>{body}</p></div></li>' for i,(title,body) in enumerate(steps,1)
    )+'</ol>'


def refine():
    soup = BeautifulSoup(PATH.read_text(), 'html.parser')
    if soup.find('style', id='enterprise-refinement-style'):
        raise SystemExit('Enterprise refinement already applied; edit the current publication directly.')
    before = len(soup.select('main > section.page'))
    edits = []

    def fragment(text): return BeautifulSoup(text, 'html.parser')
    def node(ident):
        found=soup.find(id=ident)
        if found is None: raise ValueError(ident)
        return found
    def replace_text(old, new):
        count=0
        for text in list(soup.find_all(string=lambda t: t and old in t and t.parent.name not in ['style','script'])):
            text.replace_with(str(text).replace(old,new)); count+=1
        if count: edits.append({'replacement':old,'instances':count})
    def replace_body(ident, title, html):
        p=node(ident); container=p.select_one('.content')
        if container:
            kicker=container.select_one('.td-kicker,.sa-kicker,.bc-kicker,.blueprint-page-kicker')
            keep=deepcopy(kicker) if kicker else None
            # Keep incoming bookmarks when replacing an entire authored topic.
            aliases=[a.get('id') for a in container.select('[id]')]
            container.clear()
            if keep:container.append(keep)
            container.append(fragment('<h1>'+title+'</h1>'+html))
            p['class']=list(dict.fromkeys(p.get('class',[])+['enterprise-page']))
        else:
            aliases=[a.get('id') for a in p.select('[id]')]
            p.clear();p.append(fragment('<h2 class="layout-topic-title">'+title+'</h2>'+html))
        for alias in aliases:
            if soup.find(id=alias) is None:
                p.append(fragment(f'<span class="layout-section-anchor" id="{escape(alias)}"></span>'))
        edits.append({'rewritten':ident,'title':title})
    def delete_topic(ident, target):
        old=node(ident); destination=node(target)
        aliases=[ident]+[a['id'] for a in old.select('[id]')]
        old.decompose()
        for alias in aliases:
            if soup.find(id=alias) is None:destination.append(fragment(f'<span class="layout-section-anchor" id="{escape(alias)}"></span>'))

    # One API boundary throughout: authorised development connections or explicit mocks.
    replacements = {
        'business-system connections remain mocked in this POC.':'connect only when the contract, access, permitted operations and test data are approved. Otherwise generate and test an explicit mock adapter. Record connected, mocked and untested paths separately.',
        'Mocks and synthetic test data only':'Approved APIs or explicit mocks; approved non-production/synthetic test data only',
        'mapping + mock contract → data patch':'mapping + approved API/mock contract → data patch',
        'migrations or mock adapters against a versioned mapping.':'migrations or approved API/mock adapters against a versioned mapping.',
        'source fields, target fields and mock interface contract.':'source fields, target fields and the approved API or mock contract.',
        'data changes and mock contract results':'data changes and separately labelled connected/mock contract results',
        'Use approved test data and mock market interfaces.':'Use approved non-production/synthetic test data and authorised supplied APIs; use explicit mocks when contract or access is unavailable.',
        'Block host metadata and live market endpoints.':'Block host metadata, production destinations and unapproved endpoints. Permit only the approved development API/model routes.',
        'Implementation baseline: the development environment is the development environment.':'Required execution design:',
        'AKS Job control · rule-based':'AKS build/test Jobs and reviewer-workload control · rule-based',
        'Launch the permitted isolated job with its own database, approved test data and mock endpoints.':'Start a restricted reviewer-facing AKS workload with separate credentials, its own database, approved test data and authorised APIs or explicit mocks. Build/test Jobs remain transient.',
        'platform services, isolated POC jobs and diagnostics.':'platform services, transient build/test Jobs, restricted reviewer workloads and development diagnostics.',
        'Extend planned Japan checks with one minor end-to-end generated-code change, simulation, ten-task benchmark and selected security/load/restore cases.':'Extend planned Japan checks with one minor end-to-end generated-code change, simulation-feature qualification, ten-task benchmark and selected security/load/restore cases. The agreed business-process improvement demonstration follows review and handover; it is a separate activity.',
        'Run unit/automated checks; MetLife logs pass/fail/untested across 58 cases and decides.':'Run development checks and log the 58-case results. Formal MetLife QA/UAT and acceptance follow handover.',
    }
    for a,b in replacements.items():replace_text(a,b)

    # Remove duplicated, non-informative headings and numbered badges.
    for page in soup.select('main > section.page'):
        for heading in page.select('.blueprint-section-heading'):
            badges=heading.select('.blueprint-section-index,.infra-section-number')
            if len(badges)>1 and badges[0].get_text(strip=True)==badges[1].get_text(strip=True):badges[1].decompose()
    runtime=node('TDD-EXECUTION-LIFECYCLE')
    for p in list(runtime.find_all('p',recursive=False)):
        if 'Build/test runs use AKS Jobs' in p.get_text():p.decompose()

    # Clear business evidence, without claiming a supplied or signed baseline.
    replace_body('BRD-REGIONAL','Agree the Japan POC reference',
        '<p class="bc-intro">Agree the reference and comparison rules before generation. This page defines the required baseline; it does not assert that MetLife has supplied or approved it.</p>'
        +table(['Baseline asset','What MetLife records'],[
            ('Cleaned Japan requirements','Document/version and owner; applicable journeys, channels, business rules and permitted data.'),
            ('Existing Japan POC','Repository/release or other approved reference; behaviour and governance evidence. Match agreed features and outcomes; an exact UI copy is not required.'),
            ('All 58 original UAT cases','Original IDs, expected outcomes and approved fixtures. Preserve every case; record applicability and the reason for any exclusion.'),
            ('Comparison decisions','Permitted differences, mandatory checks and thresholds; authoritative Japanese wording/disclosures; qualified Japanese reviewer and deputy.'),
            ('Consent and supplied scores','Confirm the reference consent-field meaning and the permitted score input. Record approved differences where Japan calculates scores but AIAE consumes existing model outputs unchanged.'),
        ])
        +note('Approval record · not recorded','Agnisha coordinates Japan Business and QA agreement; Priscilla confirms product interpretation. Record actual asset versions, named decision owners, decision/evidence and date. Missing inputs hold the affected build or comparison.', 'amber'))
    replace_text('Use the findings as evidence for the build decision.','Use the findings as evidence for the build decision. The questions below are an assessment plan, not validated findings about Japan’s current operation.')

    # Canonical distinction: workflow phase, submitted command, separate code-change run.
    replace_body('TDD-UI','Run status and workspace behaviour',
        '<p>Use the saved API status. Workflow phase and code-change state are separate fields; neither is a substitute for a submitted command’s status.</p>'
        +table(['Record','Current lifecycle contract'],[
            ('Engineering workflow','Requirements → Design → Plan → Build → Test/review → Handover. Checkpoints may remain open while a submitted command has finished waiting for human input.'),
            ('Durable command · agent_runs','queued → running → completed, failed, cancelled or waiting_human. These are the current stored/API status values. A browser reconnect reads this record; it does not submit work again.'),
            ('Human response','waiting_human ends that command’s delivery stream. An authorised answer/decision submits a <strong>new command ID</strong> against the same scoped workflow checkpoint. Recheck the current version, question/output identity and reviewer authority.'),
            ('Code change · code_runs','Separate state field: created/planning → awaiting_plan_approval → workspace_ready/coding → checks/review → awaiting_review_approval → delivery readiness → completed. blocked, paused, stuck, failed and cancelled remain explicit code-run states.'),
            ('Cancellation','cancel_requested_at records intent on an agent run; it is not a new stored agent-run status. Show “Cancellation pending” until stop is confirmed; record cancelled only after confirmation.'),
        ])
        +note('UI labels and compatibility','“Validating” is progress text; “Blocked” is a workflow hold; “Succeeded” displays stored completed. Do not add these as agent-run enum values without an approved API/database migration. A code-run completed state proves its bounded code task, not MetLife UAT acceptance.'))
    # Remove the old continuation rows for the replaced logical topic.
    p=node('TDD-layout-04-TDD-07-4')
    for topic in list(p.select('.layout-topic')):
        h=topic.select_one('.layout-topic-title')
        if h and h.get_text().startswith('Run status and workspace behaviour'):topic.decompose()

    # A database transaction cannot serialize an external filesystem writer.
    replace_body('TDD-06','Repository ownership and stale changes',
        '<p>Revise AIAE-generated code from a reviewed baseline, including intervening human edits. Unrelated application source remains outside this boundary.</p>'
        +table(['Bind before writing','Required value/check'],[
            ('Repository and scope','Repository, branch, base commit, assigned worktree and allowed paths. Reject traversal and symlink escapes.'),
            ('File preconditions','Operation/path, expected old hash or absence, proposed new hash, current commit and dirty-file hashes. Creating a file fails if it now exists.'),
            ('Context and checks','Requirement/design/plan hashes; protected cases and fixture hashes; candidate tree hash. A result from another tree cannot authorise this one.'),
        ])
        +flow([
            ('Reserve the writer','Use a fenced writer lease for the assigned worktree and serialize AIAE writes. Record the expected baseline in the database; a database transaction does not lock Git or human file edits.'),
            ('Recheck and apply','Under the write guard, recheck commit and affected-file hashes, apply the bounded patch and verify the resulting hashes. Recheck lease authority before publishing the candidate. If exclusive access or preconditions cannot be established, stop.'),
            ('Resolve conflicts and verify','Preserve human work and the proposed patch. Never reset, stash or overwrite it automatically. After an owner-approved rebase/replan, refresh affected context and rerun checks on the exact resulting tree.'),
        ],'Safe generated-code update')
        +note('Required verification','Edit a file after plan approval, race two writers and expire a lease during a patch. Each must stop or reconcile without losing human edits or publishing an unverified candidate. This is a required design and test, not a claim of implemented filesystem atomicity.'))

    # Logical concepts are mapped to current declarations instead of fictional physical tables.
    replace_body('TDD-SCHEMA','Platform data · current physical records',
        '<p>Physical names below come from the current backend declarations. They identify storage responsibilities; declarations alone do not prove deployed migrations or working features.</p>'
        +table(['Logical concept','Current physical records / required binding'],[
            ('Workspace, user and access','<code>workspaces</code>, <code>users</code>, <code>access_assignments</code>. Resolve active scope/authority server-side; do not assume a separate memberships table exists.'),
            ('Project and version','<code>systems</code>, <code>system_versions</code>, <code>work_items</code>. Keep project/version ownership and dependency identity across generated work.'),
            ('Sources and saved outputs','<code>artifacts</code>, <code>artifact_objects</code>, <code>source_categories</code>. Bind source/output revision, scope, object location/hash and readiness. “Saved output” is a logical term, not a new table.'),
            ('Conversation and provenance','<code>conversations</code>, <code>messages</code>, <code>evidence_links</code>. Preserve source/message and output relationships without exposing another project’s evidence.'),
            ('Requirements and expected cases','Versioned artifacts and linked evidence represent these logical records. Any normalised requirement/case tables need an explicit migration; their names are not claimed as current physical tables.'),
        ])
        +note('Migration rule','Bhagat coordinates a field-by-field mapping and compatibility review before schema changes. Reuse current declarations; add only approved gaps. Record migration version, backfill, indexes/constraints, rollback and executable verification.'))
    replace_body('TDD-SCHEMA-EXECUTION','Execution and evidence · physical mapping',
        '<p>Use the existing physical records below. Earlier shorthand such as run_events, operations, review_plans, evaluation_specs and code_candidates describes concepts, not additional implemented tables.</p>'
        +table(['Logical concept','Current physical records / qualification needed'],[
            ('Command and saved progress','<code>agent_runs</code> + <code>agent_run_events</code>; bind system/version, ordered sequence, actor, lease and idempotency key.'),
            ('Agent/tool execution','<code>executions</code> + <code>execution_operations</code>; retain model/tool identity, operation key, outcome and reconciliation of uncertain effects.'),
            ('Review plan and decision','<code>approvals</code>, <code>approval_inputs</code>, <code>access_assignments</code>, <code>code_review_packages</code>. Versioned review-plan configuration must map explicitly to these records; add a migration only if existing structures cannot express it.'),
            ('Evaluation definition and result','Versioned check specifications in artifacts; <code>test_runs</code>, <code>test_results</code>, <code>code_check_requirements</code>, <code>code_check_results</code>. Bind check/case, mandatory status, candidate/fixture hashes and actual result.'),
            ('Code candidate and manifest','<code>code_runs</code>, <code>code_run_events</code>, <code>code_file_changes</code>, <code>delivery_candidates</code>. Manifest artifacts bind exact tree/image, outputs, reviews and results.'),
            ('Audit history','<code>audit_events</code>; append scoped actor, action, target, outcome, time and safe correlation metadata. Apply approved retention and access rules.'),
        ])
        +note('Evidence before deployment','Verify foreign-key scope, stale-write rejection, event ordering, duplicate submission, migration compatibility and restore on the target development database. Do not claim a logical mapping proves these checks passed.'))

    # Consolidate repeated design/dependency narratives into records with actual closure criteria.
    replace_body('TDD-DECISIONS','Technical choices to qualify',
        '<p>These choices remain proposed until the responsible domain owner records an agreement and the affected implementation is verified.</p>'
        +table(['Design choice','Owner and closure evidence'],[
            ('Versioned outputs and workspace state','AIAE Engineering + frontend/API: schema/identity bindings, saved progress, compatible release/rollback and stale-output rejection.'),
            ('Database, files and lifecycle','AIAE + MetLife Data/Platform/Records: approved POC database limits, controlled migrations, verified Blob publication, source withdrawal, authorised deletion and recovery.'),
            ('Queue and external effects','AIAE + destination owner: fenced worker claims, bounded retries and operation reconciliation. Prove no repeated side effect after an uncertain response.'),
            ('Code and delivery adapters','AIAE + repository/DevSecOps owners: generated-file ownership, guarded patches, permitted Git/pipeline operations and exact-candidate readiness evidence.'),
            ('Reviews and handover','AIAE + project/QA/receiving owners: required/optional review configuration, returned results, separate platform/POC manifests and independent-operation exercise.'),
            ('Model, tools and limits','AIAE + MetIQ/Platform/Security: qualified model/tool contracts, policy enforcement, numeric runtime profile, denial cases and complete cancellation.'),
        ])+note('Decision fields','Chosen option, rationale, actual decision owner/deputy, date, affected contract/version and evidence. Reopen when those inputs change. Document coordinators do not replace domain approval authority.'))
    replace_body('RES-DECISIONS','Decisions needed from MetLife',
        '<p>All items below remain unrecorded in the supplied material. Coordinators obtain decisions; the named MetLife domain authority makes them. No date, approval or test result is inferred.</p>'
        +table(['Decision / coordinator','Required owner, evidence and due gate'],[
            ('Japan baseline · Agnisha / Priscilla','Japan Business + QA: actual requirements/reference/58-case versions, applicability, permitted differences, authoritative Japanese reviewer and consent/score mapping. Agree before the affected build or comparison.'),
            ('Acceptance and measurement · Agnisha / Priscilla','Business + QA: mandatory checks/thresholds, language rubric, simulation criteria and time-to-build Yes/No with comparable start/stop rules. Agree before UAT or a pass/fail claim.'),
            ('Three product removals · Priscilla','Business owner: record agreement or disagreement with Priscilla’s recorded removals, reasons and impacts. Resolve before affected scope is baselined.'),
            ('Access and data · Calvin / Bhagat','Security + Data/Privacy: approve local development identities/roles, permitted fields and source use, sensitive-data detector/test pack, region and isolation. Agree before access or data processing; SSO remains excluded.'),
            ('Services and toolchain · Calvin','MetIQ/Platform/Engineering + service owners: qualify actual routes/grants, approved packages/images and API contracts, permitted operations and deployment topology. Agree before the dependent connection or execution.'),
            ('Operating limits and records · Calvin / Bhagat','Platform + Records/Data/Operations: capacity, quotas, time/data-loss recovery targets, retention/holds, backup and deletion policy. Qualify before readiness claims.'),
            ('Delivery capacity and funding · delivery coordinator','MetLife delivery sponsor: name engineering/reviewer/service capacity, technical owner, funding/cost route, holiday cover and supported review windows. Approve or reforecast the proposed dates; no confirmed capacity is supplied.'),
            ('Receipt and support · delivery coordinator','MetLife receiving owner: name independent operator/deputy, service/licence access, receipt criteria, correction terms and support window. Agree before handover.'),
            ('Optional adapter automation · Bhagat','Repository/process owners: decide two-way Boards updates, automated merges and conditional PR operations. Keep optional automation disabled until authorised; required development deployment still needs a qualified route.'),
        ])+note('Record closure, not an intention','Store the actual decision, owner/date and evidence reference in MetLife’s existing record. A ticket closure is not proof that access works; test the permitted and denied paths. Missing decisions hold only their dependent work.','amber'))
    replace_body('TDD-DEPENDENCIES','Engineering prerequisites and proof',
        '<p>One qualification record per dependency: actual owner/deputy, contract/version, affected task, due gate, current status and closure evidence. None of the checks below is claimed complete by this document.</p>'
        +table(['Dependency','Evidence required before the path is enabled'],[
            ('MetIQ and supplied APIs','Approved route/identity, request/response or batch contract, mappings and allowed operations. Exercise success, invalid input, denied access, timeout and unavailable results. Distinguish connected/mock/untested.'),
            ('Blob and platform database','Verified upload/download, interrupted-write recovery, schema/constraint compatibility, authorised deletion and restore of identified versions.'),
            ('Generation and POC database','Qualified templates/toolchain; start a complete candidate. Verify mapped schema, persistence, restart and invalid-data handling on the approved engine.'),
            ('Queue and tools','Concurrent claims, stale lease rejection, duplicate requests and uncertain tool effects. Record resolved destination state before retry.'),
            ('Generated-code execution','Restricted identity/filesystem/network, resource limits and process-tree cancellation. Distinguish transient build/test Jobs from persistent reviewer workloads.'),
            ('Versioned stages and reviews','Validate stage schemas and dependency hashes. Demonstrate required/optional gates, actual returned decisions, revoked authority and stale-result rejection.'),
            ('Git, pipeline and deployment','Approved operations, dirty/conflicting revision handling, immutable images and deployment/compatible rollback. Retain protected human merges and enterprise authority.'),
            ('Workspace transport and access','Approved origins/TLS, browser/preview isolation, project-scoped reads/writes/downloads, reconnect and negative permissions.'),
            ('Operating profile and records','Enforced quotas/deadlines after retry/restart; approved retention/holds; demonstrated backup, restore and authorised deletion.'),
            ('Japan validation inputs','Official reference, original cases, permitted fixtures, language rules and protected expected outcomes supplied and versioned. Unavailable inputs leave affected checks untested.'),
        ]))
    for old in ['TDD-DEPENDENCIES-RUNTIME','TDD-DEPENDENCIES-DELIVERY','TDD-DEPENDENCIES-OPERATING']:
        # Continuation fragments must be removed too; the semantic reflow follows.
        topic=node(old);title=topic.h2.get_text(' ',strip=True)
        for article in list(soup.select('.layout-topic')):
            h=article.select_one('.layout-topic-title')
            if h and h.get_text(' ',strip=True).removesuffix(' · continued')==title:
                if article is not topic:article.decompose()
        delete_topic(old,'TDD-DEPENDENCIES')
    # Remove continuation fragments of the old dependency/confirmation text.
    for title in ['Development prerequisites · inputs and build','Required confirmations and assumptions']:
        for article in list(soup.select('.layout-topic')):
            h=article.select_one('.layout-topic-title')
            if h and h.get_text(' ',strip=True).removesuffix(' · continued')==title and article.get('id')!='TDD-DEPENDENCIES':
                for alias in [article.get('id')]+[x['id'] for x in article.select('[id]')]:
                    if alias and not soup.find(id=alias).get('data-enterprise-alias'):
                        a=soup.new_tag('span',id=alias,attrs={'class':'layout-section-anchor','data-enterprise-alias':'true'})
                        article.attrs.pop('id',None)
                        existing=article.find(id=alias)
                        if existing:existing.attrs.pop('id',None)
                        node('RES-DECISIONS').append(a)
                article.decompose()
    replace_body('TDD-PENDING','Readiness, receipt and acceptance',
        table(['Gate','What closes it'],[
            ('Development candidate ready','Applicable mandatory development checks passed on the exact candidate; required stage decisions returned; failures, untested work and limits remain visible.'),
            ('Package received','Named MetLife operator checks the separate platform and POC manifests, hashes, clean setup and agreed independent-operation exercise. Record receipt and unresolved items; receipt is not formal acceptance.'),
            ('Formal MetLife acceptance','MetLife QA/Business reviews the agreed Japan baseline, all 58 original case dispositions and applicable additional platform checks. Record Approved or Not approved with evidence and date.'),
            ('After review and handover','Run the separate Japan result-upload/recommendation demonstration. An approved application change requires diff, protected replay and a recorded decision; it cannot modify AIAE itself.'),
        ])+note('Evidence record','Case/check, owner, candidate/context/fixture/config versions, expected and actual result, Passed / Failed / Untested, reason, evidence, defect/retest and decision. Blocked/not-run checks count as untested in the 58-case report. Plans and historic tracker labels are not execution evidence.'))
    # The old continuation of readiness requirements is subsumed by the gate record.
    for article in list(soup.select('.layout-topic')):
        h=article.select_one('.layout-topic-title')
        if h and h.get_text(' ',strip=True)=='Delivery readiness requirements · continued':article.decompose()

    # Consolidated simulation register: retain all eight proposals and pass/stop details.
    first=node('RES-OCASES')
    intro=first.select_one('.content > p:not(.td-kicker)')
    if intro:intro.string='Use approved Japan synthetic fixtures and the agreed virtual clock. Sample sizes, follow-up windows and repetitions are proposed protocol settings until Business/QA approve them; they are not acceptance evidence.'
    replace_text('For an approved replay, keep the proposed 70% exploration / 30% protected evaluation split and 30 eligible examples per selected case.','For an approved replay, Business/QA must confirm the proposed 70% exploration / 30% protected split, 30 eligible examples per selected case and 60-day virtual window, or record a justified alternative. These are design proposals, not agreed success thresholds.')
    replace_text('Propose queue/routing repair; compare overdue count and median/p95 wait.','After checking consent and qualifying intent, propose queue/routing repair; compare overdue count and median/p95 wait.')
    replace_text('Compare replies, unsubscribe counts and contact caps.','Propose a longer permitted interval when supported; compare replies, unsubscribe counts and contact caps.')
    replace_text('Use an approved synthetic business report and permitted content alternatives.','Use an approved synthetic business report as evidence for a content proposal and permitted alternatives.')
    target=node('TDD-REPLAY-CASES-2').select_one('.content')
    for ident in ['TDD-SIMULATION-CASES','TDD-SIMULATION-CASES-2']:
        old=soup.find(id=ident)
        if old:old.attrs.pop('id',None)
        target.append(fragment(f'<span class="layout-section-anchor" id="{ident}"></span>'))
    node('TDD-REPLAY-CASES-2').select_one('.content').append(fragment(note('Decide and preserve','Rank proposals by impact, effort and cost with assumptions. A human accepts or rejects the recommendation. For an approved change, show the frontend diff and paired replay on the same fixtures; keep or restore the baseline on regression. Controlled development CI/CD only.')))
    redundant=soup.select('main > section.page')
    for page in list(redundant):
        if page.select_one('.content > h1') and page.select_one('.content > h1').get_text(strip=True)=='Japan-data simulation cases':page.decompose()

    # Concrete upload contract: minimal proposed mapping, not invented business outcomes.
    new=deepcopy(node('TDD-IMPROVEMENT-FLOW'))
    new['id']='TDD-SIMULATION-INPUTS'
    for el in new.select('[id]'):el.attrs.pop('id',None)
    node('TDD-IMPROVEMENT-FLOW').insert_after(new)
    replace_body('TDD-SIMULATION-INPUTS','Business and technical result uploads',
        '<p><strong>Proposed input mapping · owner confirmation required.</strong> MetLife Data/QA supplies an approved example of each pack. Map its agreed file format to the fields below; do not assume a particular spreadsheet layout or infer missing results.</p>'
        +table(['Pack','Required mapping and validation'],[
            ('Shared identity','Pack/schema version, source/owner, project and Japan baseline version, handed-over candidate/tree hash, fixture-set version/hash, run/time window and test mode. Both packs must identify the same candidate/cohort or an explicitly approved comparison.'),
            ('Business results','Approved pseudonymous lead/case join key, stage/event and virtual timestamp, recorded outcome and any supplied score reference needed for the selected case. Include the relevant consent/ownership context; never infer permission from a missing field.'),
            ('Technical results','Check/case ID, expected and actual result, Passed / Failed / Untested, evidence reference and run/candidate binding. Preserve not-run/blocked reasons; do not convert missing results into passes.'),
            ('Permitted join','Use agreed pseudonymous fixture/case keys; no real customer identifiers. Check duplicates, unmatched keys, missing periods and denominators before a paired comparison.'),
            ('Invalid or mismatched input','Return field/row-level errors and a safe explanation. Hold analysis for incompatible schema/candidate/cohort or unapproved data; incomplete but permitted evidence remains explicitly inconclusive.'),
        ])
        +flow([('Confirm','Data/QA approves examples, mappings, required fields and permitted data.'),('Validate','AIAE checks identity, schema, completeness and matching evidence.'),('Recommend','Return supporting records, limitations and impact/effort/cost; wait for human decision.')],'Uploaded result contract')
        +note('Acceptance','Demonstrate valid packs, missing fields, duplicate/unmatched keys, stale candidate and denied data. A rejected upload preserves the handed-over baseline; no application or AIAE platform change occurs.'))

    # Add the actual business exception flow where the architecture currently lists it.
    replace_body('RES-APP-FLOW','Generated Japan application flow',
        '<p>Validate the agreed Japan behaviours through approved fixtures and API contracts. This is the generated application’s business flow; AIAE’s engineering workflow is separate.</p>'
        +flow([
            ('Capture and confirm','Agent-led/approved entry → validate fields, identity, duplicates, source, consent and responsible owner. Unknown identity or permission routes to a human hold.'),
            ('Qualify and route','Consume the approved existing score/propensity result unchanged. Missing/disputed results follow the agreed human decision rule; preserve the sharing/servicing agent.'),
            ('Engage and hand off','Apply agreed eligibility and contact controls; prepare draft/next action and advisor brief. Required human review precedes the affected action. No live customer message is sent.'),
            ('Record the outcome','Sale/application or non-sale → permitted post-sale support, nurture, revival, hold or retirement. Record source, owner and test outcome; report missing evidence.'),
        ],'Generated Japan business flow')
        +table(['Exception / decision','Required route'],[
            ('Consent withdrawn while queued','Suppress the pending contact/action, retain withdrawal evidence and recheck permission before any later route.'),
            ('Duplicate or uncertain ownership','Hold the conflicting handoff; a person confirms identity/owner. Do not create a second competing assignment.'),
            ('Dormant or unresponsive lead','Use agreed wait/eligibility and revival rules; suppressed or ineligible records remain held/retired. Changed priorities need a human-approved rule/content change.'),
        ])+note('Reference differences','The Japan baseline determines applicable behaviour and permitted differences. Existing Japan score generation and unusual consent flags require explicit mapping; they are not silently copied into AIAE.'))

    # Delivery forecasts and simulation timing cannot imply confirmed capacity or acceptance.
    replace_text('Pre-development · AIAE handover target 31 December 2026. Development has not started.','Documentation baseline · proposed AIAE handover target 31 December 2026. No development-start or capacity evidence was supplied for this review.')
    replace_text('Development has not started.','No development-start evidence is recorded in this document.')
    node('TDD-SETUP-READINESS').select_one('.content').append(fragment(note('Forecast, not a commitment','The proposed milestones require named engineering capacity, service availability, reviewer/deputy cover and the critical-path dependencies. The delivery sponsor must approve that basis or reforecast. The post-handover simulation date remains to be agreed.','amber')))
    # Remove the standalone 47-word security-gate continuation through later semantic reflow.
    # Replace repeated generic H1s during that reflow, retaining each actual topic title.

    style=soup.new_tag('style',id='enterprise-refinement-style')
    style.string=Path(__file__).with_name('enterprise_refinement.css').read_text()
    soup.head.append(style)
    PATH.write_text(str(soup))
    report={'before_pages':before,'edited_topics_and_phrases':edits,'external_decisions':'Unrecorded; no approvals or execution results manufactured.'}
    (ROOT/'AIAE_Enterprise_Refinement_Changes.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Editorial fixes applied:',len(edits))


if __name__=='__main__':refine()
