"""V0.1 detail restored within the current, development-only POC scope."""
from html import escape

VERSIONS = {'BRD': '0.3', 'PRD': '0.6', 'SAD': '0.3', 'TDD': '0.3'}

def p(text):
 return '<p>'+escape(text)+'</p>'

def table(headers, rows):
 return '<table class="completion-table cols-'+str(len(headers))+'"><thead><tr>'+''.join('<th scope="col">'+escape(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escape(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'

def note(title, text):
 return '<aside class="completion-note"><h2>'+escape(title)+'</h2>'+p(text)+'</aside>'

def body(text):
 return '<div class="blueprint-detail">'+text+'</div>'

MEASURES = [
 ('Functional quality','Passed mandatory cases / applicable mandatory cases; report critical failures, accepted differences and all 58 Japan UAT outcomes.','Business + QA agree cases and pass criteria before execution.'),
 ('Human effort','Active hours by role for discovery, design, coding, reviews, tests, corrections and handover. Separate onboarding and governance effort.','Engineering agrees comparable scope and collection method.'),
 ('Elapsed time','Accepted requirements to sandbox-ready candidate; separate active work, queue, review and service waits.','Delivery owner records whether Japan time-to-build comparison is used, with start/end events and exclusions.'),
 ('First-pass quality and rework','Accepted without repair / evaluated tasks; count correction cycles and findings by severity.','QA locks tasks and expected results before execution.'),
 ('Total delivery cost','People hours × approved rates, plus model, tool, compute, storage and allocated services; retain currency, source and date.','Budget Owner agrees rates, allocation and contingency outside AIAE budget-management UI.'),
 ('Operability and resilience','Independent setup, replay, restart, restore and duplicate-prevention results against the approved development profile.','Platform + QA agree targets and record evidence for the exact version.'),
]
BRD_ADDITIONS = [('BRD-MEASUREMENT','Engineering value and measurement',body(
 p('The business needs repeatable quality and a measurable comparison with conventional delivery. Agree the scope, baseline, collection method and useful improvement target before observing results; no efficiency or financial benefit is assumed.')
 +table(['Measure','Business evidence needed','Accountable decision'],MEASURES)
 +note('Comparable evidence','Report absolute values and differences for the same scope. Explain missing data, sample size and repeatability. Baselines and benefit targets are not yet recorded. The Japan timing comparison remains an explicit Yes/No decision before UAT; an unmeasured benefit is not a demonstrated saving.')
 +note('Decision after the POC','Business and Engineering decide whether to continue, narrow, revise or stop based on quality, independent operation and measured engineering value. Japan-data simulation does not establish live conversion or cross-sell uplift.')))]

PRD_ADDITIONS = [
 ('PRD-BASELINE-DECISIONS','Japan baseline and qualification decisions',body(
 p('These acceptance controls expand POC success criteria. They do not claim that a reference, candidate or benchmark has been approved.')
 +table(['Decision','Required record and release condition'],[
 ('J0 · Input baseline, before generation','Japan Business + QA approve the reference owner, release/commit, configuration, included journeys, rule versions, permitted differences, supplied-score contract, fixture/data dictionary, mock contracts and protected expected cases. Record Japanese reviewer/deputy and language criteria. Missing critical inputs hold dependent generation.'),
 ('J1 · Generated result','Compare the exact candidate with J0: deterministic behaviour, rules/explanations, Japanese output, safe failure/recovery and requirement-to-test traceability. Retain expected/actual results, model/prompt/tool versions, evidence and defects. All mandatory cases must pass; safety or critical failures block handover. Non-critical differences need Business + QA agreement and retests.'),
 ('A · Platform readiness','Platform + Technical + Security/Operations owners record control tests, configured reviews, isolation, install/recovery evidence, runbooks and trained receiving owners for the platform release.'),
 ('B · Generated POC readiness','Business + QA + Technical owners record J1, candidate build/scan/test results, limitations and a reproducible handover package. Readiness and receipt are separate from formal MetLife UAT acceptance.')])
 +note('Coding qualification is separate','Engineering + QA agree and run ten reproducible repository tasks before claiming coding qualification. Proposed first-pass target: at least 8/10 tasks, every critical case passed and no unresolved critical/high security finding. Record approval of the target before running the benchmark; it does not replace the 58-case Japan UAT pack. See Technical Design: Coding qualification benchmark.')
 +note('Reference limits','If the original model route is unavailable, approve a behaviour-based comparison and disclose the changed route; do not claim same-model parity. A change to expected results creates a new baseline and affected retests. All 58 UAT cases remain passed, failed or untested; blocked/unrun cases are untested with a reason.'))),
 ('PRD-LANGUAGE-ACCESS','Market languages and workspace permissions',body(
 p('Detailed acceptance requirements for Market Localisation & Reconfiguration, Configurable Human Gates and the project workspace. Existing feature delivery statuses continue to apply.')
 +table(['Surface','Required behaviour'],[
 ('Workspace','English browser workspace is the POC baseline. Another UI language requires approved navigation, errors, accessibility, date/number formatting and role terminology before activation.'),
 ('Source documents','Preserve original Japanese source text and record translation uncertainty. Detect language/script; hold unsupported sources or unclear rule translations for the named qualified reviewer.'),
 ('Generated content','Use approved Japanese baseline wording, templates and disclosures for Japan validation. Other languages need their own market-approved pack; India stress testing does not silently authorise a new language.'),
 ('Language activation record','Market, locale/script, surface, reviewer/deputy, glossary/templates, golden and mixed-script cases, rendering/accessibility, thresholds, fallback and effective version. Missing or failed required criteria keep the language disabled.'),
 ('Workspace actions','Control view, upload, edit, approve, test, export, delete and administer by project and assigned role. Test permitted and denied actions through UI, API, background jobs and downloads. Technical Design contains the role/action matrix.'),
 ('Independent decisions','An administrator is not automatically an approver. Separate code author from required independent review and builder from final UAT authority. Optional review settings cannot waive mandatory MetLife controls.')])
 +note('Evidence for acceptance','Demonstrate supported and unsupported language inputs, translation ambiguity, mixed-script rendering and denied role actions with approved fixtures. No default export, deletion or administrative access is granted to requesters or agents.'))),
 ('PRD-CHANGE-COVERAGE','Change and simulation acceptance coverage',body(
 p('These cases qualify Updates to generated code and Continuous Learning. Select applicable cases and agree expected results before execution; they do not expand excluded delivery scope.')
 +table(['Case family','Required product coverage'],[
 ('Human-requested changes · H-01–H-08','Approved content; nurture branch; incomplete-record validation; approved-language message; local consent/contact rule; new KPI; changed business objective; and a plan revised after review.'),
 ('Japan simulation · O-01–O-08','Delayed handoff; falling replies and rising unsubscribes; low reply rate despite reads; repeated classification corrections; weak revival results; incomplete handoffs; changed approved customer priorities; and generated-solution errors or slowness.'),
 ('Acceptance for a change','Trace the request/context version to affected solution agents, workflows and files. Preserve human-owned components, show the diff, run targeted and regression checks and record the new candidate and handover decision.'),
 ('Acceptance for simulation','After review and handover, upload versioned Japan business and technical results for the candidate. Validate their provenance and completeness, then show evidence-linked recommendations ranked by impact, effort and cost. A human decides; only an approved generated-solution change is replayed on the same fixtures to compare results and regressions.'),
 ('Inconclusive or harmful result','Insufficient or conflicting evidence is inconclusive. Reject or revise an unsupported proposal. If the candidate regresses, retain the baseline and record the reason; no automatic promotion from sample data.')])
 +note('Detailed cases and controls','Technical Design includes all sixteen case IDs, expected behaviour and evidence requirements. Use mocks, supplied scores and development-sandbox CI/CD only. No live contact, new model training, platform self-improvement or production monitoring is implied.')
 +note('Measure the demonstration','Record task success, human corrections, first-pass quality, elapsed work/wait time and approved cost measures using the BRD measurement plan. Agree whether the Japan time-to-build comparison is performed before UAT.'))),
]

PROFILE = [
 ('Concurrency','2 active build jobs/project; 4/region; 100 queued runs/region; 2 active model calls/worker. Reject a full queue with 429 and Retry-After.'),
 ('Inputs','25 files/request; 25 MiB/file; 100 MiB total compressed; 200 MiB extracted; 60 s parsing deadline. Reject unsafe expansion and path traversal.'),
 ('Model context','100,000 input and 16,000 output tokens/call, or the lower qualified MetIQ limit. Reject or explicitly replan excess input; never silently truncate rules.'),
 ('Time and retry','120 s/model call; 600 s/tool command; 30 min active run; 15 s cancellation grace. At most 2 transient retries; no denial/conflict retry. One format repair stays within the same allowance.'),
 ('Job resources','Request 1 CPU/2 GiB; limit 2 CPU/4 GiB; 4 GiB writable disk; 128 processes; 10 MiB retained output. Count descendants and redact output.'),
 ('Database and storage','API pool 10 + 5 overflow; worker 5 + 2; one migration connection; regional total ≤50. Blob quota 10 GiB/project; 2 concurrent uploads; warn at 80%, reject new writes at 100%.'),
 ('Recovery targets','Proposed RPO 24 h and RTO 4 h; prove matching PostgreSQL/Blob restore. These are development qualification targets, not an approved SLA.'),
 ('Technical retention','Proposed diagnostics 30 days, development check evidence 90 days, backups 7 days. Records owners approve each class before activation; holds override purge. No blanket audit/UAT retention is inferred.'),
]
PROFILE_BODY = body(p('Shared proposed profile: poc-default-v1. Architecture and Technical Design use the same source values. MetLife Platform, MetIQ, Data/Records and QA must approve applicability and prove enforcement before activation; these are not measured or approved commitments.')
 +table(['Control','One proposed baseline'],PROFILE)
 +note('Activation and change','Record environment, profile hash/version, named owners, decisions/dates and boundary/load/restore results. Use lower provider limits where applicable; approve a revised profile before any increase. Unknown mandatory service quotas hold the affected adapter. Retry, active-time and usage counters survive restarts; human waiting time is separate.'))

BENCHMARK = [
 ('B-01 · Content','Use approved facts and values; no invented product claims.'),
 ('B-02 · Business rule','Implement a deterministic rule without calculating or updating supplied scores.'),
 ('B-03 · Screen','Implement the agreed interaction and valid/invalid/error states.'),
 ('B-04 · Consent','Enforce permission on both frontend and server; withdrawn consent blocks pending and immediate simulated contact.'),
 ('B-05 · Mapping','Reject or hold missing/invalid fields without silently changing meaning.'),
 ('B-06 · Timing','Prove before/at/after boundary cases for the approved contact or handoff window.'),
 ('B-07 · Recovery','Interrupt, retry and restart without duplicate sends, writes or business effects.'),
 ('B-08 · Handoff','Preserve one accountable agent and a traceable handoff under duplicate/reordered events.'),
 ('B-09 · Human edit','Detect changed files; rebaseline with the owner; adapt only permitted managed code.'),
 ('B-10 · Dependency','Use approved pinned packages; blocked/unavailable dependencies hold affected work without an unapproved fallback.'),
]
H_CASES = [
 ('H-01','Add approved product content','Use supplied facts only; no pricing, underwriting or new recommendation logic.'),
 ('H-02','Add an approved nurture branch','Preserve source, journey and rule contracts; no invented cohorts or personas.'),
 ('H-03','Validate incomplete records','Missing consent or handoff fields block the step; unchanged paths still pass.'),
 ('H-04','Add approved-language content','Approved language, disclosure and consent tests pass with mock messaging; no live channel activation.'),
 ('H-05','Change a local business rule','Test missing/withdrawn consent and before/at/after contact windows; preserve other markets and rules.'),
 ('H-06','Add a KPI','Correctly compute simulated request-to-handoff timing despite duplicate events, missing timestamps and incomplete handoffs.'),
 ('H-07','Change a business objective','Propose options for more completed consultations within agreed constraints; do not alter product rules or contact limits without approval.'),
 ('H-08','Revise a reviewed plan','Pause dependent work, version the changed plan and invalidate stale checks; unchanged independent work may continue.'),
]
O_CASES = [
 ('O-01','Delayed handoffs','Propose a bounded queue/routing change after checking consent and qualifying intent; preserve propensity bands.'),
 ('O-02','Replies fall; unsubscribes rise','Propose a longer interval between approved messages; keep consent and contact limits.'),
 ('O-03','Messages read but not answered','Compare two approved messages using simulated responses; do not invent live uplift.'),
 ('O-04','Repeated classification corrections','Identify the supported cause and propose an approved rule correction; no model retraining or score changes.'),
 ('O-05','Weak dormant-lead revival','Propose a longer wait or another approved message; retain eligibility and consent controls.'),
 ('O-06','Incomplete sales handoffs','Propose missing-field validation and human review; rerun duplicate and ownership checks.'),
 ('O-07','Changed customer priorities','Use an approved business report as evidence for a content proposal; require human review.'),
 ('O-08','Errors, slowness or resource anomalies','Use simulated generated-application diagnostics to propose a bounded repair. Human-authorised solution changes only; no autonomous AIAE platform modification.'),
]
ROLE_ROWS = [
 ('Business owner / requester','Assigned project; approved sources; own requests/rules. Viewer is read-only.','Assigned review/UAT authority only; never inferred from upload rights.','Export only if granted; request deletion; no admin by default.'),
 ('Architect / design specialist','Assigned designs, sources and mappings.','Assigned design reviews; applicable controls stay external.','Approved design export only; no delete/admin by default.'),
 ('Engineering lead / engineer','Permitted code, context and project records.','Authorised development checks; independent PR reviewer where required.','Approved code/evidence export; no protected merge or admin by default.'),
 ('QA lead / tester','Cases, results and defects within assigned scope.','Tester records results; lead decides only assigned gates.','Approved result export; no delete/admin by default.'),
 ('Data / Security / Records owners','Domain evidence and policy findings.','Required domain decisions and assurance tests.','Authorise scoped exports, holds or deletion within their authority; no general admin.'),
 ('AIAE administrator','Membership, checkpoints and reviewer assignment.','No approval authority from admin access; no self-acceptance.','Execute authorised export/purge; administer platform; cannot alter audit history.'),
 ('Receiving viewer','Read assigned handover package.','Verify receipt; formal acceptance remains in MetLife processes.','Only granted package download; no edit/delete/admin.'),
 ('Agents / service identities','Task-scoped artifacts via approved tools.','Run checks and record results; never self-approve.','No independent export, purge, grants or protected merge; human authorises deletion.'),
]
RETENTION_ROWS = [
 ('Sources and approved context','Regional source/project store','Approved project schedule; source permission may expire earlier.','Business + Data + Records'),
 ('Requirements, designs, plans and memory','Project store and linked Git/work-item versions','Active and approved post-project period; revoke derived access with source.','Project + Records'),
 ('Audit and approval records','Approved regional append-only / MetLife record store','Separate audit/legal schedule; no assumed 30-day limit.','Records + Privacy + Security'),
 ('Build, scan, test and UAT evidence','Version-bound evidence store','Assurance/acceptance period; 90-day development proposal does not define UAT retention.','QA + Security + Records'),
 ('Prompts, evaluations and allowed traces','Approved regional evaluation service','Only approved fields and duration for the route.','Agent Governance + Privacy + Security'),
 ('Synthetic data and development volumes','Isolated temporary runtime/storage','Retain for approved fixes/tests; human authorises deletion.','Engineering + Data/Records'),
 ('Exports and backups','Approved destination and backup store','Same or stricter class policy; align expiry and reapply deletion after restore.','Records + service owner'),
]
RISKS = [
 ('R1 · Model quota','Platform / MetIQ owner','Quota, timeout or cost allowance fails.','Reserve qualified capacity; approved route or checkpoint/pause.'),
 ('R2 · Language quality','Market Business + Compliance','Language or disclosure check fails.','Hold that language, revise content and rerun qualified review.'),
 ('R3 · Consent inputs','Market Data owner','Permission proof is missing or inconsistent.','Block simulated contact; resolve fixtures/rule and replay.'),
 ('R4 · Restricted data','Security + Privacy','Personal data or secret reaches a model/log.','Contain affected path, investigate exposure and retest controls.'),
 ('R5 · Japan reference','Japan Business + QA','Reference, fixtures or original model route unavailable.','Hold affected comparison; agree behaviour-based protocol when suitable; no same-model parity claim.'),
 ('R6 · Market hosting','Platform owner','Region, host or registry not approved.','Resolve approved dev environment and repeat isolation/setup tests.'),
 ('R7 · API contract','MetLife IT / system owner','CRM, scoring or service contract is late.','Track dependency and use approved mocks; live SIT remains separate scope.'),
 ('R8 · Reviewer capacity','Project lead','Assigned reviewer/deputy unavailable or overdue.','Assign an authorised deputy or replan the gate; silence is not approval.'),
 ('R9 · Outcome evidence','Market Data + Business','Japan simulation results incomplete or unreconciled.','Reconcile fixtures/results or mark inconclusive; no uplift claim. Live feeds are outside this POC.'),
 ('R10 · Repository route','MetLife Engineering','Git/pipeline transfer route unapproved or inaccessible.','Keep PR review separate; agree an authorised, traceable transfer route.'),
]

TDD_ADDITIONS = [
 ('TDD-BENCHMARK','Coding qualification benchmark',body(
 p('Ten reproducible repository tasks qualify engineering capability separately from J0/J1 and the 58-case Japan UAT review. QA approves protected expected results before generation.')
 +table(['Task','Required proof'],BENCHMARK)
 +note('Lock the run','Record repository commit, request, fixture/case hashes, tool/model/prompt versions, permitted paths, access and execution profile. Trace each rule across UI, API, stored state and tests. Generated code cannot delete, skip or weaken protected expectations to obtain a pass.')
 +note('Record and decide','Capture first-pass outcome, final outcome, repairs, changed files, independent findings, active hours, waits, retries, usage and approved costs. Proposed target: ≥8/10 first-pass tasks, all critical cases passed and no unresolved critical/high finding. Engineering + QA agree targets before execution and record qualification separately; no results are asserted.'))),
 ('TDD-CHANGE-CASES','Human-requested change cases',body(
 p('V0.1 H-01–H-08 retained within the current lead-management scope. Agree applicable cases, rules and expected outcomes; omitted cases need a reason.')
 +table(['ID','Change request','Expected behaviour'],H_CASES)
 +note('Evidence for every case','Case/requirement ID, context and baseline hashes, fixture version, candidate commit/image, expected/actual results, targeted and regression checks, code diff, configured review result, defect/retest and readiness decision. Preserve human edits and unchanged market configurations. Formal MetLife acceptance remains separate.'))),
 ('TDD-SIMULATION-CASES','Japan-data simulation cases',body(
 p('V0.1 O-01–O-08 use approved Japan fixtures and simulated outcomes, not live market results. AIAE identifies a pattern, supporting evidence and likely cause; weak evidence is inconclusive.')
 +table(['ID','Observed sample pattern','Expected proposal'],O_CASES)
 +note('Approve, replay and compare','Rank proposed changes by impact, effort and cost with assumptions. After human approval, produce a versioned candidate and replay the same scenarios. Record before/after measures, regressions and accept/reject decision. Keep or restore the baseline when the candidate fails. Deployment is only through controlled development-sandbox CI/CD.'))),
 ('TDD-PERMISSIONS','Workspace role and action matrix',body(
 p('Map responsibilities to named people and project-scoped permissions. Compatible roles may be combined only where required independent review remains intact. Deny actions not explicitly granted.')
 +table(['Role','View / upload / edit','Approve / test','Export / delete / administer'],ROLE_ROWS)
 +note('Enforce and verify','Data owners authorise export purpose/recipient; full audit export also requires Security/Compliance authority. Records/Data authorise holds and deletion; an administrator executes them. Audit all eight action classes. Test each allowed/denied role-action pair in UI, API, downloads, queued jobs and tool calls; revoked grants must stop subsequent actions.'))),
 ('TDD-PRIVACY-PACKS','Market-sensitive data test packs',body(
 p('Only synthetic or approved non-production samples are permitted. Never create synthetic records by copying production customers. Detection is a defence against accidental disclosure, not permission to ingest restricted records.')
 +table(['Pack element','Required specification and checks'],[
 ('Japan identifiers','My Number, passport/residence/driving identifiers, phone, email, address/postcode, birth date, bank details and Kanji/Kana names. Use permitted synthetic patterns and expected detector outcomes.'),
 ('MetLife identifier patterns','For lead, customer, system, policy, advisor, employee, branch and partner IDs: synthetic format, recogniser/checksum, valid/invalid examples and display/log masking.'),
 ('Difficult inputs','Exact, spaced, OCR-derived, mixed-script, masked and near-miss examples. Record false positives and false negatives by case; unresolved false negatives in mandatory cases block source use.'),
 ('Field treatment','Tokenise sensitive identifiers, pseudonymise names/contact/address fields and mask or hash log references as approved. Block secrets before prompts; minimise every downstream copy.'),
 ('Tool approval','Presidio with approved recognisers or an approved regional Azure PII service are options, not assumed approvals. Record selected tool/version, route, region and permitted data; no unapproved fallback.'),
 ('Activation record','Market Data + Privacy approve fields, detector pack/version, test results, owner, expiry and failure route before source use. Missing approval means quarantine or deny. India needs its own locally approved pack.')])
 +note('Retest and revoke','Changes to input language, schema, recognisers or model route require affected retests. Withdrawn source permission invalidates derived context/index access. Record expected/actual outcomes without exposing the sensitive values themselves.'))),
 ('TDD-RETENTION-CLASSES','Artifact retention and deletion authority',body(
 p('Approve a schedule by record class before activation. A development diagnostic setting or project recovery window does not define audit, UAT or legal retention.')
 +table(['Record class','System of record','Schedule rule','Authority'],RETENTION_ROWS)
 +note('Required schedule record','Class, purpose, region, system, duration/event trigger, recovery period, legal hold, backup/export expiry, approving owner/date and purge proof. Durations remain pending until owners approve them. The shared profile’s 30/90/7-day proposals are technical starting points only.')
 +note('Deletion proof','Disable access first; stop dependent reads/runs, respect holds, delete permitted copies and derived indexes, track backup expiry and verify the outcome. A restore must reapply deletion/hold records before access resumes. Never infer a general 30-day project-recovery or audit policy.'))),
]
# Keep the action matrix readable over two pages.
permission_index = next(i for i, row in enumerate(TDD_ADDITIONS) if row[0] == 'TDD-PERMISSIONS')
TDD_ADDITIONS[permission_index:permission_index+1] = [
 (('TDD-PERMISSIONS' if i == 0 else 'TDD-PERMISSIONS-2'), f'Workspace permissions · {i+1} of 2', body(
 p('Map responsibilities to named people and project-scoped permissions. Deny actions not explicitly granted. Compatible roles may be combined only where required independent review remains intact.')
 +table(['Role','View / upload / edit','Approve / test','Export / delete / administer'],ROLE_ROWS[i*4:(i+1)*4])
 +note('Independent authority','An administrator is not automatically a reviewer. Separate code authors from required independent PR approval, and builders from final UAT authority. Assigned deputies need explicit authority; silence or an expired grant cannot approve work.')
 +note('Enforce and verify','Data owners authorise export purpose and recipient; full audit export also requires Security/Compliance authority. Records/Data authorise holds and deletion; administrators execute them. Audit all eight action classes. Test allowed and denied actions through UI, API, downloads, queued jobs and tools; revocation must stop subsequent actions.')))
 for i in range(2)]

for idx,rows in enumerate([RISKS[:5],RISKS[5:]],1):
 TDD_ADDITIONS.append((f'TDD-RISKS-{idx}',f'Delivery risks and responses · {idx} of 2',body(
  p('Opening delivery-risk register, adapted from V0.1 E.14. Accountable roles are proposed; named owners, deputies, dates and current status must be recorded in MetLife’s RAID process. This is not a new AIAE risk-management module.')
  +table(['Risk / owner','Trigger','Response'],[(r+' · '+o,t,a) for r,o,t,a in rows])
  +note('Maintain the record','For every risk, record status, likelihood/impact, named owner and deputy, mitigation, due date, escalation recipient, affected requirement/version and closure evidence. Review at platform validation, candidate handover and UAT acceptance; do not mark a risk closed from a plan alone.')
  +note('Only dependent work waits','AIAE can continue independently authorised work. Missing required inputs, control results or access block only the affected path. Live feeds and production activation require separate scope; approved mocks support the current POC.'))))

GLOSSARY_ROWS = [
 ('AIAE / AI','AI-First Adaptive Engineering / Artificial Intelligence. AIAE turns agreed requirements into reviewed and tested POC solutions.'),
 ('BRD / PRD / POC','Business Requirements Document / Product Requirements Document / Proof of Concept.'),
 ('SAD / TDD','Solution Architecture Document / Technical Design Document in this suite. Some MetLife source checklists use SAD for Solution Architecture Diagram; confirm the intended artifact.'),
 ('QA / SIT / UAT','Quality Assurance / System Integration Testing / User Acceptance Testing. Development checks do not by themselves constitute formal MetLife acceptance.'),
 ('ARB / RUAI / PRA','Architecture Review Board / Responsible Use of AI / Privacy and Risk Assessment. MetLife owns applicable processes.'),
 ('J0 / J1','Japan input-baseline approval before dependent generation / generated-candidate comparison against that approved baseline.'),
 ('Agent / orchestrator','A logical engineering role, not necessarily a service / the workflow controller that routes tasks and preserves state.'),
 ('Context package / golden set','Versioned source-linked requirements, rules, plans and decisions / locked cases and expected results used for comparison.'),
 ('HITL / KT','Human in the loop: a person reviews or decides / Knowledge Transfer to receiving MetLife operators and engineers.'),
 ('CRM / KPI / NFR','Customer Relationship Management / Key Performance Indicator / Non-Functional Requirement expressed as a measurable quality constraint.'),
 ('Persona / propensity','A descriptive audience group / a supplied model score. POC adapters use mock outputs; AIAE does not calculate or update scores.'),
 ('EAI / DPC / PEGA AI Lifecycle','MetLife registration codes whose official expansions need owner confirmation / MetLife AI-use-case lifecycle process/platform referenced by the supplied checklist.'),
 ('API / contract','Application Programming Interface / versioned endpoint, method, authentication, request, response and error agreement.'),
 ('PR / Git / CODEOWNERS','Pull request / source version control / repository rules assigning code reviewers. MetLife controls protected-branch merges.'),
 ('CI/CD / IaC','Continuous Integration and approved Delivery/Deployment pipeline / Infrastructure as Code such as Terraform or pipeline configuration.'),
 ('Sandbox / image digest','The controlled development environment in this POC / immutable identity of a packaged runtime image.'),
 ('MetIQ / LLM / model route','MetLife gateway to approved AI models / Large Language Model / qualified regional deployment and configuration.'),
 ('SBOM / PII','Software Bill of Materials / Personally Identifiable Information; approved handling controls apply to all copies.'),
 ('Idempotency / checkpoint','Preventing repeated requests from duplicating effects / saved execution state reconciled with actual external actions before resuming.'),
 ('RPO / RTO','Recovery Point Objective: acceptable data loss interval / Recovery Time Objective: target restore duration. Proposed POC targets are not approved SLAs.'),
 ('RBAC / SSO / OIDC / PKCE','Role-Based Access Control / Single Sign-On / OpenID Connect / Proof Key for Code Exchange. Enterprise SSO remains outside the current POC build.'),
 ('Region / workspace / project','Approved hosting boundary / user work area / scoped requirements, versions, files and runs. Regional runtime data is not shared.'),
 ('Evidence pack / release record','Version-bound checks, results and defects / linkage between released code, configuration, tests and required decisions.'),
 ('RAID / improvement backlog','Risks, Assumptions, Issues and Dependencies / proposals awaiting business decisions. Simulation evidence does not establish live uplift.'),
 ('E2E / ML / JV / OPA','End to End / Machine Learning / Joint Venture / Open Policy Agent. Mentioning a technology or domain does not include its implementation in this POC.'),
 ('DB / ER / UI / FE / BE','Database / Entity Relationship / User Interface / Front End / Back End.'),
 ('FQDN / DNS / IP / CNAME','Fully Qualified Domain Name / Domain Name System / Internet Protocol / Canonical Name DNS record.'),
 ('CSR / certificate','Certificate Signing Request / identity material used for an approved secure connection; credentials are never embedded in generated code.'),
 ('AKS / ACA / ACR / VM','Azure Kubernetes Service / Azure Container Apps / Azure Container Registry / Virtual Machine; use only the approved deployment choices.'),
 ('SAST / DAST / CSA','Static Application Security Testing / Dynamic Application Security Testing / Container Security Assessment.'),
 ('Azure AD / Entra ID','Azure Active Directory is the name in the source checklist; Microsoft Entra ID is the enterprise identity service label.'),
 ('CAF','MetLife cloud-onboarding process in the supplied checklist. The Cloud team confirms its official expansion and applicability.'),
 ('Attribution / cadence / scenario','A method for relating outcomes to a journey, not proof of causation / approved timing and limits for contact / a testable customer or failure situation.'),
 ('Development environment / smoke test','Isolated preview, build or test runtime / a short check that the deployed candidate starts and responds.'),
 ('Tool Broker / isolated evaluation','The policy-controlled service that runs permitted agent actions / bounded qualification with approved data, platform access and security controls.'),
 ('Feature branch / handoff PR','A separate branch for proposed code changes / the candidate pull request for MetLife review. Approved development automation does not grant protected-main merge authority.'),
]
GLOSSARY_PAGES=[(f'GLOSSARY-{i+1}',f'Shared glossary · {i+1} of 3',body(p('Terms used across all four document parts. Internal MetLife names retain their supplied meaning; their owners confirm official expansions.')+table(['Term','Meaning in this suite'],GLOSSARY_ROWS[i*12:(i+1)*12]))) for i in range(3)]

INSERT_AFTER = {
 'BRD': {'BRD-05':['BRD-MEASUREMENT']},
 'PRD': {'PRD-SUCCESS':['PRD-BASELINE-DECISIONS'], 'PRD-GENERATED-CODE':['PRD-LANGUAGE-ACCESS','PRD-CHANGE-COVERAGE']},
 'SAD': {},
 'TDD': {'TDD-AUTHZ':['TDD-PERMISSIONS','TDD-PERMISSIONS-2'], 'TDD-RETENTION':['TDD-PRIVACY-PACKS','TDD-RETENTION-CLASSES'], 'TDD-CHECKS-3':['TDD-BENCHMARK'], 'TDD-PENDING':['TDD-RISKS-1','TDD-RISKS-2'], 'TDD-SCENARIOS-3':['TDD-CHANGE-CASES','TDD-SIMULATION-CASES']},
}
REPLACEMENTS = {'SAD-LIMITS':('Shared development operating profile',PROFILE_BODY), 'TDD-PROFILE':('Shared development operating profile',PROFILE_BODY)}

def additions(kind):
 return {'BRD':BRD_ADDITIONS,'PRD':PRD_ADDITIONS,'SAD':[],'TDD':TDD_ADDITIONS}[kind]

def complete_pages(pages, kind):
 extra={id:(id,title,text) for id,title,text in additions(kind)}
 result=[]
 for id,title,text in pages:
  if id in extra: continue
  if id in REPLACEMENTS:title,text=REPLACEMENTS[id]
  result.append((id,title,text))
  result.extend(extra[key] for key in INSERT_AFTER[kind].get(id,[]))
 return result

def complete_toc(toc, kind):
 ends={'BRD-05':'BRD-MEASUREMENT','TDD-PENDING':'TDD-RISKS-2','TDD-TRACE':'TDD-TRACE-PLATFORM-5'}
 return [(start,title,desc,ends.get(end,end)) for start,title,desc,end in toc]

TRACE_TARGETS = {
 'PRD-DISCOVERY':('TDD-04 / TDD-STAGE-CONTRACT','Questionnaire/interview → reviewed requirements and initial gaps; test unanswered/conflicting input and requirement links.'),
 'PRD-WORKSPACE':('TDD-UI / TDD-CHANGE-REVIEW / TDD-REGIONAL-HANDOVER','Switch projects/workflows/versions, compare files and deny cross-project/region access; Japan and India fixtures remain separate.'),
 'PRD-HANDOVER':('TDD-09 / TDD-REGIONAL-HANDOVER','Receiving MetLife team builds, operates, changes and restores independently; record package/version and results.'),
 'PRD-IMPROVEMENT':('TDD-CHANGE-REVIEW / TDD-SIMULATION-CASES','Replay Japan fixtures before/after human-approved business changes; rank impact/effort/cost; retain failed and inconclusive results.'),
 'PRD-INTEGRATION':('TDD-EXTERNAL-CONTRACT / TDD-MOCK-APIS','Generate adapters from approved endpoint contracts; mock success/errors for CRM/scoring/propensity; prove no live connection.'),
 'PRD-REGIONAL-PLATFORM':('TDD-BUSINESS-CHECKS / TDD-REGIONAL-HANDOVER','Trace Japan foundation to protected cases; stress-test Japan/India workflow, data, technology and compliance differences with isolated packages.'),
 'PRD-CONTEXT-PACKAGE':('TDD-STAGE-CONTRACT / TDD-STAGE-RULES / TDD-06','Export/edit/re-upload context; validate schema, baseline and permissions; reject stale/invalid packages and trace generated revisions.'),
 'PRD-PLATFORM-JOURNEYS':('TDD-REVIEWS / TDD-BUSINESS-CHECKS / TDD-PERMISSIONS','Exercise configurable gates, early signals, dynamic routing and revival; preserve consent and required controls under changed journeys.'),
 'PRD-PLATFORM-CHANGE':('TDD-CHANGE-REVIEW / TDD-RELEASE / TDD-OBS','Review diff; simulate improvements; trace actor/version, checks and gate result to sandbox CI/CD. No live monitoring or platform self-change.'),
 'PRD-PLATFORM-OPERATIONS':('TDD-INFRA / TDD-09 / TDD-REGIONAL-HANDOVER','MetLife-managed dev hosting, including India where agreed; clean install, run, modify, recover and knowledge-transfer receipt.'),
 'PRD-GENERATED-CODE':('TDD-06 / TDD-CODE-CONTRACT / TDD-CHANGE-CASES','Change one rule in existing generated code, preserve human edits and other markets, show targeted diff and regression results.'),
}

def trace_pages(groups):
 rows=[]
 for page,_,features in groups:
  if page not in TRACE_TARGETS:continue
  target,proof=TRACE_TARGETS[page]
  for name,_,_,_ in features:rows.append((name+' · '+page,target,proof))
 assert len(rows)==25, 'Update pagination when the platform catalogue changes'
 return [(f'TDD-TRACE-PLATFORM-{i+1}',f'Platform requirement traceability · {i+1} of 5',body(
  p('Extends the seven core features in TDD-TRACE. Each row inherits its PRD delivery status; a defined check is not evidence of completed delivery. Bind actual results to the exact requirement, context, candidate and fixture versions.')
  +table(['Platform requirement','Technical sections','Verification and handover evidence'],rows[a:b]))) for i,(a,b) in enumerate([(0,5),(5,10),(10,15),(15,20),(20,25)])]

METADATA = {'source':'V0.1 blueprint comparison; user authorised all additions on 12 November 2026','versions':VERSIONS,'items':['Coding benchmark','Japan J0/J1 decisions','Engineering measurement plan','Human change and Japan simulation cases','Language activation rules','Role/action matrix','Market privacy test packs','Artifact retention classes','Delivery risk register','Shared glossary'],'operating_profile':'poc-default-v1; one shared proposed source; owner approval and qualification required','traceability':'Seven core platform features plus 25 additional/baseline platform requirements; PRD delivery status retained','approval_status':'Requirements and proposed criteria only; no completed results or sign-off asserted'}
