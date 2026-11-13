"""Consolidate repeated architecture prose while preserving contracts and controls."""
from copy import deepcopy

REDIRECTS={
    'SAD-GOVERNANCE':'SAD-GUARDRAILS-INPUT',
    'SAD-COMMAND-LIFECYCLE':'SAD-04',
    'SAD-INFRA':'SAD-REGIONAL',
    'RES-REGIONAL':'SAD-REGIONAL',
    'SAD-OPERATING-BOUNDARY':'SAD-08',
}


def replace_body(pages,pid,title,body,make_page):
    pages[pid]=make_page(pages[pid],pid,title,body)


def consolidate(pages,make_page,fragment):
    # Overview explains intent; detailed handover/readiness lists have one home.
    c=pages['SAD-01'].select_one('.content')
    for n in list(c.select('.sad-output-strip,.sad-readiness')):n.decompose()
    for h in list(c.select('h2')):
        if 'What AIAE hands over' in h.get_text():h.decompose()

    # Keep the application component view distinct from its business sequence.
    p=pages['SAD-POC'].select_one('.content > p:last-child')
    if p and 'MetLife supplies market rules' in p.get_text():p.decompose()
    for r in list(pages['RES-APP-FLOW'].select('tbody tr')):
        if r.find(['td','th']).get_text(strip=True)=='Feedback path':r.decompose()
    scope=pages['SAD-SCOPE'].select_one('.content')
    for n in scope.find_all(string=True):
        if 'Use the seven current PRD delivery statuses' in str(n):
            n.replace_with(str(n).replace('Use the seven current PRD delivery statuses; none alone proves implementation.','Design entries do not prove implementation.'))

    # Governance controls already live in G01-G19. Preserve the unique business
    # accountability, fair-treatment and explanation obligations with their users.
    governance=pages['SAD-GOVERNANCE']
    example=pages['SAD-CHECK-EXAMPLE'].select_one('.content')
    for group in governance.select('.sad-cards'):
        example.append(deepcopy(group))
    owner=governance.select_one('.suite-note')
    if owner:pages['SAD-GUARDRAILS-INPUT'].select_one('.content').append(deepcopy(owner))
    pages['SAD-GUARDRAILS-INPUT'].select_one('.content').append(fragment('''<aside class="suite-note"><b>Fair treatment</b><p>Check audience and routing examples, local language and accessibility for unfair exclusions. Keep insurance advice with people; a business rule needing clarification holds dependent work.</p></aside>'''))
    g19=pages['SAD-GUARDRAILS-HANDOVER']
    for note in list(g19.select('.suite-note')):
        if 'Blueprint distinction' in note.get_text():note.decompose()
    for row in g19.select('tbody tr'):
        if row.find(['td','th']).get_text(strip=True).startswith('G19'):
            row.find_all(['td','th'],recursive=False)[-1].append(' Authorised engineers retain platform change control.')

    # Explain the platform/app database boundary once, with the prerequisites
    # previously isolated on a very short, misleadingly titled command page.
    replace_body(pages,'SAD-04','Data model and database boundaries','''
<p>The interface calls a <code>systems</code> record a project; each system version identifies its requirements, designs and candidate. A workspace bounds access to its projects and data.</p>
<div class="sad-cards"><article><h2>AIAE platform</h2><p>PostgreSQL holds platform records, workflow state and command progress. Azure Blob stores file bytes; metadata records their version, checksum and readiness. The schema reference shows 13 core tables; supporting access/operations tables are not expanded.</p></article><article><h2>Generated Japan POC</h2><p>Use an independently approved database, including SQLite when suitable. Generate its schema from the agreed sources, ER model and field mappings. Its database neither replaces PostgreSQL nor copies AIAE’s internal tables.</p></article></div>
<h2>Agree before database generation</h2>
<table><thead><tr><th>Prerequisite</th><th>Required decision</th></tr></thead><tbody>
<tr><th>Source and field mapping</th><td>Owner, purpose, source/target field, type, validation, transformation and missing-value handling.</td></tr>
<tr><th>ER model and migration</th><td>Keys, relationships, uniqueness, required fields and schema version. Resolve gaps before generation.</td></tr>
<tr><th>Database location</th><td>Approved SQLite path or separate database; test-data load/reset, persistence and handover instructions.</td></tr>
</tbody></table>''',make_page)
    # Retention authority belongs to the access/data owner; recovery to operations.
    for li in pages['SAD-CONTROLS'].select('.sad-steps li'):
        if 'Apply retention to every copy' in li.get_text():
            li.select_one('p').append(' Honour holds; a named MetLife data owner authorises deletion.')
    for note in list(pages['SAD-DATA-INTEGRITY'].select('.content p')):
        if note.get_text(' ',strip=True).startswith('Migration 20261111_17:'):note.decompose()
    for r in list(pages['SAD-DATA-INTEGRITY'].select('tbody tr')):
        if r.find(['td','th']).get_text(strip=True) in ['Retention and withdrawal','Restore consistency']:r.decompose()
    for row in pages['SAD-OPS'].select('tbody tr'):
        if row.find(['td','th']).get_text(strip=True)=='Database or object storage fails':
            cells=row.find_all(['td','th'],recursive=False)
            cells[1].clear();cells[1].append('Do not publish incomplete outputs. Restore database and files from matching recovery points; verify referenced objects, frozen candidates and permitted work, then reconcile pending operations.')
            if len(cells)>2:cells[2].string='Ready-object checksums, missing-object report, approved holds/permissions and measured recovery outcome.'

    # One deployment view replaces four overlapping environment narratives.
    replace_body(pages,'SAD-REGIONAL','Development topology and deployment boundary','''
<p>MetLife manages one approved development environment for AIAE and its isolated generated Japan POC. This is not a regional rollout commitment.</p>
<table><thead><tr><th>Architecture area</th><th>Required boundary</th></tr></thead><tbody>
<tr><th>AIAE runtime</th><td>Workspace, API and workers use approved PostgreSQL, object storage, secrets and command-queue services. Record configuration, versions, service owners and permissions.</td></tr>
<tr><th>Japan application</th><td>Use its own runtime, database, files and credentials. Keep source packages separate from runtime data and secrets; never inherit platform administration rights.</td></tr>
<tr><th>Project and data isolation</th><td>Authorise every read, write, download and job. Separate project/workflow state, logs, backups and secrets; a frontend region selector is insufficient. Do not move customer data or credentials across regions.</td></tr>
<tr><th>Install and verify</th><td>Use approved package/image routes, two repositories and controlled pipelines. Verify startup, access/isolation, approved connections or mocks and backup/restore before dependent use.</td></tr>
<tr><th>Capacity and operations</th><td>MetLife agrees hosting, model-processing route, capacity, quotas, DNS/TLS, logs, backup/retention and named restore owners. Estimate both runtimes using the technical cost method; no future-market onboarding target applies.</td></tr>
<tr><th>Delivery limit</th><td>Approved supplied APIs are in scope; use mocks when unavailable. Development diagnostics only. Production deployment/monitoring and additional-market installations remain excluded.</td></tr>
</tbody></table>
<aside class="suite-note"><b>Ownership and funding remain open</b><p>Calvin coordinates hosting, service owners, topology, stack, API routes and MetIQ deployments. Approved versions, endpoints and activation require recorded decisions. Calvin and Priscilla obtain the accountable technical owner and POC DPC/funding route through MetLife. The 11 November Tech Connect escalation to Piyush is not resolution; business document ownership cannot close it.</p></aside>''',make_page)

    # Review and human-edited-code recovery belong together, rather than being
    # described in the version ledger and again on a standalone review card.
    versions=pages['SAD-VERSIONS'];review=pages['SAD-POC-REVIEW']
    human_heading=versions.select_one('h2');human_steps=versions.select_one('.sad-steps')
    moved_heading=human_heading.extract() if human_heading else None
    moved_steps=human_steps.extract() if human_steps else None
    replace_body(pages,'SAD-POC-REVIEW','Code review and human changes','''
<p>Use the authorised workspace, project and workflow. Review the exact baseline and candidate before the permitted next action.</p>
<ol class="sad-steps"><li><span>01</span><div><h2>Compare the change</h2><p>Show added, changed and deleted files and lines, linked to requirements and actual test results.</p></div></li><li><span>02</span><div><h2>Record the review</h2><p>Save the authorised reviewer’s decision against both versions. Changed inputs invalidate stale reviews. Viewing or accepting a diff does not merge or deploy code.</p></div></li></ol>''',make_page)
    c=pages['SAD-POC-REVIEW'].select_one('.content')
    if moved_heading:c.append(moved_heading)
    if moved_steps:c.append(moved_steps)
    versions.h1.string='Build and version identity'

    # Package ownership and independent operation form one handover contract.
    replace_body(pages,'SAD-08','Handover and independent operation','''
<p>Identify each package, receiving owner and unresolved items. Deliver the AIAE platform and generated Japan POC as separate versioned packages.</p>
<table><thead><tr><th>AIAE supplies</th><th>MetLife verifies</th></tr></thead><tbody>
<tr><th>Source and configuration</th><td>Source, pinned build/dependencies, image digest where used, templates, migrations, configuration placeholders, API contracts/mocks and fixtures identify the delivered version.</td></tr>
<tr><th>Design and results</th><td>Requirements, screens, ER model, mappings, actual checks, defects and known gaps match the request. Keep passed, failed, untested and draft-only work distinguishable. Supporting notes enable required MetLife reviews.</td></tr>
<tr><th>Operation and access</th><td>Runbooks cover setup, start, checks, data load/reset, stop, backup and restore. Named owners receive repository and administration access; operation needs no vendor-only credentials or Addlly-hosted services.</td></tr>
<tr><th>Open dependencies</th><td>Record missing files, services, permissions and ownership with actions. Return findings to AIAE for agreed corrections within POC scope.</td></tr>
</tbody></table>
<ol class="sad-steps"><li><span>01</span><div><h2>Review business behaviour</h2><p>MetLife compares expected and actual results for the agreed request.</p></div></li><li><span>02</span><div><h2>Demonstrate independent receipt</h2><p>The receiving team builds and starts the package, repeats checks, reviews a diff and completes a change without vendor intervention. Rehearse backup/restore.</p></div></li><li><span>03</span><div><h2>Record the decision</h2><p>MetLife records Approved or Not approved for the exact package, with findings and follow-up. AIAE records the returned result without self-acceptance.</p></div></li></ol>
<aside class="suite-note"><b>MetLife after handover</b><p>MetLife owns formal QA/UAT, further development beyond POC scope, required approvals, production integration/release, maintenance and operations. Repeatable POC checks do not establish production readiness or live conversion uplift.</p></aside>''',make_page)
    # Field explanations are reference detail, not a second scope narrative.
    pages['SAD-DB-FIELDS'].select_one('.content > p').string='Selected fields identify each project and source version.'
    pages['SAD-DB-RUN-FIELDS'].select_one('.content > p').string='These records connect recoverable engineering work to an identified code version.'

    for pid in REDIRECTS:del pages[pid]
    for old,target in REDIRECTS.items():
        pages[target].select_one('.content').append(fragment('<span id="'+old+'" class="sa-retired-anchor" aria-hidden="true"></span>'))
    return REDIRECTS
