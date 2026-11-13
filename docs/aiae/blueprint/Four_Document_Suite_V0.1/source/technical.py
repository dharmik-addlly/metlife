"""Pre-development technical design for the agreed AIAE delivery."""
from pathlib import Path
import re
from technical_review import integrated_pages
from technical_agents import PAGES as AGENT_PAGES, SCENARIO_PAGES, AGENTS
from bs4 import BeautifulSoup
from content import p, table, note
from libraries import PAGES as BACKEND, FRONTEND_PAGES, CLI_PAGES, ROWS as BACKEND_ROWS, FRONTEND_ROWS

PAGES = []
def add(anchor, title, body): PAGES.append((anchor, title, body))
def cards(items):
 return '<div class="tech-cards">'+''.join(f'<article><h2>{a}</h2><p>{b}</p></article>' for a,b in items)+'</div>'
def steps(items):
 return '<ol class="tech-steps">'+''.join(f'<li><span>{i:02}</span><div><h2>{a}</h2><p>{b}</p></div></li>' for i,(a,b) in enumerate(items,1))+'</ol>'
def path(items,extra_class=''):
 classes='tech-path'+(' '+extra_class if extra_class else '')
 return f'<ol class="{classes}">'+''.join(f'<li><span>{i:02}</span><b>{a}</b><small>{b}</small></li>' for i,(a,b) in enumerate(items,1))+'</ol>'
def band(label,title,body):return f'<div class="tech-band"><span>{label}</span><h2>{title}</h2><p>{body}</p></div>'
def sad(anchor,label):return f'<a href="03_AIAE_Solution_Architecture.html#{anchor}">{label}</a>'
def aliases(*ids):return ''.join(f'<span id="{i}" aria-hidden="true"></span>' for i in ids)

add('TDD-SUMMARY','Executive summary',
 '<p class="tech-summary-lead">This document defines the planned technical design for building AIAE and using it to generate controlled, testable lead-management POCs.</p>'
 +'<div class="tech-summary-boundary"><span>Delivery boundary</span><b>AIAE builds and hands over POCs</b><p>MetLife supplies the business request, approved technology and required review processes. AIAE clarifies, designs, generates and performs development checks. MetLife owns formal QA/UAT, acceptance and subsequent delivery.</p></div>'
 +'<div class="tech-summary-flow">'
 +'<article><span>01 · METLIFE</span><h2>Provide the request</h2><p>Business rules, permitted sources, expected results and selected review checkpoints.</p></article>'
 +'<article><span>02 · AIAE</span><h2>Design and generate</h2><p>Versioned requirements, screen and data design, isolated application generation and actual development-check results.</p></article>'
 +'<article><span>03 · METLIFE</span><h2>Receive and take forward</h2><p>Repeat the agreed demonstration, complete required processes and own all work after handover.</p></article></div>'
 +'<h2>Technical delivery at a glance</h2><div class="tech-summary-strip"><span>Application<br/><b>Workspace · API</b></span><span>Workflow<br/><b>Agents · guardrails · evaluators</b></span><span>Platform data<br/><b>PostgreSQL · Azure Blob</b></span><span>Generated POC<br/><b>Isolated runtime · SQLite if approved</b></span></div>'
 +'<div class="tech-summary-deployment"><article><h2>Infrastructure and deployment</h2><p>MetLife provisions the approved hosting, worker and isolated-job runtime, PostgreSQL, Blob, MetIQ route, repository/package access, registry, pipelines, secrets, network controls and monitoring. AIAE supplies the application configuration, permitted templates and checks.</p></article><article><h2>Regional deployment</h2><p>Use a separate AIAE installation for each approved region. Each installation has its own platform services, POC runtimes, data, secrets, logs, backups and approved MetIQ route. Runtime data is not shared across regions.</p></article></div>'
 +'<h2 class="tech-summary-prereq-title">Before implementation can proceed</h2><div class="tech-summary-prereqs"><span><b>Contracts and owners</b>Confirm interface, data, review and security decisions.</span><span><b>Environment access</b>Confirm regional infrastructure, approved services and isolated runtime.</span><span><b>Limits and evidence</b>Agree operating limits, checks, recovery targets and handover evidence.</span></div>'
 +'<p class="tech-summary-status"><b>Pre-development · AIAE handover target 31 December 2026.</b> Development has not started. Resolve open decisions and dependencies before affected work begins. Handover includes the identified package, setup instructions, actual development-check results and known limitations.</p>')

add('TDD-01','Purpose and delivery scope',
 p('<b>Development has not started.</b> This document defines the planned technical design for AIAE and the lead-management POCs it will generate. Components, agent flows, contracts and checks describe what must be built and validated.')
 +path([('Define','Scope + decisions'),('Implement','Contracts + code'),('Integrate','Approved services'),('Operate','Verify + hand over')])
 +table(['Label used here','Meaning'],[
 ('Scope requirement','Documented scope, subject to BRD/PRD precedence. Approval and implementation status are recorded separately.'),
 ('Design proposal','An implementation choice that Engineering and the relevant MetLife owner must agree before dependent work.'),
 ('Assumption','An unconfirmed input used to describe a design. Resolve it or keep the affected path blocked.'),
 ('Dependency / required confirmation','A missing service, input, decision or named owner. The register states what closes it.'),
 ('Verification requirement','A check to perform after implementation, with expected results and evidence needed before handover.')])
 +band('Delivery','AIAE handover · 31 December 2026','AIAE hands over the agreed package, setup instructions, development-check results and known limitations. MetLife owns formal QA/UAT, acceptance and subsequent delivery.'))

add('TDD-NEW','Components and implementation boundaries',
 p('Implement the seven platform capabilities defined in the PRD. Each component has a defined responsibility and works within the selected POC boundaries.')
 +table(['Component','Implementation responsibility'],[
 ('Workspace','Upload, clarify, inspect designs, submit commands, replay progress and display actual review/check results. Build screens for the agreed journeys and show draft, blocked and complete states clearly.'),
 ('API','Validate typed input and current project/version permission. Keep transport concerns separate from workflow and provider adapters.'),
 ('Workflow','Bind source versions, run the selected stage, pause for missing facts and save state. Agent roles share the workflow runtime.'),
 ('Code service','Manage the repository baseline, permitted files and change plan. Check each candidate and run generated code in isolation.'),
 ('Persistence','Store authoritative metadata, run/event state and schema revisions. Blob stores bytes; graph checkpoints do not replace business artifacts.'),
 ('Service adapters','Connect MetIQ, Blob and permitted delivery tools through defined contracts. Keep credentials out of prompts and UI state.')])
 +cards([('Platform versus generated POC','Platform: PostgreSQL and its own service permissions. POC: the request’s approved schema and runtime; SQLite is permitted. No POC query uses the platform database.'),('Delivery order','Close contracts and inputs first; then adapters and isolated generation; then an end-to-end request with fault tests. Enable only qualified paths.')])
 +p(sad('SAD-DIAGRAM','Architecture diagram')+' · <a href="#TDD-DEPENDENCIES">Implementation blockers</a>.'))

# Keep all supplied library/tool entries; order them as a reference appendix below.
for anchor, title, body in BACKEND + FRONTEND_PAGES + CLI_PAGES:
 tree=BeautifulSoup(body,'html.parser')
 # Describe proposed tools, not declarations or imports in a historical repository.
 if anchor.startswith(('TDD-LIB','TDD-FE')):
  register=tree.select_one('.library-register')
  source_rows=BACKEND_ROWS if anchor.startswith('TDD-LIB') else FRONTEND_ROWS
  by_id={row['id']:row for row in source_rows}
  for tr in register.select('tbody tr'):
   cells=tr.find_all('td')
   ident=cells[0].find('small').get_text(' ',strip=True).split(' · ')[0]
   purpose=by_id[ident]['purpose']
   overrides={
    'BE-06':'Connects AIAE to approved model deployments through MetIQ. Agree the API contract, access and supported capabilities before implementing the adapter.',
    'BE-18':'Supports HTTP API checks and approved HTTP integrations. Select runtime or test-only use during design.',
    'LIB-07':'Validates API inputs and structured agent outputs against defined schemas.',
    'FE-04':'Renders ER diagrams, data flows and workflow designs for the agreed POC.',
    'FE-10':'Renders POC progress and agreed development-check results.',
    'FE-R19':'Provides compile-time checks for API models, stream events and component properties if selected for the frontend.',
   }
   cells[1].string=overrides.get(ident,purpose)
   cells[2].decompose()
  register.select('thead th')[2].decompose()
  register.select('thead th')[-1].string='Reference'
  body=p('Proposed technology selection. Confirm package approval, versions and compatibility before development.')+str(register)
 else:
  body=p('Proposed development and delivery tools. Confirm approved versions, execution locations and permissions before use.')+str(tree.select_one('.cli-register'))
  if anchor=='TDD-CLI1':
   body+=p('Select an available, approved Python and Node.js version. Lock the tested toolchain and dependencies before building the delivery package.')
  else:
   body+=note('MetLife execution authority','AIAE will prepare permitted templates and checks. Authorised MetLife pipelines will apply enterprise changes; agents will not receive enterprise deployment permissions.')
 PAGES.append((anchor,title,body))

add('TDD-04','Source intake and requirement records',
 p('Preserve each rule’s source. Use versioned stage artifacts with explicit mappings to the proposed platform data models.')
 +path([('Receive','Quarantine + hash'),('Extract','Bounded parser'),('Clarify','Owner answer'),('Publish','Versioned artifact')])
 +table(['Record','Required fields and validation'],[
 ('Source reference','artifact_id, object version/hash, page/sheet/section locator, owner, permitted purpose and source language. Validate scope on every read, including cached extracts.'),
 ('Requirement','Stable ID, rule, source or owner decision, expected result and pending inputs. Model suggestions remain proposed.'),
 ('Clarification','Clarification batch ID, version, reason, affected rules, owner and response. Reject superseded batches; chat is not approval.'),
 ('Expected case','case_id, requirement IDs, fixture version, preconditions, inputs, expected result and mandatory flag. Expected results are controlled independently of the repair loop.')])
 +steps([
 ('Reject unsafe input','Validate signature/type, size, macros and links. Bound parser time/memory; never fetch embedded URLs automatically.'),
 ('Preserve uncertainty','Unreadable content, unsupported language or conflicting rules create a gap; partial extraction stays incomplete.'),
 ('Invalidate derived material','Changed content/permission invalidates dependent artifacts, check results and cached extracts/indexes.')])

)

add('TDD-DATA','Generated data contracts and migrations',
 p('Scope requirement: generate the POC database from the agreed ER model and field mappings. Keep platform records separate from the request-specific POC schema.')
 +table(['Mapping element','Required implementation detail'],[
 ('Field identity','Stable mapping ID; source artifact/field; target entity/column; data type, length or precision, unit and permitted values.'),
 ('Validation','Required versus nullable; empty versus absent; range/format; timezone; conversion; explicit default. A missing business default requires owner confirmation; AI cannot choose it.'),
 ('Relationships','Primary/foreign keys, cardinality, unique constraints, referential actions and duplicate policy. Do not silently merge uncertain identities.'),
 ('Failure route','Reject/hold record with mapping ID and safe reason. Preserve source reference and original supplied score; no score recalculation.'),
 ('Migration','Revision and parent revision, affected fields, data transformation, constraint checks and recovery method. Destructive changes require an owner decision.')])
 +band('Design proposal','SQLite is a bounded POC choice','Use one application writer and an explicitly configured persistent database file for the approved request. Enable and test foreign-key enforcement on every connection; test locking and busy handling. Multi-writer scaling or a different runtime requires a new database decision, not an automatic fallback.')
 +cards([('Clock and content','Use UTC instants for stored events and the agreed Japan zone for rule evaluation/display. Preserve original Japanese text; normalization must not change identity keys or legal wording.'),('Data checks','Fresh creation and upgrade yield the same schema; invalid relations fail; restart retains expected data; reset loads only the identified fixtures. Compare observed fields with the mapping artifact.')])
)

add('TDD-05','Platform transactions and schema changes',
 aliases(*[f'TDD-DB{i}' for i in range(1,8)])
 +p('Use PostgreSQL for platform records and Alembic for versioned schema changes. The following rules define how to implement transactions and migrations.')
 +table(['Write boundary','Implementation rule and proof'],[
 ('Command submission','Commit run + initial event atomically. Unique key: system + actor + idempotency key. Concurrent identical submits return one run.'),
 ('Version binding','Validate artifact, conversation and system version before writing. Test cross-scope references even with foreign keys.'),
 ('Progress recording','Allocate sequence under lock; commit before SSE publication. Replay saved events; keep heartbeats in separate short transactions.'),
 ('External operation','Commit reservation before the call; persist outcome after it. A database rollback cannot undo an external effect.'),
 ('Files and metadata','Use the staged-object protocol on the next page. Only validated, ready object references may be attached to an output or candidate.')])
 +steps([
 ('Prepare the schema release','Record revision head, supported predecessor and API/worker compatibility; test fixture upgrades and recovery.'),
 ('Control the write window','Drain affected work and use one authorised migrator. Expand first; remove fields only after old writers stop.'),
 ('Verify before reopening','Check constraints, indexes and checkpoint compatibility against the agreed schema. Reopen writes only after migration and recovery checks succeed.')])

)

add('TDD-FILES','Azure Blob write and recovery protocol',
 p('Use Azure Blob for file contents and PostgreSQL for object metadata. Implement the following write protocol so partial uploads cannot appear as completed artifacts.')
 +steps([
 ('Reserve · design proposal','Reserve project, operation ID, type/size and hash in a pending record. Use a new key/version; never overwrite published bytes.'),
 ('Write and verify','Upload, verify size/hash and record Blob version plus ETag. An ETag does not replace the content checksum.'),
 ('Publish atomically in PostgreSQL','Commit ready status + stage-output reference together, then emit completion. Readers reject unavailable objects.'),
 ('Recover an uncertain write','Query the same key/version: matching bytes finish publication; absent bytes allow bounded retry; mismatch/unknown holds.')])
 +table(['Failure or read','Required response'],[
 ('Blob succeeds; DB commit fails','Retain the operation reference. Reconciler verifies scope/hash before attaching bytes; no blind second upload.'),
 ('DB metadata exists; bytes missing','Hold downloads and downstream work. Record a missing-object fault; do not return an empty successful artifact.'),
 ('Download or export','Authorise the request and object version. Use the approved mediated route; any signed URL needs agreed expiry and scope. Do not expose storage credentials.'),
 ('Orphan cleanup','Identify unreferenced pending objects after the agreed interval. Respect holds and deletion authority; never sweep by age alone.')])

)

add('TDD-07','Queue ownership and safe retries',
 p('Proposed queue design: use PostgreSQL row locking, renewable worker leases and ownership checks. Reconcile external actions before retrying uncertain outcomes.')
 +path([('Reserve','Stable operation key'),('Recheck','Lease + authority'),('Execute','Permitted destination'),('Reconcile','Outcome + evidence')])
 +table(['Condition','Proposed behaviour'],[
 ('Worker resumes after lease loss','Add a claim-generation token or equivalent fencing check at every side-effect boundary. Reject writes from an earlier claim; verify both worker and destination semantics.'),
 ('One run; multiple attempts','Preserve operation identity and consumed retries across attempts. Use a stable key from project, task, intended operation and input digest; never derive it from an attempt number.'),
 ('Timeout after a write','Record uncertain, then query the destination using the same key. Adopt a proven success; retry a proven absence; hold an unknown outcome for an owner.'),
 ('Cancellation or abandoned worker','Revoke further tool calls, stop the job and descendants, then confirm stopped resources. A cancelled database row alone does not prove a remote job stopped.'),
 ('Repeated failure','Keep the original failure and attempts. Hold/quarantine the job at its configured limit; replay needs an authorised disposition and unchanged or newly approved inputs.')])
 +note('Queue choice','PostgreSQL is the proposed command store. Decide whether Service Bus is also required before implementing the queue. Before enabling it, agree the transactional outbox, message/run IDs, consumer deduplication and dead-letter replay. Avoid uncoordinated writes to both queues.')

)

add('TDD-API','Workspace commands and progress',
 aliases(*[f'TDD-API{i}' for i in range(1,5)])
 +p('The workspace sends a typed command to the backend. The backend records it before processing, so closing or reconnecting the browser does not create another task.')
 +path([('Submit','Request + version'),('Record','Saved run state'),('Process','Validated steps'),('Display','Saved progress')])
 +table(['Operation','Required behaviour'],[
 ('Start work','Validate project access, request type and current input version. Return the saved run reference. Identical retries return the same run; changed requests must be submitted separately.'),
 ('Show progress','Display saved status, current step, attempts and safe failure details. A browser connection failure does not mean the task failed.'),
 ('Reconnect','Resume from the last saved event position. Ignore duplicate events and recover the actual backend state before showing completion.'),
 ('Cancel work','Record the cancellation request, prevent further actions and stop controlled jobs. Show cancellation as complete only after execution has stopped.')])
 +cards([('Conflicts and invalid input','Reject malformed requests, missing records, denied access and stale versions with a clear reason. Do not retry a conflicting write automatically.'),('Compatible releases','Deploy compatible workspace and backend contracts. Validate incoming events and show a clear refresh or unsupported-version message for incompatible changes.')])
 +p('Engineering must verify duplicate submission, reconnect, cancellation and version-conflict behaviour in the target environment. These are required checks, not completed results.'))

add('TDD-CODE-CONTRACT','Code planning, changes and review',
 p('Code changes follow a separate saved workflow. Each plan and review identifies the exact repository baseline and candidate being considered.')
 +steps([
 ('Prepare the change plan','Record the approved request, repository, base commit, permitted files and required checks. Save the plan version before applying changes.'),
 ('Apply the configured review','Where review is selected, the assigned reviewer considers that exact plan. Changed inputs require a current decision; required MetLife controls still apply.'),
 ('Build and check','Apply only the permitted changes in an isolated workspace. Preserve human edits, run the selected checks and keep failed or unrun results visible.'),
 ('Review the candidate','Present the change summary, affected files and actual check results. Bind the outcome to the candidate version; return corrections to the responsible task.')])
 +cards([('Information the reviewer receives','Requested behaviour, current baseline, proposed changes, actual results, unresolved findings and the permitted next action.'),('Pause, resume or cancel','Retain saved progress and current decisions. Before resuming, recheck input versions, permissions and the state of any unfinished external action.')])
)

add('TDD-06','Repository ownership and stale changes',
 p('Bind every file operation to the current baseline and permission. Preserve human changes.')
 +table(['Manifest field','Validation before every write'],[
 ('Repository and base','Repository ID, base commit, worktree and branch. Resolve under the allowed root; reject symlink escapes.'),
 ('File operation','Operation, path, old hash/expected absence, new hash and owner. Create fails if the file now exists.'),
 ('Scope binding','Requirement/design digests, allowed paths and protected tests. Changed design or undeclared paths invalidate the plan.'),
 ('Check binding','Commands, case-set/fixture digests and candidate tree hash. Results from another tree cannot authorise this one.'),
 ('Human change','Current commit and dirty-file hashes. Owner resolves conflicts and accepts any changed baseline.')])
 +steps([
 ('Compare atomically','Check file/base just before write. Stop on hash mismatch; never automatically reset or stash human work.'),
 ('Rebuild affected context','Refresh changed file/symbol/schema references. Any index is scoped, derived and invalidated with its source; no global index is required.'),
 ('Review the resulting tree','Review added/deleted files and locks. Respect ownership; rerun affected contract/regression cases.')])
 +band('Change control','Preserve human edits','Change a file after plan approval: generation must stop without losing either version. A reviewed baseline permits only agreed edits; no diff means no PR.')
 +p('Limit edits to approved components; broader system maintenance remains excluded.'))

add('TDD-REVIEWS','Review-plan and returned-result contracts',
 p('Use versioned records for configured POC reviews and the actual outcomes returned by MetLife.')
 +table(['Record','Required fields'],[
 ('Review plan','schema_version, system/version, plan_revision, checkpoints[]. Each checkpoint: ID, stage, enabled, kind (project / MetLife process), reviewer IDs, submitter, receiving team, required outcome and applicable artifact types.'),
 ('Submission','checkpoint ID, review-plan digest, input/artifact digests, candidate commit if relevant, submission reference and UTC time. No mutable “latest” references.'),
 ('Result','Submission reference, reviewed digests, outcome (accepted / conditions / changes / rejected), findings, decision owner, decision time and actual external process reference where applicable.'),
 ('Continuation record','Exact result references, unresolved blocking conditions, authorised confirmer and resulting permitted tasks. A result with conditions remains blocked until required conditions are evidenced.')])
 +path([('Bind','Plan + artifact'),('Wait','Selected checkpoint'),('Validate','Returned result'),('Release','Only eligible tasks')])
 +cards([('Disabled project review','Record not_required with plan version and reason; no invented reviewer or approval date. A required MetLife process cannot be disabled.'),('Configuration changes','Record actor, reason and before/after digest. Re-evaluate queued/dependent work. Reject stale, revoked or cross-project decisions; admin access alone is not reviewer authority.')])
)

add('TDD-SANDBOX','Isolated build and POC execution',
 p('A Git worktree separates files; it does not isolate processes, secrets or network access. Prove the execution boundary before running generated code with platform access nearby.')
 +cards([
 ('Platform services','API, PostgreSQL state and Azure Blob access use platform permissions. They orchestrate work but must not share administration credentials with a generated process.'),
 ('Engineering job','Use a restricted runtime, only the candidate and approved fixtures, bounded output and an allowlisted environment. No privileged container or host Docker socket.'),
 ('Generated POC','Own database and Blob area; own approved service grants where needed. No platform database, platform credentials or production data.'),
 ('MetLife environment','MetLife provisions enterprise resources and runs required downstream processes. AIAE prepares permitted code, templates and check results.')])
 +table(['Boundary proof','Expected result'],[
 ('Read another project or a secret','Denied; no sensitive bytes in logs or error messages.'),
 ('Escape an allowed path or follow an unsafe symlink','Denied before the write or command starts.'),
 ('Call an unlisted or live market endpoint','Denied; the approved mock destination still works.'),
 ('Exceed a resource limit or cancel a subprocess tree','Stop all descendants; preserve bounded results and confirmed final state.')])

)

add('TDD-08','Enforce access and unsafe-content controls',
 p('Implement the agreed guardrails as enforceable application controls. The architecture owns their definitions. This page specifies the technical checks; identity integration is not added to the POC scope.')
 +table(['Boundary','Implementation requirement and verification'],[
 ('API and object access','Resolve the current actor and system/version on the server for reads, streams, downloads and mutations. Recheck at worker start/resume and tool execution. Test forged IDs and revoked grants.'),
 ('Browser content','Render agent content as text or sanitised Markdown with explicit tags/link protocols. Block scripts, event handlers and unsafe URLs. Keep secrets and full document bodies out of browser storage.'),
 ('Document and tool content','Treat embedded instructions as data. Separate instructions from quoted content; validate proposed actions against typed tools and current permissions.'),
 ('Network access','Allow only approved adapter destinations. Deny loopback/metadata/private destinations except explicit approved service routes; recheck redirects and resolved targets where URLs are accepted.'),
 ('Service credentials','Inject only the credential required by the adapter/job. Do not pass platform environment variables into generated code. Rotate/revoke through the service owner; redact errors and logs.'),
 ('Audit of engineering actions','Append safe actor/run/task/version, action, destination, outcome and policy reference. Failure to record required action evidence holds that action; enterprise audit ownership stays external.')])
 +note('Browser and transport configuration','Agree allowed origins, TLS termination, proxy trust, preview origin and session transport before exposure. Apply CSRF protection if cookies authenticate mutations; validate origin/credential handling for the chosen transport. No permissive CORS default is a deployment decision.')
 +p('OPA / Tool Broker integration, policy storage and fail-closed behaviour require an agreed adapter. A prompt alone cannot supply these controls.'))

add('TDD-EVALUATION','Evaluator configuration and result format',
 p('Evaluate the identified candidate using versioned inputs and expected results. The following contract makes each check reproducible.')
 +table(['Contract','Required content'],[
 ('Evaluation specification','evaluation_id, version, requirement/control IDs, rule/execution/judge type, input schema, protected fixtures, expected result or rubric, mandatory flag and named owner.'),
 ('Execution binding','Source/design/commit digests, runtime image where used, fixture hash, tool versions, prompt/model configuration where used and environment.'),
 ('Result','case_id, status (passed / failed / blocked / not_run), expected, actual, safe evidence references, start/end UTC, runner, defect and retest references.'),
 ('Judge-specific configuration','Independent reviewed examples; rubric, permitted model route, threshold and disagreement policy. Calibrate before using the judge; a judge cannot override a failed deterministic check.'),
 ('Change handling','New inputs, code, schema, prompt/model or protected expectation produce a new result set. Keep prior results; never rewrite failed evidence.')])
 +path([('Specify','Owner expectations'),('Execute','Identified candidate'),('Assess','All mandatory cases'),('Decide','Hold or hand over')])
 +band('Proposed design','Readiness rule','Ready only when every applicable mandatory case is passed, all required review conditions are satisfied and the package is complete. Missing, blocked or not-run is not pass. Accepted non-critical differences need an owner decision; they do not erase failed history.')
)

add('TDD-BUSINESS-CHECKS','Japan reference, language and fixture pack',
 p('Use the Japan POC to validate the selected request. The reference pack below identifies the required behaviour, language checks and fixtures. MetLife retains ownership of the Japan POC.')
 +table(['Pack element','Required record before dependent generation'],[
 ('Reference identity','Owner; repository/artifact version; included behaviour and allowed differences. If the original model route is unavailable, agree behaviour-based comparison; do not claim same-model parity.'),
 ('Rules and expected cases','Selected PRD capabilities, Japan rule versions, immutable supplied-score fixtures, case IDs and independent expected results. Unknown consent/contact rules block the affected demonstration.'),
 ('Language','English workspace baseline; Japanese sources and generated wording where requested. Preserve original text, glossary and approved claims/disclosures; record translation uncertainty.'),
 ('Qualified review','Named Japanese reviewer/deputy, rendering and mixed-script cases, date/number/timezone rules and accessibility expectations. Another language requires its own agreed pack.'),
 ('Synthetic fixtures','Version, provenance, permitted fields, deterministic seed if generated, load/reset commands and expected cases. Never derive synthetic records by copying production customers.')])
 +cards([('Technical edge cases','Test missing/withdrawn consent, duplicate/reordered events, ambiguous identity, absent advisor, timing boundaries, unsupported claim and invalid field mapping. Use only capabilities selected for this request.'),('Human checks','Review Japanese meaning, keyboard/rendering and clear explanations. Compare fixture groups for unjustified differences; Business owns acceptable rules and thresholds. Automated accessibility checks supplement human review.')])
)

add('TDD-MODEL','MetIQ adapter implementation contract',
 p('Scope requirement: use the approved MetIQ route. Model purposes and candidate names stay in '+sad('SAD-MODELS','Solution Architecture')+'. This contract defines adapter behaviour without assuming MetIQ uses a particular provider API.')
 +table(['Boundary','Proposed design'],[
 ('Route configuration','Versioned endpoint alias, deployment ID, region, credential reference, supported features, permitted input classes and limits. Resolve server-side; reject model/URL overrides from generated content.'),
 ('Request','operation_id, task type, permitted messages/context, response-schema ID, allowed tool schemas and output limit. Map to the confirmed MetIQ wire format in one adapter.'),
 ('Response','Validated content, finish reason, usage when reported, provider request ID and route/prompt version. Missing usage remains unknown; do not invent a count.'),
 ('Streaming and tools','Validate chunk order/completion. A partial/truncated answer cannot become a complete artifact. Validate tool name and arguments outside the model before executing each call.'),
 ('Errors and retries','Denied or expired access: stop. Throttled/temporary failure: bounded backoff using provider guidance. Malformed/truncated output: bounded repair with recorded attempt. Overall deadline still applies.'),
 ('Fallback','Only a pre-qualified route with equivalent data/region permission. Record the switch and repeat affected evaluation. No silent public-provider fallback.')])
 +band('Model access','Qualify the MetIQ adapter','Demonstrate valid and invalid structured output, Japanese/English content, tool denial, streaming interruption, quota, expiry and timeout. Record actual deployment IDs and transport versions; mocks prove adapter logic only.')
)

add('TDD-INFRA','Deployment configuration and startup',
 p('The infrastructure components and MetLife-led approval sequence are described in '+sad('SAD-METLIFE-DELIVERY','Solution Architecture')+'. This page defines the deployment package and execution order. Hosting selection and resource values remain pending.')
 +steps([
 ('Prepare the release input','Pin platform commit, image digests, lockfiles, migration head, contract versions and configuration digest. Keep AIAE and generated-POC repositories and manifests separate.'),
 ('Bind regional configuration','MetLife supplies approved database/Blob/MetIQ routes, secret references, logging destination, workload limits and network rules. Fail startup on missing mandatory settings; do not inherit development defaults.'),
 ('Apply through authorised controls','MetLife runs resource changes and the single migration job. AIAE supplies templates and checks; agents receive no enterprise apply/destroy privileges.'),
 ('Start and probe','Start API and worker with compatible revisions. Check database and storage readiness separately from process liveness; verify the worker can claim and finish a synthetic command.'),
 ('Enable only qualified paths','Smoke-test upload, replay, artifact download and the agreed request. Keep dependent model/build paths disabled until adapter and isolation checks pass.')])
 +cards([('Process readiness','Implement separate liveness and dependency-readiness checks, with graceful worker drain. Do not restart a healthy process solely because a provider is unavailable.'),('Generated POC startup','Inject its own configuration and fixtures; verify schema version and approved SQLite volume if selected. POC access grants do not inherit platform permissions.')])
)

add('TDD-RECOVERY','Recovery procedures and restore proof',
 p('Recover without duplicate effects or lost permissions. Targets remain open; this procedure is not an SLA.')
 +steps([
 ('Contain','Stop affected claims; record incident/run IDs. Isolate unsafe jobs and preserve bounded diagnostics.'),
 ('Classify','Distinguish worker/effect/candidate/storage failure. Read committed events and destination state before retry.'),
 ('Restore or reconcile','Restore compatible database, checkpoint and Blob versions in isolation. Reapply deletion/hold records before access.'),
 ('Verify','Check hashes, schema, grants, pending operations and candidate. Reconcile unknown Git/Blob/job outcomes; lost response is not failure.'),
 ('Resume deliberately','Named operator authorises resumption after successful recovery checks. Recheck input versions and permissions, preserve attempts and release only dependency-ready work.')])
 +table(['Exercise','Evidence to retain'],[
 ('Worker stops during effect','One destination result, rejected stale worker and ordered final events.'),
 ('Restore point selected','Database/checkpoint/Blob versions, missing-object report and scope/hold validation.'),
 ('POC recovery','Database file or migration/fixture restore, application start and repeated expected cases.'),
 ('Recovery target','Measured data loss and elapsed restore time against the separately agreed targets. Unknown targets stay pending.')])
)

add('TDD-09','Handover manifest and returned defects',
 p('Prepare separate handover manifests for the AIAE platform and each generated POC.')
 +table(['Manifest group','Required fields / artifacts'],[
 ('Identity and scope','Package ID/type, schema version, system/version, request, time, exclusions and draft-only parts.'),
 ('Candidate','Repo, commit/tree hash, image digest if used, lock hashes, toolchain/configuration, database engine/revision.'),
 ('Design and inputs','Requirement/design/mapping, review-plan and fixture digests. Permission references only; never credentials.'),
 ('Results','Case/results, review outcomes, defects, accepted differences and blocked/not-run work.'),
 ('Operations','Install/start/check/reset/stop/recovery commands, configuration template with placeholders, service dependencies and receiving contacts.'),
 ('File inventory','Relative path, media type, byte size and SHA-256 for every deliverable. Exclude secrets and unapproved data; verify checksums at receipt.')])
 +path([('Freeze','One candidate'),('Package','Files + digests'),('Reproduce','Clean setup'),('Receive','MetLife record')])
 +cards([('Receipt check','Recipient verifies file hashes, clean setup and agreed demonstration. Missing files or results are returned.'),('Returned defect','Record defect/candidate/case, expected/actual, severity, reproduction and owner. Agree correction, create a new candidate and retest; retain the prior package.')])
 +p('MetLife records acceptance separately from package receipt. Agree the receiving owner and correction responsibilities before handover.'))

add('TDD-DEPENDENCIES','Development prerequisites · inputs and build',
 p('Confirm these development prerequisites with the listed teams. Assign owners and record the required decisions before starting dependent tasks.')
 +table(['Dependency','Owner to assign','Closure before dependent work'],[
 ('DEP-01 · MetIQ','AIAE + MetIQ owner','Confirm the API contract, approved model routes, deployment names and credential mechanism. Demonstrate successful and failed model calls.'),
 ('DEP-02 · Azure Blob','AIAE + Platform','Implement the storage adapter and access controls. Verify upload, download, interrupted-write recovery and restored objects.'),
 ('DEP-03 · Application generation','AIAE Engineering','Agree the task and file contracts, templates and toolchain. Generate, start and check a complete candidate.'),
 ('DEP-04 · Configurable reviews','AIAE + project owner','Agree review records, assigned reviewers and returned-result formats. Demonstrate different POC review settings and stale-result handling.'),
 ('DEP-05 · Queue and retries','AIAE + Platform','Select the queue design and limits. Prove that retries, duplicate messages and expired worker claims cannot repeat an action.'),
 ('DEP-06 · Tool/policy boundary','AIAE + Security','Agree the tool gateway and policy integration. Verify permitted actions succeed and denied or unknown actions cannot run.'),
 ('DEP-07 · Isolated execution','AIAE + Platform/Security','Demonstrate runtime isolation, network restrictions, secret separation and complete job cancellation.'),
 ('DEP-08 · Stage artifacts','AIAE Engineering','Map stage contracts to the proposed platform entities. Verify schema validation and rejection of stale or cross-project outputs.')])
 +note('Blocking rule','A missing dependency blocks its affected path. Independent permitted work may continue. A draft approach can describe a blocked feature but cannot be reported as a functioning implementation.'))

add('TDD-STAGE-CONTRACT','Stage outputs and dependency rules',
 p('A stage can start only when the output it needs from the earlier stage is current and complete enough for that work. The table below shows the handoff between stages.')
 +path([('Context',''),('Requirements',''),('Design and plan',''),('Build',''),('Development checks',''),('Handover','')],'tech-path-six')
 +table(['Stage','Main output','Next stage can start when'],[
 ('1 · Context','Business request, approved source list, process boundary and pending inputs.','The request is within the lead-management boundary and each missing source input has an owner and action.'),
 ('2 · Requirements','Versioned requirements, business rules, expected cases and selected POC capabilities.','Required confirmations are recorded and each required behaviour has a clear expected result.'),
 ('3 · Design and plan','Screen flow, data sources, field mapping, ER model, technical choices, tasks and development-check plan.','Required fields and technology choices are known, tasks have inputs, and any configured review is complete.'),
 ('4 · Build','Runnable candidate with source, configuration, database changes and identified test data.','The exact candidate builds and starts in the isolated development environment.'),
 ('5 · Development checks','Results for the exact candidate, defects, corrections and known limitations.','Every mandatory development check passes and no blocking defect remains.'),
 ('6 · Handover','Frozen POC package, setup guide, evidence, checksums and known limitations.','MetLife confirms receipt of the complete package and can begin its required QA/UAT and acceptance processes.')])
)

add('TDD-STAGE-RULES','How stage dependencies are controlled',
 p('These rules prevent AIAE from building on missing, changed or unconfirmed information while allowing unrelated work to continue.')
 +path([('Earlier output changes','Create a revision'),('Find affected work','Follow input links'),('Pause affected tasks','Keep other work moving'),('Rebuild and recheck','Save new results')])
 +table(['Status','Meaning','AIAE action'],[
 ('Ready','All required inputs are current, permitted and complete. Required tools are available and any configured review is complete.','Allow the dependent task to start.'),
 ('Draft','Useful work exists, but inputs, fields, checks or review results are still missing.','Save it visibly as a draft. Do not use it to release the next dependent task.'),
 ('Stale','An input used by this output has changed or been replaced.','Pause affected work, show the changed input and rebuild from the earliest affected stage.'),
 ('Blocked','A required source, decision, tool, permission or MetLife result is unavailable.','Stop the affected path, name the owner and required action, and preserve completed work.')])
 +cards([('Every output is identifiable','Store its type, project, version, revision, checksum, source, creator, time and exact input revisions. This allows AIAE to find what a change affects.'),('Decision evidence','A person’s decision or a MetLife process result must reference the reviewed output and actual returned result. AIAE cannot create or assume that decision.')])
)

add('TDD-UI','Workspace states and streaming behaviour',
 p('Users must see the actual saved state. The workspace follows the backend event contract when showing progress, errors and reviews.')
 +table(['UI situation','Required interaction'],[
 ('Submission in progress','Disable duplicate clicks for the same intent; retain its idempotency key until the submission outcome is known. A new intentional request uses a new key.'),
 ('Receiving saved events','Key events by run ID + sequence. Apply only newer events, retain the cursor and reload durable state if there is a gap or incompatible event.'),
 ('Connection interrupted','Show reconnecting / status unknown. Resume from the saved cursor; do not create a new run. On return, reconcile against GET status before showing completion.'),
 ('Waiting for a person','Show the exact clarification batch or artifact and assigned reviewer. Disable a stale form; refetch before sending a version-bound decision.'),
 ('Cancel requested','Show cancellation pending until durable confirmation and required job-stop proof. Browser closure does not cancel the run.'),
 ('Failure, partial or draft','Show safe reason, affected step, preserved outputs and permitted next action. Do not replace missing evidence with a green completion indicator.')])
 +cards([('Usability and access','Keyboard navigation, focus on errors, labels, text status and readable diagrams. Do not rely on colour alone. Supported browsers and acceptance thresholds need agreement.'),('Compatibility','Validate event payloads before rendering. Unknown events produce a safe refresh/unsupported-version notice; never silently ignore a required state transition.')])
)

add('TDD-GENERATION','Generate a runnable application',
 p('Generate each POC from the agreed requirements, screen flow, data design and approved technology choices.')
 +steps([
 ('Bind the generation request','Bind selected capabilities, requirement/design digests, screen flow, template/stack version, allowed paths and protected cases.'),
 ('Produce a task/file plan','Declare files, owners and dependencies. Order schema → API → screen → tests as needed. Parallel tasks need disjoint write sets and a combined review.'),
 ('Create within an isolated job','Use the approved base. Create only expected absent files; apply mapped fields/migrations. Deny undeclared packages, endpoints or templates.'),
 ('Build and exercise','Use locked dependencies, apply migrations to disposable permitted data, start the application and run normal, invalid, denied and recovery cases.'),
 ('Repair or stop','Use actual failures within the configured attempt/deadline limits. Keep expected tests unchanged. Missing tools or unresolved data rules return a draft approach and blocked task.'),
 ('Package one candidate','Freeze the final tree/commit and check results. Review the complete diff and startup instructions before handing over the manifest.')])

)

add('TDD-DELIVERY-ADAPTERS','Git, pipelines and work-item adapters',
 p('Each enabled adapter has a typed operation, current permission check, stable operation key and destination-specific reconciliation. MetLife supplies the permitted route and retains protected merges and enterprise execution.')
 +table(['Adapter','Request → result / uncertain outcome'],[
 ('Git repository','Approved repo/base SHA, branch and change manifest → new commit/tree and diff. Fetch current state before write. A changed head conflicts; never force-push to recover.'),
 ('Pull request · conditional','Repo, head/base, candidate digest and stable task key → PR ID/URL and head SHA. Search by task/head before retry after timeout; no diff means no new PR.'),
 ('Pipeline / registry · conditional','Approved pipeline ID, candidate SHA and config digest → job ID, result and immutable image digest. On timeout read that job; never deploy an unconfirmed digest.'),
 ('Work-item sync · unresolved','Work item ID, expected revision, permitted fields and operation key → new revision. On conflict fetch and show the human edit; do not overwrite it. Humans retain closure.'),
 ('Manual MetLife process','Package and submission reference → actual returned result. A ticket or submitted request is not verified access or acceptance.')])
 +note('Delivery-adapter decision','Historical Blueprint assumes automated two-way Boards sync and development merges. The current product does not establish their complete delivery contract. Agree whether this POC needs those adapters; otherwise use manual linked references and keep automation disabled. Do not silently add it as mandatory scope.')
)

add('TDD-TOOL-CONTRACT','Tool requests and policy enforcement',
 p('Agents use only permitted operations. The tool gateway checks each request against current permissions, policy and execution limits.')
 +table(['Typed tool request','Validation / result'],[
 ('Identity and scope','operation_id, run/task, current claim, system/version and executing actor. Resolve permissions on the server; do not trust role fields supplied by the model.'),
 ('Action and arguments','Allowlisted tool/version and action; schema-validated arguments; approved destination; input digests. Reject shell fragments and arbitrary executable names.'),
 ('Execution profile','Profile/version with deadline, retries, resource caps, allowed paths/network and output limits. Required unresolved values block execution.'),
 ('Policy decision','Allow/deny, policy version, reason and required review references. Missing, stale or unavailable policy returns hold, never permissive fallback.'),
 ('Execution result','Status, start/end, exit code when relevant, safe output references, external job/reference and reconciliation state. Preserve failed and uncertain results.')])
 +path([('Validate','Typed request'),('Permit','Current policy'),('Run','Restricted job'),('Record','Actual outcome')])
 +cards([('Permission changes','Revalidate before retries and writes. A cached allow result cannot survive permission withdrawal or a changed artifact/review plan.'),('Required controls','Route file writes, commands, model tools and external actions through the same enforcement boundary. An agent cannot bypass the gateway through a raw network or shell call.')])
)

add('TDD-PROFILE','Configuration, limits and capacity',
 p('Bind a versioned execution profile to each job. Numeric proposals remain in '+sad('SAD-LIMITS','the architecture operating profile')+'; this TDD does not create a second set of values.')
 +table(['Profile fields','Validation and capacity rule'],[
 ('Concurrency / queue','Per-system build limit, per-worker model limit, queue bound and admission response. Enforce shared limits across workers, not only in one process.'),
 ('Deadline / retry','Model/action/active-run timeouts, cancel grace and retry allowance. Persist consumed attempts and active time; exclude explicit human-wait intervals.'),
 ('Job resources','CPU, memory, processes, writable disk and streamed-output cap. Stop at enforced limits; truncating output only after collection does not bound memory.'),
 ('Input / model context','File count/bytes, extracted/expanded bytes, parser deadline and prompt/output tokens. Validate at ingress and after extraction; never equate compressed size with safe content.'),
 ('Service capacity','Database pool/overflow per process plus checkpoint/migration connections; model quota; concurrent uploads and storage quota. Total allocated connections must fit the approved DB budget.'),
 ('Operations','Backup interval, retention classes, acceptable data loss and restore time. Owner and environment required; unknown mandatory values block activation of that path.')])

)

add('TDD-RELEASE','Release, rollback and configuration drift',
 p('Release only an identified candidate through the authorised MetLife route. These steps apply to the POC environment; production delivery remains outside AIAE responsibility.')
 +path([('Build once','Locked inputs'),('Verify','Candidate + schema'),('Activate','MetLife controls'),('Recover','Known compatible set')])
 +table(['Step','Required evidence and stop condition'],[
 ('Build','Commit, image digest where used, dependency lock hashes, base-image version and toolchain. Approved package route only; missing signature/scan result holds where mandated.'),
 ('Check supply chain','Record dependency inventory and permitted security/license results from the agreed tools. Agent cannot install a substitute package because an approved one is unavailable.'),
 ('Promote / activate','Verify same candidate digest and approved environment configuration. Reject drift in images, rules, permissions or schema before activation.'),
 ('Graceful shutdown','Stop new claims, allow bounded completion/checkpoint, terminate controlled children, then release leases. A replacement worker must not repeat an uncertain operation.'),
 ('Rollback','Select the last compatible code/configuration/schema/data set. Restore or forward-fix under owner direction if a schema change is not safely reversible. Do not assume image rollback reverses data.'),
 ('Recheck','Run startup, scoped access, artifact and selected business checks on the recovered version. Preserve failed candidate and rollback result references.')])
 +cards([('Release prerequisites','Pipeline route, scan policy, migration compatibility and operator commands must be supplied and rehearsed. Signing and registry records are dependencies, not generated evidence.'),('Rollback check','Fail activation after migration, introduce config drift and interrupt a rolling restart. Confirm no mixed-version writes or duplicate effects and a reproducible recovery.')]))

add('TDD-RETENTION','Data handling, retention and deletion',
 p('Keep access tied to source permissions and apply authorised deletion rules. Record-class periods and detector technology remain owner decisions.')
 +steps([
 ('Classify before use','Assign record class. Data/Privacy approve fields and detector cases; quarantine until required checks pass.'),
 ('Limit copies','Minimise prompt content. Withdrawal invalidates derived context and indexes. Logs retain safe references, not secrets or full payloads.'),
 ('Disable access first','Disable reads, exports and dependent runs. Record affected artifacts and copies before physical purge.'),
 ('Apply holds and schedules','Records/Privacy authorise schedules and holds. Cache defaults and the old 30-day recovery proposal are not universal retention rules.'),
 ('Purge and verify','Authorised operator deletes eligible bytes and derived copies, records completion and exceptions, and confirms backup expiry. Restores must reapply deletion/hold records before access.')])
 +table(['Open decision','Closure evidence'],[
 ('Sensitive-data checks','Approved recognisers, language/identifier cases, false-positive handling and mandatory failure tests. Historical Presidio/Azure PII choices are not approved dependencies by this TDD.'),
 ('Retention schedules','Class, purpose, owner, region, retention/hold rule, backup expiry, purge authority and tested deletion procedure.'),
 ('Lifecycle check','Withdraw a source mid-run; deny derived reads; verify legal hold prevents purge; restore a backup without resurrecting deleted access.')])
 +p('Enterprise audit-record management remains with MetLife. Engineering logs and handover evidence follow its approved schedules.'))

add('TDD-DEPENDENCIES-DELIVERY','Environment and delivery prerequisites',
 p('Owners must confirm decisions, dates and service levels. Record the environment, version, next action and closure evidence for each item.')
 +table(['Dependency','Owner to assign','Closure before dependent work'],[
 ('DEP-09 · Git / delivery adapters','AIAE + repo/process owners','Agree automated operations and manual handoffs. Verify the approved routes, revision conflicts and recovery after an uncertain write.'),
 ('DEP-10 · POC database','AIAE + data owner','Approve the database engine, persistence, concurrency and field mapping. Verify schema, restart and invalid-data behaviour.'),
 ('DEP-11 · Hosting / release','MetLife Platform/DevSecOps','Confirm hosting, network and deployment controls. Demonstrate installation, compatible rollback and recovery.'),
 ('DEP-12 · Database migration','AIAE + database owner','Compatibility, checkpoint upgrade, migration identity and tested recovery.'),
 ('DEP-13 · Execution profile','AIAE + Platform/MetIQ','Agree numeric limits and quotas. Test that all workers enforce them, including after retry and restart.'),
 ('DEP-14 · Records / recovery','MetLife Records/Data/Operations','Agree retention, holds, backups, acceptable data loss and restore time. Demonstrate recovery and authorised deletion.'),
 ('DEP-15 · Workspace transport','AIAE + Security/project owner','Agree access boundaries, allowed origins, TLS, preview isolation and supported browsers. Verify denied access and reconnect behaviour.'),
])
 +note('Scope guard','These are technical dependencies for the agreed POC. They do not authorise an AIAE enterprise provisioning, identity integration, release-management or audit-management product.'))

add('TDD-DEPENDENCIES-INPUTS','Required confirmations and assumptions',
 p('These assumptions require owner confirmation before dependent work proceeds.')
 +table(['Assumption / required confirmation','Owner / resolution'],[
 ('A-01 · Japan baseline is available','Japan Business/QA: supply the authoritative reference, selected cases and allowed differences before comparing POC behaviour.'),
 ('A-02 · Approved toolchain can run','MetLife Engineering: confirm available and approved runtimes, packages and images. Resolve incompatible version pins before freezing the build.'),
 ('A-03 · Review results can be returned','Project owner: name the submitter and receiving team, agree the returned-result format and confirm how it reaches AIAE.'),
 ('DEP-16 · Sensitive-data handling','Data/Privacy: select the detector and test pack, allowed fields and error route. No unapproved sample is sent to a provider.'),
 ('DEP-17 · Japan data and language','Business/Data/QA: approve rule and fixture versions, glossary, reviewer and timezone/format cases.'),
 ('DEP-18 · Evaluation applicability','QA + Business/Security: select mandatory cases and thresholds; establish protected expectations and judge calibration.'),
 ('DEP-20 · Receipt and correction','MetLife receiving team: name actual owner, evidence format, acceptance conditions and agreed correction scope.'),
 ('DEP-21 · Version compatibility','AIAE + MetLife Engineering: resolve runtime pins, locks, parsers and proposed libraries; record build and applicable check results.')])
 +band('Decision record','Required fields','Record the item, chosen option, reason, decision owner/date, affected contract/version and supporting results. Reopen the item when those inputs change. Named owners and target dates remain to be assigned.'))


add('TDD-AGENT-MAP','Agent execution and stage handoffs',
 p('The planned workflow has six stages. The following pages define 24 engineering roles and six illustrative scenarios. These roles will share the workflow runtime; they do not require separate services.')
 +cards([
 ('Stage 1 · Context','<b>Intake + discovery</b><br>Read permitted source versions → publish context and pending items. Bind source hashes before model calls. Unsafe or unreadable input holds affected work.'),
 ('Stage 2 · Requirements','<b>Discovery + test design</b><br>Read confirmed context → publish traceable requirements and expected cases. Business answers resolve missing rules; agents cannot invent approval.'),
 ('Stage 3 · Design and plan','<b>Planning + screen/data design</b><br>Read requirements and supplied data contracts → publish screens, ER model, field mappings and task plan. Validate schema and technology before generation.'),
 ('Stage 4 · Build','<b>Coding + relevant specialists</b><br>Read the current plan and repository baseline → create a candidate in restricted execution. Tool permissions apply on every call; conflicting human edits stop the write.'),
 ('Stage 5 · Development checks','<b>Code review + test/security roles</b><br>Read the exact candidate and protected cases → publish actual check results. Repairs produce a new candidate; rerun affected checks. An AI review cannot substitute for execution.'),
 ('Stage 6 · Handover','<b>Documentation + coordination</b><br>Read the candidate, results and applicable reviews → assemble the manifest and remaining issues. MetLife receives the package and owns formal QA/UAT and subsequent delivery.')])
 +note('Every stage','Record actions and actual results. Agents cannot change their own services, models or controls. The orchestrator validates stage contracts and current authority. Missing facts pause dependent work; failed checks return findings to the responsible stage.')
 +p('<b>Inactive reference roles:</b> 08 Architecture, 10 Architecture Review, 27 Technical Monitoring and 28 Business Performance. Automated architecture and improvement workflows are excluded. Those roles have no active execution flow in this document.'))

add('TDD-CONTROL-FLOW','Guardrails, evaluators and human checkpoints',
 p('One control sequence applies to every stage. Enforce permissions and version checks in application code; a model recommendation cannot bypass them.')
 +steps([
 ('Set up the POC review plan','The admin selects checkpoints and actual reviewers. Agree files, submitter, receiving team and continuation conditions for applicable MetLife processes. One person may hold several responsibilities.'),
 ('Check before acting','Validate project access, source permission, version, tool destination and execution limits. Deny unsafe actions before a model/tool call. A disabled project review never disables these controls.'),
 ('Evaluate the exact output','Run schema, grounding, build, security and relevant business checks against the bound artifacts and candidate. Save pass, fail or not-run results. Required failures or missing results hold dependent work.'),
 ('Apply the configured checkpoint','If review is selected, wait for the authorised reviewer’s version-specific decision. For a MetLife process, the internal team submits the package and returns the actual result. A button click alone is insufficient.'),
 ('Continue or correct','Return findings to the responsible agent; preserve history. Changed inputs or code invalidate affected results. Proceed only after applicable checks and decisions allow it.')])
 +table(['Outcome','Workflow action'],[
 ('Control denied / evaluator failed','Hold the affected action. Record the reason and required correction; do not retry a denied action automatically.'),
 ('Project review not selected','Record not_required against the review-plan version. Continue only after machine checks and required MetLife conditions pass.'),
 ('Approved with conditions / stale result','Hold affected dependent work until conditions are evidenced or a current decision is returned.')])
)

add('TDD-MILESTONES','Implementation milestones and exit criteria',
 p('<b>AIAE handover: 31 December 2026.</b> Development has not started. The AIAE platform prototype is the first engineering target, followed by the platform foundation and generated POC. Close each milestone with its stated evidence.')
 +table(['Milestone / proposed window','Exit evidence and lead responsibility'],[
 ('M0 · Blueprint and scope baseline\n20 November','AIAE Delivery + MetLife business/product owners: review the BRD, PRD, Solution Architecture and TDD; confirm the lead-management boundary, selected POC objective, exclusions and review plan.'),
 ('M1 · AIAE platform prototype\n20 November','AIAE Engineering: demonstrate the initial workspace, navigation, request intake, stage flow and prototype screens using synthetic data. Record known limits and the foundation work still required.'),
 ('M2 · MetLife services and development setup\n27 November','MetLife service owners + AIAE: confirm repository, approved libraries, MetIQ route, PostgreSQL, Blob Storage, AKS/container build path, pipeline route, monitoring and financial code required for development.'),
 ('M3 · AIAE platform foundation\n4 December','AIAE Engineering: connect the prototype to the API, saved workflow state, stage records, approved model/storage routes and isolated job start using approved synthetic data.')])
 +note('Milestone rule','A date alone does not close a milestone. The named output and evidence must be available. Missing access or decisions hold only the work that depends on them.')
 +cards([('Prototype basis','Use the agreed platform scope and approved synthetic data. Record demonstrated behaviour, known limits and the foundation work required after the prototype.'),('People and access','Engineering, business reviewers, service owners and year-end coverage must support the overlap shown in the Gantt. Unavailable capacity changes the forecast.')]))

add('TDD-MILESTONES-2','Prototype, POC and handover milestones',
 p('After the 20 November platform prototype, these milestones cover the generated AIAE Lead Management POC, development checks, corrections and the 31 December handover.')
 +table(['Milestone / proposed window','Exit evidence and lead responsibility'],[
 ('M4 · AIAE Lead Management POC\n24 December','AIAE Engineering + Business: generate and start the selected POC with its screen flow, mapped data, approved rules and synthetic test data. Record normal, invalid and permission-denied development checks.'),
 ('M5 · Integrated checks and controlled change\n27 December','AIAE Engineering + development-check reviewers: run security, quality, business-rule, isolation and failure checks. Apply one approved bounded change, preserve human edits and rerun affected checks.'),
 ('M6 · Corrections and final regression\n29 December','AIAE Engineering: close blocking development defects, rerun the mandatory checks against the frozen candidate and keep unresolved non-blocking limitations visible.'),
 ('M7 · Readiness review, knowledge transfer and pack\n30 December','AIAE Delivery + MetLife receiving team: review the AIAE platform package and generated-POC package, setup guide, manifests, checksums, check results, known limitations and correction route.'),
 ('M8 · AIAE handover\n31 December 2026','AIAE + MetLife receiving team: receive the exact-version packages and evidence. Package receipt is separate from MetLife formal QA/UAT, acceptance, release and subsequent operation.')])
 +cards([('AIAE platform package','Platform source and configuration, approved templates, setup guide, data design, development-check results and known limitations.'),('Generated POC package','Selected AIAE Lead Management POC source, screen flow, ER model, field mapping, synthetic test data, setup steps, evidence and known limitations.')]))

gantt_rows = [
 ('Blueprint review + scope',1,1,'engineering'),
 ('AIAE platform prototype · 20 Nov',1,1,'engineering'),
 ('MetLife services + access',1,3,'metlife'),
 ('AIAE platform foundation',2,3,'engineering'),
 ('Requirements-to-code workflow',3,4,'engineering'),
 ('Generated POC build',4,6,'engineering'),
 ('Guardrails + evaluators',4,6,'engineering'),
 ('Configured reviews + returned results',3,6,'engineering'),
 ('Development checks + evidence',5,6,'engineering'),
 ('Controlled change + corrections',6,7,'engineering'),
 ('Regression + KT + handover pack',6,7,'engineering'),
 ('AIAE handover · 31 Dec',7,7,'engineering'),
]
weeks=['13–20 Nov','21–27 Nov','28 Nov–4 Dec','5–11 Dec','12–18 Dec','19–25 Dec','26–31 Dec']
gantt='<div class="tech-gantt"><table aria-label="Implementation schedule ending with AIAE handover on 31 December 2026"><thead><tr><th>Workstream</th>'+''.join(f'<th scope="col">W{i}<small>{dates}</small></th>' for i,dates in enumerate(weeks,1))+'</tr></thead><tbody>'
for title,start,end,kind in gantt_rows:
 gantt+='<tr><th scope="row">'+title+'</th>'+''.join(f'<td class="{kind if start<=week<=end else "idle"}"><span>{"●" if start<=week<=end else "—"}</span></td>' for week in range(1,8))+'</tr>'
gantt+='</tbody></table></div>'
add('TDD-GANTT','Delivery schedule · handover 31 December',
 p('<b>AIAE handover: 31 December 2026.</b> The working plan includes the Blueprint, AIAE platform prototype, generated POC, controls, development checks and handover preparation. Shaded cells show planned work, not completed work.')
 +gantt
 +'<div class="tech-gantt-key"><span><i></i>AIAE engineering</span><span><i class="metlife"></i>MetLife-led dependency work</span></div>'
 +'<p class="tech-gantt-caption"><b>Schedule rule:</b> Overlap requires the stated inputs, access and people. MetLife formal QA/UAT, acceptance and release follow handover on a separately agreed schedule.</p>')

# Implementation-ready contracts. These replace high-level descriptions without
# claiming that MetLife approvals or runtime verification are complete.
def replace_page(anchor,title,body):
 for index,row in enumerate(PAGES):
  if row[0]==anchor:
   PAGES[index]=(anchor,title,body);return
 raise KeyError(anchor)

replace_page('TDD-API','API command contract',
 p('Planned API contract for the POC environment. Publish it as OpenAPI 3.1 and validate every request and response against the declared schema.')
 +table(['Operation','Contract and result'],[
 ('POST /v1/systems/{system_id}/runs','Header Idempotency-Key; body RunCommand. Return 202 RunAccepted. The same actor, key and payload returns the saved run with reused=true; a different payload returns 409.'),
 ('GET /v1/systems/{system_id}/runs/{run_id}','Return RunStatus for an authorised project and run. Unknown or inaccessible IDs do not expose another project.'),
 ('GET /v1/systems/{system_id}/runs/{run_id}/events','Query after_sequence and limit. Return ordered EventEnvelope records plus next_sequence and terminal flag.'),
 ('GET /v1/systems/{system_id}/runs/{run_id}/events/stream','SSE uses event ID=sequence and JSON EventEnvelope. Resume with Last-Event-ID; heartbeat every 15 seconds; close after the terminal event is delivered.'),
 ('POST /v1/systems/{system_id}/runs/{run_id}/cancel','Body expected_run_version and reason. Return current status. 202 means cancellation is pending; 200 means the run was already terminal.')])
 +table(['RunCommand','Required definition'],[
 ('Envelope','schema_version=1.0; action enum; conversation_id; system_version_id; input_refs[]; payload; client_request_time; review_plan_revision where applicable.'),
 ('Validation','Reject unknown fields, unsupported major versions, stale or cross-project references, missing digests and actions not allowed for the actor.'),
 ('RunAccepted','run_id, run_version, status, event_sequence, reused, submitted_at and correlation_id. No credentials or raw provider response.'),
 ('Compatibility','Additive optional fields keep the major version. Removed, renamed or meaning-changing fields require a new major version and coordinated UI/API release.')])
 +note('Transport rules','JSON UTF-8; request body limit 1 MB excluding uploaded objects; correlation ID accepted only when safe, otherwise generated. Mutating requests require authenticated actor context, CSRF protection for cookie sessions and current project permission.'))

replace_page('TDD-UI','Run states, events and errors',
 p('Persist state before publishing progress. The workspace renders saved state; SSE is a transport, not the source of truth.')
 +table(['Current state','Allowed next state'],[
 ('queued','validating, cancel_requested, failed'),('validating','running, waiting_human, blocked, cancel_requested, failed'),
 ('running','waiting_human, blocked, succeeded, cancel_requested, failed'),('waiting_human','queued, blocked, cancel_requested, failed'),
 ('blocked','queued or cancelled after an authorised resolution'),('cancel_requested','cancelled or failed after stop reconciliation'),
 ('succeeded / failed / cancelled','Terminal. Corrections create a new run or attempt record; terminal history is not rewritten.')])
 +table(['EventEnvelope field','Definition'],[
 ('Identity','schema_version, run_id, sequence, event_type, occurred_at UTC, correlation_id and safe actor/service reference.'),
 ('Binding','run_version, system_version_id, step, attempt and artifact/candidate references with revision and digest.'),
 ('Payload','Event-specific typed object. Required events: run_accepted, state_changed, step_started, step_completed, waiting_human, finding_recorded, cancel_requested and terminal.'),
 ('Replay','Sequence is unique per run. Clients persist the last applied sequence, ignore duplicates, detect gaps and reload RunStatus before continuing.')])
 +table(['HTTP / error code','Retry rule'],[
 ('400 invalid_request / 422 schema_error','Correct the request; never retry unchanged.'),('401 unauthenticated / 403 denied','Re-authenticate or obtain permission; no automatic retry.'),
 ('404 not_found','Do not infer whether an inaccessible record exists.'),('409 idempotency_conflict / stale_version','Reload current state and submit an intentional new command if appropriate.'),
 ('429 capacity_or_quota','Retry only after Retry-After and within the saved attempt budget.'),('502/503 dependency_unavailable / 504 deadline','Retry only idempotent operations within the execution profile; reconcile uncertain writes first.')]))

replace_page('TDD-SANDBOX','AKS job isolation for build and POC execution',
 p('Implementation baseline: each build or generated-POC execution uses a dedicated AKS Job in the regional execution namespace. A Git worktree alone is never an execution boundary.')
 +table(['Control','Required AKS configuration'],[
 ('Identity','Dedicated service account per workload class; no default-token mount unless required; workload identity grants only the named Blob/MetIQ route. Platform database credentials are never mounted.'),
 ('Container security','runAsNonRoot=true, runAsUser/runAsGroup 10000, allowPrivilegeEscalation=false, readOnlyRootFilesystem=true, seccompProfile=RuntimeDefault and all Linux capabilities dropped.'),
 ('Filesystem','Read-only candidate mount plus emptyDir work and tmp volumes. No hostPath, Docker socket, privileged mode or writable platform volume. Writable storage is removed after evidence upload.'),
 ('Network','Default-deny ingress and egress. Allow DNS plus the approved proxy, mock endpoint, Blob and request-specific MetIQ route only. Block metadata, loopback-to-host and unrelated private ranges.'),
 ('Resources','Request 1 CPU/2 GiB; limit 2 CPU/4 GiB; ephemeral storage limit 4 GiB; process limit 128; output captured up to 10 MiB. The versioned profile may lower these values.'),
 ('Lifecycle','activeDeadlineSeconds=1800, terminationGracePeriodSeconds=15 and ttlSecondsAfterFinished=3600. Cancellation sends TERM, waits 15 seconds, sends KILL to the process group and confirms pod termination.'),
 ('Image and cleanup','Run immutable approved digest only. No latest tag. Delete working volumes, short-lived credentials and network grants after success, failure or cancellation; retain only authorised evidence references.')])
 +note('Boundary proof','Run path escape, secret read, unlisted network, resource exhaustion and process-tree cancellation cases before enabling generated code. Any successful escape blocks the execution path.'))

replace_page('TDD-08','POC authentication, authorisation and secure transport',
 p('SSO integration remains outside this POC. Until a separately approved enterprise identity integration exists, use a development-only account mode inside the MetLife-controlled environment; never expose it as a production identity solution.')
 +table(['Area','Implementation baseline'],[
 ('User authentication','No self-registration. A named bootstrap administrator creates project accounts through an administrative command. Store Argon2id password hashes only; require a 14-character minimum and rotate the bootstrap secret after first use.'),
 ('Session','Secure, HttpOnly, SameSite=Strict cookie; 30-minute idle and 8-hour absolute expiry. Rotate session ID at sign-in and privilege change. CSRF token required for mutations; sign-out and account disable revoke active sessions.'),
 ('Roles','Project administrator manages project membership and optional checkpoints; requester submits and views own project work; engineer performs assigned build work; reviewer decides only assigned checkpoints; receiving viewer reads the handover package. No role grants MetLife acceptance authority.'),
 ('Authorisation','Resolve actor, project membership, system version and object permission server-side on every read, stream, download, mutation, resume and tool call. Deny by default and test forged IDs and revoked access.'),
 ('Service identity','API, worker and execution jobs use separate workload identities and Key Vault references. Use short-lived tokens; never send credentials to prompts, browser storage, generated code or logs.'),
 ('Transport','TLS 1.2+ at the approved ingress; explicit allowed origins; trusted proxy list; separate preview origin; HSTS in hosted environments. CORS is deny-by-default.')])
 +table(['Role boundary','Can do / cannot do'],[
 ('Project administrator','Assign project access and optional reviewers / cannot disable mandatory controls or approve their own acceptance.'),
 ('Engineer','Change permitted branches and run development checks / cannot merge protected branches, provision enterprise resources or view unrelated projects.'),
 ('Reviewer','Return a version-bound decision / cannot change the reviewed artifact through the decision action.'),
 ('Service account','Call only its adapter or job route / cannot use interactive login or inherit another service’s grants.')]))

replace_page('TDD-MODEL','MetIQ adapter and model governance',
 p('Use only MetLife-approved deployments exposed through MetIQ. The adapter keeps provider details behind one versioned contract and rejects caller-supplied endpoint or model overrides.')
 +table(['Control','Implementation contract'],[
 ('Route registry','route_id, MetIQ deployment ID, region, supported features, permitted data classes, context/output limit, owner, qualification result and effective dates. Resolve server-side.'),
 ('Prompt registry','prompt_id, version, task, template hash, input/output schema, approved tools, owner and evaluation-set version. Prompts are code-reviewed artifacts; agents cannot change them at runtime.'),
 ('Request and response','Bind operation, task, route, prompt version, permitted context, output schema and tools. Validate structured output, finish reason, usage and provider request ID before publication.'),
 ('Limits','Maximum 100,000 input tokens and 16,000 output tokens per call, or the lower approved MetIQ limit. Timeout 120 seconds; at most two retry attempts for temporary failures; one structured-output repair within the same overall deadline.'),
 ('Fallback','Only a pre-qualified route with the same regional and data permissions. Record the switch and rerun affected evaluations. No public-provider or generated-POC-selected fallback.'),
 ('Change approval','A route, model, prompt, tool or schema change creates a new configuration version and reruns the protected evaluation set before activation.')])
 +table(['Qualification gate','Required result'],[
 ('Deterministic safety and schema cases','100% pass; zero secret exposure, policy bypass or invalid required structure.'),
 ('Task-quality cases','At least 95% pass on the owner-approved set, with every mandatory case passed.'),
 ('Judge calibration','At least 30 human-reviewed examples; disagreement no more than 5%; human result wins.'),
 ('Failure handling','Denied access, expiry, quota, interruption, malformed output and timeout produce the declared safe result with no provider bypass.')]))

replace_page('TDD-PROFILE','Initial POC operating profile',
 p('Version this baseline as poc-default-v1. MetLife service owners may approve lower values. Higher values require a new reviewed profile and capacity evidence; agents cannot raise limits.')
 +table(['Limit','Initial value and enforcement'],[
 ('Concurrency and queue','Maximum 2 active build jobs per project and 4 per regional installation; 100 queued runs per installation. Return 429 with Retry-After when full.'),
 ('Request and files','25 files per request; 25 MiB each; 100 MiB total compressed; 200 MiB total extracted; 60-second parser deadline; reject archives with unsafe expansion ratio.'),
 ('Model and action','120 seconds per model call, 600 seconds per tool command, 30 minutes active run, 15-second cancellation grace; maximum 2 retries for a temporary failure and none for denial or conflict.'),
 ('Job resources','AKS request 1 CPU/2 GiB; limit 2 CPU/4 GiB; 4 GiB writable ephemeral disk; 128 processes; 10 MiB captured output.'),
 ('Database','API pool 10 + overflow 5; worker pool 5 + overflow 2 per process; migration uses one dedicated connection. Regional total must remain at or below 50 connections until load evidence approves more.'),
 ('Storage','10 GiB active Blob quota per project and 2 concurrent uploads. At 80% warn; at 100% reject new writes without deleting existing evidence.'),
 ('Recovery','POC baseline RPO 24 hours and RTO 4 hours. PostgreSQL/Blob backup and restore must be demonstrated together before handover.'),
 ('Technical retention','Application diagnostics 30 days, development check evidence 90 days and backups 7 days, unless an approved MetLife record schedule or hold requires different treatment. Never shorten an active hold.')])
 +note('Activation rule','Run boundary, load, restore and deletion cases against the exact regional configuration. Unknown mandatory service quotas still block the affected adapter.'))

add('TDD-COST','Cost estimate and budget controls',
 p('Development has not started, so this section defines how cost will be estimated and controlled; it does not state an approved amount. MetLife must provide the rate card, expected usage, financial code and Budget Owner before the total can be calculated.')
 +note('Cost formula','Total POC cost = people + MetIQ use + compute + data and storage + delivery services + shared setup + contingency. Keep the source, date and currency for every rate.')
 +table(['Cost area','What to measure','Input needed from MetLife'],[
 ('People','AIAE engineering, review, correction and MetLife process-support hours multiplied by approved role rates.','Role rates, available reviewers and allocation method.'),
 ('MetIQ','Input and output tokens, selected route, calls, retries and failed attempts.','Approved route, price snapshot, currency and request limits.'),
 ('Compute','AIAE services, isolated AKS build jobs and generated-POC runtime measured by size and duration.','Azure region, approved service sizes, expected job volume and rate card.'),
 ('Data and storage','PostgreSQL, Azure Blob Storage, backups, logs and data transfer measured by size, operations and retention.','Expected data volume, retention, backup level and approved rates.'),
 ('Delivery services','Container registry, pipelines, scans, monitoring and approved tracing services measured by use or licence.','Selected services, licence position, usage forecast and charge method.'),
 ('Shared setup and contingency','Regional setup, required MetLife reviews, support and agreed contingency.','Financial code, allocation rule, contingency percentage and Budget Owner.')]))

add('TDD-COST-CONTROL','Cost approval, limits and reporting',
 p('The approved estimate becomes the POC budget baseline. AIAE records actual consumption against that baseline; MetLife owns the funding decision and any increase.')
 +path([('Estimate','Approved rates + volume'),('Reserve','Task and POC caps'),('Track','Actual use + retries'),('Control','Warn, pause or approve')])
 +table(['Control','Required rule'],[
 ('Approval','The Budget Owner approves the rate sources, date, currency, volume assumptions, allocation method and contingency.'),
 ('Limits','Set a cap for each chargeable task and the full POC before work starts. Warn at 80% and pause new chargeable work at 100%.'),
 ('Retries and fallback','Count every attempt, retry and qualified model fallback. Restarting work does not reset the approved cap.'),
 ('Actual cost','Record people hours, MetIQ use, compute time, data and storage, delivery services and rework as separate values.'),
 ('Reporting','Show forecast, approved cap, actual amount, remaining amount and reason for any variance. Keep the supporting usage record.'),
 ('Unit measures','Report total actual cost per handed-over POC and per accepted task. Keep first-pass work and correction cost separate.')])
 +cards([('Before work starts','MetLife supplies the financial code, Budget Owner, approved rates and expected volume. Without these inputs, monetary totals remain pending.'),('At the budget cap','AIAE saves progress and pauses chargeable work. Only the Budget Owner can approve a higher cap or a reduced plan; the decision is recorded before work resumes.')]))

replace_page('TDD-RELEASE','CI/CD, release and rollback contract',
 p('Build once and promote the same immutable candidate through the authorised MetLife pipeline. Production release remains outside AIAE responsibility.')
 +table(['Pipeline stage','Required action and evidence'],[
 ('1 · Validate','Resolve locked dependencies from approved sources; lint; type-check; validate schemas, migrations, Dockerfile and configuration. Fail on an unlocked or undeclared dependency.'),
 ('2 · Test','Run unit, API/contract, migration, UI and selected generated-POC cases with synthetic fixtures. Preserve passed, failed, blocked and not-run results.'),
 ('3 · Secure','Run secret, dependency, source, license, IaC and container scans using approved tools. Produce CycloneDX SBOM and bind reports to commit and image digest.'),
 ('4 · Build and sign','Build backend/frontend images once, record base-image and lock hashes, create immutable digest and sign through the approved pipeline identity.'),
 ('5 · Publish','Push signed image and SBOM to ACR. Registry admission accepts approved repository, signature, digest and severity policy only.'),
 ('6 · Deploy POC environment','Apply configuration and one migration job through MetLife controls. Verify digest, schema, readiness and synthetic worker command before enabling users.'),
 ('7 · Promote or rollback','Promote the same digest. On failure, drain workers and restore the last compatible code/config/schema/data set; image rollback alone never claims data rollback.')])
 +cards([('Branch and merge','Feature branch → reviewed pull request → protected branch. AIAE may prepare changes; MetLife owns required reviewers, merge and pipeline authority.'),('Rollback proof','Test failed activation, incompatible migration, config drift and interrupted rollout. Record recovered digest, schema, data point and repeated checks.')]))

replace_page('TDD-09','Handover, correction and support boundary',
 p('Prepare separate manifests for the AIAE platform and every generated POC. Receipt verifies the package; MetLife records formal acceptance separately.')
 +table(['Manifest group','Required content'],[
 ('Identity and scope','Package ID/type, system/version, request, exclusions, draft-only parts, repository/tree hash and image digest.'),
 ('Design and data','Requirement, screen, ER model, field mapping, migration, fixture and review-plan versions.'),
 ('Results','Actual checks, review outcomes, defects, accepted differences and blocked/not-run work bound to the candidate.'),
 ('Operations','Install, configure, start, check, reset, stop, backup and recovery instructions with placeholder secrets and service contacts.'),
 ('Inventory','Relative path, media type, size and SHA-256 for every deliverable. Exclude credentials and unapproved data.')])
 +path([('Freeze','One candidate'),('Package','Files + digests'),('Reproduce','Clean setup'),('Receive','MetLife record')])
 +table(['After receipt','Responsibility'],[
 ('Correction window','For 10 business days after package receipt, AIAE corrects reproducible defects against the agreed request and handover candidate, then supplies a new identified package and affected development-check results.'),
 ('MetLife responsibility','MetLife provides the defect, expected/actual result, severity, reproduction, environment and package version; it reruns formal QA/UAT and records acceptance.'),
 ('Outside correction boundary','New features, changed business rules, live integrations, enterprise setup, production support and defects in modified downstream code require a separate agreement.'),
 ('End of AIAE support','The correction window closes when its date expires or the agreed defects are resolved, whichever is later for defects reported within the window. Known unresolved items remain in the manifest.')]))

# New core pages close the implementation gaps identified during architecture review.
add('TDD-TRACE','Requirement-to-evidence traceability',
 p('Use this matrix for every selected POC. Add request-specific rows beneath the applicable feature; no feature is complete until its design, candidate and evidence references resolve to the same version.')
 +table(['PRD platform feature','Implementation component and agent flow','Verification and handover evidence'],[
 ('Project workspace','Workspace, API, access and review-plan contracts · Intake and Discovery','Access/reconnect/review cases · source register and workspace configuration.'),
 ('Business understanding','Workflow artifact contract · Discovery and Change Impact','Source linkage, conflict and clarification cases · versioned context and pending inputs.'),
 ('Requirements and journeys','Requirement/case schemas · Discovery, Planning and Test Design','Stale/cross-project and expected-case checks · requirements, journeys and case set.'),
 ('Screens and workflow design','Prototype and frontend contracts · HTML Prototype and Frontend','Normal, empty, invalid, error, keyboard and safe-rendering cases · selected screen flow.'),
 ('Data sources and database design','Mapping, schema and migration contracts · Data Mapping and Schema Design','Fresh/upgrade, key, mapping and restart cases · ER diagram, field map and migration.'),
 ('Application generation','Repository, tool and AKS isolation contracts · Coding and specialists','Clean generation, human edit, isolation, cancellation and reproducibility · candidate manifest.'),
 ('Testing and handover','Evaluator, CI/CD and manifest contracts · Review, Testing and Documentation','All mandatory results, clean setup, checksums and known limits · exact handover package.')]))

add('TDD-ORCHESTRATION','Workflow state machine and routing',
 p('LangGraph implements the stage graph; PostgreSQL business records remain authoritative. Each transition validates the current artifact revisions, actor authority, review conditions and execution profile.')
 +table(['State','Entry → allowed transition'],[
 ('context','Request accepted → requirements when source register is complete; waiting_human for missing or conflicting facts; blocked for denied source.'),
 ('requirements','Current context → design_plan when rules and expected cases are ready; waiting_human for owner decision.'),
 ('design_plan','Confirmed requirements/mapping → build when tasks, allowed files and selected reviews are ready; blocked when tool or data dependency is absent.'),
 ('build','Released plan → development_checks for one identified candidate; correction returns to build; stale baseline returns to design_plan.'),
 ('development_checks','Candidate and protected cases → handover when all mandatory checks pass; correction routes findings to the owning build/design task.'),
 ('handover','Complete manifest → succeeded after receipt record; returned defect creates a new correction run bound to the received candidate.'),
 ('waiting_human / blocked','Resume only through a version-bound answer, decision or dependency-resolution record. Revalidate downstream artifacts before release.'),
 ('cancel_requested','Stop model/tool/job work, reconcile uncertain effects and move to cancelled only after stop proof. Terminal states never transition in place.')])
 +cards([('Routing rule','Deterministic policy selects required nodes from artifact kind, stage and findings. A model may propose a task but cannot select permissions, skip a required node or mark itself ready.'),('Checkpoint rule','Persist graph checkpoint after the corresponding business artifact/event commit. On resume, compare checkpoint input digests with authoritative records; stale checkpoints are discarded.')]))

add('TDD-SCHEMA','Physical platform schema',
 p('Initial PostgreSQL schema. Every mutable table includes created_at, updated_at and row_version; identifiers are UUID; timestamps are UTC. Project-owned rows carry workspace_id and system_id for scoped queries and deletion.')
 +table(['Table group','Primary keys, relationships and required indexes'],[
 ('workspaces / users / memberships','workspace_id; user_id; membership(workspace_id,user_id) unique. Index membership by user and active status.'),
 ('systems / system_versions','system_id → workspace; system_version_id → system. Unique system slug per workspace and version number per system; index current version.'),
 ('artifacts / artifact_objects','artifact_id → system_version; object_id → artifact. Unique artifact kind/revision and object storage key/version; index content hash and readiness.'),
 ('requirements / expected_cases','Stable requirement/case ID plus artifact revision. Join tables map requirements to sources and cases; index status and source locator.'),
 ('agent_runs / run_events','run_id → system_version; event(run_id,sequence) unique. Unique system+actor+idempotency key; indexes for queue status, lease expiry and event replay.'),
 ('operations','operation_id → run/task. Unique stable operation key; index status and reconciliation deadline. Store external reference and outcome, never credentials.'),
 ('review_plans / submissions / results','Plan revision unique per system version; submission binds exact artifact/candidate digests; result references submission. Index assigned reviewer and pending state.'),
 ('evaluation_specs / evaluation_results','Spec ID/version unique; result unique by spec version, candidate digest and case ID. Index mandatory status and defect reference.'),
 ('code_candidates / manifests','Candidate ID → system version/run; unique tree hash. Manifest references candidate, artifacts and result set; index handover status.'),
 ('audit_events','Append-only audit ID, actor/service, action, scope, target, policy version, outcome and correlation ID. Index time, project, actor and run; payload stores safe metadata only.')]))

add('TDD-SCHEMA-2','Schema constraints, checkpoints and POC database',
 table(['Concern','Implementation rule'],[
 ('Ownership and deletion','Foreign keys prevent cross-project references. Delete project content only through an authorised lifecycle operation that records holds, affected Blob objects and completion; audit records follow the approved schedule.'),
 ('Optimistic concurrency','Update mutable records with primary key + row_version. A zero-row update is 409 stale_version; reload rather than overwrite.'),
 ('Queue concurrency','Claim queued runs with SELECT … FOR UPDATE SKIP LOCKED; set lease_owner, lease_generation and lease_expires_at atomically. Side effects verify the current generation.'),
 ('Indexes','Create partial indexes for queued runs, expired leases, pending operations, waiting reviews and mandatory failed evaluations. Measure query plans before adding broad JSON indexes.'),
 ('Migration order','Expand tables/columns → deploy compatible readers/writers → backfill in bounded batches → verify constraints/indexes → stop old writers → contract fields in a later revision.'),
 ('LangGraph checkpoints','Use a separate checkpoint schema and database role. Checkpoints reference run/thread and input digest but never replace requirements, artifacts, events, reviews or results.'),
 ('Blob metadata','Database stores container, object key, version, ETag, SHA-256, size and state. Ready references publish only after verified upload; Blob bytes are immutable per version.'),
 ('Generated POC SQLite','Request-specific tables follow the approved ER model. Enable foreign_keys and WAL; one application writer; busy_timeout=5000 ms; schema_migrations records version/checksum; fixtures load through an idempotent reset command.'),
 ('POC handover','Package migration files, ER diagram, field mapping, empty database creation and approved fixture load/reset. Never include platform tables or platform credentials.')])
 +note('Database proof','Create from empty, upgrade from the supported predecessor, reject invalid relationships, survive restart, restore the identified backup and compare observed columns/constraints with the approved mapping.'))

add('TDD-THREATS','Security threat model and required controls',
 table(['Threat','Prevent, detect and prove'],[
 ('Prompt or document injection','Treat source text as data; separate instructions; typed tools only; policy check outside the model. Test embedded override, hidden text and malicious link cases.'),
 ('Unsafe file or archive','Allowlisted signatures, macro rejection, expansion/file-count limits and bounded parser. Quarantine and record incomplete extraction.'),
 ('Path traversal or symlink escape','Resolve below the assigned root, reject absolute/parent paths and recheck immediately before write. Run malicious archive and symlink tests.'),
 ('SSRF and network escape','Default-deny egress; approved destinations by resolved address; reject redirects to loopback, metadata or unapproved private ranges.'),
 ('Cross-project access','Server-side workspace/system/object checks on every operation and stream; scoped database queries; forged-ID and revoked-membership tests.'),
 ('Secret leakage','Separate workload identities; Key Vault references; redaction at log/event boundaries; no secret in prompt, browser, candidate or handover. Run canary-secret tests.'),
 ('Generated-code escape','AKS restricted security context, no host mounts/socket, read-only root and resource/network limits. Run filesystem, process and network escape tests.'),
 ('Dependency or image compromise','Approved source, locked dependency, SBOM, scans, immutable digest, signature and registry admission. Block unverified image or package.'),
 ('Stale approval or result','Bind decision/check to exact artifact and candidate digests; changed input invalidates affected results. Test replay and cross-version submission.'),
 ('Evidence tampering','Append-only event/audit records, object hashes and immutable candidate manifests; restrict correction to new result records.')])
 +note('Security gate','Zero critical/high unresolved findings in the agreed scan policy, zero successful boundary escapes and 100% pass for mandatory access, secret and policy-denial cases before handover.'))

add('TDD-OBS','Observability, alerting and incident handling',
 p('Azure Monitor is the operational system of record. LangSmith may store approved model traces only after data/region approval; otherwise retain prompt/model version and safe metrics without content.')
 +table(['Signal','Required implementation and alert'],[
 ('Correlation','Propagate correlation_id, run_id, task_id, operation_id, candidate digest and regional installation ID through API, worker, adapter and job records. Never log credentials or full source/model payloads.'),
 ('API and workspace','Request rate, p50/p95 latency, 4xx/5xx, SSE reconnect/gap and active sessions. Alert when 5xx exceeds 5% for 5 minutes or p95 exceeds 2 seconds for 10 minutes.'),
 ('Queue and worker','Depth, oldest age, claims, lease expiry, retries, blocked and cancellation duration. Alert when oldest eligible item exceeds 5 minutes or expired leases exceed 3 in 15 minutes.'),
 ('MetIQ','Calls, latency, denial, quota, timeout, malformed output, tokens when reported and fallback. Alert on denial/expiry immediately and failure rate above 10% for 10 minutes.'),
 ('PostgreSQL and Blob','Pool use, query latency, deadlocks, storage errors, pending objects and missing bytes. Alert above 80% pool for 10 minutes, any missing ready object or backup failure.'),
 ('AKS jobs','Pending/start time, CPU/memory/disk, deadline, OOM, cancellation and cleanup. Alert on boundary violation, OOM, job older than 35 minutes or cleanup failure.'),
 ('Delivery','Build/test/scan/sign/publish/deploy result and exact digest. Alert on signature/admission failure, configuration drift or incompatible schema.')])
 +table(['Operational response','Owner and evidence'],[
 ('Triage','MetLife Platform receives infrastructure alerts; AIAE Engineering receives application/run alerts; Security receives boundary, secret and policy alerts. Page severity 1 immediately; review severity 2 within 30 minutes.'),
 ('Incident','Contain affected route/job, preserve safe correlation evidence, classify, reconcile uncertain effects, correct, verify and deliberately resume. Record owner, timeline, impact, cause and follow-up.'),
 ('Retention','Diagnostics 30 days and development evidence 90 days under poc-default-v1, subject to approved records rules and holds. Dashboards identify region and environment.')]))

# Four compact appendix pages define the per-agent implementation contract.
agent_tech = [
 ('Source Intake','source_bundle → source_register','Blob read, parsers','Light','Read permitted source; write intake artifact; stop unsafe/unreadable input'),
 ('Discovery','source_register + answers → context/requirements','Artifact read/write, clarification','Core','No tool side effects; wait for owner on conflicts'),
 ('Data Mapping & Feasibility','requirements + schemas → field_map','Schema/sample read','Core','Read permitted metadata/fixtures; stop missing semantics'),
 ('Planning','requirements/designs → task_plan','Artifact read/write','Core','Release dependency-ready tasks only'),
 ('Change Impact & Traceability','baseline + change → impact_map','Repo read, artifact graph','Core','Read-only repo analysis; stop incomplete context'),
 ('Test Design','requirements → expected_cases','Fixture/case registry','Core','Cannot modify expected results during repair'),
 ('HTML Prototype','journey → preview','Isolated file write, browser check','Core','Synthetic data only; no platform session'),
 ('Database / Schema Design','field_map + rules → ER/migrations','Diagram/schema tools','Core','Design files only; no enterprise DB mutation'),
 ('Coding','task_plan → candidate','Repo/worktree, tool gateway','Core','Permitted files/branch only; stop stale baseline'),
 ('Frontend','screen + API contract → UI patch','Repo, UI tests','Core','Assigned UI files; no server permission substitution'),
 ('Backend / API','API contract + rules → backend patch','Repo, API tests','Core','Assigned server files; no live adapter'),
 ('Data / Integration','mapping + mock contract → data patch','Repo, migration/mock tests','Core','Mocks and synthetic fixtures only'),
 ('AI / LLM','AI feature spec → prompt/code/results','MetIQ via adapter','Core','Approved route/tools only; stop unavailable route'),
 ('DevOps','runtime contract → build/config files','Repo, Docker/config checks','Core','Templates only; no apply/deploy'),
 ('Code Review','candidate → consolidated findings','Read repo/results, dispatch reviews','Core','Read-only candidate; cannot merge or waive'),
 ('Security Review','candidate + boundaries → findings','Approved SAST/config tools','Core','No external probing or credential access'),
 ('Vulnerability Review','locks/image → findings','Approved scan reports','Deterministic','Exact digest only; stale/missing scan is not pass'),
 ('Code Quality','changed files → quality findings','Lint/static results','Core','Read-only review; no scope expansion'),
 ('Correctness Review','rules/cases/candidate → mismatches','Repo read, case trace','Core','Cannot replace executed tests or invent expectations'),
 ('Dependency Review','manifests/locks → inventory','Approved package metadata','Core','No package approval or unapproved source'),
 ('IaC Review','config diff → findings','Config/IaC scanners','Core','Read-only; no apply/destroy or waiver'),
 ('Dev Environment','checked candidate → endpoint/resource record','AKS Job control','Deterministic','Approved digest/profile only; project-isolated runtime'),
 ('Testing & Evidence','candidate + cases → result set','Test runners, evidence store','Deterministic','Expected cases immutable; failed/unrun mandatory blocks'),
 ('Documentation','candidate + results → handover notes','Artifact read/write','Core','Cannot change code, results or claim acceptance')]
for page_no in range(4):
 rows=agent_tech[page_no*6:(page_no+1)*6]
 add(f'TDD-AGENT-MATRIX-{page_no+1}',f'Appendix A · Agent technical matrix · {page_no+1} of 4',
  p('Each role is a LangGraph node or bounded task in the shared runtime, not a separate service. Core/Light routes mean the approved qualified MetIQ route for that task; deterministic means no model is required.')
  +table(['Agent','Input → output','Tools / route','Authority and stop rule'],[(a,b,f'{c} · {d}',e) for a,b,c,d,e in rows])
  +note('Retry and stopping rule','All roles use the run execution profile. Retry temporary model/tool failures at most twice; never retry denial, stale input, conflict or failed mandatory evidence automatically.'))

# Keep implementation contracts readable at normal print size.
replace_page('TDD-SCHEMA-2','Schema constraints and platform persistence',
 table(['Concern','Implementation rule'],[
 ('Ownership and deletion','Foreign keys prevent cross-project references. Delete project content only through an authorised lifecycle operation that records holds, affected Blob objects and completion; audit records follow the approved schedule.'),
 ('Optimistic concurrency','Update mutable records with primary key + row_version. A zero-row update is 409 stale_version; reload rather than overwrite.'),
 ('Queue concurrency','Claim queued runs with SELECT … FOR UPDATE SKIP LOCKED; set lease_owner, lease_generation and lease_expires_at atomically. Side effects verify the current generation.'),
 ('Indexes','Create partial indexes for queued runs, expired leases, pending operations, waiting reviews and mandatory failed evaluations. Measure query plans before adding broad JSON indexes.'),
 ('Migration order','Expand tables/columns → deploy compatible readers/writers → backfill in bounded batches → verify constraints/indexes → stop old writers → contract fields in a later revision.'),
 ('LangGraph checkpoints','Use a separate checkpoint schema and database role. Checkpoints reference run/thread and input digest but never replace requirements, artifacts, events, reviews or results.'),
 ('Blob metadata','Store container, object key, version, ETag, SHA-256, size and state. Publish a ready reference only after verified upload; bytes are immutable per version.')]))
add('TDD-SCHEMA-3','Generated POC database rules',
 p('The generated POC database is request-specific and never contains AIAE platform tables or credentials.')
 +table(['Area','Required SQLite implementation'],[
 ('Schema','Generate tables, keys, relationships, required fields and constraints from the approved ER model and field mapping. No inferred business default.'),
 ('Connection','Enable foreign_keys and WAL on every connection; one application writer; busy_timeout=5000 ms; parameterised statements only.'),
 ('Migration','schema_migrations stores version, parent, checksum and applied_at. Fresh creation and upgrade from the supported predecessor must produce the same schema.'),
 ('Fixtures','Use approved synthetic fixtures through an idempotent load/reset command. Reset refuses unknown or non-POC database paths.'),
 ('Persistence and backup','Use the approved persistent volume/file path. Close cleanly before backup; record checksum and application/schema version.'),
 ('Handover','Package migration files, ER diagram, field mapping, empty-database creation, fixture load/reset and restore instructions.')])
 +note('Database proof','Reject invalid relationships and mappings, survive restart, restore the identified backup and compare observed columns/constraints with the approved mapping.'))

replace_page('TDD-API','API operations',
 p('Planned POC API. Publish as OpenAPI 3.1 and validate every request and response against the declared schema.')
 +table(['Operation','Contract and result'],[
 ('POST /v1/systems/{system_id}/runs','Header Idempotency-Key; body RunCommand. Return 202 RunAccepted. Same actor, key and payload returns the saved run with reused=true; different payload returns 409.'),
 ('GET /v1/systems/{system_id}/runs/{run_id}','Return RunStatus for an authorised project and run. Unknown or inaccessible IDs do not expose another project.'),
 ('GET …/{run_id}/events','Query after_sequence and limit. Return ordered EventEnvelope records plus next_sequence and terminal flag.'),
 ('GET …/{run_id}/events/stream','SSE ID=sequence and JSON EventEnvelope. Resume with Last-Event-ID; heartbeat every 15 seconds; close after terminal event delivery.'),
 ('POST …/{run_id}/cancel','Body expected_run_version and reason. 202 means cancellation pending; 200 means already terminal.')])
 +note('Mutation rule','Require authenticated actor context, CSRF protection for cookie sessions, current project permission and a current system version. Record the command and initial event atomically before processing.'))
add('TDD-API-SCHEMA','API schemas and compatibility',
 table(['Schema','Required fields and validation'],[
 ('RunCommand','schema_version=1.0; action enum; conversation_id; system_version_id; input_refs[]; payload; client_request_time; review_plan_revision when applicable.'),
 ('RunAccepted','run_id, run_version, status, event_sequence, reused, submitted_at and correlation_id. Never return credentials or raw provider responses.'),
 ('RunStatus','run identity/version, status, current stage/step, attempt counts, waiting reason, safe error, latest sequence, cancellation time and terminal time.'),
 ('Input references','artifact ID, revision and SHA-256. Reject unknown fields, unsupported major versions, stale/cross-project references, missing digests and unauthorised actions.'),
 ('Compatibility','Additive optional fields keep the major version. Removed, renamed or meaning-changing fields require a new major version and coordinated UI/API release.'),
 ('Transport','JSON UTF-8; command body limit 1 MiB excluding uploaded objects. Accept a correlation ID only when safe, otherwise generate one.')])
 +cards([('Generated POC API','A generated POC receives its own request-specific OpenAPI contract. It cannot expose AIAE run, artifact or platform-database interfaces.'),('Contract evidence','Store the OpenAPI digest with the candidate and run positive, invalid-input, denied-access and incompatible-version cases.')]))

replace_page('TDD-UI','Run lifecycle and workspace projection',
 p('Persist state before publishing progress. The workspace renders saved state; SSE is a transport, not the source of truth.')
 +table(['Current state','Allowed next state'],[
 ('queued','validating, cancel_requested, failed'),('validating','running, waiting_human, blocked, cancel_requested, failed'),
 ('running','waiting_human, blocked, succeeded, cancel_requested, failed'),('waiting_human','queued, blocked, cancel_requested, failed'),
 ('blocked','queued or cancelled after an authorised resolution'),('cancel_requested','cancelled or failed after stop reconciliation'),
 ('succeeded / failed / cancelled','Terminal. Corrections create a new run or attempt record; history is not rewritten.')])
 +cards([('Workspace display','Show saved state, stage, safe reason and permitted next action. Connection loss means status unknown, not failed.'),('Human action','Bind every clarification or review form to run version, artifact digest and assignment. Disable stale forms and reload current state.')]))
add('TDD-EVENTS','Event and replay contract',
 table(['EventEnvelope field','Definition'],[
 ('Identity','schema_version, run_id, sequence, event_type, occurred_at UTC, correlation_id and safe actor/service reference.'),
 ('Binding','run_version, system_version_id, stage, step, attempt and artifact/candidate references with revision and digest.'),
 ('Payload','Event-specific typed object. Unknown optional event fields are ignored; an unsupported required event/version causes safe refresh.'),
 ('Required events','run_accepted, state_changed, step_started, step_completed, waiting_human, finding_recorded, cancel_requested and terminal.'),
 ('Replay','Sequence is unique per run. Persist the last applied sequence, ignore duplicates, detect gaps and reload RunStatus before continuing.'),
 ('Terminal delivery','After a terminal event is saved, return all later saved events up to the terminal sequence, then close SSE. Reconnect remains read-only.')])
 +path([('Save','Event + state'),('Publish','Ordered sequence'),('Reconnect','Last sequence'),('Reconcile','Durable status')]))
add('TDD-ERRORS','API errors and retry behaviour',
 table(['HTTP / error code','Client and worker response'],[
 ('400 invalid_request','Correct malformed syntax or unsupported action; never retry unchanged.'),('401 unauthenticated','Sign in again; no command is created.'),
 ('403 denied','Request permission or use an authorised project; no automatic retry.'),('404 not_found','Stop. Do not infer whether an inaccessible record exists.'),
 ('409 idempotency_conflict','Use the original payload or a new key for intentional work.'),('409 stale_version','Reload state and create a new version-bound request; never overwrite.'),
 ('422 schema_error','Show field-level safe errors and correct the payload.'),('429 capacity_or_quota','Retry after Retry-After within the saved attempt/deadline budget.'),
 ('502/503 dependency_unavailable','Retry an idempotent call only; hold when authority/service access is missing.'),('504 deadline','Reconcile destination state before retrying any operation that might have succeeded.')])
 +note('Error envelope','schema_version, code, message, correlation_id, retryable, retry_after_seconds when applicable and field_errors[] without stack traces, credentials or cross-project details.'))

replace_page('TDD-08','POC user authentication and session control',
 p('Use development-only accounts inside the MetLife-controlled POC environment. This account mode is limited to POC access and must not be presented as a production identity solution.')
 +table(['Area','Implementation baseline'],[
 ('Provisioning','No self-registration. A named bootstrap administrator creates project accounts through an administrative command and rotates the bootstrap secret after first use.'),
 ('Credential','Store Argon2id hashes only; minimum 14 characters; throttle failed sign-ins and lock for 15 minutes after 10 failures within 15 minutes.'),
 ('Session','Secure, HttpOnly, SameSite=Strict cookie; 30-minute idle and 8-hour absolute expiry. Rotate session ID at sign-in and privilege change.'),
 ('Mutation protection','CSRF token for cookie-authenticated mutations; explicit allowed origins; server-side object permission on every request.'),
 ('Revocation','Account disable, membership removal, password change and sign-out revoke active sessions. Worker/tool calls recheck current authority.'),
 ('Boundary','Local accounts are approved only for the POC environment. Any later production identity design is a separate MetLife decision.')])
 +note('Authentication proof','Test password storage, throttling, fixation, CSRF, expiry, revocation, forged project IDs and removed membership before exposing the workspace.'))
add('TDD-AUTHZ','Roles, service identity and secure transport',
 table(['Role or identity','Permitted authority and boundary'],[
 ('Project administrator','Manage project membership and optional checkpoints / cannot disable mandatory controls, grant acceptance authority or approve their own acceptance.'),
 ('Requester','Submit and view work in assigned projects / cannot change code, permissions or review outcomes.'),
 ('Engineer','Use permitted branch/tools and run development checks / cannot merge protected branches, provision enterprise resources or access unrelated projects.'),
 ('Reviewer','Return decisions for assigned, exact-version checkpoints / cannot alter the reviewed artifact through the decision action.'),
 ('Receiving viewer','Read and verify the handover package / cannot create a MetLife acceptance record inside AIAE.'),
 ('Service identity','API, worker and job use separate workload identities and Key Vault references. Short-lived token, named adapter scope, no interactive login or inherited grants.')])
 +table(['Transport control','Required configuration'],[
 ('Ingress','TLS 1.2+, HSTS in hosted environments, explicit proxy trust and deny-by-default CORS.'),
 ('Preview','Separate origin and cookie boundary; no platform credentials or browser storage shared with generated POC.'),
 ('Credential handling','Inject only the adapter/job secret reference. Never place credentials in prompts, UI storage, generated code, logs or handover files.'),
 ('Audit','Append actor/service, project, action, target, outcome, policy version and correlation ID. Failure to record required action evidence holds the action.')]))

replace_page('TDD-OBS','Operational signals and alert thresholds',
 p('Azure Monitor is the operational system of record. LangSmith may store approved model traces only after data and regional approval; otherwise retain prompt/model version and safe metrics without content.')
 +table(['Signal','Metric and alert'],[
 ('Correlation','Propagate regional installation, correlation, run, task, operation and candidate identifiers across API, worker, adapter and job records.'),
 ('API / workspace','Rate, p50/p95 latency, 4xx/5xx, SSE gaps and reconnects. Alert when 5xx >5% for 5 minutes or p95 >2 seconds for 10 minutes.'),
 ('Queue / worker','Depth, oldest age, claims, lease expiry, retries, blocked and cancellation time. Alert when oldest eligible >5 minutes or expired leases >3 in 15 minutes.'),
 ('MetIQ','Calls, latency, denial, quota, timeout, malformed output, tokens when reported and fallback. Alert on denial/expiry immediately or failures >10% for 10 minutes.'),
 ('PostgreSQL / Blob','Pool use, query latency, deadlocks, storage errors, pending/missing objects and backup result. Alert at pool >80% for 10 minutes, any missing ready object or backup failure.'),
 ('AKS jobs','Pending/start time, CPU/memory/disk, deadline, OOM, cancellation and cleanup. Alert on boundary violation, OOM, job >35 minutes or cleanup failure.'),
 ('Delivery','Build/test/scan/sign/publish/deploy result and exact digest. Alert on signature/admission failure, drift or incompatible schema.')]))
add('TDD-OPS','Operational ownership and incident response',
 table(['Operation','Owner and required response'],[
 ('Application/run alert','AIAE Engineering triages API, workflow, adapter and generated-candidate failures; preserve safe correlation evidence and affected version.'),
 ('Infrastructure alert','MetLife Platform owns AKS, PostgreSQL, Blob, ingress, registry, pipeline and backup availability.'),
 ('Security alert','MetLife Security plus AIAE Engineering contain boundary, secret, access and policy incidents. Disable affected route/job before diagnosis.'),
 ('Severity 1','Boundary escape, secret exposure, cross-project access or regional isolation failure: immediate escalation and affected-path shutdown.'),
 ('Severity 2','Sustained service failure or blocked delivery path: acknowledge within 30 minutes during the agreed development support window.'),
 ('Incident flow','Contain → identify run/version → reconcile uncertain effects → correct → rerun mandatory checks → named operator resumes.'),
 ('Evidence and retention','Record owner, timeline, impact, cause, correction and follow-up. Diagnostics 30 days and development evidence 90 days, subject to records rules and holds.')])
 +cards([('Dashboards','Separate region/environment views for API, queue, workers, MetIQ, database/storage, AKS jobs and delivery pipeline.'),('Runbooks','Maintain model denial, queue stall, worker loss, missing Blob object, database restore, cancellation failure and regional access runbooks.')]))

replace_page('TDD-09','Handover manifest and receipt',
 p('Prepare separate manifests for the AIAE platform and every generated POC. Receipt verifies the package; MetLife records formal acceptance separately.')
 +table(['Manifest group','Required content'],[
 ('Identity and scope','Package ID/type, system/version, request, exclusions, draft-only parts, repository/tree hash and image digest.'),
 ('Design and data','Requirement, screen, ER model, field mapping, migration, fixture and review-plan versions.'),
 ('Results','Actual checks, review outcomes, defects, accepted differences and blocked/not-run work bound to the candidate.'),
 ('Operations','Install, configure, start, check, reset, stop, backup and recovery instructions with placeholder secrets and service contacts.'),
 ('Inventory','Relative path, media type, size and SHA-256 for every deliverable. Exclude credentials and unapproved data.')])
 +path([('Freeze','One candidate'),('Package','Files + digests'),('Reproduce','Clean setup'),('Receive','MetLife record')])
 +note('Receipt check','The receiving team verifies file hashes, performs clean setup and repeats the agreed demonstration. Missing files or results return to AIAE; receipt is not formal acceptance.'))
add('TDD-SUPPORT','Correction period and support boundary',
 table(['After receipt','Responsibility'],[
 ('Correction window','For 10 business days after package receipt, AIAE corrects reproducible defects against the agreed request and handover candidate, then supplies a new identified package and affected development-check results.'),
 ('Defect record','MetLife supplies package version, expected/actual result, severity, reproduction, environment and evidence. AIAE links correction and retest to that record.'),
 ('MetLife responsibility','MetLife reruns formal QA/UAT, required processes and acceptance. It controls downstream modifications and deployment.'),
 ('Outside correction boundary','New features, changed business rules, live integrations, enterprise setup, production support and defects in modified downstream code require a separate agreement.'),
 ('Closure','The window closes when its date expires or agreed defects reported during the window are resolved. Known unresolved items remain in the final manifest.')])
 +cards([('AIAE support','Handover clarification and agreed defect correction only; no production operation or on-call service.'),('MetLife ownership','Further development, formal testing, live integrations, release, maintenance and operations after handover.')]))

# Clarify that milestone verification is AIAE development checking, not formal QA/UAT.
for index,row in enumerate(PAGES):
 if row[0]=='TDD-MILESTONES':
  PAGES[index]=(row[0],row[1],row[2].replace('AIAE Engineering + QA: verify UI replay, reviews, adapter failures and POC business checks.','AIAE Engineering + development-check reviewer: verify UI replay, reviews, adapter failures and POC business checks. This is not MetLife formal QA/UAT.'))
  break

# Consolidated registers: each detailed entry has one location in the TDD.
PAGES.extend(integrated_pages(Path(__file__).resolve().parents[1]))
PAGES.extend(AGENT_PAGES + SCENARIO_PAGES)
# Remove isolated navigation rows; retain links that identify a technical contract or source.
cleaned=[]
for anchor,title,body in PAGES:
 tree=BeautifulSoup(body,'html.parser')
 for row in tree.select('tbody tr'):
  cell=row.find('td')
  if cell:
   match=re.match(r'((?:DEP|A)-\d{2}) · ',cell.get_text(' ',strip=True))
   if match:row['data-record-id']=match.group(1)
 for paragraph in tree.find_all('p',recursive=False):
  if paragraph.find('a'):
   residual=BeautifulSoup(str(paragraph),'html.parser')
   for link in residual.find_all('a'):link.decompose()
   if not residual.get_text().strip(' .·→\n '):paragraph.decompose()
 for node in list(tree.find_all(string=True)):
  if node.parent.name in ('style','script'):continue
  text=str(node)
  text=re.sub(r'\b(?:TD|DEP|V|A)-\d{2}(?:\s*(?:/|–|,|or)\s*(?:(?:TD|DEP|V|A)-)?\d{2})*(?:\s*·\s*)?', '', text)
  text=re.sub(r'\bG\d{2}(?:[–/]G?\d{2})?', '',text)
  text=re.sub(r' +([.,;:])',r'\1',text)
  text=re.sub(r' {2,}',' ',text)
  node.replace_with(text)
 for empty in tree.find_all(['small','span']):
  if not empty.get_text(strip=True) and not any(k.startswith('data-') or k=='id' for k in empty.attrs):empty.decompose()
 for br in list(tree.find_all('br')):
  if not br.next_sibling:br.decompose()
 cleaned.append((anchor,title,str(tree)))
PAGES=cleaned

# Plain-language pass for the stakeholder copy. Exact API paths, field names and
# standards remain unchanged so the document can still guide implementation.
simple_titles = {
 'TDD-TRACE':'How each product requirement is checked',
 'TDD-AGENT-MAP':'Agent workflow and responsibilities',
 'TDD-CONTROL-FLOW':'Workflow stages and handoffs',
 'TDD-REVIEWS':'POC review plans and returned results',
 'TDD-04':'Stage inputs and outputs',
 'TDD-STAGE-CONTRACT':'Stage outputs and dependency rules',
 'TDD-STAGE-RULES':'How stage dependencies are controlled',
 'TDD-DATA':'POC data design and field mapping',
 'TDD-SCHEMA':'AIAE PostgreSQL data model',
 'TDD-SCHEMA-2':'Database rules and platform storage',
 'TDD-SCHEMA-3':'Generated POC database rules',
 'TDD-FILES':'Azure Blob save and recovery steps',
 'TDD-07':'Run queue and worker flow',
 'TDD-API-SCHEMA':'API data formats and version rules',
 'TDD-UI':'Run status and workspace behaviour',
 'TDD-EVENTS':'Saved events and reconnect behaviour',
 'TDD-ERRORS':'API errors and retry rules',
 'TDD-DELIVERY-ADAPTERS':'Git, pipeline and work-item connections',
 'TDD-TOOL-CONTRACT':'Tool access and safety rules',
 'TDD-SANDBOX':'Isolated build and test runtime',
 'TDD-AUTHZ':'Roles, service access and secure connections',
 'TDD-THREATS':'Security risks and controls',
 'TDD-MODEL':'MetIQ model use and controls',
 'TDD-EVALUATION':'How checks decide pass or fail',
 'TDD-BUSINESS-CHECKS':'Lead-management checks',
 'TDD-RELEASE':'Build and deployment pipeline',
 'TDD-PROFILE':'Initial POC limits',
 'TDD-COST':'Cost estimate and budget controls',
 'TDD-COST-CONTROL':'Cost approval, limits and reporting',
 'TDD-RECOVERY':'Recovery steps and proof',
 'TDD-RETENTION':'Data access, retention and deletion',
 'TDD-OBS':'Monitoring and alert levels',
 'TDD-OPS':'Operations and incident response',
 'TDD-09':'Handover package and receipt',
 'TDD-SUPPORT':'Correction period and support responsibilities',
}
simple_phrases = {
 'Each role is a LangGraph node or bounded task in the shared runtime, not a separate service. Core/Light routes mean the approved qualified MetIQ route for that task; deterministic means no model is required.':
  'Each agent is a task in one shared LangGraph workflow. It is not a separate service. Core and Light identify the approved MetIQ model route. Rule-based means no model is used.',
 'Historical Blueprint assumes automated two-way Boards sync and development merges. The current product does not establish their complete delivery contract. Agree whether this POC needs those adapters; otherwise use manual linked references and keep automation disabled. Do not silently add it as mandatory scope.':
  'Two-way Boards updates and automatic development merges are not confirmed. Decide whether this POC needs them. If not, use manual references and keep automation off.',
 'Use one application writer and an explicitly configured persistent database file for the approved request. Enable and test foreign-key enforcement on every connection; test locking and busy handling. Multi-writer scaling or a different runtime requires a new database decision, not an automatic fallback.':
  'Use one application process to write to the approved database file. Enforce relationships on every connection, and test locking and busy-file behaviour. More writers or another database require a new decision.',
 'Ready only when every applicable mandatory case is passed, all required review conditions are satisfied and the package is complete. Missing, blocked or not-run is not pass. Accepted non-critical differences need an owner decision; they do not erase failed history.':
  'The POC is ready only when every required check passes, required reviews are complete and the package is complete. Missing, blocked and unrun checks do not pass. An owner may accept a minor difference, but the original result remains recorded.',
 'PostgreSQL is the proposed command store. Decide whether Service Bus is also required before implementing the queue. Before enabling it, agree the transactional outbox, message/run IDs, consumer deduplication and dead-letter replay. Avoid uncoordinated writes to both queues.':
  'PostgreSQL will store commands. Decide before development whether Azure Service Bus is also needed. If it is used, define how database changes create messages, how duplicate messages are ignored and how failed messages are retried. Do not run two uncoordinated queues.',
 'Maximum 100,000 input tokens and 16,000 output tokens per call, or the lower approved MetIQ limit. Timeout 120 seconds; at most two retry attempts for temporary failures; one structured-output repair within the same overall deadline.':
  'Allow up to 100,000 input tokens and 16,000 output tokens per call, or the lower MetIQ limit. Stop a call after 120 seconds. Retry a temporary failure at most twice. Allow one format correction within the same time limit.',
 'The teal row shows coordination, not a committed service lead time. MetLife owns formal QA/UAT, acceptance and release after handover, on a separately agreed schedule. Approved findings may return to AIAE within the agreed correction scope.':
  'The teal row shows coordination only; it is not a promised service time. After handover, MetLife owns formal QA/UAT, acceptance and release on its agreed schedule. MetLife may return approved defects during the correction period.',
 'Development has not started. This document defines the planned technical design for AIAE and the lead-management POCs it will generate. Components, agent flows, contracts and checks describe what must be built and validated.':
  'Development has not started. This document explains how AIAE and its lead-management POCs must be built and checked.',
 'Use a separate AIAE installation for each approved region. Each installation has its own platform services, POC runtimes, data, secrets, logs, backups and approved MetIQ route. Runtime data is not shared across regions.':
  'Use a separate AIAE installation in each approved region. Each region has its own services, POC environments, data, secrets, logs, backups and MetIQ route. Do not share runtime data between regions.',
 'Pre-development · AIAE handover target 31 December 2026. Development has not started. Resolve open decisions and dependencies before affected work begins. Handover includes the identified package, setup instructions, actual development-check results and known limitations.':
  'Pre-development · AIAE handover target: 31 December 2026. Development has not started. Resolve open decisions before related work begins. Handover includes the named package, setup instructions, actual check results and known limits.',
 'Initial PostgreSQL schema. Every mutable table includes created_at, updated_at and row_version; identifiers are UUID; timestamps are UTC. Project-owned rows carry workspace_id and system_id for scoped queries and deletion.':
  'Initial PostgreSQL design. Every editable table records when it was created and updated, plus a row version. IDs use UUIDs and time uses UTC. Project records include workspace_id and system_id so access and deletion stay within the correct project.',
 'Use this matrix for every selected POC. Add request-specific rows beneath the applicable feature; no feature is complete until its design, candidate and evidence references resolve to the same version.':
  'Use this matrix for every POC. Add rows for the selected features. A feature is complete only when its design, POC build and check results all point to the same version.',
 'The planned workflow has six stages. The following pages define 24 engineering roles and six illustrative scenarios. These roles will share the workflow runtime; they do not require separate services.':
  'The workflow has six stages, 24 engineering roles and six example scenarios. All roles use the same workflow service.',
 'Inactive reference roles: 08 Architecture, 10 Architecture Review, 27 Technical Monitoring and 28 Business Performance. Automated architecture and improvement workflows are excluded. Those roles have no active execution flow in this document.':
  'Reference roles 08, 10, 27 and 28 are inactive. AIAE will not automate architecture review, technical monitoring or business improvement in this POC.',
 'Record actions and actual results. Agents cannot change their own services, models or controls. The orchestrator validates stage contracts and current authority. Missing facts pause dependent work; failed checks return findings to the responsible stage.':
  'Record every action and actual result. Agents cannot change their services, models or controls. The workflow checks required inputs and permissions. Missing information pauses related work; failed checks return to the responsible stage.',
 'Code review + test/security roles Read the exact candidate and protected cases → publish actual check results. Repairs produce a new candidate; rerun affected checks. An AI review cannot substitute for execution.':
  'Code review and test/security roles read the exact POC build and protected cases, then save actual results. A correction creates a new build and reruns affected checks. AI review does not replace executed checks.',
 'Agree scope and review plan. Obtain repository access, approved tools/environment, source/fixtures, and a MetIQ route or agreed access date. MetLife identifies the environment owner and funding path. Missing services block dependent tasks.':
  'Agree the scope and review plan. Obtain repository access, approved tools and environment, source files, test data and a MetIQ route or access date. MetLife names the environment owner and funding route. Missing services block related work.',
 'MetLife provisions the approved hosting, worker and isolated-job runtime, PostgreSQL, Blob, MetIQ route, repository/package access, registry, pipelines, secrets, network controls and monitoring. AIAE supplies the application configuration, permitted templates and checks.':
  'MetLife provides the approved hosting, workers, isolated job environment, PostgreSQL, Blob Storage, MetIQ route, repositories, package access, registry, pipelines, secrets, network controls and monitoring. AIAE provides its configuration, approved templates and checks.',
 'Azure Monitor is the operational system of record. LangSmith may store approved model traces only after data and regional approval; otherwise retain prompt/model version and safe metrics without content.':
  'Azure Monitor holds the official operational records. Use LangSmith for model traces only after data and regional approval. Without that approval, save only the prompt version, model version and safe metrics, without content.',
 'Prepare separate manifests for the AIAE platform and every generated POC. Receipt verifies the package; MetLife records formal acceptance separately.':
  'Prepare a separate file list for the AIAE platform and for each generated POC. The receiving team checks the package. MetLife records formal acceptance through its own process.',
 'Persist state before publishing progress. The workspace renders saved state; SSE is a transport, not the source of truth.':
  'Save the run state before showing progress. The workspace displays saved state. Server-sent events (SSE) carry updates but do not replace the saved record.',
 'Planned POC API. Publish as OpenAPI 3.1 and validate every request and response against the declared schema.':
  'Planned POC API. Publish it as an OpenAPI 3.1 definition. Check every request and response against that definition.',
 'Use Azure Blob for file contents and PostgreSQL for object metadata. Implement the following write protocol so partial uploads cannot appear as completed artifacts.':
  'Store file contents in Azure Blob Storage and file details in PostgreSQL. Use these steps so an incomplete upload can never appear complete.',
 'The generated POC database is request-specific and never contains AIAE platform tables or credentials.':
  'Each generated POC has its own database design. It must not contain AIAE platform tables or credentials.',
}

plain_word_rules = [
 (r'\bartifacts\b','saved outputs'), (r'\bartifact\b','saved output'),
 (r'\bcandidates\b','POC builds'), (r'\bcandidate\b','POC build'),
 (r'\bdigests\b','hashes'), (r'\bdigest\b','hash'),
 (r'\bdurable\b','saved'), (r'\bbounded\b','limited'),
 (r'\bdeterministic\b','rule-based'), (r'\bprovenance\b','source history'),
 (r'\bauthoritative\b','official'), (r'\bimmutable\b','locked'),
 (r'\breconcile\b','check and resolve'), (r'\breconciliation\b','result check'),
 (r'\benvelope\b','response format'), (r'\bprojection\b','display'),
 (r'\bfixtures\b','test data'), (r'\bfixture\b','test data'),
]
plain_pages=[]
for anchor,title,body in PAGES:
 title=simple_titles.get(anchor,title)
 tree=BeautifulSoup(body,'html.parser')
 for node in list(tree.find_all(string=True)):
  if node.parent.name in ('style','script'):continue
  text=str(node)
  for old,new in simple_phrases.items():text=text.replace(old,new)
  for pattern,replacement in plain_word_rules:text=re.sub(pattern,replacement,text,flags=re.I)
  text=text.replace('Idempotency-Key','Idempotency-Key (duplicate-request key)')
  text=text.replace('Optimistic concurrency','Safe update check')
  text=text.replace('atomically','in one database transaction')
  text=text.replace('RPO 24 hours and RTO 4 hours','recovery point of 24 hours and recovery time of 4 hours')
  text=text.replace('p50/p95 latency','median and 95th-percentile latency')
  text=text.replace('4xx/5xx','client/server errors')
  text=re.sub(r'\bOOM\b','out-of-memory',text)
  text=text.replace('POC build build','container build')
  text=text.replace('check and resolve Outcome + evidence','Check outcome + evidence')
  text=text.replace('check and resolve saved status','Check saved status')
  text=text.replace('Restore or check and resolve','Restore or check the external result')
  text=text.replace('rule-based policy','Rule-based policy')
  text=text.replace('Each new stage saved output uses the versioned response format below.','Every stage output uses the versioned format below.')
  text=text.replace('business saved outputs','business records')
  text=text.replace('saved output revisions','output versions')
  text=text.replace('saved output kind','output type')
  text=text.replace('bound saved outputs','linked inputs')
  text=text.replace('saved output contracts','Output data rules')
  text=text.replace('valid current saved outputs proceed','valid current inputs continue')
  text=text.replace('Persist graph checkpoint after the corresponding business saved output/event commit.','Save the workflow checkpoint after the matching business record and event are saved.')
  text=text.replace('Development has not started. This document defines the planned technical design for AIAE and the lead-management POCs it will generate.','Development has not started. This document explains how AIAE and its lead-management POCs must be built and checked.')
  text=text.replace('Components, agent flows, contracts and checks describe what must be built and validated.','It covers the required components, agent flows, interfaces and checks.')
  text=text.replace('This document defines the planned technical design for AIAE and the lead-management POCs it will generate.','This document explains how AIAE and its lead-management POCs must be built and checked.')
  text=text.replace('Documented scope, subject to BRD/PRD precedence. Approval and implementation status are recorded separately.','A requirement already stated in the BRD or PRD. If documents conflict, the BRD and PRD decide the scope. Track approval separately.')
  text=text.replace('An implementation choice that Engineering and the relevant MetLife owner must agree before dependent work.','A technical choice that Engineering and the MetLife owner must agree before related work starts.')
  text=text.replace('An unconfirmed input used to describe a design. Resolve it or keep the affected path blocked.','Information that is not yet confirmed. Confirm it before using it, or keep the related work blocked.')
  text=text.replace('A missing service, input, decision or named owner. The register states what closes it.','A missing service, input, decision or owner. The dependency list states what is needed to close it.')
  text=text.replace('A check to perform after implementation, with expected results and evidence needed before handover.','A check to run after implementation. It states the expected result and the proof needed before handover.')
  text=text.replace('Validate typed input and current project/version permission. Keep transport concerns separate from workflow and provider adapters.','Check input data and current project/version access. Keep API communication separate from workflow and external-service connections.')
  text=text.replace('Bind source versions, run the selected stage, pause for missing facts and save state. Agent roles share the workflow runtime.','Use the correct source versions, run the selected stage, pause when information is missing and save progress. All agents share the workflow service.')
  text=text.replace('Store official metadata, run/event state and schema revisions. Blob stores bytes; graph checkpoints do not replace business records.','Store official file details, run status, events and schema versions. Blob Storage holds file contents. Workflow checkpoints do not replace business records.')
  text=text.replace('Connect MetIQ, Blob and permitted delivery tools through defined contracts. Keep credentials out of prompts and UI state.','Connect MetIQ, Blob Storage and approved delivery tools through agreed interfaces. Never place credentials in prompts or the browser.')
  text=text.replace('Close contracts and inputs first; then adapters and isolated generation; then an end-to-end request with fault tests. Enable only qualified paths.','Agree inputs and interfaces first. Next build service connections and isolated generation. Then test one complete request, including failures. Enable only tested paths.')
  text=text.replace('Use versioned records for configured POC reviews and the actual outcomes returned by MetLife.','Save each POC review plan and every result returned by MetLife as a numbered version.')
  text=text.replace('Submission reference, reviewed hashes, outcome (accepted / conditions / changes / rejected), findings, decision owner, decision time and actual external process reference where applicable.','Record the submission, reviewed file hashes, outcome, findings, decision owner, decision time and external process reference when used.')
  text=text.replace('Exact result references, unresolved blocking conditions, authorised confirmer and resulting permitted tasks. A result with conditions remains blocked until required conditions are evidenced.','Link the exact result, open conditions, authorised reviewer and work that may continue. A conditional result stays blocked until the required proof is supplied.')
  text=text.replace('Record actor, reason and before/after hash. Re-evaluate queued/dependent work. Reject stale, revoked or cross-project decisions; admin access alone is not reviewer authority.','Record who made the change, why, and the before/after hashes. Recheck queued and related work. Reject old, revoked or cross-project decisions. An administrator is not automatically a reviewer.')
  text=text.replace('Preserve each rule’s source. Use versioned stage saved outputs with explicit mappings to the proposed platform data models.','Keep the source of every rule. Number each stage output and map it clearly to the planned platform records.')
  text=text.replace('Validate signature/type, size, macros and links. Bound parser time/memory; never fetch embedded URLs automatically.','Check file type, signature, size, macros and links. Limit parsing time and memory. Never open embedded web links automatically.')
  text=text.replace('Claim queued runs with SELECT … FOR UPDATE SKIP LOCKED; set lease_owner, lease_generation and lease_expires_at in one database transaction. Side effects verify the current generation.','Use SELECT … FOR UPDATE SKIP LOCKED so only one worker takes a queued run. Save the worker claim and expiry in one database transaction. Before an external action, confirm that the claim is still current.')
  text=text.replace('Expand tables/columns → deploy compatible readers/writers → backfill in limited batches → verify constraints/indexes → stop old writers → contract fields in a later revision.','Add new tables or columns first. Deploy code that supports both versions. Copy existing data in small batches and check keys and indexes. Remove old fields only in a later release.')
  text=text.replace('Use a separate checkpoint schema and database role. Checkpoints reference run/thread and input hash but never replace requirements, saved outputs, events, reviews or results.','Store LangGraph checkpoints in a separate database schema and account. A checkpoint links to the run and input hash, but it never replaces requirements, outputs, events, reviews or results.')
  text=text.replace('Use approved synthetic test data through an idempotent load/reset command.','Use approved synthetic test data through a load/reset command that is safe to repeat.')
  text=text.replace('Proposed queue design: use PostgreSQL row locking, renewable worker leases and ownership checks. check and resolve external actions before retrying uncertain outcomes.','Use PostgreSQL row locks and temporary worker claims. Before retrying an external action, check whether the first attempt succeeded.')
  text=text.replace('Add a claim-generation token or equivalent fencing check at every side-effect boundary. Reject writes from an earlier claim; verify both worker and destination semantics.','Give each worker claim a generation number. Before any external change, confirm that the claim is still current. Reject work from an older claim.')
  text=text.replace('Preserve operation identity and consumed retries across attempts. Use a stable key from project, task, intended operation and input hash; never derive it from an attempt number.','Keep the same operation ID and retry count across attempts. Build the duplicate-request key from the project, task, action and input hash, not from the attempt number.')
  text=text.replace('Record uncertain, then query the destination using the same key. Adopt a proven success; retry a proven absence; hold an unknown outcome for an owner.','Mark the result as unknown, then check the destination with the same key. Accept a confirmed success, retry only when no change occurred, and ask an owner when the result is still unknown.')
  text=text.replace('Revoke further tool calls, stop the job and descendants, then confirm stopped resources. A cancelled database row alone does not prove a remote job stopped.','Block new tool calls, stop the job and its child processes, then confirm that all resources stopped. A cancelled database record alone is not enough.')
  text=text.replace('Keep the original failure and attempts. Hold/quarantine the job at its configured limit; replay needs an authorised disposition and unchanged or newly approved inputs.','Keep the original failure and attempt history. Stop the job at its retry limit. An authorised owner must approve another run and confirm the inputs.')
  text=text.replace('Require authenticated actor context, CSRF protection for cookie sessions, current project permission and a current system version.','Require a signed-in user, cross-site request forgery (CSRF) protection for cookie sessions, current project access and a current system version.')
  text=text.replace('Additive optional fields keep the major version. Removed, renamed or meaning-changing fields require a new major version and coordinated UI/API release.','Adding optional fields does not change the major version. Removing or renaming a field, or changing its meaning, requires a new major version and a coordinated UI/API release.')
  text=text.replace('Event-specific typed object. Unknown optional event fields are ignored; an unsupported required event/version causes safe refresh.','Structured data for that event type. Ignore unknown optional fields. If a required event type or version is unsupported, reload the saved run status.')
  text=text.replace('Sequence is unique per run. Persist the last applied sequence, ignore duplicates, detect gaps and reload RunStatus before continuing.','Each event has a unique number within the run. Save the last number handled, ignore duplicates and reload RunStatus when a number is missing.')
  text=text.replace('After a terminal event is saved, return all later saved events up to the terminal sequence, then close SSE. Reconnect remains read-only.','After saving the final event, send all remaining events in order and close the server-sent event stream. Reconnecting can only read events.')
  text=text.replace('Retry an idempotent call only; hold when authority/service access is missing.','Retry only a call that is safe to repeat. Stop when permission or service access is missing.')
  text=text.replace('check and resolve destination state before retrying any operation that might have succeeded.','Check the destination before retrying an operation that may already have succeeded.')
  text=text.replace('Bind selected capabilities, requirement/design hashes, screen flow, template/stack version, allowed paths and protected cases.','Record the selected features, requirement and design hashes, screen flow, template version, technology version, allowed file paths and protected test cases.')
  text=text.replace('Declare files, owners and dependencies. Order schema → API → screen → tests as needed. Parallel tasks need disjoint write sets and a combined review.','List files, owners and dependencies. Build the database, API, screens and tests in the required order. Parallel tasks must change different files and receive one combined review.')
  text=text.replace('Use actual failures within the configured attempt/deadline limits. Keep expected tests unchanged. Missing tools or unresolved data rules return a draft approach and blocked task.','Handle actual failures within the retry and time limits. Do not change expected test results to make a build pass. Missing tools or unresolved data rules produce a draft and a blocked task.')
  text=text.replace('This page defines the deployment package and execution order. Hosting selection and resource values remain pending.','This page lists the deployment package and startup order. Hosting and resource sizes still require agreement.')
  text=text.replace('Implement separate liveness and dependency-readiness checks, with graceful worker drain. Do not restart a healthy process solely because a provider is unavailable.','Check separately whether the process is running and whether required services are available. Allow workers to finish current work before stopping. Do not restart a healthy process only because an external service is unavailable.')
  text=text.replace('Recover without duplicate effects or lost permissions. Targets remain open; this procedure is not an SLA.','Recovery must not repeat external changes or restore old permissions. Recovery targets still require agreement; this is not a service-level commitment.')
  text=text.replace('Distinguish worker/effect/POC build/storage failure. Read committed events and destination state before retry.','Identify whether the failure is in the worker, external action, POC build or storage. Read saved events and check the destination before retrying.')
  text=text.replace('Check hashes, schema, grants, pending operations and POC build. check and resolve unknown Git/Blob/job outcomes; lost response is not failure.','Check file hashes, schema, access, unfinished operations and the POC build. Verify unknown Git, Blob and job results; a lost response does not prove failure.')
  text=text.replace('Keep access tied to source permissions and apply authorised deletion rules. Record-class periods and detector technology remain owner decisions.','Keep access linked to the source permission. Follow approved deletion rules. Data owners still need to confirm retention periods and sensitive-data detection tools.')
  text=text.replace('Assign record class. Data/Privacy approve fields and detector cases; quarantine until required checks pass.','Assign the data category. Data and Privacy teams approve the fields and sensitive-data test cases. Hold the data until required checks pass.')
  text=text.replace('Minimise prompt content. Withdrawal invalidates derived context and indexes. Logs retain safe references, not secrets or full payloads.','Send only required information to models. If source permission is withdrawn, block derived context and indexes. Logs keep safe references, never secrets or full request data.')
  text=text.replace('Disable reads, exports and dependent runs. Record affected saved outputs and copies before physical purge.','Stop reads, exports and related runs. Record affected outputs and copies before deleting stored data.')
  text=text.replace('Records/Privacy authorise schedules and holds. Cache defaults and the old 30-day recovery proposal are not universal retention rules.','Records and Privacy teams approve retention schedules and legal holds. Cache settings do not define business retention.')
  text=text.replace('Authorised operator deletes eligible bytes and derived copies, records completion and exceptions, and confirms backup expiry. Restores must reapply deletion/hold records before access.','An authorised operator deletes approved data and copies, records the result and confirms when backups expire. After a restore, reapply deletion and hold rules before allowing access.')
  text=text.replace('AIAE Engineering triages API, workflow, adapter and generated-POC build failures; preserve safe correlation evidence and affected version.','AIAE Engineering investigates API, workflow, service-connection and POC build failures. Keep the safe tracking IDs and affected version.')
  text=text.replace('MetLife Security plus AIAE Engineering contain boundary, secret, access and policy incidents. Disable affected route/job before diagnosis.','MetLife Security and AIAE Engineering handle isolation, secret, access and policy incidents. Disable the affected connection or job before investigation.')
  text=text.replace('These are technical dependencies for the agreed POC. They do not authorise an AIAE enterprise provisioning, identity integration, release-management or audit-management product.','These dependencies apply only to the agreed POC. They do not approve enterprise provisioning, release management or audit-management capabilities.')
  text=text.replace('Development has not started. Resolve open decisions and dependencies before affected work begins.','Development has not started. Resolve open decisions before related work begins.')
  text=text.replace('identified package, setup instructions, actual development-check results and known limitations','named package, setup instructions, actual check results and known limits')
  text=text.replace('The admin selects checkpoints and actual reviewers. Agree files, submitter, receiving team and continuation conditions for applicable MetLife processes. One person may hold several responsibilities.','The admin selects checkpoints and reviewers. For each MetLife process, agree the files, sender, receiving team and rule for continuing. One person may cover several roles.')
  text=text.replace('Validate project access, source permission, version, tool destination and execution limits. Deny unsafe actions before a model/tool call. A disabled project review never disables these controls.','Check project access, source permission, version, tool destination and limits. Stop unsafe actions before calling a model or tool. These controls always apply.')
  text=text.replace('Run schema, grounding, build, security and relevant business checks against the linked inputs and POC build. Save pass, fail or not-run results. Required failures or missing results hold dependent work.','Check the output format, source support, build, security and relevant business rules. Save pass, fail or not run. A required failure or missing result stops related work.')
  text=text.replace('If review is selected, wait for the authorised reviewer’s version-specific decision. For a MetLife process, the internal team submits the package and returns the actual result. A button click alone is insufficient.','If a review is selected, wait for the assigned reviewer to decide on the exact version. For a MetLife process, submit the package and record the returned result. An AIAE button alone is not an approval.')
  text=text.replace('Rule-based policy selects required nodes from output type, stage and findings. A model may propose a task but cannot select permissions, skip a required node or mark itself ready.','Rules select the required workflow steps from the output type, stage and findings. A model may suggest a task, but it cannot grant access, skip a required step or approve its own work.')
  text=text.replace('Start API and worker with compatible revisions. Check database and storage readiness separately from process liveness; verify the worker can claim and finish a synthetic command.','Start compatible API and worker versions. Check that the database and storage are ready, then confirm the worker can complete a synthetic command.')
  text=text.replace('Manifest group','Package section')
  text=text.replace('GET /v1/systems/{system_id}/runs/{run_id}','GET …/{run_id}')
  text=text.replace('Approved recognisers, language/identifier cases, false-positive handling and mandatory failure tests. Historical Presidio/Azure PII choices are not approved dependencies by this TDD.','Approve the detection rules, languages, identifiers, false alarms and required failure tests. Presidio and Azure PII tools still need approval.')
  text=text.replace('Class, purpose, owner, region, retention/hold rule, backup expiry, purge authority and tested deletion procedure.','Record category, purpose, owner, region, retention or hold period, backup expiry, deletion approver and tested deletion steps.')
  text=text.replace('Withdraw a source mid-run; deny derived reads; verify legal hold prevents purge; restore a backup without resurrecting deleted access.','Withdraw source permission during a run. Confirm related reads stop, holds prevent deletion and restore does not return removed access.')
  text=text.replace('Enterprise audit-record management remains with MetLife. Engineering logs and handover evidence follow its approved schedules.','MetLife manages enterprise audit records. Engineering logs and handover evidence follow the approved schedules.')
  text=text.replace('Read permitted source; write intake saved output; stop unsafe/unreadable input','Read approved sources; save the intake record; stop unsafe or unreadable input')
  text=text.replace('saved output read/write, clarification','Read/write project records, request clarification')
  text=text.replace('Read permitted metadata/test data; stop missing semantics','Read approved field details and test data; stop when a field meaning is unclear')
  text=text.replace('Release dependency-ready tasks only','Release a task only when its inputs are ready')
  text=text.replace('Repo read, saved output graph','Read repository and linked records')
  text=text.replace('Read-only repo analysis; stop incomplete context','Read repository only; stop when information is incomplete')
  text=text.replace('Exact hash only; stale/missing scan is not pass','Check the exact file or image hash; an old or missing scan does not pass')
  text=text.replace('Expected cases locked; failed/unrun mandatory blocks','Do not change expected results; a required failed or unrun check stops progress')
  text=text.replace('Approved hash/profile only; project-isolated runtime','Use only the approved hash and limits; isolate the runtime by project')
  node.replace_with(text)
 plain_pages.append((anchor,title,str(tree)))
PAGES=plain_pages

# Follow implementation dependencies; package registers are reference material.
order = ['TDD-SUMMARY','TDD-01','TDD-NEW','TDD-TRACE','TDD-AGENT-MAP','TDD-ORCHESTRATION','TDD-CONTROL-FLOW','TDD-REVIEWS','TDD-04','TDD-STAGE-CONTRACT','TDD-STAGE-RULES','TDD-DATA','TDD-SCHEMA','TDD-SCHEMA-2','TDD-SCHEMA-3','TDD-05','TDD-FILES',
 'TDD-07','TDD-API','TDD-API-SCHEMA','TDD-UI','TDD-EVENTS','TDD-ERRORS','TDD-CODE-CONTRACT','TDD-GENERATION','TDD-06',
 'TDD-MODEL','TDD-DELIVERY-ADAPTERS','TDD-TOOL-CONTRACT','TDD-SANDBOX','TDD-08','TDD-AUTHZ','TDD-THREATS',
 'TDD-EVALUATION','TDD-BUSINESS-CHECKS','TDD-INFRA','TDD-RELEASE','TDD-PROFILE','TDD-COST','TDD-COST-CONTROL','TDD-RECOVERY','TDD-RETENTION','TDD-OBS',
 'TDD-OPS','TDD-MILESTONES','TDD-MILESTONES-2','TDD-GANTT','TDD-CHECKS','TDD-CHECKS-2','TDD-CHECKS-3','TDD-09','TDD-SUPPORT','TDD-DECISIONS','TDD-DEPENDENCIES','TDD-DEPENDENCIES-DELIVERY','TDD-DEPENDENCIES-INPUTS','TDD-PENDING',
 'TDD-AGENT-MATRIX-1','TDD-AGENT-MATRIX-2','TDD-AGENT-MATRIX-3','TDD-AGENT-MATRIX-4',*[r[0] for r in AGENT_PAGES],*[r[0] for r in SCENARIO_PAGES]]
register_ids = [row[0] for row in BACKEND + FRONTEND_PAGES + CLI_PAGES]
by_id = {row[0]:row for row in PAGES}
assert len(by_id)==len(PAGES) and set(order+register_ids)==set(by_id)
PAGES = [by_id[anchor] for anchor in order+register_ids]
TOC = [
 ('TDD-SUMMARY','Executive summary, purpose and scope','Delivery boundary, components and requirement-to-evidence traceability.','TDD-TRACE'),
 ('TDD-AGENT-MAP','Orchestration and controls','Stage routing, workflow states, guardrails and configurable reviews.','TDD-REVIEWS'),
 ('TDD-04','Inputs, data and persistence','Stage contracts, physical schema, POC mapping, PostgreSQL and Blob protocols.','TDD-FILES'),
 ('TDD-07','Commands and generation','Queue, API, workspace, candidate generation and human edits.','TDD-06'),
 ('TDD-MODEL','Adapters, security and evaluation','MetIQ, delivery tools, isolated execution and qualification.','TDD-BUSINESS-CHECKS'),
 ('TDD-INFRA','Deployment and operations','CI/CD, limits, cost controls, recovery, data lifecycle, observability and incident response.','TDD-OPS'),
 ('TDD-MILESTONES','Milestones and delivery schedule','Milestone exits and the Gantt chart ending 31 December 2026.','TDD-GANTT'),
 ('TDD-CHECKS','Verification and handover','Detailed test criteria, delivery package and correction boundary.','TDD-SUPPORT'),
 ('TDD-DECISIONS','Decisions and prerequisites','Design choices, required inputs, assumptions and delivery readiness.','TDD-PENDING'),
 ('TDD-AGENT-MATRIX-1','Appendices · agents, scenarios and tools','Per-agent contracts, detailed flows, worked scenarios and proposed tool catalogues.','TDD-CLI2'),
]

# Current POC delivery boundary and implementation detail.
from delivery_alignment import VERSION, align_pages, align_toc
PAGES = align_pages(PAGES, 'TDD')
TOC = align_toc(TOC, 'TDD')

# Restored verification/register detail and expanded platform traceability.
from blueprint_completion import VERSIONS, complete_pages, complete_toc, trace_pages
from product import GROUPS as CURRENT_PRODUCT_GROUPS
VERSION = VERSIONS['TDD']
PAGES = complete_pages(PAGES, 'TDD')
trace_index = next(i for i, row in enumerate(PAGES) if row[0] == 'TDD-TRACE') + 1
PAGES[trace_index:trace_index] = trace_pages(CURRENT_PRODUCT_GROUPS)
TOC = complete_toc(TOC, 'TDD')

# Consolidated scope and ownership wording.
from document_consistency import VERSIONS as CURRENT_VERSIONS, apply_pages
VERSION = CURRENT_VERSIONS['TDD']
PAGES = apply_pages(PAGES)
