"""Keep both editions focused on AIAE delivery and Japan-generated POC validation."""
from bs4 import BeautifulSoup
from html import escape

FOCUS = 'Build the AIAE Lead Management POC and validate it by using AIAE to generate the Japan lead-management POC from cleaned, agreed Japan requirements.'

def apply_lead_management_focus(soup):
    changed = set()
    def page(id, title, intro, rows):
        section = soup.find(id=id)
        if not section: return
        c = section.select_one('.content')
        markup = '<h1>'+escape(title)+'</h1><div class="blueprint-detail"><p>'+escape(intro)+'</p><table class="completion-table cols-2"><thead><tr><th scope="col">Topic</th><th scope="col">Requirement and evidence</th></tr></thead><tbody>'
        markup += ''.join('<tr><td>'+escape(a)+'</td><td>'+escape(b)+'</td></tr>' for a,b in rows)
        markup += '</tbody></table></div>'
        new = BeautifulSoup(markup, 'html.parser')
        if str(c.decode_contents()) != str(new): changed.add(id)
        c.clear(); c.append(new)
    def first_p(id, text):
        section=soup.find(id=id)
        if section:
            node=section.select_one('.content > p, .content .sad-lead')
            if node and node.get_text()!=text: node.string=text; changed.add(id)
    def feature(old, new, description, acceptance):
        for node in soup.select('[data-feature]'):
            if node.get('data-feature') not in (old,new): continue
            node['data-feature']=new
            node['aria-label']=new+': '+node['data-delivery-status']
            heading=node.find('h3')
            if heading: heading.string=new
            desc=node.find('p',class_=False)
            if desc: desc.string=description
            acc=node.select_one('.prd-acceptance')
            if acc:
                acc.clear(); b=soup.new_tag('b');b.string='Acceptance example:';acc.append(b);acc.append(' '+acceptance)
            changed.add(node.find_parent('section')['id'])
    feature('Reusable Regional AI Platform','AIAE Lead Management POC',
        FOCUS+' AIAE captures requirements, plans, generates, checks and revises the agreed solution. Reusable regional-platform delivery, additional markets and other business use cases are outside this POC.',
        'Use AIAE to generate a runnable Japan application with a usable interface, deploy it in the controlled development sandbox and retain checks and MetLife review results against all 58 existing UAT cases.')
    feature('Market Portability & Flexibility','Japan POC configuration and revision',
        'Configure the generated Japan POC for the agreed workflows, data, approved API contracts and business controls. Revise an existing generated version for an agreed Japan rule change, retaining the baseline and unaffected workflows.',
        'Agree Japan scenarios and expected results before testing. Review the candidate code differences and record passed, failed and untested checks. No cross-market portability exercise is included.')
    feature('Multiple-market project use','Japan project isolation',
        'Keep Japan requirements, configuration, permissions, versions and acceptance results attached to their own projects. Use separate Japan baseline and candidate projects to verify isolation during the agreed generation and change workflows.',
        'Change one Japan project and verify that the other project, its files, permissions and results are unchanged.')
    summary=soup.find(id='PRD-summary')
    if summary:
        summary.select_one('.prd-purpose p').string=FOCUS+' Regional rollout and other markets or business use cases are outside scope.'
        small=summary.select_one('.prd-small')
        small.clear();small.append('Every feature has one delivery status. Requirements are not evidence of completed delivery. ')
        a=soup.new_tag('a',href='#PRD-STATUS');a.string='See delivery status definitions';small.append(a)
        # Use the existing status section identifier rather than inventing an anchor.
        baseline=next((p for p in soup.select('section') if p.get('id','').startswith('PRD-') and p.find('h1') and 'status' in p.find('h1').get_text().lower()),None)
        if baseline:a['href']='#'+baseline['id']
        else:a.unwrap()
        changed.add('PRD-summary')
    first_p('PRD-REGIONAL-PLATFORM','The earlier platform requirements are bounded by the confirmed AIAE Lead Management POC and Japan validation scope. Historical delivery statuses do not establish implementation or acceptance.')
    first_p('SAD-01',FOCUS+' Keep AIAE engineering services separate from the generated application runtime, data and credentials in the approved development sandbox.')
    first_p('TDD-01',FOCUS+' This design defines the components, contracts, controls and checks for those two outcomes. Implementation and acceptance results require recorded evidence.')
    first_p('MASTER-reading-guide',FOCUS+' The four named owners review their own parts. Document completion is not implementation evidence or signed acceptance.')
    section=soup.find(id='PRD-SUCCESS')
    if section:
        first_p('PRD-SUCCESS','Validate the AIAE Lead Management POC by using it to generate the Japan lead-management POC. Agree these criteria before UAT; record actual results without inferring completion from this specification.')
    for section in soup.select('section.suite-cover'):
        title=section.select_one('.publication-hero h1 span')
        if title and title.get_text(strip=True)=='Lead Management':title.string='Lead Management POC';changed.add(section['id'])
    section=soup.find(id='MASTER-cover')
    if section:
        section.select_one('.publication-purpose').string=FOCUS+' Four parts share one sign-off page.'
    page('BRD-REGIONAL','Japan reference and current-state assessment',
        'Compare the cleaned Japan requirements with the existing Japan POC and the agreed traffic-to-lead-to-sale business journey. Complete the initial gap assessment before generation.',[
        ('Business baseline','Confirm new- and existing-customer journeys, stages, lead-entry channels, agent ownership and handoffs with the Japan business owner.'),
        ('Reference capabilities','Identify the existing Japan behaviours and governance controls to retain. The Technical Design contains the Japan capability matrix; do not duplicate it here.'),
        ('Business gaps','Record missing or changed business outcomes, data, contact permissions, human decisions and performance definitions, with supporting evidence and an accountable owner.'),
        ('Treatment of differences','Agree each difference as retained behaviour, an approved Japan requirement or an unresolved decision. The PRD owns detailed delivery scope; do not silently expand it.'),
        ('Acceptance baseline','Map the agreed requirements to the existing 58 Japan UAT cases. Retain original case IDs and record passed, failed and untested results during validation.'),
        ('Assessment versus improvement','Initial gap analysis sets the generation baseline. Later simulated business-process improvement uses Japan test data and a reviewed candidate change; it does not self-modify the AIAE platform.'),
        ('Scope boundary','This is an assessment for Japan POC validation. Regional comparison programmes, other-market discovery and portability exercises are outside the delivery.')])
    page('RES-EXTENSION','Japan POC change boundaries',
        'Changes in this delivery apply to the Japan application generated by AIAE. They demonstrate that AIAE can revise its own output while preserving the accepted baseline.',[
        ('Business-rule change','Use one agreed Japan rule change, such as a reminder interval or agent-routing condition. Identify the requirement, baseline, affected workflow and expected result.'),
        ('Configuration and code','Update affected generated configuration, agents, workflows, interface or data mapping as required. Preserve human-owned paths and unrelated behaviour; resolve conflicts before accepting a candidate.'),
        ('API contract change','Use a MetLife-approved endpoint contract with request/response schemas and mock fixtures. Generate or revise the adapter without a live business-system connection.'),
        ('Review and checks','Show file and line differences in the frontend. Run unit and automated regression checks; retain candidate version, review decision and relevant Japan UAT results.'),
        ('Controlled deployment','Deploy the accepted candidate only to the development sandbox. Retain the prior runnable baseline and demonstrate recovery if the candidate fails.'),
        ('Excluded expansion','No additional market, new business use case, chatbot or regional extension exercise is included. Unrelated existing applications cannot be imported; approved API contracts are the integration boundary.')])
    page('RES-REGIONAL','POC deployment boundary',
        'Deploy AIAE and its generated Japan POC within the approved MetLife-managed development sandbox. This delivery does not establish a regional rollout topology.',[
        ('AIAE runtime','Provision the approved engineering services, workers, platform database, object storage and model route. Record their configuration, versions, ownership and access controls.'),
        ('Generated Japan runtime','Run the generated application under separate credentials and data permissions. Use Japan test fixtures and mock business interfaces; do not inherit AIAE service credentials.'),
        ('Hosting decision','MetLife confirms the development hosting location, permitted model-processing route, capacity and access. Actual hosts, quotas and activation decisions remain pending until recorded.'),
        ('Release and checks','Use the controlled pipeline to install the approved build, run access/isolation checks, validate the usable interface and rehearse backup/restore. No additional installation rollout is committed.'),
        ('Cost and timing','Estimate the AIAE and Japan POC development resources and agreed validation effort using the technical cost method. Do not apply a future-market onboarding target.'),
        ('Handover','Transfer source, configuration, API mocks, test evidence and runbooks so MetLife can operate and revise the delivered POC independently.')])
    page('SAD-REGIONAL','AIAE and Japan POC development sandbox',
        'One approved development environment hosts the AIAE Lead Management POC and an isolated generated Japan POC. Hosting location and service approvals remain MetLife decisions.',[
        ('1 · AIAE engineering services','The workspace, API and agent workers turn cleaned Japan requirements into a reviewed solution package. Platform state uses its approved PostgreSQL, object storage and secrets services.'),
        ('2 · Generated Japan POC','Deploy the reviewed package to an isolated application runtime with its own application data and credentials. Keep generated-application storage separate from platform state; apply the agreed database design.'),
        ('3 · Validation','Use Japan test data and mock CRM, database, scoring and other business API contracts. Run unit and automated checks and let MetLife review the usable application against the 58 existing UAT cases.'),
        ('4 · Controlled revision','Review a generated-code difference, retain baseline and candidate versions, run regression checks and deploy the accepted candidate through the sandbox pipeline.'),
        ('Data and access boundary','Enforce authorised workspace/project access on every operation. Restrict processing to the approved hosting/model boundary; isolate logs, backups and secrets. No customer data or credentials move to another region.'),
        ('Operational receipt','MetLife follows the runbooks to build, start, change, test and restore the two delivered components. Record missing dependencies and ownership before acceptance.'),
        ('Deployment limit','Development diagnostics only. Live business-system connections, production monitoring, production deployment and additional-market installations are excluded.')])
    replacements={
        'F8: run the third-market paper walkthrough and identify all missing packs/owners. F9: add a mock connector or workflow template under the registry contract; reject unapproved operations. Live new-market delivery stays outside scope.':'F8: revise an agreed Japan rule in an existing generated candidate; review the diff and preserve the baseline. F9: add an approved mock connector or Japan workflow template under the registry contract; reject unapproved operations. No live connection is included.',
        'F8 / F9 · extension':'F8 / F9 · Japan revision',
        'Discovery and market reconfiguration':'Discovery and Japan reconfiguration',
        'Discovery and market assessment':'Discovery and Japan assessment',
        'Trace one market interview':'Trace one Japan requirements interview',
        'Re-upload a changed market rule':'Re-upload a changed Japan rule',
        'update market configuration':'update Japan configuration',
        'Current state, regional differences and evidence':'Japan current state, reference differences and evidence',
        'Market and regional assessment':'Japan current-state assessment',
        'Each market must confirm its actual process.':'The Japan business owner must confirm the applicable process.',
        'Each market must validate the process assumptions;':'The Japan business owner must validate applicable process assumptions;',
        'Confirm the receiving market team or advisor.':'Confirm the receiving Japan team or advisor.',
        'Assess regional practice;':'Assess the Japan reference practice;',
        'market evidence, regional baseline and PRD scope':'Japan evidence, agreed reference baseline and PRD scope',
        'Regional differences':'Japan reference differences',
        'Current-state material, regional assumptions, validated differences and missing inputs.':'Japan current-state material, reference assumptions, validated differences and missing inputs.',
        'Capture each market’s requirements':'Capture the Japan POC requirements',
        'compare market responses and evidence with the regional business baseline':'compare Japan responses and evidence with the agreed Japan business baseline',
        '. Regional design:':'. POC deployment design:',
        'Confirm regional infrastructure, approved services and isolated runtime.':'Confirm approved development infrastructure, services and isolated Japan runtime.',
        'Market/localisation requirements are in Part 2':'Japan configuration requirements are in Part 2',
        'Regional platform foundation':'AIAE POC and Japan validation',
        'Reusable Regional AI Platform':'AIAE Lead Management POC',
        'Market Portability & Flexibility':'Japan POC configuration and revision',
        'Multiple-market project use':'Japan project isolation',
        'Workspace, code review and markets':'Workspace, code review and Japan projects',
        'Market Localisation & Reconfiguration':'Japan Configuration & Reconfiguration',
        'Regional development workspaces':'AIAE and Japan POC development sandbox',
        'Regional MetLife comparison':'Japan reference and current-state assessment',
        'New market and solution extension':'Japan POC change boundaries',
        'Regional deployment decision':'POC deployment boundary',
        'Regional isolation and independent handover':'POC isolation and independent handover',
        'Regional separation and independent operation':'POC separation and independent operation',
        'Reusable assets and ownership':'POC source and asset ownership',
        'September regional platform baseline':'AIAE POC baseline',
        'Regional and workspace separation':'Sandbox and workspace separation',
        'Each approved region keeps its own installation, workspace permissions, databases, object storage, secrets, queues, execution state, logs and backups.':'The approved development installation keeps its own workspace permissions, databases, object storage, secrets, queues, execution state, logs and backups.',
        'Share only approved release assets or templates without project/customer data or secrets. Additional regional deployments need separate approval. A market may share an approved regional installation but keeps its authorised project and data boundary; market and region are not interchangeable.':'Keep AIAE and generated Japan POC source packages separate from runtime data and secrets. Enforce the approved project and hosting boundaries; additional regional deployments are outside this delivery.',
        'Use a separate AIAE installation in each approved region. Each region has its own services, POC environments, data, secrets, logs, backups and MetIQ route. Do not share runtime data between regions.':'Use the approved development installation for AIAE and its isolated generated Japan POC. Keep services, data, secrets, logs, backups and the permitted model route within the approved boundary.',
        'The workspace design supports future market packages; no additional market demonstration or live rollout is included.':'This verifies Japan project isolation and version handling within the POC.',
        'other markets’ configurations':'unaffected Japan project configurations',
        'Change one market’s reminder interval':'Change the Japan POC’s reminder interval',
        'unchanged baseline and other market':'unchanged baseline and unaffected Japan project',
        'preserve human edits and other markets':'preserve human edits and unaffected Japan projects',
        'preserve other markets and rules':'preserve unaffected Japan workflows and rules',
        'A governed pattern catalogue distributes approved, data-free assets. It is a release discipline using MetLife’s repositories, not a new enterprise approval-management product.':'Maintain versioned source and asset manifests for AIAE and its generated Japan POC in MetLife’s repositories. This supports reproducible builds and independent handover.',
        'source owner/market':'source owner',
        'Source-market owner removes data/secrets and approves release; Platform owner verifies provenance, licence and checks, then signs the package. Receiving market pins a version, localises config and reruns its tests before adoption.':'The source owner removes data/secrets. The platform owner verifies provenance, licence and checks before release. The Japan candidate pins approved asset versions and reruns its checks before acceptance.',
        'Proposed cross-market Product Owner role':'Proposed POC Product Owner role',
        'Only approved code/templates without business data or secrets may be reused across regions. Extra regional activation remains a separate decision.':'The package is limited to AIAE and Japan POC delivery; additional regional activation is outside scope.',
        'D2C / other market routes':'Other lead-entry routes',
        'Regional deployment':'POC deployment',
        'regional test segments':'Japan test segments',
    }
    for node in list(soup.main.find_all(string=True)):
        if node.parent.name in ('script','style'):continue
        old=str(node);new=old
        for a,b in replacements.items():new=new.replace(a,b)
        if old!=new:
            section=node.find_parent('section')
            if section:changed.add(section.get('id',''))
            node.replace_with(new)
    for node in soup.select('[data-feature]'):
        for attr in ('data-feature','aria-label'):
            if attr in node.attrs:
                for a,b in replacements.items():node[attr]=node[attr].replace(a,b)
    if soup.title and 'AIAE Lead Management POC' not in soup.title.string:
        soup.title.string=soup.title.string.replace('AIAE Lead Management','AIAE Lead Management POC')
    return sorted(changed)
