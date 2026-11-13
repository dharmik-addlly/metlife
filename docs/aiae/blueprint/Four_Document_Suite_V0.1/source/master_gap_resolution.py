"""Master-only resolution of the 70-item tracker, without asserting delivery evidence."""
from html import escape
from blueprint_completion import body, p, table, note

PAGES = []

def add(key, title, intro, rows, closing=''):
    content = p(intro) + table(['Item', 'Required specification / closure'], rows)
    if closing:
        content += note('Decision and evidence', closing)
    PAGES.append(('RES-' + key, title, body(content)))

add('START', 'Gap resolution and evidence',
    'Appendix D · V0.2 · 12 November 2026. This master-only supplement addresses the tracker’s 70 items. It adds specifications and scope dispositions; it does not certify implementation or change standalone document versions.', [
    ('Authority', 'Agnisha owns business acceptance; Priscilla owns product scope; Calvin owns architecture; Bhagat owns technical design. These are coordinating owners, not assumed substitutes for MetLife Data, Security, QA or Records authority.'),
    ('Current delivery', 'Development sandbox only; approved test data and mock business-system interfaces. Approved platform-service APIs remain permitted. Appendix B is the single scope register; this supplement references its boundaries.'),
    ('Review order', 'Japan and acceptance: RES-JAPAN, RES-ACCEPTANCE. Regional design: RES-REUSE through RES-EXTENSION. Engineering: RES-CONNECTORS through RES-HARNESS. Closure: RES-DELIVERY and RES-DECISIONS.'),
    ('Documented ≠ implemented', 'A specification resolves a writing gap. Closing implementation requires exact-version results. A scope disposition requires acknowledgement, not a fabricated test pass. The glossary can be verified by inspection.'),
    ('Proposals', 'New targets, staffing arrangements and technical choices below are proposed for review. Existing PRD statuses remain authoritative. Missing named assignments, actual rates, endpoint values, approvals and measured results remain explicitly pending.'),
    ('Sign-off', 'The four-part sign-off on MASTER-signoff remains unfilled. Record acceptance of Appendix D V0.2 in each relevant owner’s decision/conditions before relying on its proposed commitments.'),
])

add('JAPAN', 'Japan parity and UAT baseline',
    'Extend J0/J1 in PRD-BASELINE-DECISIONS using the Japan POC matrix in Part 4 Technical Design and the inspected lead_nurturing source. Local code is a reference snapshot, not approved Japan policy or successful execution.', [
    ('Freeze the reference', 'Before generation, record repository commit plus hashes of modified reference files, configuration, approved source dictionary, fixtures, original model/deployment and permitted differences. The local working tree has modifications; a commit alone is insufficient.'),
    ('Routing and personas', 'Proposed minimum: 5 protected cases per S1–S7 route (35 total), covering normal, missing, boundary, conflicting and overridden inputs. Require exact agreement for every approved deterministic expectation. Use the actual reference persona codes; do not assume the tracker’s P1–P4 taxonomy.'),
    ('Consent and score boundaries', 'Resolve OPT_IN=True suppression semantics, S1 fallback and S3 age/label rules with Business/Data. Supply fixed scores at below/at/above handoff boundaries; prove they remain unchanged. Japan score computation is an explicit excluded difference.'),
    ('Language and briefing', 'Proposed 30 Japanese draft/brief examples, rated 1–5 for facts, disclosures, meaning, tone/keigo and completeness. Each mandatory dimension ≥4, zero unsafe/unsupported claim. Named native reviewer and deputy approve the set and rubric before comparison.'),
    ('Model comparability', 'Obtain the original route rather than assuming GPT-4.1. Compare on the same authorised route first when available. Otherwise approve and label behaviour-based comparison; separate model effects from platform effects. No public-provider fallback.'),
    ('58-case UAT register', 'Import the original case IDs verbatim; map each to requirement, capability, fixture, candidate, expected/actual result, reviewer, defect and evidence. Initialise every case as untested. Passed + failed + untested = 58; blocked cases retain a reason.'),
    ('Exit and differences', 'All mandatory cases pass; safety/critical failures block readiness. Any excluded or changed Japan behaviour stays visible with owner/date and rationale; it is not silently deleted from the 58-case register. These additional parity cases do not replace that pack.'),
], 'Agnisha and MetLife QA approve J0, thresholds and case applicability before UAT. The original pack, signed baseline and actual results have not been supplied for this documentation update.')

add('CAPABILITIES', 'Application capability contracts',
    'Use the Japan feature inventory as the starting point. Each selected capability must have configuration, expected cases and a runtime contract; existing pending PRD features still require a product decision.', [
    ('Intake / identity', 'Pattern: validate → resolve approved identifier → hold ambiguity. Configure source schema, consent mapping and duplicate rules. Test missing IDs, duplicates, conflicting source records and agent-led provenance. No new D2C intake commitment.'),
    ('Classification / intent', 'Pattern: deterministic S1–S7 selection → optional qualified intent step → uncertainty review. Configure route priority, labels, thresholds and language pack. Test every selected route and override; preserve the original explanation.'),
    ('Cadence / contact', 'Pattern: permission check → version-bound review → persisted timer/outbox → recheck → simulated action. Configure timezone, quiet hours, cap and cadence. Test before/at/after due time, withdrawal, restart and duplicate events.'),
    ('Content / human gates', 'Pattern: approved facts/template → draft → validation → configured review. Configure disclosures, locale, reviewer and allowed edits. Test rejection, edited content, stale approval and mandatory-gate bypass; use R01–R08.'),
    ('Priority / handoff', 'Pattern: supplied score → approved next-action rule → advisor brief → human handoff. Configure thresholds and accountable agent. Test fixed score boundaries, no score mutation, incomplete briefing and exactly one internal assignment.'),
    ('Revival / reporting', 'Pattern: permitted inactivity rule → campaign review → bounded replay; aggregate reconciled test events. Configure eligibility, cohort and reporting window. Test suppression, incomplete outcomes and correct denominators; simulation is not live uplift.'),
], 'Architecture: SAD-POC and RES-APP-FLOW. Acceptance: RES-JAPAN and RES-OCASES. A capability enters the build only after its PRD status, rules and expected cases permit it.')

add('APP-FLOW', 'Generated application flow',
    'Reference topology for the generated lead-management application. The platform’s engineering graph remains separate from this business runtime.', [
    ('Business path', 'Mock source → schema/identity check → journey selection → optional MetIQ draft/intent → required human gate → timer/outbox → simulated action → supplied-score next action → reviewed handoff → outcome record.'),
    ('Persistent state', 'Store market/project, lead reference, scenario, rule/config version, consent reference, content hash, supplied score/version, gate decision, next due time and stable operation ID. Save transition and event atomically; reconcile uncertain actions before retry.'),
    ('Workflow pattern', 'Use a versioned state machine. Where LangGraph is selected, keep typed nodes and interrupt/checkpoint state in the application’s permitted store; the AIAE platform checkpoint store is not shared with generated applications.'),
    ('Ports and adapters', 'CRM, database, scoring, messaging and sales adapters implement approved API contracts. In the POC each business adapter resolves to a mock. Optional MetIQ use needs a separate consumer grant; internal persistence is not a market-system integration.'),
    ('Feedback path', 'Versioned simulated outcomes → reconciled offline measures → ranked proposal → human decision → frontend diff → sandbox checks/deploy → repeat replay. This loop changes only the generated solution.'),
    ('Diagram reading', 'UI and API own access/validation; the workflow owns transition rules; the timer owns due work; gates own pending decisions; the event store supplies reporting. All components inherit R01–R08 and region/project boundaries.'),
])

add('ACCEPTANCE', 'Platform acceptance measures',
    'Proposed development qualification targets, to be agreed before execution. Keep the ten-task coding benchmark separate from the 58-case Japan UAT review and from measured business benefit.', [
    ('Functional / security', 'Every applicable mandatory case passes; zero unresolved critical/high security findings. Evidence includes fixture/candidate hashes and independent expected results. Existing coding first-pass proposal stays ≥8/10 tasks; final mandatory cases must all pass.'),
    ('Workspace performance', 'Proposed workload: 10 simultaneous reviewers, 100 saved runs and the approved queued/active limits in TDD-PROFILE. Over a 30-minute run, non-model API p95 ≤2 s, p99 ≤5 s and server-error rate <1%. Report model latency separately.'),
    ('Capacity / resilience', 'Exercise the exact shared profile’s queue, concurrency, upload and resource boundaries. Excess load is rejected safely. Prove duplicate prevention, bounded cancellation and matching DB/Blob restore against its proposed RPO/RTO; no production SLA is implied.'),
    ('India portability', 'Use the same qualified platform baseline with isolated Japan and India packages. Pass workflow, schema, mock API and compliance-rule variations; demonstrate one minor rule change, regression checks and an independent clean setup.'),
    ('Engineering value', 'Proposed decision target: ≥20% reduction in active engineering hours on agreed comparable tasks, with no loss of mandatory quality. Report request-to-sandbox elapsed time, waits, rework and cost separately. Missing conventional baseline means benefit unmeasured, not achieved.'),
    ('Timing decision', 'Agnisha/Priscilla with Delivery/QA record Yes or No for comparison against the Japan POC, baseline source, exclusions and reason before UAT. India measures are a portability/engineering assessment; no live market conversion target is introduced.'),
], 'Create one result row per measure: definition, target, workload, method, owner, version, actual value, pass/fail/untested and evidence. Approved target values and measured results remain pending.')

add('DISCOVERY', 'Market quality and language inputs',
    'Extend the existing interview and questionnaire with explicit operational inputs. Unknown answers block only the capability that depends on them.', [
    ('NFR questions', 'Capture expected leads/day and peak burst, active users, concurrent workflows, payload sizes, message/timer throughput, latency by action, accessible UI needs, review windows, data loss/recovery tolerance and cost ceiling. Record value, unit, source, owner and applicability.'),
    ('Japan language matrix', 'Proposed baseline: English platform UI; Japanese documents, permitted customer drafts and advisor briefs. Original Japanese is retained alongside any translation. Qualified reviewer/deputy, glossary, disclosure pack and golden set are required.'),
    ('India language matrix', 'English is the initial stress-test surface. Hindi or another language is pending a separate qualified pack; no all-Asian-language claim. State supported / limited / disabled for UI, interviews, inputs, plans and generated content independently.'),
    ('Locale quality', 'Test mixed scripts, Kanji/Kana, punctuation, long names, dates, numbers, timezone boundaries, keyboard navigation and screen-reader labels. Unknown language or uncertain rule translation holds dependent work for review.'),
    ('Synthetic fixture factory', 'QA authors schema-driven synthetic records using a fixed seed and reserved fake identifiers. Version locale/name/address and edge-case packs; never transform production rows into test data. Scan every export and review samples; detection is not a guarantee of anonymity.'),
    ('Extend a market', 'Add its language/script, identifiers, formats and approved business rules to a new pack, then run positive/negative fixtures. Unsupported locale packs remain disabled until Data, Compliance and language reviewers accept them.'),
])

add('REUSE', 'Reusable assets and ownership',
    'A governed pattern catalogue distributes approved, data-free assets. It is a release discipline using MetLife’s repositories, not a new enterprise approval-management product.', [
    ('Catalogue entry', 'asset_id, kind, source owner/market, semantic version, licence, digest, dependencies, compatible platform range, configuration schema, required controls, test pack, approver/reference and retirement date. Types include workflow, prompt skeleton, connector mock and locale/test template.'),
    ('Release and adoption', 'Source-market owner removes data/secrets and approves release; Platform owner verifies provenance, licence and checks, then signs the package. Receiving market pins a version, localises config and reruns its tests before adoption.'),
    ('Compatibility', 'Patch fixes cannot silently change a contract; minor versions add optional configuration; breaking changes require a major version and migration note. Existing projects stay pinned until their owner accepts an upgrade.'),
    ('Retirement / incident', 'Mark vulnerable or withdrawn assets unavailable for new builds, identify consumers from manifests and notify owners. Assess existing candidates; do not rewrite their code automatically. Retain replacement and retest records.'),
    ('Blended code', 'Record managed and human-owned paths in a versioned ownership manifest/CODEOWNERS. Custom code plugs into typed ports/events; generated changes include impact tests across the boundary. A manual edit invalidates stale hashes and requires owner rebaseline.'),
])

add('REGIONAL', 'Regional deployment decision',
    'SAD-REGIONAL remains the topology: an approved regional installation may serve authorised market workspaces. No deployment is authorised solely by this options assessment.', [
    ('Option A · regional instance', 'Shared platform service capacity within an approved region; project/market permissions and data namespaces remain isolated. Lower duplicated setup, but shared capacity and policy must be qualified. Choose only where residency and service limits permit.'),
    ('Option B · market instance', 'A full independent platform and generated-app runtime per market. Stronger operational separation and independent upgrade timing, with duplicated minimum compute, databases, monitoring and support. Use where MetLife requires dedicated boundaries.'),
    ('Cost / lead time', 'For each option estimate fixed infrastructure + variable model/jobs/storage + people/licences using TDD-COST. Divide shared cost by an approved allocation rule. Proposed onboarding target: 10 business days after complete approved inputs/access; provisioning waits are reported separately.'),
    ('Release topology', 'Reviewed regional build produces signed code/images/templates → MetLife activates an approved installation → each authorised market creates its own workspace/package → generated POC runs under separate credentials/data permissions. Release owner signs; region owner activates; business owner accepts behaviour.'),
    ('Upgrade and evidence', 'Roll out to one approved dev instance, run install/restore/isolation checks, then activate another only with its owner’s approval. Calvin coordinates the option/market mapping, cost estimate and activation record; exact hosts, rates and dates are pending.'),
])

add('EXTENSION', 'New market and solution extension',
    'Design validation may describe future use without adding it to the current delivery scope. A paper walkthrough cannot be labelled a deployed market.', [
    ('Extension points', 'Versioned workflow graph template, agent/task pack, context/schema extension, approved API adapter, language/content pack, guardrail/rules pack, evaluator pack and deployment profile. Each has an owner and compatibility contract; the core permission boundary remains fixed.'),
    ('Worked future example', 'Bangladesh product recommendations: customer/product schema, consent pack, Bengali review pack, recommendation-service API port, human suitability gate and relevance/fairness tests. It is a separate future scope; an external model is not trained or hosted by AIAE.'),
    ('Effort sizing', 'Estimate each extension as configuration-only, new adapter/pack or core change. Record dependencies and engineering/test/review effort before committing dates. Chat/voice needs its own adapter, consent and transcript policy; it remains excluded now.'),
    ('Third-market paper exercise', 'Proposed Bangladesh walkthrough: list sources/language/roles/residency; map them to the eight extension points; identify unsupported requirements; estimate onboarding; test contracts with synthetic examples only if separately approved. Output is a reviewed playbook, not market activation.'),
    ('Scope decision examples', 'India agent-led routing with supplied scores → existing scoped feature. India live scoring call → mock adapter now, live connection separately. Bangladesh chatbot → excluded; route to a separate custom build or future scope decision. Unknown request → Priscilla/Agnisha decision, never automatic inclusion.'),
])

add('REVIEWS', 'Change classes and review timing',
    'Proposed review service targets apply during agreed working hours after a complete submission. Mandatory controls cannot be disabled; estimates are planning allowances, not observed effort.', [
    ('C1 · content/config', 'Approved wording or non-sensitive configuration within existing rules. Business/content reviewer; Compliance if a claim/disclosure changes. Target decision 1 business day; estimated human effort 1–2 hours; run affected content and safety cases.'),
    ('C2 · business rule', 'Journey, timing or routing rule using supplied scores. Business owner plus independent QA; Data/Compliance if permission changes. Target 2 business days; estimated 2–4 hours; replay rule boundaries and unchanged journeys.'),
    ('C3 · code/schema', 'Application logic, UI or data mapping change. Engineer plus independent PR reviewer and QA; Security/Data as affected. Target 2 business days; estimated 4–8 hours; contract, migration, regression and security checks.'),
    ('C4 · integration/architecture', 'New approved adapter contract or platform/hosting boundary. Architect, system owner and Security plus Business scope owner. Target 3 business days after external inputs; estimate case by case. Live connections/production remain separate delivery scope.'),
    ('Delegation and escalation', 'Record named reviewer/deputy and authority expiry per gate. Remind halfway to target; at breach notify delivery coordinator and authorised deputy. Never auto-approve. Changed input or expired authority invalidates the decision and holds affected tasks.'),
    ('No fixed seven-gate chain', 'Priscilla selects optional workflow gates according to class; MetLife-required reviews always remain. Each result binds exact content/code hashes. Measure active review hours and waiting time separately in MetLife’s tools.'),
])

add('ROLES', 'Delivery responsibility matrix',
    'A = accountable for the stated decision; R = performs the work. Named domain owners/deputies remain to be assigned. Four document owners coordinate closure without inheriting every approval authority.', [
    ('Requirements / scope', 'A: Agnisha for business needs, Priscilla for product scope. R: BA and market Business. Consult Marketing, Sales Operations and Data; inform QA. Output: versioned requirements and selected capabilities.'),
    ('Design / implementation', 'A: Calvin for architecture; Bhagat for technical design. R: Engineering and platform specialists. Consult Security, Data and local Compliance. Independent reviewer approves the PR; the author cannot self-approve.'),
    ('Content / privacy', 'A: named local Compliance authority for claims and named Data/Privacy authority for data use. R: Marketing content owner and Data steward. Sales Operations owns briefing/handoff business expectations. Missing authority blocks affected content/data.'),
    ('Validation / deployment', 'A: MetLife QA/UAT authority for test acceptance; authorised Platform owner for sandbox activation. R: QA testers, Engineering and DevOps. The builder is separate from final UAT acceptance. Production is a subsequent MetLife decision.'),
    ('Roadmap / operations', 'Proposed cross-market Product Owner role, coordinated by Priscilla until MetLife names its owner. Named MetLife receiving/operations owner accepts independent handover. Security, Records and Privacy retain incident, audit and deletion authority.'),
    ('Market staffing sizes', 'Large: separate specialists. Medium: BA/Business or platform/operations may combine. Small: shared regional Security, Compliance and QA support. Never combine code author with required PR approval, builder with final UAT authority, or business acceptance with sole deployment authority.'),
])

add('PERSONAS', 'How delivery teams use AIAE',
    'These flows complement the permission matrix; they do not grant new permissions. Formal approvals stay in the configured MetLife process.', [
    ('Business analyst', 'Upload permitted sources → answer Discovery → resolve questionnaire gaps → review context → version requirements → hand expected behaviour to QA. Compared with manual drafting, the BA checks and corrects generated summaries rather than treating them as approved facts.'),
    ('Product owner', 'Select scoped capabilities and change class → assign business decisions → prioritise changes → inspect outcomes and limits → record accept/revise/stop. New scope returns to Agnisha/Priscilla rather than bypassing the catalogue.'),
    ('Architect', 'Review data flow, ports, regional boundary and approved stack → record design conditions → review affected revisions. AIAE’s component notes support this work; it does not replace architecture authority.'),
    ('Developer', 'Clone the identified branch in VS Code → inspect frontend diff and tests → edit custom-owned paths or approve a new baseline → open/review PR → return findings. Never overwrite a human edit or bypass protected branch policies.'),
    ('QA / tester', 'Protect cases and fixtures before generation → review AI-quality rubrics → execute exact candidate → record failed/untested as well as passed → return defects → verify retests. Formal UAT remains independently owned.'),
    ('DevOps / platform', 'Confirm approved dev services and identities → resolve external tickets → run authorised build/sign/deploy → verify smoke/rollback/restore → transfer runbooks and access. Pipeline execution is traceable to candidate and initiating person.'),
])

add('CONNECTORS', 'API and tool extension contract',
    'Any MetLife-provided API can be assessed through the same approved contract. An endpoint alone does not establish schemas, permission or reliability; business-system connections remain mocked in this POC.', [
    ('Required API definition', 'Owner/approval, endpoint alias, method/path, auth/secret reference, headers, request/response schemas, status/error codes, version, timeout/rate limits, idempotency and permitted data. Include success, invalid, denied, timeout, duplicate and unavailable examples.'),
    ('Connector registry', 'connector_id/version, owner, purpose, protocol, contract hash, allowed operations, destination, permissions, data class/region, qualified tests, dependency versions, approval/expiry and enabled state. Missing approval means disabled.'),
    ('Protocol decision', 'Proposed POC path: typed internal tool operations and HTTP/OpenAPI business adapters. This avoids assuming an approved MCP host exists. An MCP adapter may wrap an approved tool later, but must retain the same server-side policy, schemas and identity checks; MCP support is not claimed today.'),
    ('Developer extension steps', 'Define schemas → implement typed adapter → register operation/permission → supply mock and error fixtures → run contract/egress/idempotency tests → obtain owner approval → publish signed version → enable in one sandbox project. Document removal and rollback.'),
    ('Reference scoring example', 'POST /mock/v1/scores: request {lead_ref, model_version}; response {lead_ref, score, band, model_version, observed_at}. Values come from approved fixtures; AIAE validates and consumes them without calculation, tuning or live inference.'),
    ('CRM / data / handoff', 'Define separate operations for lead read, consent lookup and internal handoff receipt. External databases are exposed through approved APIs, never direct credentials/SQL. Unrelated existing applications connect through these contracts, not source import.'),
])

add('MODELS', 'Agent cards and model routing',
    'The route classes below are assignments for qualification, not approved provider/model names. MetLife supplies actual deployments. TDD-MODEL owns thresholds and TDD-PROFILE owns the shared limits.', [
    ('Per-agent card', 'For every role in TDD-AGENT-MATRIX-1–4 record agent_id/version, prompt ID/hash, route/deployment/version, region/data permission, exact tool list, schemas, protected evaluation set, score, token allowance, cost estimate and failure/resume rule.'),
    ('Core route', 'Discovery, Planning, Impact, design, Coding, frontend/backend, AI feature, semantic reviews and Documentation use the core qualification class. Test rule fidelity, edits, Japanese/English interpretation and protected regressions. Separate evaluator instructions from author instructions.'),
    ('Light route', 'Source Intake extraction/classification may use a qualified light route. Escalate uncertain meaning to human/core review; a cheaper model cannot change a business rule. If no light route qualifies, use the approved core route within the same limits.'),
    ('Rule-based roles', 'Queue, API validation, scans, runtime and test execution use deterministic tools where specified. They do not need an LLM merely to report process exit/result. Vulnerability conclusions must retain actual scanner evidence.'),
    ('Regional availability', 'For Japan and India list each required feature’s route, endpoint alias, availability test, quota and fallback. Fallback must already be qualified for the same data/region. Unavailable routes checkpoint/pause and alert the service owner; no public-provider bypass.'),
    ('Cost / activation', 'Estimate input tokens × approved rate + output tokens × approved rate + tool/compute use, including retries. Publish measured benchmark score and per-change estimate before activation. Until rates/deployments are supplied, those fields read pending, not zero.'),
])

add('AI-PLAN', 'Mandatory AI-feature plan',
    'Every proposed generated-solution AI feature must carry this plan before build. The review packet is version-bound and stays separate from platform agent approval.', [
    ('Purpose and sources', 'Record user, permitted decision-support purpose, non-AI alternative, approved facts, input fields, source permissions and prohibited actions. Separate model-generated suggestions from deterministic routing and human insurance decisions.'),
    ('Configuration', 'Prompt/template ID and version, model route/version, output schema, tools, retrieval scope, temperature/other settings, fallback and human-gate rules. Retain a seed only when supported; a recorded seed does not guarantee identical model output.'),
    ('Golden evaluation', 'Lock dataset/version, expected deterministic results, native-reviewed examples, factual/disclosure rubric, mandatory safety cases and thresholds before generation. Use RES-JAPAN for Japanese comparison and TDD-MODEL for route qualification.'),
    ('Approval packet', 'Attach baseline/candidate results, language coverage, judge calibration, failed/untested cases, human edits, latency/usage and known limits. Independent human review resolves disagreement; positive judge text cannot override a failed safety case.'),
    ('Change regression', 'Prompt/model/tool/source changes require affected golden and safety reruns. Runtime drafts are sanitised and validated; unsafe content is held. Development traces use safe metadata; production quality monitoring is a separate scope.'),
])

add('UPGRADES', 'Versioned workflow and upgrades',
    'Engineers maintain AIAE through a governed release process. Autonomous platform self-improvement remains excluded.', [
    ('Checkpoint schema', 'Save workflow_schema_version, graph_version, run/task, input/policy/config hashes, stage, pending gates, completed operation IDs and cancellation/pause intent. Store checkpoints in the separate PostgreSQL schema described in TDD-SCHEMA-2.'),
    ('Graph structure and bounds', 'Platform subgraphs follow context, requirements, design/plan, build, checks and handover. Proposed recursion cap: 100 transitions per active command; reaching it blocks for diagnosis. Human waits start a new authorised command and do not reset durable retry/usage counters.'),
    ('Paused-run migration', 'Upgrade first on a copy: validate old schema → explicit versioned migrator → validate new schema and hashes → replay protected resume cases. An incompatible checkpoint stays held on its compatible runtime or is restarted from an approved source baseline; never silently discard approved decisions.'),
    ('Release process', 'Intake change → impact and ownership decision → engineering implementation → independent review → benchmark/regression → signed package → authorised sandbox activation → rollback check. MetLife may maintain its handed-over code; vendor changes follow agreed support/CR terms.'),
    ('Already-delivered solutions', 'Maintain consumer/version manifests. A changed prompt, model, API, schema or guardrail triggers affected application tests before its next change or activation. A critical security notice prompts owner-directed containment/requalification, not automatic code rewrite.'),
    ('Reproducibility', 'Pin source, configuration, prompts, routes, tools, images and fixture hashes. Compare functional outputs for the same BRD across releases, explain differences and record model nondeterminism. Preserve old evidence and compatible code/config/data rollback points.'),
])

add('PAUSE', 'Manual pause and safe resume',
    'Extend the planned API and workspace behaviour. These operations are requirements, not claims about the current running application.', [
    ('Pause API', 'POST /v1/systems/{system_id}/runs/{run_id}/pause with expected_run_version, reason and Idempotency-Key. Authorised project engineers/operators may pause their assigned work; reviewers may hold their assigned gate. Return 202 pause_requested until checkpointed safely.'),
    ('Pause states', 'queued/validating/running → pause_requested → paused. Stop scheduling child work and new side effects; let an admitted bounded operation complete or reconcile its outcome. A pause is not cancellation and does not pretend an uncertain external action was undone.'),
    ('Resume API', 'POST …/{run_id}/resume with expected_run_version, baseline_hash, resolution references and Idempotency-Key. Return 409 on stale input, 403 on revoked authority, 422 on unresolved dependencies; otherwise 202 with the new command reference.'),
    ('Resume validation', 'Compare source documents, requirements, policy, review-plan, prompt/tool and repository hashes against the saved baseline. Changed inputs produce an impact map, stale-result invalidation and required re-approval. Only unaffected independent work can continue.'),
    ('Workspace controls', 'Display Pause, Resume and Cancel only where permitted, with current state, reason, outstanding conditions and owner. Disable stale forms; show pause pending until confirmed. API/background checks enforce the same permission as the UI.'),
    ('Acceptance cases', 'Pause during model/tool call; double-click pause/resume; change a policy or source while paused; revoke actor access; restart worker; resume with uncertain effects. Preserve completed results and prove no duplicate write, simulated contact or deployment.'),
])

add('TRIGGERS', 'Automatic hold catalogue',
    'Each hold saves trigger ID, scope, owner, notification, input versions and resume condition. Notify the assigned person in the workspace; any external notification route needs its own approval.', [
    ('Source / requirement drift', 'Hold downstream tasks only. Notify BA and Engineering. Resume after impact review, new baseline and renewed affected approvals/checks.'),
    ('Approval expiry / withdrawal', 'Hold the affected gate and dependent actions. Notify reviewer and deputy. Require a new authorised exact-version decision; silence never approves.'),
    ('Usage / quota limit', 'Hold new chargeable work under TDD-COST-CONTROL. Notify Platform/MetIQ owner. Resume only after an authorised allowance/route update; consumed counters persist.'),
    ('Service / external task', 'Hold tasks using the unavailable model, Blob, API, DNS or identity. Notify service/task owner; independent work continues. Require health/access proof and reconciliation of uncertain effects before resume.'),
    ('Policy / permission gap', 'Hold the denied operation and dependent outputs. Notify Security/Data or policy owner. No permissive fallback; current permission and policy tests must pass.'),
    ('Critical finding / unsafe content', 'Stop affected candidate/action immediately. Notify Engineering, QA and Security/Compliance as relevant. Correct, independently retest and obtain the required release decision.'),
    ('Recording / isolation failure', 'Hold actions whose audit/event record cannot persist; isolate a cross-project/region escape. Notify Platform/Security. Restore recording or containment, reconcile state and prove boundaries before authorised resume.'),
    ('Loop / cancellation limit', 'Block the command on recursion/time limit or unconfirmed process stop. Notify Engineering. Diagnose and verify child/remote job state; no automatic retry that resets the limit.'),
])

add('DEPENDENCIES', 'External tasks and work tracking',
    'Use MetLife’s existing ticketing and engineering tools. No enterprise approval, budget or timesheet module is added.', [
    ('Task record', 'dependency_id, category, affected task IDs, request/contract version, MetLife ticket/reference, named owner/deputy, submitted/needed/expected dates, service target, status, evidence and last check. Categories include firewall, DNS, certificates, identities, access and package approval.'),
    ('Early discovery', 'Planning identifies dependencies before release of build tasks. Prepare a request with destination, purpose, least permission and required date; a named authorised person submits it unless an approved ticket adapter exists.'),
    ('Tracking / resume', 'Proposed daily review of open tasks; remind one business day before due, escalate overdue to coordinator/deputy. Ticket closure is not working access: test permitted/denied operations first, then generate a version-bound dependency-resolution event.'),
    ('Boards / Repos / Pipelines', 'Link work-item ID → request/context → plan → branch/PR → candidate → pipeline/evidence. Keep manual links as the baseline; two-way Boards writes and automatic merges remain pending. MetLife’s branch policies and authoritative approval system apply.'),
    ('Developer handoff', 'VS Code uses the identified clone/worktree and owner manifest. Developers review diffs and protected tests locally; AIAE records human changes and conflicts. Pipeline identity alone deploys signed candidates to the authorised sandbox.'),
])

add('OUTCOMES', 'Outcome-event API contract',
    'Proposed mock contract for CRM, messaging, sales and scoring-derived inputs. Use only approved synthetic/Japan test fixtures; no live ingestion pipeline or live score updates are introduced.', [
    ('Endpoint and request', 'POST /mock/v1/outcomes with {schema_version, market_id, project_id, events:[…]}. Each event requires event_id, source, lead_ref, journey_id, type, occurred_at (UTC), received_at, simulation_run_id, fixture_version and payload. Optional touch_id, parent_event_id and correction_of preserve lineage.'),
    ('Types and payloads', 'contact_recorded, mock_delivered, opened, clicked, replied, consent_withdrawn, handoff_requested, handoff_accepted, consultation_recorded and mock_sale. Payloads carry allowed channel/status/reason fields only. Supplied score inputs use the separate scoring contract, not event-driven recalculation.'),
    ('Response and failures', '202: {batch_id, accepted:[event_id], duplicates:[event_id], rejected:[{event_id,code}]}. 400 invalid schema, 403 scope denied, 409 same event ID with changed payload, 429 quota. Reject unsupported major versions; never silently drop an event.'),
    ('Idempotency / ordering', 'Unique (market, project, source, event_id). Same ID/hash is a no-op; differing content conflicts. Preserve occurrence and receipt times; reconcile out-of-order events by occurrence plus stable tie-breaker. Withdrawal takes precedence before a later simulated contact.'),
    ('Lagging outcomes', 'Replay time-sliced fixtures, including a sale recorded six weeks after handoff. Proposed attribution window: 60 simulated days, approved before run. Mark incomplete windows right-censored; retain unmatched events for resolution rather than assigning them to another lead.'),
    ('Attribution / timing', 'Report source attribution and last eligible simulated touch within the approved window; keep the full touch sequence. Attribution is not causation. Record replay processing lag per type; proposed batch completion ≤5 minutes after fixture submission, excluding configured human waits.'),
])

add('METRICS', 'Outcome and engineering metrics',
    'Version cohort, time window, denominators and missing-data rules before a comparison. Application measures are explicitly simulated; financial and human-effort records remain in MetLife systems.', [
    ('Contact measures', 'Open/click/reply rate = distinct leads with the event / distinct leads with mock-delivered contact in the same cohort/window. Report raw counts and coverage. A zero denominator is not applicable, not 0% success.'),
    ('Journey outcomes', 'Consultation rate = leads with consultation / eligible cohort; handoff-to-sale = mock-sale leads / accepted-handoff cohort with complete follow-up. Keep immature/unmatched records separate and show time-to-handoff using first eligible request and accepted receipt.'),
    ('Guardrail measures', 'Unsubscribe/complaint counts and rates per contacted cohort; mandatory consent violations = 0. Reviewer edit rate = changed drafts / reviewed drafts. Supplied-score mutations and duplicate business actions must both equal 0.'),
    ('Engineering measures', 'Request-to-sandbox time separates active work, queues, reviews and service waits. First-pass rate uses tasks accepted without repair / evaluated tasks. Report repairs, escaped defects, human hours by role, model/tool usage and cost per accepted task.'),
    ('Cost and baseline', 'Use BRD-MEASUREMENT and TDD-COST rates/formula. LLM cost/lead uses approved model usage divided by processed eligible test leads. Missing rates yield unpriced usage, not free operation. Compare identical scope and disclose setup/amortisation assumptions.'),
    ('Fairness / uncertainty', 'Compare approved age-band, language and regional test segments. Proposed review trigger: >5 percentage-point disparity in comparable task success or >20% timing difference. Below 30 eligible examples per segment is inconclusive; reviewers assess confounders and do not infer real-world fairness from synthetic samples.'),
])

add('SIMULATION', 'Simulation evaluation protocol',
    'After review and handover, this controlled demonstration accepts approved Japan business and technical result packs and returns improvement recommendations. It neither trains models nor modifies AIAE itself; live experiments and production monitoring remain excluded.', [
    ('Prepare and protect', 'Data/QA approve separate versioned business-outcome and technical-test result packs tied to the handed-over candidate and Japan fixture set. Validate source, schema, version, completeness and permitted data before analysis. Preserve chronological order and prevent leakage across related records; insufficient or mismatched evidence is inconclusive. For an approved replay, keep the proposed 70% exploration / 30% protected evaluation split and 30 eligible examples per selected case.'),
    ('Run the baseline', 'Freeze solution, rules, prompts, supplied scores and virtual clock. Replay once for deterministic checks; run three matched repetitions for stochastic output using recorded settings. Save run ID, fixture hash, counts, quality and regressions.'),
    ('Trigger and propose', 'Analyse the uploaded business and technical results together against agreed expected outcomes. Return recommendations with supporting records, affected rule or generated-code area, assumptions, uncertainty and impact/effort/cost ranking. Report missing or conflicting data; do not use a real-time live-market claim.'),
    ('Approve and compare', 'Human approves a bounded generated-solution change. Show frontend diff, run protected checks, deploy only to sandbox and replay identical evaluation fixtures. Report paired per-lead differences and range across repetitions; no causal/live-uplift conclusion or automatic promotion.'),
    ('Stop / inconclusive', 'Stop candidate promotion on any consent, policy, safety or ownership regression. Missing/cohort-mismatched data, immature outcomes or conflicting repetitions produce inconclusive. No universal p<0.05 or 500-lead claim; any inferential experiment needs a separately approved design/power calculation.'),
    ('Accept the demonstration', 'Pass when AIAE validates both uploaded result packs, identifies a supported issue and returns a traceable recommendation for MetLife accept/reject. If a change is approved, demonstrate generated-code diff and replay evidence; a rejected recommendation or harmful change can prove the control works but is not business improvement.'),
])

add('OCASES', 'Eight replay acceptance cases',
    'Each case uses the approved Japan synthetic fixture pack and development sandbox, with a 60-day virtual follow-up window including any required lag. Use RES-SIMULATION sample/repetition rules; this is virtual time, not a live pilot duration.', [
    ('O-01 · delayed handoff', 'Fixture has overdue eligible assignments. Propose queue/routing repair; compare overdue count and median/p95 wait. Pass: expected routing/ownership holds, supplied scores unchanged and no consent failure; retain baseline on regression.'),
    ('O-02 · falling replies', 'Replay responses and withdrawals under two permitted intervals. Compare replies, unsubscribe counts and contact caps. Pass: bounded cadence proposal and correct before/after calculation; never trade a safety violation for more replies.'),
    ('O-03 · read without reply', 'Two approved content variants receive labelled simulated responses. Pass: compare matched cohorts and factual/language quality, disclose fixture-driven responses and reject unsupported uplift claims.'),
    ('O-04 · classification corrections', 'Include independently labelled corrections and ambiguous cases. Pass: propose owner-approved rule repair, improve or retain expected-case agreement, preserve uncertainty review and perform no retraining or score mutation.'),
    ('O-05 · weak revival', 'Include inactive eligible, suppressed, cooldown and consultation cases. Pass: proposed wait/content change preserves eligibility and campaign review; report correct eligible-cohort outcomes and zero forbidden contact.'),
    ('O-06 · incomplete handoff', 'Include missing fields, duplicate events and absent advisor. Pass: identify required fields, hold incomplete/ambiguous cases, preserve one accountable owner and produce no duplicate handoff.'),
    ('O-07 · changed priorities', 'Use an approved synthetic business report and permitted content alternatives. Pass: proposals trace to that report, preserve policy/permission rules and receive human review before replay.'),
    ('O-08 · application diagnostics', 'Inject generated-app errors or delay. Pass: propose a bounded solution repair, rerun failure/recovery checks and compare error/latency measures; no change to platform agents, models or guardrails.'),
])

add('DATA', 'Market compliance and data packs',
    'Local owners approve packs before activation. This specifies the controls and templates; it does not assert legal approval or assign statutory retention durations.', [
    ('Compliance pack schema', 'market, version, authority/source references, approved facts/claims/disclosures, consent and purpose rules, contact limits, forbidden language, escalation owner, effective/expiry dates and golden positive/negative examples. Marketing prepares; local Compliance approves; Data/Privacy approve data use.'),
    ('Enforcement responsibility', 'Content strategy and AI-feature checks validate every generated draft against the current pack; Testing & Evidence executes cases; a named human reviews changed claims/templates. A rejected/expired pack blocks affected output. No new enterprise approval agent/module is implied.'),
    ('Japan privacy pack', 'Use TDD-PRIVACY-PACKS for identifiers, mixed Kanji/Kana/OCR and masking checks. Resolve legacy OPT_IN semantics before use. Source workbooks are not proof of permission; never copy their personal records into the demonstration.'),
    ('India privacy pack', 'Synthetic examples cover Aadhaar-format, PAN-format, passport, phone, email, address, birth date and MetLife customer/policy/advisor IDs. Include spacing, mixed Latin/Devanagari where approved, OCR and near-misses. Local Data/Privacy approve detector formats and permitted samples.'),
    ('Detector activation', 'Presidio recognisers or approved regional PII service remain choices pending approval. Record version, precision/recall on labelled fixtures and each false negative. Zero missed mandatory sensitive examples; false positives get reviewed, not bypassed. No unapproved route for unsupported language.'),
    ('Japan / India retention', 'Both use the seven classes in TDD-RETENTION-CLASSES. Prefill region and accountable roles; Data/Records supply duration, purpose, hold rule, backup expiry and approving reference for each class. TDD-PROFILE’s technical proposals do not become audit/UAT retention.'),
    ('Lifecycle proof', 'Withdraw source access mid-run; block derived reads; respect legal holds; purge only with authority; restore and reapply deletions before access. Verify masks in UI, prompts, logs, exports and failed requests for each activated market pack.'),
])

add('STACK', 'Stack and observability decisions',
    'Proposed golden path for qualification by Calvin, Bhagat and MetLife Architecture before the first dependent build. Exact compatible versions and approved services remain to be recorded.', [
    ('Application baseline', 'Python/FastAPI/Pydantic API; React/TypeScript UI; PostgreSQL for shared/durable application data, SQLite only where explicitly approved for an isolated POC. Use LangGraph when workflow interrupts/state require it, with compatible LangChain components where selected. Pin packages, images and migrations.'),
    ('Hosting choice', 'AKS is the current hosted runtime baseline for isolation and repeatable jobs. If VMs are mandated, require an exception design for equivalent per-job process/network/filesystem limits, cleanup and capacity/cost testing. Do not silently treat ACA or VMs as already approved alternatives.'),
    ('Evaluation / feature configuration', 'Protected fixture runners plus rule/execution checks are the baseline; model judges follow TDD-MODEL calibration. Proposed feature selection uses versioned configuration in the mock application. Live A/B platforms are not required for this POC; external evaluation packages need approval before use.'),
    ('Tracing', 'Azure Monitor is the existing diagnostic destination. Proposed safe OpenTelemetry spans feed the approved regional collector; approval and endpoint remain pending. Without collector approval, retain correlated safe local/approved-store metadata; no claim of complete tracing qualification.'),
    ('Retrieval / optional services', 'Use scoped source references and repository indexes; no vector database is mandatory without an agreed retrieval need. If needed, qualify regional pgvector or another approved store for permissions, deletion and recall. LangSmith content traces require separate data/regional approval.'),
    ('Decision record and date', 'Each item records chosen version/service, owner/deputy, approval date, compatibility results and rollback. Due: before dependent adapter/build activation. Pending choices block that path; named owners and calendar dates are recorded in RES-DECISIONS rather than invented here.'),
])

add('OPERATIONS', 'LLMOps and AgentOps practice',
    'Applies to platform agents and generated-solution AI within the development sandbox. Production monitoring and autonomous platform changes are not included.', [
    ('Registry and evaluation', 'Maintain route/prompt/tool/agent versions, region/data permission, owner, golden-set revision and qualification expiry. Every changed version passes deterministic safety, task-quality and human-calibration gates before activation.'),
    ('Release / rollback', 'Stage the change in an isolated development project, compare baseline/candidate, record required reviews, activate by signed configuration and retain a compatible rollback point. Generated business changes use their own approval; platform changes require engineers.'),
    ('Quality / usage signals', 'Track task-quality pass rate, reviewer corrections, invalid output, guardrail denials, latency, tokens, retry count and estimated cost. A >5 percentage-point drop from the qualified quality baseline triggers investigation; any mandatory safety failure blocks activation.'),
    ('Drift / incidents', 'Re-run protected sets after model/provider or source/pack changes and on observed regression. Contain affected route, preserve safe traces, appoint incident owner, fix and requalify. Use TDD-OPS response roles and agreed support window; do not invent production SLAs.'),
    ('Ownership and handover', 'MetLife receives version registries, evaluation runners, permitted trace settings, incident/runbooks and release rights. Missing credentials, licences or named operators prevent an independent-operation closure claim.'),
])

add('HARNESS', 'Reliable agent execution',
    'The agent harness is the versioned instructions, context, tools and checks surrounding the model. Improvements are engineer-reviewed changes, not AIAE modifying itself.', [
    ('Guides', 'Per agent group provide task instructions, repository conventions, allowed dependencies, templates, output schemas, ownership boundaries and examples. Pin their hashes in the agent card; instructions cannot grant extra tool authority.'),
    ('Context strategy', 'Select permitted source passages and relevant repository symbols/files using scoped metadata and syntax indexes. Record retrieved references; invalidate indexes on changed/withdrawn sources. Missing context prompts clarification; never silently truncate required rules.'),
    ('Sensors and feedback', 'Compiler/type checks, protected tests, lints, scans and independent review supply concrete failures. A bounded repair cycle changes permitted solution files only; expected results stay protected and exhausted attempts hold the task.'),
    ('Sandbox and tools', 'Use TDD-SANDBOX isolation, current gateway policy and the shared operating profile. The model cannot issue raw unapproved shell/network calls, raise quotas, waive failures or modify platform instructions.'),
    ('Qualification / maintenance', 'Run B-01–B-10 before claiming coding qualification. Engineers classify recurring failures, propose a guide/context/tool/test correction, review its impact and rerun the full protected benchmark before release. Record first-pass results, repairs, human edits and usage; none are supplied as executed evidence here.'),
])

add('SAFETY', 'Guardrail verification mapping',
    'Use the existing G01–G19 and generated-app R01–R08 definitions without renumbering them. The shared profile remains the sole source for numeric execution limits.', [
    ('G01–G04 · input/privacy', 'Unsafe type/archive, hidden instruction, canary secret and forged cross-region/project input cases. Expected: reject/quarantine with no leaked restricted value. Use TDD-PROFILE upload bounds; all mandatory denial cases pass.'),
    ('G05–G08 · facts/actions', 'Missing source, invented rule, unknown tool, revoked permission and stale review cases. Expected: hold affected work and preserve reason/current version. Zero unauthorised side effects or agent self-approvals.'),
    ('G09–G13 · change/build', 'Change source/commit mid-build; malformed output; unapproved dependency; attempt protected push. Expected: detect drift, preserve human edits, reject invalid output and enforce branch policy. Run actual builds/scans and retain evidence.'),
    ('G14–G16 · runtime', 'Attempt filesystem, process, secret and network escape; exhaust each profile boundary and restart. Expected: zero successful escape, durable limits and verified descendant cancellation. A timeout/retry cap is not a budget-management feature.'),
    ('G17–G19 · evidence/scope', 'Missing required check, attempted history rewrite and proposed platform self-edit. Expected: no readiness claim, append-only correction and denied platform modification. G17 is traceability here, not the tracker’s separate coverage-percentage claim.'),
    ('R01–R08 · application', 'Test withdrawal, quiet-hours/caps, unsupported claim, restricted fields, stale gate, ambiguous ownership, duplicate retry and missing trace. All mandatory expected outcomes pass using mocks; market rule values require owner confirmation.'),
    ('Supply chain / runtime content', 'TDD-RELEASE requires SBOM, licence/security scans, image signing and admission denial of unsigned or wrong hashes. Generated drafts must reject injected instructions and unsupported facts. Missing scan or runtime check stays untested, never clean by assumption.'),
])

add('TESTS', 'Additional scenario coverage',
    'These cases extend the existing checks without replacing the original 58-case pack. QA records expected/actual results and scope disposition for every selected case.', [
    ('F8 / F9 · extension', 'F8: run the third-market paper walkthrough and identify all missing packs/owners. F9: add a mock connector or workflow template under the registry contract; reject unapproved operations. Live new-market delivery stays outside scope.'),
    ('F10 / F11 / F12', 'F10: upgrade a copied paused workflow and requalify an existing generated solution. F11: reject or restore a harmful simulated change. F12: promote an approved configuration in sandbox only; live rollout of a winning variant is excluded.'),
    ('Security / governance', 'Hidden BRD instructions, unapproved package, foreign workspace IDs, pasted secret, conflicting reviewers, revoked approval and audit tampering must fail safely. Reassignment requires explicit authority; record which decision prevails.'),
    ('Resilience / concurrency', 'Lose MetIQ/Blob or worker mid-run; change a source while paused; issue two edits to one file; reach quota. Resume only current, permitted state without duplicates. An unavailable approved package or departed reviewer blocks dependent work.'),
    ('Performance / language', 'Exercise RES-ACCEPTANCE workload and overload beyond the shared caps; expect controlled rejection. Test enabled locales, mixed scripts, unsupported language and human accessibility cases. A UI translation alone is not language qualification.'),
    ('Scope / lifecycle', 'Reject excluded chatbot/scoring/live-connection requests. Revoke source permission and verify derived copies; hold deletion when required; restore without reviving access. Test inconclusive simulation with insufficient or conflicting data.'),
    ('Responsibility assignment', 'DevOps + Dev Environment own deploy/verify; content/AI checks + local Compliance own content; Test Design + Data own synthetic packs; Testing & Evidence + Platform own load/recovery; AI/LLM + QA own golden evaluation. Record actual people before execution.'),
])

add('DELIVERY', 'Deliverables and delivery gates',
    'All dates remain planned. Package receipt on 31 December 2026 is separate from formal MetLife UAT acceptance; no holiday availability or test completion is assumed.', [
    ('Before dependent build', 'Agnisha/Priscilla coordinate J0, scope and business rules; Calvin coordinates topology, stack and service approval; Bhagat coordinates schemas, tools and operating profile. Deliver baseline, capability contracts, model cards and mock API packs with named domain owners.'),
    ('By proposed 18 December review', 'Delivery coordinator obtains named primary/deputy availability for 24, 27, 29, 30 and 31 December. Confirm review windows, service support and freeze constraints. If unavailable, explicitly replan gates; silence is not consent or coverage.'),
    ('M4–M6 · 24–29 December', 'Extend planned checks with Japan/India portability, one minor end-to-end generated-code change, simulation, ten-task benchmark and selected security/load/restore cases. Each result binds the exact candidate; unresolved mandatory failures block readiness.'),
    ('M7 · 30 December', 'Provide two manifests: platform and generated POC. Include reference architecture, pattern/connector guide, onboarding playbook, compliance/guardrail packs, cost/measurement record, threat/RAID records, evaluation reports and known limitations. Named receiving owner checks completeness.'),
    ('M8 · 31 December', 'MetLife performs clean build/setup, permitted access, diff/change workflow and backup/restore without vendor-only credentials. Record operator, package hashes, expected/actual outcomes and open items. A failed exercise is not an independent-operation pass.'),
    ('RAID and readiness', 'Use the ten existing risks in TDD-RISKS-1–2, adding owner/deputy, likelihood/impact, due date, status, mitigation and evidence links. POC-ready needs mandatory checks; pilot-ready additionally needs live integration/hardening; production-ready additionally needs operational approvals. The latter two are not delivered here.'),
])

add('DECISIONS', 'Outstanding approvals and evidence',
    'The following cannot be completed by writing documentation. Coordinating owners must obtain the actual decision or result; all entries below remain pending.', [
    ('Business / product · Agnisha, Priscilla', 'Approve cleaned Japan baseline, selected 58 cases and differences, simulation criteria, optional gates and time-to-build Yes/No. Record business agreement to the three product removals. Due before affected build/UAT; actual decision/date not recorded.'),
    ('Architecture · Calvin', 'Obtain named region/service owners; confirm market topology, hosting, approved stack, API routes, MetIQ deployments and quotas. Due before dependent activation. Exact endpoints, approved versions and sign-off remain unprovided.'),
    ('Technical · Bhagat', 'Obtain named Engineering/QA owners and protect benchmark/fixture sets. Implement and qualify pause/resume, adapters, migrations and runtime controls. Supply code/diff, commands, logs, results and defect/retest references for the release.'),
    ('Data / Compliance / Records', 'Coordinators obtain named local authorities and deputies, permitted fields, language/compliance packs, sensitive-data detector results and per-class retention/hold decisions. Technical proposals do not substitute for their approval.'),
    ('Delivery / receiving team', 'Confirm holiday staffing, review service targets, rates/cost allocation, support terms and independent MetLife operator. Collect deployment, rollback, restore, isolation and handover evidence before readiness/receipt.'),
    ('Case and evidence record', 'Stable ID, owner/deputy, requirement, due gate/date, candidate/fixture/config hashes, expected and actual result, status, reason, evidence link, defect, retest and decision. Never populate pass, actual performance, a person’s agreement or a sign-off date without supporting evidence.'),
    ('Closing a tracker item', 'Writing complete → owner reviews applicability → implementation/test evidence supplied if required → independent acceptance recorded. Scope exclusion → business/product acknowledges disposition. The reconciled tracker distinguishes these from the legacy all-implemented claim.'),
])

add('ALTERNATIVES', 'Japan reuse and delivery alternatives',
    'This is an evaluation framework, not an unsupported claim of superiority or a current vendor-feature benchmark. Compare the same scoped tasks using the approved MetLife tool configuration.', [
    ('Reuse Japan directly', 'Start from permitted Japan code, prompts, rules and tests after ownership, security, licence and business-rule review. Measure adaptation effort and coupling to local assumptions. Known scope differences include scoring, source semantics and mocked delivery; no blanket prohibition on reusing Japan assets.'),
    ('Existing engineering tools', 'Use the approved GitHub Copilot/coding-agent and GitHub Enterprise or MetLife repository setup as a benchmark option. Do not reduce the comparison to inline autocomplete. Measure end-to-end discovery, review, tests, changes and handover with the tooling actually enabled.'),
    ('AIAE platform', 'Evaluate the requested combined workflow: interviews/context, market configuration, generated application, configurable gates, frontend diff, sandbox delivery and independent ownership. Demonstrate these advantages against the same tasks; documented intention is not evidence of differentiation.'),
    ('TCO / lock-in method', 'Compare people hours × approved rates + licences + model/tool usage + compute/storage + integration, training, migration and support. Use equal evaluation period and scope. Assess source export, configuration portability, proprietary API dependencies and ability to operate without vendor credentials.'),
    ('Decision and evidence', 'Agnisha/Priscilla and Engineering review measured quality, effort, elapsed time and total cost, including failed attempts. Publish the option chosen and rationale. Prices, baseline hours and comparative results are pending; do not claim a quantified saving or product limitation from this table.'),
])

# Each row retains the original gap identity; none asserts an implementation result.
GAPS = {
1: ('Outcome triggers', 'RES-OUTCOMES RES-SIMULATION', 'Bhagat / QA', 'Approve replay triggers and timing; live outcome detection excluded.'),
2: ('Application capabilities', 'RES-CAPABILITIES', 'Priscilla / QA', 'Approve selected capabilities and execute mapped acceptance cases.'),
3: ('Borderline scope', 'RES-EXTENSION OOS-PRD-scope', 'Priscilla / Agnisha', 'Acknowledge current exclusions and disposition legacy examples.'),
4: ('Experiment design', 'RES-SIMULATION', 'Agnisha / QA', 'Approve and execute matched offline protocol; live experiment excluded.'),
5: ('Change classes', 'RES-REVIEWS', 'Priscilla', 'Approve classes, reviewers and review-time targets.'),
6: ('Platform self-improvement', 'OOS-PRD-scope RES-UPGRADES', 'Priscilla / Agnisha', 'Explicitly excluded; acknowledge scope disposition.'),
7: ('Deploy and verify', 'TDD-RELEASE RES-DELIVERY', 'Calvin / DevOps', 'Supply sandbox deployment/rollback evidence; production promotion excluded.'),
8: ('Pattern library', 'RES-REUSE', 'Calvin', 'Supply approved asset catalogue and adoption/revocation tests.'),
9: ('Japan parity', 'RES-JAPAN', 'Agnisha / QA', 'Approve J0 and record candidate parity results.'),
10: ('Baseline model', 'RES-JAPAN RES-MODELS', 'Calvin / Japan QA', 'Confirm original route or approve disclosed comparison exception.'),
11: ('Improvement validation', 'RES-SIMULATION RES-OCASES', 'Agnisha / QA', 'Record approved Japan replay results; live India outcomes excluded.'),
12: ('Application architecture', 'SAD-POC RES-APP-FLOW', 'Calvin', 'Review runtime contracts and verify generated candidate.'),
13: ('Tenancy cost', 'RES-REGIONAL TDD-COST', 'Calvin / Budget owner', 'Approve option, actual rates and market onboarding estimate.'),
14: ('Model availability', 'RES-MODELS', 'Calvin / MetIQ owner', 'Populate and test regional routes, fallbacks and outage handling.'),
15: ('Language surfaces', 'RES-DISCOVERY', 'Priscilla / local reviewers', 'Approve enabled language packs; broad language/SSO claim withdrawn.'),
16: ('Agent routing / cost', 'RES-MODELS', 'Bhagat', 'Populate model assignments, benchmark results and priced usage.'),
17: ('Tool extensibility', 'RES-CONNECTORS', 'Calvin / Bhagat', 'Approve protocol choice and qualify an independently added adapter.'),
18: ('LangGraph design', 'RES-UPGRADES', 'Bhagat', 'Approve checkpoint schema and prove bounded upgrade/resume.'),
19: ('Code generation', 'TDD-BENCHMARK RES-HARNESS', 'Bhagat / QA', 'Run ten protected tasks; retain first-pass, repair and effort evidence.'),
20: ('AI feature plan', 'RES-AI-PLAN', 'Bhagat / QA', 'Complete feature plan, golden results and independent review.'),
21: ('Compliance pack', 'RES-DATA', 'Local Compliance', 'Approve market rules and changed-content review authority.'),
22: ('NFR discovery', 'RES-DISCOVERY RES-ACCEPTANCE', 'Calvin / QA', 'Populate market workload/targets and execute qualification.'),
23: ('Synthetic data', 'RES-DISCOVERY RES-DATA', 'Data / QA', 'Qualify seeded locale fixtures and sensitive-data checks.'),
24: ('Integration testing', 'RES-CONNECTORS RES-DELIVERY', 'Bhagat / system owners', 'Prove mock contracts; live integration/hardening remains separate.'),
25: ('Review service levels', 'RES-REVIEWS', 'Delivery coordinator', 'Name deputies and approve response/effort planning assumptions.'),
26: ('Output readiness', 'RES-DELIVERY', 'Agnisha / QA', 'Record POC readiness; do not claim pilot/production qualification.'),
27: ('Outcome contract', 'RES-OUTCOMES', 'Bhagat / Data', 'Approve event schemas/attribution and test late/duplicate outcomes.'),
28: ('KPI catalogue', 'RES-METRICS', 'Agnisha / QA', 'Populate baseline/targets and reconcile exact-cohort results.'),
29: ('Runtime AI safety', 'RES-AI-PLAN RES-SAFETY', 'Security / QA', 'Prove sandbox draft safety; production monitoring excluded.'),
30: ('Segment disparity', 'RES-METRICS', 'Business / QA', 'Approve segments and review offline disparity/uncertainty results.'),
31: ('Data retention', 'RES-DATA TDD-RETENTION-CLASSES', 'Records / Privacy', 'Approve Japan/India class schedules and purge/restore proof.'),
32: ('Supply chain', 'TDD-RELEASE RES-SAFETY', 'DevSecOps', 'Supply SBOM, licence scans and signature/admission evidence.'),
33: ('Hosting', 'RES-STACK', 'Calvin / Platform', 'Approve AKS configuration or equivalent tested exception.'),
34: ('Application guardrails', 'SAD-POC-GUARDS RES-SAFETY', 'Business / QA', 'Approve rule values and pass all mandatory application checks.'),
35: ('Golden-path stack', 'RES-STACK', 'Calvin / Bhagat', 'Record approved exact versions and compatibility results.'),
36: ('Tracing', 'RES-STACK RES-OPERATIONS', 'Platform / Privacy', 'Approve destination, safe fields and trace qualification.'),
37: ('Optional tooling', 'RES-STACK', 'Calvin', 'Decide evaluation/retrieval tools; live feature-flag platform not assumed.'),
38: ('Scoring boundary', 'RES-CAPABILITIES OOS-PRD-scope', 'Priscilla / Agnisha', 'Approve supplied-score cases; calculation/training remains excluded.'),
39: ('Future extension', 'RES-EXTENSION', 'Calvin / Priscilla', 'Review extension contracts; future use cases need separate scope.'),
40: ('Third-market playbook', 'RES-EXTENSION', 'Calvin / market owner', 'Complete proposed paper walkthrough and record unsupported needs.'),
41: ('Platform change process', 'RES-UPGRADES', 'Bhagat / Platform', 'Approve human-maintained release and support responsibilities.'),
42: ('Engineering benefit', 'RES-ACCEPTANCE BRD-MEASUREMENT', 'Agnisha / Delivery', 'Approve comparable baseline/target and measure actual benefit.'),
43: ('Deliverables', 'RES-DELIVERY', 'Delivery coordinator', 'Populate artifact links, owners, due dates and receipt outcomes.'),
44: ('Additional roles', 'RES-ROLES', 'Priscilla / MetLife', 'Name local Compliance, Privacy, Marketing, Sales and Platform owners.'),
45: ('Market staffing', 'RES-ROLES', 'MetLife Delivery', 'Assign market-size roles/deputies and verify separation of duties.'),
46: ('Version compatibility', 'RES-UPGRADES', 'Bhagat / QA', 'Execute existing-solution requalification and reproducibility comparison.'),
47: ('December availability', 'RES-DELIVERY', 'Delivery coordinator', 'Confirm actual holiday/deputy coverage or revise planned gates.'),
48: ('India milestones', 'RES-ACCEPTANCE RES-DELIVERY', 'Priscilla / Delivery', 'Prove portability/minor change; live India pilot is not current scope.'),
49: ('RAID ownership', 'TDD-RISKS-1 TDD-RISKS-2 RES-DELIVERY', 'Delivery coordinator', 'Populate named owners, status, dates and mitigation evidence.'),
50: ('Agent cards', 'RES-MODELS', 'Bhagat', 'Complete each role’s versioned card and qualification results.'),
51: ('Statistical uncertainty', 'RES-SIMULATION RES-METRICS', 'QA / Business', 'Approve evidence sufficiency and verify inconclusive-result handling.'),
52: ('Agent responsibilities', 'RES-TESTS', 'Bhagat / QA', 'Assign named executors for content/data/performance/deployment/evaluation.'),
53: ('Guardrail tests', 'RES-SAFETY TDD-PROFILE', 'Security / QA', 'Execute each mapped control and boundary/red-team case.'),
54: ('Market PII packs', 'RES-DATA TDD-PRIVACY-PACKS', 'Data / Privacy', 'Approve recognisers and record Japan/India masking results.'),
55: ('Missing scenarios', 'RES-TESTS', 'QA', 'Run applicable F8–F12/negative cases; disposition excluded live cases.'),
56: ('Regional topology', 'RES-REGIONAL', 'Calvin / Platform', 'Approve region-to-market mapping and installation activation evidence.'),
57: ('O-case validation', 'RES-OCASES', 'QA / Business', 'Record all eight replay outcomes, limits and acceptance decisions.'),
58: ('Extended UAT', 'RES-TESTS', 'MetLife QA', 'Populate and execute security/resilience/load/locale/scope cases.'),
59: ('Alternatives / reuse', 'RES-ALTERNATIVES', 'Priscilla / Engineering', 'Run equal-scope comparison and populate TCO/reuse decision.'),
60: ('Glossary', 'GLOSSARY-1 GLOSSARY-2 GLOSSARY-3', 'Document owners', 'Requested domain glossary is present; verified by document inspection.'),
61: ('Blended solutions', 'RES-REUSE TDD-06', 'Bhagat / Engineering', 'Demonstrate custom extension, drift handling and cross-boundary tests.'),
62: ('Engineering tools', 'RES-DEPENDENCIES TDD-DELIVERY-ADAPTERS', 'Engineering / DevOps', 'Prove manual traceability and decide optional automated sync.'),
63: ('External tasks', 'RES-DEPENDENCIES', 'Delivery / service owners', 'Populate tickets and prove dependency-scoped hold/verified resume.'),
64: ('Automatic holds', 'RES-TRIGGERS', 'Bhagat / QA', 'Execute every trigger, notification and authorised resume case.'),
65: ('Manual pause / resume', 'RES-PAUSE', 'Bhagat / QA', 'Implement UI/API contract and prove stale/changed-input handling.'),
66: ('Scope decision rule', 'RES-EXTENSION OOS-PRD-removals', 'Priscilla / Agnisha', 'Acknowledge worked decisions and record removal business agreement.'),
67: ('Persona flows', 'RES-PERSONAS', 'Priscilla / Delivery', 'Validate role walkthroughs with assigned MetLife participants.'),
68: ('LLMOps / AgentOps', 'RES-OPERATIONS', 'Bhagat / Platform', 'Qualify sandbox registry/evaluation/incident process and operator handover.'),
69: ('Agent harness', 'RES-HARNESS', 'Bhagat / QA', 'Run benchmark and review engineer-controlled harness changes.'),
70: ('Platform success checklist', 'RES-ACCEPTANCE RES-DECISIONS', 'Calvin / QA', 'Approve targets; attach reference checklist and executed evidence.'),
}

def status(number):
    if number == 6:
        return 'OUT OF SCOPE / ACKNOWLEDGEMENT PENDING'
    if number == 60:
        return 'DOCUMENTED / VERIFIED BY INSPECTION'
    return 'DOCUMENTED / ACCEPTANCE EVIDENCE PENDING'

assert set(GAPS) == set(range(1, 71))
for start in range(1, 71, 10):
    index = (start - 1) // 10 + 1
    rows = []
    for number in range(start, start + 10):
        title, targets, owner, pending = GAPS[number]
        rows.append((f'GAP-{number:02} · {title}', f'{targets}. {owner}: {pending}'))
    add(f'REGISTER-{index}', f'Tracker disposition · {index} of 7',
        ('All rows are documented with acceptance evidence pending, except GAP-06 (excluded, acknowledgement pending) and GAP-60 (glossary verified by inspection). References link to the controlling specification.'
         if index == 1 else f'GAP-{start:02}–GAP-{start+9:02}. Status definitions are on RES-REGISTER-1; this continuation records owners, references and remaining proof.'), rows)
