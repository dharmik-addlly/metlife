"""Current POC solution design aligned to the maintained BRD and PRD."""
from html import escape
from pathlib import Path
from schema_reference import read_core_schema
from content import p, table, note

PAGES = []
def add(id, title, body): PAGES.append((id, title, body))
def cards(items):
 return '<div class="sad-cards">'+''.join(f'<article><h2>{a}</h2><p>{b}</p></article>' for a,b in items)+'</div>'
def guardtable(rows):
 return table(['Blueprint control','Required behaviour and enforcement point'],[(a,f'<b>{c}:</b> {b}') for a,b,c in rows])
def steps(items, start=1):
 return '<ol class="sad-steps">'+''.join(f'<li><span>{i:02}</span><div><h2>{a}</h2><p>{b}</p></div></li>' for i,(a,b) in enumerate(items,start))+'</ol>'
def svg(title, height, body):
 return f'<svg class="sad-diagram" viewBox="0 0 740 {height}" role="img" aria-label="{escape(title,quote=True)}"><title>{escape(title)}</title><defs><marker id="arrow-{height}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="#087abd"/></marker></defs>{body}</svg>'
def box(x,y,w,h,title,lines=(),tone='blue'):
 fill,stroke={'blue':('#edf6fb','#087abd'),'teal':('#edf7f4','#168a87'),'amber':('#fcf4e7','#b48340')}[tone]
 return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}"/><text x="{x+w/2}" y="{y+25}" text-anchor="middle" fill="#103f59" font-family="Inter,Arial,sans-serif" font-size="16" font-weight="650">{escape(title)}</text>'+''.join(f'<text x="{x+w/2}" y="{y+48+i*19}" text-anchor="middle" fill="#345a70" font-family="Inter,Arial,sans-serif" font-size="14">{escape(t)}</text>' for i,t in enumerate(lines))
def arrow(path,h): return f'<path d="{path}" fill="none" stroke="#087abd" stroke-width="2" marker-end="url(#arrow-{h})"/>'

add('SAD-01','Purpose and delivery boundaries',
 '<p class="sad-lead">AIAE develops lead-management POCs from requests agreed with MetLife’s business team.</p>'
 +'<div class="sad-scope-band"><span>Functional boundary</span><b>MetLife lead management</b><p>The BRD describes the full business journey. The current PRD and exclusions define permitted POC capabilities. Each agreed request selects what to build.</p></div>'
 +'<div class="sad-delivery-flow">'
 +'<article><span class="sad-stage-label">01 · METLIFE</span><h2>Define the request</h2><p>Provide business rules, permitted sources and expected results.</p><small>Agree the POC and its review checkpoints.</small></article>'
 +'<article><span class="sad-stage-label">02 · AIAE</span><h2>Design and build</h2><p>Clarify gaps, create the POC and run development checks.</p><small>Use approved technology, test data and mock interfaces.</small></article>'
 +'<article><span class="sad-stage-label">03 · METLIFE</span><h2>Review and take forward</h2><p>Run required processes, return findings and validate corrections.</p><small>Own formal QA/UAT, acceptance and delivery after handover.</small></article></div>'
 +'<h2>What AIAE hands over</h2><div class="sad-output-strip"><span>Requirements<br/><b>Rules + examples</b></span><span>Screen + data design<br/><b>ER + field mappings</b></span><span>Application code<br/><b>Identified version</b></span><span>Checks + setup<br/><b>Results + known gaps</b></span></div>'
 +'<div class="sad-readiness"><h2>What still needs to be demonstrated</h2><dl><div><dt>Execution isolation</dt><dd>AIAE + MetLife Platform/Security: prove POC access is limited to its own files, database and approved service grants.</dd></div><div><dt>MetIQ connection</dt><dd>AIAE + MetIQ owner: verify the adapter, permitted models, access and failure handling.</dd></div><div><dt>Configurable reviews</dt><dd>AIAE + project owner: demonstrate reviewer assignment, returned findings and version checks.</dd></div></dl></div>'
 +'<p class="sad-caption">These are design requirements, not verified capabilities. If an approved tool is unavailable, AIAE provides a draft approach, owner and next step.</p>'
 +'<p class="sad-caption">The Japan POC is a validation reference. Automated system architecture generation is excluded.</p>')

h=340
sdlc=''
for x,y,title,lines,tone in [
 (15,15,'1 · Requirements',('MetLife supplies processes,','rules and expected results'),'teal'),
 (265,15,'2 · Design and build',('AIAE clarifies gaps; creates','designs, code and dev tests'),'blue'),
 (515,15,'3 · Required checks',('Internal team submits files;','MetLife runs its process'),'teal'),
 (515,205,'4 · Returned findings',('MetLife returns decisions,','findings and conditions'),'teal'),
 (265,205,'5 · Agreed corrections',('AIAE records findings,','updates and reruns checks'),'blue'),
 (15,205,'6 · Validate and accept',('MetLife checks the revision','and records its decision'),'teal')]:
 sdlc+=box(x,y,210,95,title,lines,tone)
sdlc+=arrow('M225 62 H265',h)+arrow('M475 62 H515',h)+arrow('M620 110 V205',h)+arrow('M515 252 H475',h)+arrow('M265 252 H225',h)
sdlc+=f'<path d="M370 205 V155 H550 V110" fill="none" stroke="#087abd" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#arrow-{h})"/><text x="380" y="145" font-family="Arial,sans-serif" font-size="14" fill="#345a70">Repeat required checks</text>'
add('SAD-WORK','Review flow and configurable checkpoints',
 '<span id="SAD-CHECKPOINTS" aria-hidden="true"></span>'
 +p('During POC setup, the admin selects review checkpoints and assigns project participants. One person may cover several responsibilities. Required MetLife controls remain mandatory.')
 +svg('MetLife requirements, AIAE design and build, MetLife checks, returned findings, AIAE corrections, then MetLife validation and acceptance. Revised work repeats the applicable checks.',h,sdlc)
 +table(['Agree at setup','Record for each checkpoint'],[
 ('Timing and authority','Output and stage; optional project review or required MetLife process; assigned reviewer, submission owner and receiving team.'),
 ('Files to review','Exact requirement, design and candidate versions; check results and known gaps needed by the receiving team.'),
 ('Returned result','Process reference, reviewed version, outcome, findings, conditions, reviewer and date. Missing results stay pending.'),
 ('Conditions to continue','Required outcome and who confirms it. Hold dependent work until conditions are met. Changed inputs reopen affected checks.'),
 ('Optional reviews','Show “Review not required” when unselected. Record reviewer changes. The admin cannot disable required controls or grant acceptance authority.')])
 +note('A MetLife process must actually be completed','An approval inside AIAE alone cannot close an external checkpoint. The internal team submits the files and returns the process result; AIAE records it and makes agreed corrections.')
 +'<p class="sad-caption">Required design; configuration and external-result handling remain unverified. <a href="assets/AIAE_MetLife_Review_Flow.png">Review flow · PNG</a>.</p>')

add('SAD-04','Data model and database boundaries',
 p('AIAE uses PostgreSQL. A generated POC may use its own SQLite database when approved for the request. The POC database never substitutes for the platform database.')
 +table(['Term','Meaning in this design'],[
 ('Workspace','Regional/environment access boundary, stored in workspaces.'),
 ('Project / system','A managed application or request area. The interface calls a systems record a project.'),
 ('System version','An identified baseline of requirements, design and delivery for a project.'),
 ('Agent command','agent_runs records the request, status and worker lease; agent_run_events records progress.'),
 ('Execution','executions records agent activity and checkpoint references. A shared correlation ID is a logical association with a command, not a foreign key.'),
 ('Artifact / object','Artifact: metadata. Artifact object: file location, version, checksum and storage status.'),
 ('Candidate','The exact code, configuration and check references proposed for handover.')])
 +cards([('AIAE platform records','The following views cover 13 core tables. Supporting access and operational tables are not expanded here.'),('Generated POC schema','Defined from the request’s sources, ER model and mappings. Its separate database does not copy AIAE’s internal tables.')])
 +table(['Before POC database generation','Required decision'],[
 ('Source and field mapping','Owner, purpose, source/target field, type, validation, transformation and missing-value handling.'),
 ('ER model and migration','Keys, relationships, uniqueness, required fields and schema version. Resolve gaps before generation.'),
 ('Database location','Approved SQLite path or separate database; test-data load/reset, persistence and handover instructions.')])
 +p('<a href="references/AIAE_Database_Schema.html">Core table details: field purpose, type, required value, keys and rules</a> · <a href="references/AIAE_Database_Schema.json">Core schema · JSON</a>. Source declarations are not proof of a deployed database.'))

add('SAD-SCOPE','Lead-management scope in the design',
 '<span id="SAD-NEW" aria-hidden="true"></span>'+p('Use reusable data and workflow contracts for the selected request. The eleven business stages are a functional boundary, not eleven compulsory services or applications.')
 +table(['Business area','POC design pattern','Current limit'],[
 ('Stages 1–2 · Attract and capture intent','Audience rules, campaign briefs/content, review findings and dynamic form schemas.','No campaign activation, media controls, traffic routing, optimisation, chatbots or conversational AI.'),
 ('Stages 3–4 · Capture and qualify','Test lead records, including agent-led intake, identity matching, consent history, supplied scores and priority rules.','No D2C intake. Supplied scores only; no score calculation, updates or scoring-model work.'),
 ('Stages 5–7 · Allocate and engage','Journey state, agent-led routing and return to the sharing agent, advisor test directory, deadlines, drafts and briefs.','No D2C routes, live sends, advisor coaching or role-play.'),
 ('Stages 8–11 · Record and continue','Mock outcomes, nurture/post-sale state and business reporting from test events.','No win/loss analytics, live sales connections or platform self-improvement. Separate Japan test-data business-process simulation is included.')])
 +cards([
 ('Campaign compliance review','Flag content, consent and privacy issues against the agreed rules for MetLife review. This is not an enterprise approval workflow.'),
 ('Human business decisions','People retain insurance advice, suitability and approval decisions. The POC demonstrates the selected support workflow.'),
 ('Request-specific schemas','Do not build a regional master schema from the whole catalogue. Use only the entities and fields needed by the agreed request.'),
 ('One scope authority','Use the current PRD labels and exclusions. Planned/New describes origin, not implementation. Additional markets require separate scope.')])
)

add('SAD-OPS','Recovery cases and required evidence',
 p('AIAE Engineering runs development recovery checks. MetLife Platform/Operations sets recovery targets for the POC environment and accepts the results. No availability or restore commitment is implied.')
 +table(['Failure scenario','Expected result','Evidence to retain'],[
 ('Worker dies during generation','Eligible work is reclaimed; scope and inputs are rechecked; completed external operations are reconciled.','Old/new lease owner, attempts, checkpoint and operation history; no duplicate effect.'),
 ('Browser disconnects / duplicate submit','The original command continues. Reconnect replays saved events; a matching idempotency key reuses the run.','One command for the same key/payload; complete ordered event history.'),
 ('Cancellation with child processes','Pending cancellation becomes final only after the workload and descendants stop.','Process-tree termination, final event and release of resources; marked pending until implemented.'),
 ('Input or human code changes','Reject a stale decision/write. Preserve human edits; agree a new baseline and rerun affected checks.','Before/after hashes, reviewed diff and new exact-version results.'),
 ('Database or object storage fails','Do not publish incomplete output. Restore matching state/files and reconcile pending objects.','Ready-object checksum checks, missing-object report and recovery outcome.'),
 ('Model denial / timeout / invalid result','Hold dependent work or retry within the configured allowance; never use an unapproved route.','Safe error, attempt count, approved model ID and final outcome.'),
 ('Cross-project or revoked access','Deny subsequent reads/actions/resume and remove access to derived copies.','Permitted and denied cases using actual runtime identities.')])
 +p('<a href="#SAD-EVALUATOR-STAGES">Select stage checks</a> · <a href="#SAD-LIMITS">Agree recovery and operating targets</a>.'))

add('SAD-08','Handover and responsibilities',
 p('Identify the package, receiving owner and unresolved items. Keep working functionality separate from draft approaches. Findings return to AIAE for agreed corrections within the POC scope.')
 +table(['AIAE supplies','MetLife checks or takes forward'],[
 ('Code version and setup guide','Run the identified version in the approved environment and confirm dependencies.'),
 ('Requirements, screen flow and data design','Check the requested business rules, ER diagram, mappings and demonstrated behaviour.'),
 ('Sample cases and actual results','Repeat agreed examples; distinguish passed, failed and not-demonstrated cases. Include test-data load/reset steps, pinned dependencies and the image digest if supplied.'),
 ('Known limits and open dependencies','Assign owners and next actions. Keep draft approaches separate from implemented features.'),
 ('Supporting component and configuration notes','Submit the required files to architecture review, security, formal testing and other applicable MetLife processes.')])
 +steps([
 ('Business review','MetLife checks expected versus actual results for the agreed request.'),
 ('Technical receipt','The receiving team follows setup instructions and repeats the demonstration.'),
 ('Acceptance decision','MetLife validates the revised package and records acceptance, conditions or further findings through its required process. AIAE records the returned result; it does not self-accept.')])
 +note('After handover · MetLife','Further development, QA, UAT, all remaining testing, live integrations, required approvals, production deployment, maintenance and operations.')
 +p('A repeatable POC demonstrates the agreed cases. It does not prove production readiness, live conversion uplift or the performance of the full regional journey.'))

add('SAD-CONTROLS','Project access, data and code ownership',
 p('Keep each request tied to its permitted sources, users and code. These are application controls; enterprise identity and governance remain MetLife responsibilities.')
 +table(['Responsibility','Permitted work','Boundary'],[
 ('Business requester / reviewer','Submit permitted sources, clarify rules and review assigned outputs.','No access to unrelated projects or platform administration.'),
 ('Engineer / generated-code worker','Read task inputs and edit the assigned application files.','No changes to human-owned files, main branches or platform controls.'),
 ('Project administrator','Set project access, select POC checkpoints and assign actual reviewers.','Cannot waive required MetLife controls or grant themselves acceptance authority.'),
 ('MetLife data and receiving owners','Confirm data use, retention, receipt and downstream acceptance.','Apply MetLife processes; AIAE does not replace them.')])
 +steps([
 ('Keep source permissions with the data','Record source owner, version, purpose and allowed fields. Use approved test fixtures; do not copy production records to manufacture test data. Reject secrets and unpermitted content before model calls.'),
 ('Apply retention to every copy','Derived context, indexes, exports and logs inherit source restrictions. Revoke access when a source is withdrawn. MetLife sets retention and deletion rules, including backups and holds; do not assume a 30-day policy.'),
 ('Respect code ownership','Record human-owned and AIAE-editable paths. MetLife controls protected branches and merge decisions. Follow the version and resume process on the next page.')])
 +note('Trace the work without expanding product scope','Keep safe project/run IDs, input and code versions, actions, timestamps and results. Preserve earlier failed results. Enterprise approval records and full audit-management workflows remain outside this POC.'))

h=110
versions=''
for i,(title,lines) in enumerate([
 ('Sources',('Request + files',)),('Requirements',('Rules + examples',)),('Data design',('ER + mappings',)),('Build run',('Prompts + code',)),('Candidate',('Commit + checks',))]):
 x=15+i*145
 versions+=box(x,15,130,75,title,lines,'teal' if i==4 else 'blue')
 if i<4:versions+=arrow(f'M{x+130} 52 H{x+145}',h)
add('SAD-VERSIONS','Build and code ownership',
 '<span id="SAD-BUILD" aria-hidden="true"></span>'
 +p('Build from agreed requirements, screen/data designs and expected results. Use a separate workspace and permitted branch; pin dependencies and base images.')
 +svg('Sources link to requirements, data design, a build run and an identified candidate with check results.',h,versions)
 +table(['Version record','Link to keep'],[
 ('Requirements and data','Source checksums → requirement version → ER model, field maps and migration. Link reviews and required MetLife results to the same version.'),
 ('Prompts and execution','Run ID → prompt, model, tool/configuration versions and input references. Exclude secrets.'),
 ('Code and results','Run ID → base/candidate commits, allowed paths, configuration and image digest where used. Record expected/actual results for normal, invalid-input, permission and failure cases using fixtures and mocks.')])
 +'<h2>When work resumes after a human change</h2>'
 +steps([
 ('Compare the current work','Compare both the commit and uncommitted files with the saved baseline. Preserve human edits and show conflicts.'),
 ('Agree the revision','The engineer confirms editable paths and the new baseline. Update affected requirements/designs and renew decisions where inputs changed.'),
 ('Build and recheck','Generate permitted changes, inspect the diff and rerun affected cases. Link results to the new candidate; stale results cannot establish a pass.')])
 +note('Hold conflicting or failed work','Preserve human edits; never force a push. Hold unclear ownership, failed checks or unrun mandatory checks. Apply the <a href="#SAD-SANDBOX">execution boundary</a> and <a href="#SAD-LIMITS">limits</a>; freeze the candidate for <a href="#SAD-08">handover</a>.'))

add('SAD-LIMITS','Operating profile · values to confirm',
 p('This operating profile is proposed for AIAE running one POC project. Values are pending confirmation; they are not measured capacity or implemented limits. Record the agreed values in versioned configuration before dependent work runs.')
 +table(['Control','Proposed starting value / current fact','Owner and closure'],[
 ('Concurrent execution','1 active build per system; 2 active model calls per worker. Queue additional work.','AIAE + MetLife Platform: confirm available capacity and prove caps across workers.'),
 ('Execution time','Model request: 120 s; build/test action: 300 s; active command: 30 min; cancellation grace: 10 s. Exclude human waiting time.','AIAE + MetIQ owner: qualify long responses and workload needs; persist remaining active-time allowance across recovery.'),
 ('Retry allowance','Up to 2 transient retries after the first attempt, with backoff/jitter within the overall deadline. No denial/conflict retry.','AIAE + interface owner: honour service retry guidance; reconcile uncertain writes.'),
 ('Resource caps','Initial sandbox proposal: 2 CPU, 4 GiB RAM, 128 processes, 5 GiB writable disk, 2 MiB retained output per command.','MetLife Platform + AIAE: validate the toolchain; configure enforcement before running generated code.'),
 ('Files and model context','Proposed upload cap: 20 MiB/file and 10 files/request. Parsed-content, expanded-archive and model-token caps: pending.','AIAE + Data/MetIQ owners: set all limits and test boundary/rejection cases; do not equate upload size to safe prompt size.'),
 ('Retention and recovery','Project/storage quota, retention, backup interval, acceptable data loss and restore time: pending.','MetLife Data/Operations: agree values, holds and restore evidence; no automatic deletion or assumed SLA.')])
 +p('Every approved profile needs its environment, version, named owner and measured check results. Numeric limits are operational controls, not a new budget/time-management product feature.'))

add('SAD-ACCESS','Enterprise access and open decisions',
 p('These blueprint boundaries apply when MetLife enables enterprise access. The diagram does not establish that any connection or approval already exists.')
 +cards([
 ('Development API access','Authenticated developer → permitted AIAE action → approved route → destination. Use APIM where required. Confirm Git, JFrog and ticketing routes individually; do not assume all services sit behind APIM.'),
 ('QA and production access','MetLife approval → CyberArk-controlled access or execution → authorised environment. No permanent developer credentials or assumed AIAE automation. Production remains a separate MetLife delivery decision.')])
 +table(['Blueprint decision','MetLife must confirm'],[
 ('IAM-01 · AIAE identity','Dedicated, delegated or combined identity; permissions in each environment.'),
 ('IAM-02 · Functional identities','Named owner, provisioning, expiry, review and revocation process.'),
 ('API-01 · Service routes','Endpoint, destination, allowed operations and the approved route for every required service.'),
 ('AUD-01 · Action attribution','Link the initiating person, executing identity, AIAE run and resulting system action using safe IDs.'),
 ('PAM-01 · Privileged access','Approved CyberArk operating process. No programmatic interface is assumed.'),
 ('OPS-01 · Execution ownership','Who approves and performs QA, release and operational actions after handover.')])
 +note('Readiness means working access','MetLife supplies the applicable decision and permitted/denied access results, including expiry and revocation. A submitted ticket is not proof. Only dependent work waits; local work can continue within its approved access.')
 +p('MetIQ onboarding follows the <a href="#SAD-METLIFE-SETUP">setup process</a>. A generated POC needs its own permitted consumer access; platform permission does not transfer to it.'))

add('SAD-DIAGRAM','AIAE platform architecture',
 '<span id="SAD-03" aria-hidden="true"></span><figure class="sad-reference"><a href="assets/AIAE_Current_Detailed_Architecture.png"><img src="assets/AIAE_Current_Detailed_Architecture.svg" alt="AIAE architecture: workspace, API and agent workflow; guardrails constrain actions and evaluators check outputs across stages. Shared data and service adapters, separate generated POC runtime, MetLife review responsibilities and proposed infrastructure are shown." style="width:100%;height:auto"/></a><figcaption><a href="assets/AIAE_Current_Detailed_Architecture.png">Full-size PNG</a> · <a href="assets/AIAE_Current_Detailed_Architecture.svg">Editable SVG</a> · <a href="AIAE_Infrastructure_Requirements.html">Infrastructure components and purpose</a>.</figcaption></figure>')

# Current architecture views keep agent responsibilities separate from infrastructure.
h=570
agentflow=''
rows=[('Stage 1 · Context','Intake + discovery','Sources, purpose and open questions'),('Stage 2 · Requirements','Discovery + test design','Rules, scope and expected examples'),('Stage 3 · Design and plan','Planning · screens · data design','ER model, mappings and tasks'),('Stage 4 · Build','Coding · frontend / API / data / AI','Versioned code and migrations'),('Stage 5 · Development checks','Code review · security · test roles','Actual results, failures and limits'),('Stage 6 · Handover','Documentation + coordination','Code, designs, setup and results')]
for i,(stage,roles,output) in enumerate(rows):
 y=10+i*93
 agentflow+=box(15,y,430,79,stage,(roles,output))
 if i<5:agentflow+=arrow(f'M230 {y+79} V{y+93}',h)
agentflow+=box(480,10,245,100,'POC review plan',('Admin selects checkpoints','and assigns project reviewers'),'amber')
agentflow+=box(480,158,245,100,'At a selected checkpoint',('Pause the dependent work;','send the identified output'),'amber')
agentflow+=box(480,308,245,100,'Where MetLife requires it',('Complete the actual process;','return findings and evidence'),'teal')
agentflow+=box(480,458,245,100,'Continue or correct',('Use the returned result and','agreed continuation conditions'),'amber')
agentflow+=arrow('M602 110 V158',h)+arrow('M602 258 V308',h)+arrow('M602 408 V458',h)
agentflow+=f'<path d="M445 236 H480" fill="none" stroke="#b48340" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#arrow-{h})"/>'
add('SAD-AGENTS','AI agents and engineering stages',
 p('LangGraph coordinates the roles needed for the request. Stage 5 covers AIAE development checks; MetLife owns formal QA/UAT. Human reviews occur at configured checkpoints, not automatically at every stage.')
 +svg('Six sequential engineering stages alongside a configurable POC review plan. A selected checkpoint pauses dependent work; required MetLife processes return results before work continues.',h,agentflow)
 +p('The dotted review path can apply at any agreed stage. Roles are responsibilities, not separate deployed services. Each stage passes its versioned output to the next.')
 +p('<a href="#SAD-GUARDRAILS-INPUT">Guardrails across stages</a> · <a href="#SAD-EVALUATOR-STAGES">Checks for each output</a>.')
 +p('<a href="assets/AIAE_AI_Agent_Workflow.png">AI-agent workflow · PNG</a> · <a href="#SAD-CHECKPOINTS">Configure reviewers and checkpoint results →</a>'))



add('SAD-GOVERNANCE','Responsible AI and explainable results',
 p('Every generated output must be understandable, traceable to its inputs and open to human correction. A fluent answer or model review is not proof that a requirement is met.')
 +table(['Control','What AIAE must do','When it holds dependent work'],[
 ('Grounding','Link rules to permitted sources. Separate facts, assumptions and open questions.','A required rule or source is missing or conflicting.'),
 ('Privacy','Use permitted test data and minimal prompt fields. Derived context inherits source permissions.','Input contains secrets or exceeds the data boundary.'),
 ('Fair treatment','Check audience/routing examples, local language and accessibility for unfair exclusions. Keep advice with people.','A business rule needs owner clarification.'),
 ('Safe actions','Validate model output. Enforce file, destination and runtime permissions outside the model.','Action denied, injected instructions detected or access expired.'),
 ('Independent checks','Compare actual behaviour with agreed expected results. A model review cannot override execution checks.','A required check fails or has not run.'),
 ('Configured review','Record decisions and returned MetLife findings against the exact artifact. Reopen affected checks after changes.','A selected review or required process result is pending, failed or stale.')])
 +cards([
 ('Explain a result','Show the source references, input version, applied business rule, result and limitations. For a failed check, show expected versus actual behaviour and the next action.'),
 ('Explain a change','Show what changed, why, affected fields/screens/rules and the checks rerun. Show reasons and supporting evidence. Do not invent confidence scores or hide failures.')])
 +note('Governance ownership','MetLife owns AI ARB, data/privacy decisions and formal acceptance. Name the owner for harmful output or complaints; users can challenge, correct or stop a result. AIAE supplies documents and check results. No scoring-model work or platform self-improvement. A separate human-reviewed business-process simulation may use Japan test data.'))

h=430
poc=box(245,10,250,65,'Business user / reviewer',('Approved demonstration access',),'teal')
poc+=box(25,125,200,83,'POC interface',('Selected screens','Forms and reports'),'teal')
poc+=box(270,125,200,83,'POC application API',('Validation and access','Agreed business rules'),'teal')
poc+=box(515,125,200,83,'Mock interfaces',('Lead / consent / advisor','Messages and outcomes'),'amber')
poc+=arrow('M370 75 V98 H125 V125',h)+arrow('M225 165 H270',h)+arrow('M470 165 H515',h)
poc+=box(25,310,200,83,'POC database',('SQLite if approved','Test fixtures only'),'teal')
poc+=box(270,310,200,83,'POC artifact files',('Azure Blob Storage','Own permitted area'),'teal')
poc+=box(515,310,200,83,'Optional AI step',('Approved MetIQ grant','Only if request needs AI'),'amber')
poc+=arrow('M345 208 V255 H125 V310',h)+arrow('M370 208 V310',h)+arrow('M395 208 V255 H615 V310',h)
add('SAD-POC','Architecture of a generated POC',
 p('This reference view explains the generated application. Each request selects its screens, rules, data and mock market interfaces. It does not add automated architecture generation to AIAE’s scope.')
 +svg('Generated POC has its own interface, application API, database and files. SQLite is permitted when approved for the request. Market interfaces are mocks; optional MetIQ access needs its own permission.',h,poc)
 +cards([
 ('Build only what the request needs','Use the approved stack. Add timers, workflows or AI only when required by the selected behaviour.'),
 ('Define data before generating code','Use the agreed ER model and field mappings. Include migrations and test-data load/reset instructions.'),
 ('Check the business behaviour','Use MetLife’s rules and expected cases for consent, contact limits, content, matching and duplicate prevention.'),
 ('Keep the runtime separate','Own files and database permissions; no AIAE administration rights. Apply the <a href="#SAD-SANDBOX">execution boundary</a>.')])
 +p('MetLife supplies market rules and expected results. Supplied scores are inputs; external events remain simulated.')
 +p('<a href="assets/AIAE_Generated_POC_Architecture.png">Generated POC architecture · PNG</a> · <a href="#SAD-04">Data contracts</a> · <a href="#SAD-POC-GUARDS">Business safeguards</a>'))

h=390
infra='<rect x="10" y="10" width="720" height="370" rx="6" fill="#f6fafc" stroke="#bdd7e2"/><text x="30" y="38" font-family="Arial,sans-serif" font-size="16" fill="#103f59" font-weight="bold">One approved environment · separate platform and POC permissions</text>'
infra+=box(30,65,205,75,'Web + API hosting',('AIAE workspace / API',))+box(265,65,205,75,'Worker runtime',('Workflow + build jobs',))+box(500,65,205,75,'Approved services',('MetIQ / Git / packages',),'amber')
infra+=arrow('M235 100 H265',h)+arrow('M470 100 H500',h)
infra+=box(30,200,205,75,'Platform PostgreSQL',('State and metadata',))+box(265,200,205,75,'Azure Blob Storage',('Sources + outputs',))+box(500,200,205,88,'Isolated POC runtime',('SQLite if approved','Test fixtures + mocks'),'teal')
infra+=arrow('M130 140 V200',h)+arrow('M368 140 V200',h)+arrow('M410 140 V170 H605 V200',h)
infra+='<rect x="30" y="310" width="675" height="46" rx="4" fill="#103f59"/><text x="368" y="339" text-anchor="middle" font-family="Arial,sans-serif" font-size="15" fill="white">Access controls · secrets · permitted network routes · logs · retention</text>'
add('SAD-INFRA','Infrastructure components required',
 p('MetLife provisions the environment. Persistent platform services and generated POC jobs use separate permissions and runtime resources.')
 +svg('Infrastructure components for AIAE and its POCs: hosting, worker and isolated POC runtime, PostgreSQL, storage and approved services with shared environment controls.',h,infra)
 +cards([
 ('Code and package supply','Two Git repositories, approved package/image sources, a container registry and controlled build pipelines.'),
 ('Network and operations','DNS/TLS, approved routes, logs and alerts; named owners for backup and restore.'),
 ('Queue decision','Current commands use PostgreSQL. Add a managed queue only after a separate design decision.'),
 ('POC persistence','Confirm the approved database path, storage lifetime and recovery needs for each generated POC.')])
 +p('<a href="AIAE_Infrastructure_Requirements.html">Azure components, MetIQ models and purpose</a> · <a href="#SAD-LIMITS">Capacity and recovery values</a> · <a href="assets/AIAE_Infrastructure_Components.png">Infrastructure diagram · PNG</a>. Resource approval and working access remain to be confirmed.'))

add('SAD-STACK','Backend libraries and technology choices',
 p('The backend library reference separates packages already declared in the repository from proposed additions. MetLife technology approval and working-environment checks remain separate decisions.')
 +cards([
 ('Current declarations','18 runtime packages and 2 development tools are listed in pyproject.toml. This records the source baseline, not deployment.'),
 ('Additional reference tools','5 listed packages are indirect dependencies; 11 are proposed. Pydantic is already imported by AIAE, although declared indirectly.')])
 +table(['Layer','Library role and current position'],[
 ('API and platform data','FastAPI, Uvicorn, Pydantic/settings and email validation support the API. SQLAlchemy, asyncpg, Psycopg and Alembic support AIAE’s PostgreSQL database.'),
 ('Agents and model calls','LangGraph and its PostgreSQL checkpoint package support resumable workflows. Model requests use the approved MetIQ route; adapter implementation, access and endpoint qualification remain pending.'),
 ('Documents and uploads','python-multipart receives uploads. python-docx, python-pptx, openpyxl, xlrd and pypdf read supported documents. defusedxml supports safer XML parsing; it does not replace file-intake controls.'),
 ('Code understanding','Tree-sitter, its language pack, repository filters, diff parsing and multilspy are proposed tools. Select the needed capabilities and qualify grammars or language-server binaries before use.'),
 ('Controlled execution and edits','Proposed or indirect tools cover schema checks, retries, process handling, dependency graphs and safe configuration editing. Their presence does not establish working guardrails or isolation.'),
 ('Developer checks','httpx and Ruff are declared development tools. Optional file watching supports a future persistent index only if the workflow needs one.')])
 +p('Generated POCs select their own approved libraries; the <a href="#SAD-04">database boundary</a> remains separate.')
 +p('<a href="04_AIAE_Technical_Details.html#TDD-LIB1">Complete backend reference · all 36 packages, purposes, statuses and official sources</a>. The supplied 35 entries are retained; pypdf completes the declared runtime inventory.'))

add('SAD-FRONTEND','Frontend libraries and technology choices',
 p('The frontend provides the AIAE workspace, document and code review, data-design views and run progress. Library selection follows the agreed POC features.')
 +cards([
 ('Current declarations','11 packages are listed under dependencies and 9 under devDependencies. The first group includes build-time packages; it is not a list of browser-only dependencies.'),
 ('Additional options','Zod is present indirectly. The other 16 reference additions are proposed; select and verify only the tools needed for the agreed workflow.')])
 +table(['Interface layer','Library role and current position'],[
 ('Workspace and styling','React, React DOM and React Router provide rendering and navigation. Tailwind, its Vite integration and Heroicons support the visual interface.'),
 ('Code and data-design review','Monaco and its React wrapper provide the editor. diff supplies text comparisons; React Flow renders ER/data-flow views. Recharts shows POC progress and results.'),
 ('Data, streams and forms','React Query, fetch-event-source and React Hook Form/resolvers are proposed options for backend state, streamed run progress and clarification forms. Zod-based payload validation needs explicit adoption.'),
 ('Agent content','react-markdown, remark-gfm and rehype-sanitize are proposed for formatted agent output. Configure allowed content, plugins and links before use.'),
 ('Build and code quality','Vite and the React plugin support builds and development refresh. ESLint and its current plugins check code. Type declarations are present; a TypeScript migration remains a separate choice.'),
 ('POC verification','Vitest, Testing Library, Playwright, MSW and accessibility tools are proposed for selected component, browser and failure cases. Their inclusion in this reference does not establish executed checks.')])
 +p('Before adoption, confirm the required capability, approved version and build requirements. <a href="04_AIAE_Technical_Details.html#TDD-FE1">Full frontend reference · 37 packages</a>.'))

add('SAD-CLI','Technology stack and required CLI tools',
 p('The stack supports the AIAE runtime and approved build pipelines. Qualify versions, packages and access routes for the selected environment.')
 +p('The table identifies where each command runs. Library choices are in the <a href="#SAD-STACK">backend</a> and <a href="#SAD-FRONTEND">frontend</a> references.')
 +table(['CLI tools','Required where','Purpose and boundary'],[
 ('git + rg · P0','Analysis worker and applicable Azure jobs.','Find code, create separate worktrees, inspect diffs and prepare branches. MetLife controls protected merges.'),
 ('python3.14 + uv · P0','Backend development and Azure jobs.','Run the backend, migrations and checks with the agreed interpreter and locked Python dependencies.'),
 ('node + npm · P0','Frontend development and build jobs.','Run Vite, install locked dependencies and execute the repository’s build/lint and configured tests.'),
 ('docker / buildx · P0 for images','Approved VDI runtime; pipeline build stage.','Build and run isolated candidates from pinned inputs. Container access does not grant enterprise deployment rights.'),
 ('terraform + az · P1 when needed','Dedicated MetLife infrastructure / Azure pipelines.','Validate and plan infrastructure; authorised MetLife pipelines apply changes and run permitted Azure operations.'),
 ('Target repository toolchain · conditional','Isolated generated-project job.','Use the compilers, package managers and checks declared for that request. No arbitrary tool installation.')])
 +note('Version readiness · pending','The backend currently declares Python ==3.14.7. Confirm an available, approved interpreter and reconcile that exact pin before setup. Pin the agreed Node/npm and other CLI versions; this reference does not prove VDI installation.')
)

add('SAD-METLIFE-SETUP','MetLife-led process · enable development',
 p('These steps describe responsibilities and dependencies. MetLife confirms the applicable process and participants; they are not a fixed approval sequence or a requirement for separate people.')
 +steps([
 ('Confirm the request and review plan','MetLife supplies the use case, rules, expected examples and permitted fixtures. The admin records the <a href="#SAD-CHECKPOINTS">review plan</a>. Output: an agreed request and assigned participants.'),
 ('Complete applicable registration and AI governance','MetLife Architecture / Governance: confirm EA/ERI, DPC, PRA, RUAI and AI ARB/ARB applicability and sequence. AIAE supplies component and data-flow notes. Output: decisions and conditions for dependent onboarding; technical/EA ownership and funding remain open.'),
 ('Enable VDI and software access','MetLife Workplace / Engineering: provide VDI access, Docker permission, AIAE’s PostgreSQL, approved Python/Node tooling and package/image routes. Repository owners grant access to both repositories. Output: working clone, push, build and database checks.'),
 ('Enable and verify MetIQ','MetIQ / Identity / DevSecOps owners: register the consumer, provision required groups and certificate/token access, and confirm endpoint, model IDs, limits and allowed data. Output: a permitted request succeeds; denied, expired and revoked access behave as expected.')])
 +note('Development start condition','Required VDI tools, repository access, AIAE’s PostgreSQL and the approved MetIQ route work. Independent screens, data design or mock work can proceed while a dependency is pending. Model-backed work waits for working MetIQ access.')
 +p('<b>AIAE provides:</b> component needs, package requirements, required operations, data-flow notes and setup/check results. MetLife submits enterprise requests and grants access.'))

add('SAD-METLIFE-DELIVERY','MetLife-led process · environment and delivery',
 '<span id="SAD-PILOT" aria-hidden="true"></span>'
 +p('MetLife prepares the shared environment and delivery route. Steps can run in parallel with development; each dependency must be ready before it is used.')
 +steps([
 ('Provision through CAF','MetLife CAF / Cloud / Network: select hosting and region; map both repositories to approved pipelines; provision compute, PostgreSQL, blob, secrets and routes. Agree backup, retention and restore ownership. Output: verified resources and named owners. AIAE supplies migrations, component notes and permitted draft templates.'),
 ('Verify access and delivery controls','MetLife DevSecOps / Security: confirm users, roles, service access and required APIM, CyberArk, Tool Broker and policy controls. Configure the registry, JFrog/package supply, pipelines and scans. Output: permitted/denied access results and a controlled delivery route.'),
 ('Receive the POC package','MetLife Engineering + Business follow the <a href="#SAD-08">handover checklist</a>. Output: an identified package, receiving owner and recorded receipt or requested corrections.'),
 ('Validate and decide','MetLife QA / Business / Release / Operations complete formal QA/UAT and remaining checks. Output: acceptance or findings, release conditions and support ownership. Production use requires its own MetLife decision.')], start=5)
 +note('Provisioning and process authority','MetLife selects the hosting service and applies enterprise changes through authorised pipelines. AIAE does not build enterprise approval or provisioning workflows. A ticket tracks progress; it does not grant permission.')
 +p('<a href="AIAE_Infrastructure_Requirements.html">Component requirements</a> · <a href="#SAD-ACCESS">Access decisions</a> · <a href="#SAD-08">Responsibilities after handover</a>.'))


add('SAD-GUARDRAILS-INPUT','AI guardrails · inputs and decisions',
 p('Guardrails prevent unpermitted actions. Evaluators check the quality and behaviour of an output. Neither can replace the business owner or grant an agent new authority.')
 +guardtable([
 ('G01 · Input check','Accept permitted file types and readable content. Reject incomplete or unsafe input with a reason.','Upload / intake'),
 ('G02 · Unsafe instructions','Treat documents and tool replies as data. Block attempts to change instructions, permissions or scope.','Intake / context / tool results'),
 ('G03 · Sensitive data','Block secrets and restricted fields before model calls, file exports and logs.','Model route / files / logging'),
 ('G04 · Data separation','Enforce project and regional access. Withdraw access to sources and derived context when permission ends.','API / database / storage'),
 ('G05 · Source grounding','Link facts and rules to permitted sources or confirmed decisions. Keep unknowns and conflicts visible.','Requirements / design'),
 ('G06 · Agent permissions','Give each task only its permitted data and tools. A supporting agent cannot expand access.','API / workflow'),
 ('G07 · Tool actions','Check operation, inputs, destination and current permission before every action and retry.','Tool execution boundary'),
 ('G08 · Human decisions','Apply the POC review plan and required MetLife results to the exact version. Reject stale decisions and agent self-approval.','Configured checkpoint'),
 ('G09 · Scope and version','Hold dependent work after a material scope change. Do not overwrite newer artifacts with stale results.','Workflow / write / merge'),
 ('G10 · Design check','Check ER models, mappings and selected technology against the agreed design. System architecture generation stays excluded.','Data design / before build')])
 +note('A denial is a stop, not a suggestion','Record the control ID and reason, preserve the current version and hold the affected action. Continue only after the owner resolves the issue and the applicable check passes.')
 +p('These are required design controls. File limits, selected tools and implementation results must be agreed and verified; no proposed blueprint limit is treated as already approved.'))

add('SAD-GUARDRAILS-BUILD','AI guardrails · build and handover',
 p('Apply these controls to the identified code and runtime. A branch merge or model-generated review does not prove that the application passed its checks.')
 +guardtable([
 ('G11 · Output completeness','Check required fields, files and references before passing an output to the next stage.','Agent / stage handoff'),
 ('G12 · Code and packages','Use approved dependencies and actual build/check results. Do not weaken expected tests to make code pass.','Code review / build'),
 ('G13 · Protected branches','Use permitted feature branches and reviewed PRs. MetLife controls main and production branches.','Git permissions'),
 ('G14 · Runtime isolation','Separate previews, builds and generated POCs from platform administration and higher environments.','Worker / POC runtime'),
 ('G15 · Infrastructure access','Prepare permitted templates/checks only. MetLife applies enterprise changes; no agent apply/destroy privileges.','Tool / environment permissions'),
 ('G16 · Execution limits','Use agreed timeout, retry and resource caps. Preserve attempt counts on restart; stop at the limit.','Worker / model calls'),
 ('G17 · Result traceability','Link basic-check results to the exact inputs, commit and image where used. Missing mandatory results hold handover.','Check results / package'),
 ('G18 · Action history','Keep safe run IDs, versions, actions and results. Agents cannot rewrite earlier results; a recording failure holds the action.','Run history / storage'),
 ('G19 · Improvement boundary','Platform self-improvement is excluded: no automatic learning or platform edits. Permit only human-reviewed business-process simulation using Japan test data.','Scope / change control')])
 +cards([
 ('Current-scope interpretation','G08 follows configured POC reviews and required MetLife processes. G16 limits execution; it is not project budgeting. G18 records run results; enterprise audit management remains external.'),
 ('Blueprint distinction','G19 excludes platform self-improvement. The separate Japan POC demonstration compares baseline and candidate business-process results after human review. It does not train models, change AIAE or deploy to production. Authorised engineers retain platform change control.')])
 +p('<a href="#SAD-LIMITS">Operating values and owners to confirm</a>.'))

add('SAD-POC-GUARDS','Guardrails in the generated POC',
 p('R01–R08 apply to the selected lead-management demonstration. Use approved test fixtures and mock interfaces; these controls do not authorise live customer contact.')
 +table(['Control','What the POC must demonstrate','Example check'],[
 ('R01 · Permission','Use current consent, purpose and channel permission before a simulated contact.','Missing or withdrawn consent holds the action.'),
 ('R02 · Contact limits','Apply the agreed contact windows and frequency rules.','A boundary-time or repeated-contact case is held correctly.'),
 ('R03 · Content','Treat generated wording as a draft and use approved product facts and disclosures.','An unsupported claim or injected instruction is rejected.'),
 ('R04 · Data minimisation','Use only permitted fields and keep outputs inside the project/region boundary.','Restricted fields are excluded from prompts and logs.'),
 ('R05 · Human decisions','Use the required human review for the exact content or rule version.','Changed content cannot reuse an earlier decision.'),
 ('R06 · Identity and handoff','Hold ambiguous matches and preserve one accountable owner.','Duplicate or unclear handoff does not create a second assignment.'),
 ('R07 · Safe retry','Use stable operation IDs and reconcile uncertain results before retrying.','Timeout/restart does not repeat a simulated action.'),
 ('R08 · Traceable results','Record the rule, permission, content and result versions needed to explain the example.','A missing required result holds the affected action.')])
 +note('MetLife supplies the business rules','Do not invent consent defaults, contact windows, matching rules or local requirements. The business/data owners confirm the rules and expected examples before dependent build work.')
 +p('<a href="#SAD-EVALUATOR-STAGES">Select the corresponding evaluation checks</a>.'))

h=170
checks=box(15,20,210,85,'1 · Select checks',('Stage + artifact version','Applicable requirements',))
checks+=box(265,20,210,85,'2 · Run evaluators',('Rule / execution / judge','Independent expected result',))
checks+=box(515,20,210,85,'3 · Record outcome',('PASS / FAIL / BLOCKED','Result + next action'),'teal')
checks+=arrow('M225 62 H265',h)+arrow('M475 62 H515',h)
checks+='<rect x="15" y="130" width="710" height="35" rx="5" fill="#fcf4e7" stroke="#b48340"/><text x="370" y="153" text-anchor="middle" font-family="Arial,sans-serif" font-size="16" fill="#103f59">Required checks + configured reviews + MetLife results → continue</text>'
checks+=arrow('M620 105 V130',h)
add('SAD-EVALUATORS','Evaluator framework and decisions',
 p('An evaluator checks one defined output or behaviour and records the result. The blueprint catalogue contains 317 proposed evaluators: 105 rule checks, 103 execution checks and 109 model-judge checks.')
 +svg('Run applicable evaluators, record the outcome and resolve configured reviews and required MetLife process results before continuing.',h,checks)
 +table(['Evaluator type','What it checks','Example'],[
 ('R · Rule','Structure, access, required fields and versions using deterministic checks.','Reject a field mapping with a missing key or a stale source version.'),
 ('E · Execution','Run behaviour and compare observed results with independently agreed expectations.','Interrupt and resume a run; verify no duplicate write.'),
 ('J · Model judge','Assess grounding, meaning, completeness and uncertainty against permitted source material.','Identify an invented rule or an omitted exception.')])
 +table(['PASS','FAIL','BLOCKED'],[('Required checks passed for this version. Complete configured reviews and required MetLife processes.','Record the defect, correct it and rerun affected checks. Keep the failed result.','Resolve missing input, access or evidence. An unrun mandatory check cannot pass.')])
 +note('Independent authority','A model judge cannot override a failed rule or execution check. Define expected results before evaluating the generated output. No check can approve scope, grant permission or replace MetLife acceptance.')
)

add('SAD-EVALUATOR-STAGES','Stage checks and example',
 p('Select the checks needed for the request. Record the expected result before running generated code. The 317-check catalogue is a reference, not a mandatory test suite for every POC.')
 +table(['AIAE stage','Required verification','Catalogue groups'],[
 ('1 · Context','Current, permitted sources; supported statements; unresolved gaps.','D1–D4, 01–02'),
 ('2 · Requirements','Source-linked rules, exclusions and agreed expected cases.','D5, 02, 05–06'),
 ('3 · Design and plan','Screens, ER, mappings and failure paths match the request.','D6, 03–04, 07, 09'),
 ('4 · Build','Permitted edits, approved packages and valid schema/API contracts.','11–15, 17–22'),
 ('5 · Development checks','Normal, error, permission and restart results for this version.','24–25 + affected groups'),
 ('6 · Handover','Setup, designs, results and known limits for the package.','25–26')])
 +'<div class="sad-example"><h2>Example · simulated nurture-message request</h2><p>Illustrative only. Before build, the business reviewer supplies the rule version, permitted fields and expected outcomes for synthetic cases.</p>'
 +table(['Selected check','Independent expected result','Failure action'],[
 ('Rule · field mapping','Generated fields match the agreed mapping; no extra customer fields.','Block build; data reviewer resolves the mismatch.'),
 ('Execution · permission case','The supplied withdrawn-consent fixture produces no simulated send event.','Hold candidate; AIAE corrects and reruns the case.'),
 ('Model judge · message draft','Every product claim is supported by the supplied facts; no invented benefit.','Return flagged wording to the assigned business reviewer.')])
 +'<p><b>Record:</b> check, source and candidate versions; expected/actual result; evidence and reviewer. Missing mandatory results block continuation.</p></div>'
)

# Principal-architecture review: concrete contracts and source-backed design.
# Each row follows a real request boundary; arrows show message order, not timing.
h=510
seq=''
for i,(title,lines,tone) in enumerate([
 ('1 · Workspace → API',('Send a typed command and Idempotency-Key.','API checks the user, system, version and conversation.'),'blue'),
 ('2 · API → PostgreSQL',('Commit agent_runs + queued event together.','Return 202 with the durable run ID.'),'blue'),
 ('3 · Worker → workflow',('Claim queued work with a lease; renew while active.','Load the scoped graph checkpoint and call permitted tools.'),'blue'),
 ('4 · Workflow → records + files',('Persist progress events and identified output artifacts.','Check file readiness before publishing a completed output.'),'blue'),
 ('5 · Workspace ← saved events',('Read status or replay events after the last sequence.','A disconnected browser does not cancel durable work.'),'teal')]):
 y=10+i*100
 seq+=box(25,y,690,82,title,lines,tone)
 if i<4:seq+=arrow(f'M370 {y+82} V{y+100}',h)
add('SAD-RUNTIME','How a request runs',
 p('Durable commands currently cover context, requirements and data design. Code-change work uses a separate code-run service. The six-stage product journey is broader than the implemented durable-command union.')
 +svg('Request sequence from workspace to API, PostgreSQL queue, worker, graph, records and replayed progress.',h,seq)
 +table(['Record','Purpose'],[
 ('agent_runs / agent_run_events','One submitted command, worker ownership and replayable progress.'),
 ('executions / execution_operations','Agent activity, model/tool versions and reconciliation of external actions.'),
 ('code_runs / code_run_events','Separate code-change lifecycle, plan, base commit, worktree and checks.')])
)

add('SAD-RUN-STATES','Pause, resume and cancellation',
 p('A command can finish waiting for a person while its workflow remains open. A later answer or decision is a new command that resumes the same scoped graph state.')
 +table(['State / trigger','Required transition and effect'],[
 ('queued → running','A worker claims the row using a database lock and lease. A competing worker cannot own the same active lease.'),
 ('running → waiting_human','Persist the current checkpoint and awaited artifact/question. End this command’s event stream after its saved events are delivered.'),
 ('Person replies or decides','Submit a new command. Validate the current phase, system/version, conversation and exact artifact or question-batch ID before resuming.'),
 ('running → completed / failed','Save final events and actual outputs or a safe error. Failure does not imply that earlier external actions were undone.'),
 ('Cancel requested','Queued work can cancel immediately. Running work stops cooperatively; show cancellation pending until the worker confirms it has stopped.'),
 ('Worker lost / lease expired','Reclaim eligible work, increment the attempt count and recheck authority. Reconcile uncertain effects before continuing.'),
 ('Browser reconnects','Read the existing run and replay events after its last sequence. Do not resubmit work merely because the stream disconnected.')])
 +cards([('Code-level evidence','Queue claiming, heartbeat, ordered events, cancellation requests and scoped graph-resume validation are present. This review did not execute recovery on MetLife VDI.'),('Required verification','Kill a worker before and after a tool action; replay a decision; revoke access; cancel a command with child processes. Confirm final state and absence of duplicate effects.')])
 +note('Current limit','The worker lease is not an overall execution deadline. The current configuration explicitly has no overall run deadline. A bounded operating profile and process-tree cancellation must be implemented and demonstrated before relying on those controls.'))


# Readable physical ER views. Selected edges only; the dictionary retains all constraints.
def entity(x,y,title,fields,tone='blue'):
 fill,stroke=('#edf6fb','#087abd') if tone=='blue' else ('#edf7f4','#168a87')
 result=f'<rect x="{x}" y="{y}" width="210" height="112" rx="5" fill="{fill}" stroke="{stroke}"/><text x="{x+12}" y="{y+24}" font-family="Arial,sans-serif" font-size="15" font-weight="bold" fill="#103f59">{escape(title)}</text><path d="M{x} {y+35} H{x+210}" stroke="{stroke}"/>'
 for i,field in enumerate(fields):
  result+=f'<text x="{x+12}" y="{y+55+i*21}" font-family="Arial,sans-serif" font-size="14" fill="#345a70">{escape(field)}</text>'
 return result

def rel(path,x,y,label,h):
 return arrow(path,h)+f'<text x="{x}" y="{y}" font-family="Arial,sans-serif" font-size="13" fill="#345a70">{escape(label)}</text>'

h=540
core=entity(10,10,'systems',['PK id','system_key / status','working_version_id*'])+entity(520,10,'system_versions',['PK id','FK system_id','version_no'])
core+=rel('M220 65 H520',340,55,'1 : N',h)
core+=entity(10,210,'work_items',['PK id','FK system_version_id','parent_id*'])+entity(265,210,'conversations',['PK id','FK system_version_id','FK system_id'])+entity(520,210,'artifacts',['PK id','FK introduced_in_version_id','FK system_id'])
core+=rel('M625 122 V165 H115 V210',120,195,'1 : N',h)+rel('M370 165 V210',375,195,'1 : N',h)+rel('M625 165 V210',630,195,'1 : N',h)
core+=entity(265,410,'messages',['PK id','FK conversation_id','reply_to_id*'])+entity(520,410,'artifact_objects',['PK id','FK artifact_id','object key + checksum'],'teal')
core+=rel('M370 322 V410',378,370,'1 : N',h)+rel('M625 322 V410',633,370,'1 : N',h)
add('SAD-DB-CORE','Core schema · projects and source data',
 p('A system is the project. Its version groups the requirements, conversations and source artifacts used for a POC. The diagram shows only the core workflow relationships.')
 +svg('Core project records: a system has versions; a version has work items, conversations and artifacts. Conversations have messages. Artifacts have stored file objects.',h,core)
 +'<div class="sad-boundary-notes"><p><b>Metadata and file bytes</b>artifacts records the document and its origin. artifact_objects identifies the stored bytes, checksum and retention state.</p><p><b>Same project and version</b>Composite foreign keys keep related records within the intended system/version. A file name alone is not a reliable reference.</p></div>'
 +p('PK = primary key; FK = foreign key. 1 : N permits zero or more child records. Shown child links are required. * Working-version, parent and reply references are optional.')
 +p('<a href="references/AIAE_Database_Schema.html#project">Read field details and rules</a> · <a href="assets/AIAE_Platform_Core_ER.png">Core ER diagram · PNG</a>. Access and operational support tables remain outside this focused view.'))

h=358
runer=''
for x,y,title,fields in [
 (10,10,'agent_runs',['PK id','FK system_version_id','request / status / lease']),
 (265,10,'executions',['PK id','FK system_version_id','thread / checkpoint IDs']),
 (520,10,'code_runs',['PK id','FK execution_id*','base SHA / plan / state']),
 (10,210,'agent_run_events',['PK id','FK run_id','UNIQUE run + sequence']),
 (265,210,'code_check_results',['PK id','FK run_id → code_runs','result / exit code']),
 (520,210,'delivery_candidates',['PK id','FK code_run_id*','commit / image / versions'])]:
 runer+=entity(x,y,title,fields,'teal' if y==210 else 'blue')
runer+=rel('M115 122 V210',123,170,'1 : N',h)+rel('M475 65 H520',478,55,'1 : N*',h)
runer+=rel('M625 122 V165 H370 V210',380,195,'1 : N',h)+rel('M625 165 V210',632,195,'1 : N*',h)
add('SAD-DB-RUNS','Core schema · runs, checks and handover',
 p('A command, an agent execution and a code change are separate records. Together they retain the request, recoverable work and the version proposed for handover.')
 +svg('An agent run has ordered events. An execution may have code runs. A code run has check results and can be referenced by delivery candidates.',h,runer)
 +'<div class="sad-example"><h2>Worked trace · illustrative record IDs</h2><div class="sad-trace-row"><span>Context command<br/><b>AR-01</b><small>correlation_id = C-01</small></span><i>associated with</i><span>Context execution<br/><b>EX-01</b><small>correlation_id = C-01</small></span></div><p>Match the correlation ID within the same project/version and inspect the attempt. This is a logical association, not a direct foreign key or a guaranteed one-to-one relationship.</p>'
 +'<div class="sad-trace-row"><span>Build execution<br/><b>EX-02</b></span><i>FK ←</i><span>Code run<br/><b>CR-01</b><small>execution_id = EX-02</small></span><i>FK ←</i><span>Candidate<br/><b>DC-01</b><small>code_run_id = CR-01</small></span></div><p>The code run uses a separate lifecycle. Its required context_package_id identifies the source artifact; its check results reference CR-01. These aliases illustrate populated links, not an observed run.</p></div>'
 +'<p class="sad-caption">* execution_id and code_run_id are optional. Other shown child links are required. No direct agent_runs → executions FK is declared. Thread/checkpoint IDs are logical references to framework-managed storage.</p>'
 +p('<a href="references/AIAE_Database_Schema.html#execution">Read run and execution fields</a> · <a href="references/AIAE_Database_Schema.html#delivery">Read code and candidate fields</a> · <a href="assets/AIAE_Platform_Execution_ER.png">Execution ER diagram · PNG</a>.'))

# Main-document field guides stay short; the linked dictionary contains every
# declared field and constraint for the selected core workflow tables.
core_schema = {t['table']: t for t in read_core_schema(Path(__file__).resolve().parents[5])}
def schema_cards(specs):
 result = '<div class="sad-schema-cards">'
 for name, purpose, fields, rule in specs:
  cols = {c['name']: c for c in core_schema[name]['columns']}
  result += f'<article class="sad-schema-card"><h2><a href="references/AIAE_Database_Schema.html#{name}">{name}</a></h2><p>{purpose}</p><dl>'
  for field in fields:
   c = cols[field]
   key = 'PK · ' if c['primary_key'] else ''
   required = 'optional' if c['nullable'] else 'required'
   result += f'<div><dt>{escape(field)}<span>{key}{escape(c["type"])} · {required}</span></dt><dd>{escape(c["description"])}</dd></div>'
  result += f'</dl><p class="sad-schema-rule"><b>Key rule:</b> {rule}</p></article>'
 return result + '</div>'

add('SAD-DB-FIELDS','Core fields · project and source identity',
 p('Selected fields explain how AIAE keeps each request and source version identifiable. Select a table name for all of its fields, defaults, references and validation rules.')
 +schema_cards([
 ('systems','One managed project / application.', ['system_key','working_version_id','current_stage'], 'system_key is unique within its workspace. The working version must belong to the same system.'),
 ('system_versions','One version of the project baseline.', ['system_id','version_no','based_on_id'], 'The system/version number is unique. A prior-version reference stays within the same system.'),
 ('artifacts','Metadata for a source or generated output.', ['introduced_in_version_id','artifact_revision','extraction_status'], 'The introduced version belongs to the same system. Optional work-item links must match that version.'),
 ('artifact_objects','The exact file bytes behind an artifact.', ['object_key','checksum_sha256','storage_status'], 'Container + object key + blob version is unique. Deleted objects need a deletion record and no legal hold.')])
 +'<p class="sad-caption">Conversation, message and requirement fields are in the <a href="references/AIAE_Database_Schema.html#context">core schema reference</a>. Azure Blob Storage holds file bytes; PostgreSQL holds their identity and state.</p>')

add('SAD-DB-RUN-FIELDS','Core fields · execution and candidate identity',
 p('These records connect recoverable engineering work to an identified code version. Selected fields are shown here; the linked table reference contains the full declaration.')
 +schema_cards([
 ('agent_runs','The command accepted by AIAE.', ['request_hash','idempotency_key','lease_expires_at'], 'A supplied idempotency key is unique for the system and requester; it is not a global key.'),
 ('executions','The agent activity and saved state.', ['thread_id','checkpoint_id','prompt_version'], 'Input/output artifact references stay within the same system. Checkpoint identifiers are logical links.'),
 ('code_runs','The controlled change to application code.', ['base_sha','allowed_paths','candidate_sha'], 'Plan and baseline identify the intended change. Composite references constrain its system ownership.'),
 ('delivery_candidates','The version prepared for MetLife.', ['commit_sha','image_digest','identity_hash'], 'The code-run link is optional; supplied artifact and code-run references must stay in the same system.')])
 +'<p class="sad-caption">Event ordering and actual check-result fields are in the <a href="references/AIAE_Database_Schema.html#delivery">core schema reference</a>. A stored field or constraint does not prove that the full workflow has been verified.</p>')

add('SAD-DATA-INTEGRITY','Data integrity, reviews and recovery',
 p('PostgreSQL holds platform state; file storage holds artifact bytes. Both must identify the same system, version and checksum before an output can be used.')
 +table(['Control','Design and acceptance condition'],[
 ('Scope and database roles','Check access in the API and apply the intended database scope. Qualify row-level policies with the actual runtime role; verify that it cannot bypass them or use migration privileges.'),
 ('Immutable result identity','Keep source hashes, candidate commits, check results and superseded decisions. A correction creates a new revision; it must not rewrite the result of an earlier failed check.'),
 ('Database / file consistency','Stage file bytes, calculate checksum and record metadata; expose only ready objects. Reconcile abandoned writes and missing bytes. Save failure status rather than publishing an incomplete artifact.'),
 ('Retention and withdrawal','Apply approved retention to sources, derived context, exports and backups. Honour holds. A named MetLife owner authorises deletion; no retention interval is assumed.'),
 ('Migration control','AIAE supplies reviewed Alembic revisions; the authorised environment owner applies them. Capture pre-change backup, revision and restore instructions. Never assume downgrade is safe after destructive changes.'),
 ('Restore consistency','Restore database and files from a matching recovery point. Verify referenced objects and frozen candidates, reconcile uncertain operations, then resume permitted work.')])
 +cards([('Proposed review-plan storage','Use an immutable, schema-versioned artifact for checkpoints, reviewer assignments and continuation conditions. Approval/input records link exact files; external results use identified artifacts and submission references.'),('Before this design is called implemented','Agree artifact types and validation, reviewer authority, uniqueness and stale-result rules. Add any necessary migrations and show configured-review and external-result tests. Existing approval tables alone are insufficient.')])
 +p('Migration 20261111_17 consolidates budgets into executions, worktree state into code_runs and tool calls into execution_operations. The focused diagrams use current declarations; they do not reintroduce removed tables.'))

add('SAD-SANDBOX','Generated-code execution boundary',
 p('Required design: generated code must run under a separate, restricted identity. File, command and network controls must be enforced outside the model.')
 +table(['Boundary','Required configuration','Proof before use'],[
 ('Identity and secrets','Unprivileged runtime and allowlisted environment; no inherited platform, Git or deployment secrets.','A fixture cannot read worker secrets or environment variables outside the allowlist.'),
 ('Filesystem','Mount only the candidate and fixtures. Read-only inputs; bounded writable output/temp. Block traversal, symlink escape and host access.','Attempted writes outside the candidate fail; platform and other projects stay unreadable.'),
 ('Network','Deny by default; allow only required approved destinations. Block host metadata and live market endpoints.','Unlisted egress fails; approved mock access succeeds without broader network access.'),
 ('Process and resources','Approved container or OS isolation; no privileged mode or host Docker socket. Cap CPU, memory, processes, disk and output.','A runaway process hits its cap; cancellation terminates descendants and releases the workload.'),
 ('Permission and result','Validate arguments, paths and versions before execution. Record exit code, bounded logs and candidate identity.','Denied or stale commands never launch. A killed or incomplete check cannot be marked passed.')])
 +p('<b>Owner and next action:</b> AIAE Engineering defines the execution adapter; MetLife Platform/Security agrees the permitted runtime. Verify the denial and cancellation cases before executing untrusted generated code. The document update does not claim that this implementation work is complete.'))


add('SAD-SERVICE-CONTRACTS','Model, tool and storage contracts',
 p('These are the required integration contracts. The common envelope is a design proposal; it must be reconciled with each adapter and MetIQ’s actual API before implementation.')
 +table(['Interface','Required request and result','Failure rule'],[
 ('Workflow → agent','schema_version, system/version, input artifact IDs/hashes, task, allowed actions and limits → structured output, source references and status.','Reject invalid or stale output. Missing business rules return a clarification; never silently fill them in.'),
 ('Model adapter → MetIQ','Approved deployment, task, permitted context, response schema and output limit → validated content, usage and provider request ID where available.','401/403: stop and correct access. 429/temporary failure: bounded backoff. Truncated/invalid output: bounded repair or hold. No direct-provider fallback.'),
 ('Worker → Git / tools','operation ID, repository, base SHA, allowed paths and typed command → actual diff/commit, exit status and evidence references.','Check current permissions and human changes. On uncertain writes, query the destination before retrying; never force an overwrite.'),
 ('API / worker → artifact store','Object key + bytes + type → container, object key, version, SHA-256, type and size. PostgreSQL keeps metadata.','A failed or missing write stays unavailable. Reconcile DB/file mismatch before an artifact or package becomes ready.'),
 ('Build → generated POC','Candidate manifest, own database path, test fixtures, mock contracts and permitted runtime config → preview and actual test results.','No platform credentials. Hold failed startup/schema/checks and retain bounded diagnostics.')])
 +note('Operation state is not exactly-once execution','execution_operations can record reserved, running, uncertain, succeeded, failed or cancelled. A lost response may hide a completed external effect. Stable operation keys and destination-specific reconciliation are required before retrying writes.')
 +p('<b>Before enabling an interface:</b> agree the owner, route, API/schema version, permitted data, credentials, limits and failure tests.'))



add('SAD-MODELS','MetIQ models and qualification',
 '<span id="SAD-MODEL-ROUTING" aria-hidden="true"></span>'
 +p('MetIQ availability and approval are unconfirmed. MetLife supplies deployment IDs and API capabilities. Start with one core model; agree comparisons and calibrate reviewer models against human-reviewed examples.')
 +table(['Category','Models to qualify through MetIQ','AIAE purpose'],[
 ('Core engineering · start here','GPT-6.1 Sol<br/>Claude Sonnet 5.5','Context, requirements, screen/data design, plans, code and development tests. Select one primary model using agreed POC examples.'),
 ('Complex reasoning · optional','GPT-6 Astra<br/>Claude Opus 5.5','Difficult changes, conflicting requirements and complex defects. Add only when the core model cannot meet the agreed quality cases.'),
 ('Light tasks · optional','GPT-6 Luna<br/>Claude Haiku 5.5','Classification, extraction, labels and summaries. Validate fields; keep material decisions with the core model and reviewers.')])
 +steps([
 ('MetLife confirms access','Confirm deployment/version, endpoint, credentials, data, region and quotas. Generated POCs need separate consumer permission.'),
 ('AIAE qualifies the adapter','Check Japanese/English cases, structured outputs, tools and code quality. Test denied access, throttling, timeout and invalid output.'),
 ('Record and control changes','Version model, prompt and schema choices with results. Recheck changes. Agents cannot select a new provider, increase permissions or bypass MetIQ.')])
)


# Deployment topology is a design pattern, not an instruction to activate another region.
h=350
regional=box(190,10,360,78,'Approved release package',('Reviewed code, images and templates','No project data or secrets'))
regional+=arrow('M370 88 V116 H185 V148',h)
regional+=f'<path d="M370 116 H555 V148" fill="none" stroke="#087abd" stroke-width="2" stroke-dasharray="6 4" marker-end="url(#arrow-{h})"/>'
for x,title,tone in [(15,'Approved region','blue'),(395,'Additional region · separate approval','teal')]:
 regional+=box(x,148,330,170,title,('Workspace, API and agent workers','Isolated generated-POC jobs','Own PostgreSQL, Blob and secrets','Own queues, state, logs and backups','Region-approved MetIQ route'),tone)
regional+='<text x="370" y="343" text-anchor="middle" font-family="Arial,sans-serif" font-size="14" fill="#345a70">Reuse the release package; keep regional runtime data separate.</text>'
add('SAD-REGIONAL','Regional deployment of AIAE',
 p('Deployment model: a separate AIAE installation in each approved region. MetLife selects the hosting region and the markets it serves; a market does not automatically require a separate installation.')
 +svg('An approved code and template package can be deployed independently into an approved region and a separately approved additional region. Each installation has its own platform services, POC runtimes, data, secrets, logs, backups and permitted model route. No regional runtime data is shared.',h,regional)
 +steps([
 ('Confirm the regional boundary','MetLife confirms hosting location, served markets, permitted model-processing locations, retention and recovery requirements, and operational ownership.'),
 ('Provision and configure','MetLife applies reviewed templates through authorised pipelines. Provide regional compute, PostgreSQL, Blob, secrets, network and monitoring; configure the approved MetIQ route.'),
 ('Verify before activation','Check regional isolation, permitted and denied access, model connectivity and restore. Record the accepted release/configuration and MetLife’s activation decision.')])
 +note('Data stays within its approved boundary','Do not share customer/project records, memory, indexes, logs, telemetry or backups across regions. Share only approved release assets without business data or secrets. Each additional installation requires separate scope and activation approval.')
 +p('<a href="assets/AIAE_Regional_Deployment.png">Regional deployment diagram · PNG</a> · <a href="AIAE_Infrastructure_Requirements.html">Infrastructure components</a>.'))

order=['SAD-01','SAD-DIAGRAM','SAD-POC','SAD-WORK','SAD-AGENTS','SAD-RUNTIME','SAD-RUN-STATES','SAD-GOVERNANCE','SAD-GUARDRAILS-INPUT','SAD-GUARDRAILS-BUILD','SAD-POC-GUARDS','SAD-EVALUATORS','SAD-EVALUATOR-STAGES','SAD-04','SAD-DB-CORE','SAD-DB-RUNS','SAD-DB-FIELDS','SAD-DB-RUN-FIELDS','SAD-DATA-INTEGRITY','SAD-CONTROLS','SAD-VERSIONS','SAD-SCOPE','SAD-SANDBOX','SAD-INFRA','SAD-REGIONAL','SAD-CLI','SAD-MODELS','SAD-STACK','SAD-FRONTEND','SAD-METLIFE-SETUP','SAD-METLIFE-DELIVERY','SAD-SERVICE-CONTRACTS','SAD-ACCESS','SAD-OPS','SAD-LIMITS','SAD-08']
PAGES.sort(key=lambda p:order.index(p[0]))
TOC = [
 ('SAD-01','AIAE and generated POC architecture','Purpose, platform diagram, system boundaries and generated POC design.','SAD-POC'),
 ('SAD-WORK','AI workflow, reviews and MetLife processes','Agent stages, durable execution, configurable reviews and responsible AI.','SAD-GOVERNANCE'),
 ('SAD-GUARDRAILS-INPUT','AI guardrails and evaluators','Platform controls, generated-POC safeguards, stage checks and the full catalogue.','SAD-EVALUATOR-STAGES'),
 ('SAD-04','Data, versions and controlled build','Core database relationships and fields, POC data design, safe edits and isolated execution.','SAD-SANDBOX'),
 ('SAD-INFRA','Technology, infrastructure and MetLife setup','Infrastructure, regional deployment, models, libraries and MetLife setup.','SAD-METLIFE-DELIVERY'),
 ('SAD-SERVICE-CONTRACTS','Interfaces, access and operating limits','Service contracts, access, operating limits and recovery.','SAD-LIMITS'),
 ('SAD-08','Handover and responsibilities','Package contents, receipt and MetLife responsibilities after handover.','SAD-08'),
]

# Current POC delivery boundary and implementation detail.
from delivery_alignment import VERSION, align_pages, align_toc
PAGES = align_pages(PAGES, 'SAD')
TOC = align_toc(TOC, 'SAD')

# One operating profile shared with Technical Design.
from blueprint_completion import VERSIONS, complete_pages, complete_toc
VERSION = VERSIONS['SAD']
PAGES = complete_pages(PAGES, 'SAD')
TOC = complete_toc(TOC, 'SAD')

# Consolidated scope and ownership wording.
from document_consistency import VERSIONS as CURRENT_VERSIONS, apply_pages
VERSION = CURRENT_VERSIONS['SAD']
PAGES = apply_pages(PAGES)
