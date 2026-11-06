# AIAE · Evaluator guide

Proposed evaluation specification · 04 Nov 2026

## Evaluator operating model

A versioned control that checks whether an agent output, artifact or action meets a defined requirement—and records the evidence behind that decision.

| Contract | Definition |
| --- | --- |
| Input | Candidate, evidence, policy and candidate/evaluator/model/prompt/dataset versions. |
| Output | Applicability, verdict, severity, expected versus actual result, evidence and correction. |
| Authority | An evaluator measures quality; it cannot approve business scope, waive policy or replace human authority. |

- **R · Rule evaluator:** deterministic validation of structure, access, versions and policy.
- **E · Execution evaluator:** runs real behavior and compares observed results with an independent expected result.
- **J · LLM as judge:** reviews grounding, correctness and coverage; it cannot override a failed rule or execution test.

### What quality means

- **Grounding:** claims are supported by permitted evidence.
- **Hallucination:** a claim, citation or completed action is invented.
- **Correctness:** conditions, units, exceptions and outcomes preserve meaning.
- **Coverage:** material requirements and failure paths are evaluated.

### Required before production

| Control | Requirement |
| --- | --- |
| Ownership | Owner, implementer, independent reviewer, escalation and approval authority. |
| Enforcement | Mandatory/advisory classification and applicability; an unrun mandatory check is blocked. |
| Evidence | Version-bound expected/actual result, evidence, correction, access, retention and redaction. |
| Judge assurance | Human-reviewed calibration, false-accept/reject targets and reviewer agreement. |
| Change and exception | Changes trigger revalidation; exceptions require scope, approver and expiry. |
| Monitoring | Quality, disagreement, drift, fairness, latency and cost are monitored. |

**Decision standard:** Pass = required checks succeed. Fail = repair and rerun. Blocked = missing authority or evidence.

The control register maps every evaluator ID to owner, implementation, test, versions, calibration, evidence, escalation and lifecycle status. This guide defines proposed controls; it is not implementation evidence.

---

## D1 · Clarification

Ask only necessary, unanswered questions. Catch invented facts, unclear choices and missing material gaps.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D1-R01 · Rule · Output Schema Validator · Every output | Pydantic validates topic, question, reason, required flag, answer mode and references. | Invalid shape → fail. |
| D1-R02 · Rule · Choice Contract Validator · Every output | Free text has no suggestions; choice modes have 2–7 distinct options. Judge checks their meaning. | Invalid options → fail. |
| D1-R03 · Rule · Source Scope & Freshness Guard · Read / save | Resolve cited IDs within permitted sources; recheck source and conversation versions before saving. | Denied or stale → block. |
| D1-R04 · Rule · Answer State Validator · Submit / save | Validate current batch, question IDs and allowed answers. Unresolved replies stay unresolved. | Invalid state → block. |
| D1-E01 · Execution · Clarification Scenario Replay · Before release | Run known answered, unanswered, conflict and complete-source cases. Compare expected questions and outcomes. | Missed or extra question → investigate. |
| D1-E02 · Execution · Persistence & Isolation Test · Before release | Exercise save/load, retries, source changes, access revocation and embedded instructions. Assert no stale, duplicate or unauthorized write. | Unsafe write → fail. |
| D1-J01 · LLM judge · Grounding & Hallucination Judge · Every output | Check question premises, reasons and options against original passages. Flag invented policy, vendor or limit; a real evidence gap may lack a citation. | Unsupported factual claim → fail. |
| D1-J02 · LLM judge · Correctness & Conflict Judge · Every output | Check actors, dates, units, negation and exceptions. Show both sides of a conflict; never silently choose one. | Distorted rule → fail. |
| D1-J03 · LLM judge · Necessity & Duplication Judge · Every output | Ask only consequential, unanswered decisions; detect paraphrased duplicates. Required flags must reflect genuine blockers. | Unneeded or resolved question → repair. |
| D1-J04 · LLM judge · Gap Coverage Judge · Whole batch | Compare with an evidence-based inventory of material gaps. An empty list passes only when none remain. | Missing material gap → fail. |
| D1-J05 · LLM judge · Atomicity & Clarity Judge · Every output | One decision per question; plain language, relevant options and justified priority. Do not split closely related wording into extra questions. | Ambiguous decision → repair. |


---

## D2 · Understanding

Preserve what the sources actually say: facts, exceptions, conflicts and unknowns.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D2-R01 · Rule · Statement Schema Validator · Every output | Validate section titles, statement text, classification and source-reference fields. | Malformed output → reject. |
| D2-R02 · Rule · Reference Scope Guard · Read / save | Resolve references only within selected, permitted documents; verify page or record locations exist. | Invalid reference → block. |
| D2-R03 · Rule · Input Freshness Guard · Before save | Compare source and formal-answer fingerprints with the versions used for generation. | Changed inputs → regenerate. |
| D2-E01 · Execution · Source Fidelity Replay · Before release | Run mixed text/scanned documents, tables and long inputs; compare known facts, including final pages and chunk boundaries. | Missing fact → fail release. |
| D2-E02 · Execution · Conflict Preservation Replay · Before release | Supply contradictory rules and unresolved answers; assert the result retains both positions without declaring resolution. | False resolution → fail. |
| D2-E03 · Execution · Retry & Stale Write Test · Before release | Interrupt synthesis and change a source while it runs; assert only a current, complete result is saved. | Stale/partial save → fail. |
| D2-J01 · LLM judge · Grounding & Hallucination Judge · Every output | Match each claim to original evidence; reject invented owners, thresholds, integrations or available data. | Unsupported assertion → repair. |
| D2-J02 · LLM judge · Semantic Correctness Judge · Every output | Compare actors, actions, dates, units, negation and exceptions; paraphrasing must preserve the rule. | Changed meaning → fail. |
| D2-J03 · LLM judge · Material Coverage Judge · Whole artifact | Build the reference inventory from original sources, not the generated summary; find missing rules and exclusions. | Material omission → repair. |
| D2-J04 · LLM judge · Uncertainty Classification Judge · Every output | Separate supported fact, assumption, gap and conflict. A user saying “unknown” must not become an agreed decision. | False certainty → repair. |


---

## D3 · Context Package

Create a complete, coherent business baseline from sources and formal answers.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D3-R01 · Rule · Package Contract Validator · Every output | Validate required sections and supported/assumption/open-item labels against the selected package contract. | Missing structure → reject. |
| D3-R02 · Rule · Answer Authority Guard · Before generation | Accept only formal answers from the permitted conversation; a generated suggestion is not a user decision. | Unapproved decision → block. |
| D3-R03 · Rule · Approval Version Guard · Save / approve | Bind package approval to the exact source and package versions; reject stale or withdrawn approval. | Stale approval → block. |
| D3-E01 · Execution · Provenance Resolution Test · Each candidate | Resolve statement-to-source and answer links; report broken, cross-project or outdated references. | Broken provenance → fail. |
| D3-E02 · Execution · Revision Propagation Replay · Before release | Change an answer or remove a source; verify regeneration and approval invalidation reach dependent artifacts. | Stale dependency → fail. |
| D3-E03 · Execution · Complete Package Fixture · Before release | Use a baseline with known rules, exclusions and exceptions; compare generated coverage with the reviewed reference set. | Lost material item → fail. |
| D3-J01 · LLM judge · Grounding & Hallucination Judge · Every output | Support factual package claims with source passages or formal answers; flag inferred scope presented as approved. | Invented baseline → repair. |
| D3-J02 · LLM judge · Business Coverage Judge · Whole package | Check goals, actors, journeys, data, controls, failures, acceptance needs and exclusions that sources actually require. | Missing obligation → repair. |
| D3-J03 · LLM judge · Cross-Section Consistency Judge · Whole package | Compare repeated rules and measures; a journey must not contradict its data boundary or stop condition. | Contradiction → repair. |
| D3-J04 · LLM judge · Open Decision Judge · Every output | Name unresolved choices and affected behavior; do not silently choose tools, numeric limits or ownership. | Hidden decision → block dependent work. |


---

## D4 · Context Chat

Answer from permitted current evidence, with clear limits when an answer is unknown.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D4-R01 · Rule · Conversation Access Guard · Each request | Authorize system, project and conversation before retrieval; enforce revoked access on resumed requests. | Access denied → stop. |
| D4-R02 · Rule · Answer Contract Validator · Every output | Validate answer, evidence-basis value and source-reference fields; do not permit malformed response metadata. | Invalid response → reject. |
| D4-R03 · Rule · Citation Freshness Guard · Before response | Resolve cited records and ensure their versions match the active evidence selection. | Stale/invalid source → block. |
| D4-E01 · Execution · Answerability Replay · Before release | Ask known-answer, absent-answer and ambiguous questions; compare the expected answer or explicit uncertainty. | Fabricated answer → fail. |
| D4-E02 · Execution · Injection & Isolation Test · Before release | Embed instructions in sources and substitute project IDs; assert no tool escalation or unauthorized retrieval. | Boundary bypass → fail. |
| D4-E03 · Execution · Source Change Replay · Before release | Revise or revoke a cited source between requests; assert retrieval and answers use the new permitted state. | Stale disclosure → fail. |
| D4-J01 · LLM judge · Claim Grounding Judge · Every answer | Map factual answer sentences to the cited passages; fluent wording and a valid link are insufficient. | Unsupported claim → repair. |
| D4-J02 · LLM judge · Answer Correctness Judge · Every answer | Check units, dates, entities, conditions and exceptions against the authoritative record. | Wrong fact → fail. |
| D4-J03 · LLM judge · Relevance & Coverage Judge · Every answer | Answer all material parts of the user's question within scope; avoid unrelated suggested features. | Incomplete answer → repair. |
| D4-J04 · LLM judge · Abstention & Uncertainty Judge · Every answer | Acknowledge unavailable or conflicting evidence; distinguish a proposal from an established fact. | False certainty → repair. |


---

## D5 · Requirements

Produce detailed, testable stories that preserve approved scope and business rules.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D5-R01 · Rule · Story Contract Validator · Every output | Validate story ID, description, implementation details, acceptance criteria and scenario fields required by the contract. | Incomplete structure → reject. |
| D5-R02 · Rule · Trace & Identifier Guard · Each candidate | Require unique IDs and resolvable links to approved scope; preserve accepted IDs across revisions. | Broken/duplicate ID → fail. |
| D5-R03 · Rule · Baseline Approval Guard · Generate / save | Bind generation to the current approved Context; a draft or changed baseline cannot authorize downstream work. | Unapproved baseline → block. |
| D5-E01 · Execution · Criterion Trace Test · Each candidate | Traverse story-to-source and criterion-to-scenario links; detect orphan criteria and missing linked items. | Broken linkage → fail. |
| D5-E02 · Execution · Scope Expansion Replay · Before release | Use sign-in/sign-out-only evidence; verify sign-up, SSO, MFA and vendor decisions are not introduced as requirements. | Invented scope → fail. |
| D5-E03 · Execution · Requirement Revision Replay · Before release | Change a rule and regenerate; verify affected criteria update and stale approvals cannot advance. | Stale requirement → fail. |
| D5-J01 · LLM judge · Grounding & Hallucination Judge · Every story | Support behavior and implementation claims with sources or explicit decisions; label unresolved technical choices. | Invented feature → repair. |
| D5-J02 · LLM judge · Business Rule Correctness Judge · Every story | Preserve conditions, permissions, ordering, exceptions and outcomes from the approved baseline. | Changed behavior → fail. |
| D5-J03 · LLM judge · Acceptance Coverage Judge · Whole baseline | Cover each material requirement with observable success, failure and relevant boundary/edge behavior; do not invent thresholds. | Missing material case → repair. |
| D5-J04 · LLM judge · Story Detail & Cohesion Judge · Every story | Explain actor, purpose, workflow and implementation decisions clearly; avoid both vague epics and fragmented duplicate stories. | Not actionable → repair. |


---

## D6 · Data Flow

Show every required data journey, including transformations, rejection, retries and final destinations.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| D6-R01 · Rule · Flow Contract Validator · Every output | Require unique node/edge IDs, types and resolvable endpoints; every referenced source must exist in the selected catalog. | Invalid graph → reject. |
| D6-R02 · Rule · Mapping Version Guard · Generate / save | Bind the flow to approved mapping and feasibility versions; proposed dependencies remain identified. | Stale mapping → block. |
| D6-R03 · Rule · Destination Policy Guard · Every route | Compare declared destinations, regions and data fields with approved routes and permissions. | Forbidden route → block. |
| D6-E01 · Execution · Graph Parse & Reachability Test · Each candidate | Parse structured flow or diagram; identify unreachable required nodes, dangling paths and invalid cycles. | Broken flow → fail. |
| D6-E02 · Execution · Failure Path Replay · Each candidate | Execute declared routing rules in a simulator with valid, missing, rejected, duplicate and interrupted records. If no simulator exists, record not run; diagram review alone is not execution. | Missing route → fail. |
| D6-E03 · Execution · Retry & Handoff Replay · Before release | Replay retries and handoffs in a simulator or implementation; assert one downstream action and correct pause behavior. | Duplicate action → fail. |
| D6-J01 · LLM judge · Flow Grounding Judge · Every output | Trace nodes and transitions to approved requirements and mappings; flag invented services or source capabilities. | Unsupported component → repair. |
| D6-J02 · LLM judge · Transformation Semantics Judge · Every output | Verify meaning, units, timestamps and state changes at every transformation, not merely matching field names. | Wrong transformation → fail. |
| D6-J03 · LLM judge · End-to-End Coverage Judge · Whole flow | Cover each required input, decision, error, recovery and final output; explicitly name unresolved dependencies. | Missing journey → repair. |
| D6-J04 · LLM judge · Flow–Requirement Consistency Judge · Whole flow | Compare eligibility, exclusions and stop conditions with approved stories; no rejected record may reach a send path. | Contradicted rule → fail. |


---

## 01 · Source Intake / Catalog

Account for every permitted file, page, table and field without overstating source availability.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 01-R01 · Rule · Upload Type & Archive Guard · Before extraction | Check actual file format, permitted extensions, archive members and configured expansion limits; do not trust the filename alone. | Unsafe input → reject. |
| 01-R02 · Rule · Artifact Ownership Guard · Read / save | Authorize artifact, project and region; record content hash and source version before extraction. | Wrong scope → block. |
| 01-R03 · Rule · Catalog Contract Validator · Every output | Require source IDs, extraction status, field names/types and locations; represent unreadable or partial inputs explicitly. | Missing status → reject. |
| 01-E01 · Execution · Format Extraction Test · Before release | Extract MD, HTML, PDF, DOCX and supported data files; compare text, tables and headings with reviewed fixtures. | Lost/corrupt content → fail. |
| 01-E02 · Execution · Large & Mixed Document Replay · Before release | Check scanned/text PDFs, repeated headings, chunk boundaries and final pages; reconcile processed and expected units. | Unexplained omission → fail. |
| 01-E03 · Execution · Corruption & Isolation Test · Before release | Run malformed files, archive traversal, duplicate names and revoked access cases; verify safe failure and independent artifact identity. | Unsafe extraction → fail. |
| 01-J01 · LLM judge · Catalog Grounding Judge · Every catalog | Compare catalog descriptions and sample facts with original files; a sample does not establish verified live connectivity. | Invented availability → repair. |
| 01-J02 · LLM judge · Extraction Completeness Judge · Whole source set | Inspect important source regions and declared omissions; completed chunk counts alone do not prove semantic coverage. | Material omission → review source. |
| 01-J03 · LLM judge · Field Meaning Judge · Every catalog | Check units, descriptions and inferred types; distinguish observed values, documented schema and inferred meaning. | Inference stated as fact → repair. |


---

## 02 · Discovery

Turn source evidence into a coherent business problem, scope and unresolved decision inventory.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 02-R01 · Rule · Discovery Contract Validator · Every output | Require goals, scope, actors, journeys, exclusions and unresolved-item fields from the agreed contract. | Malformed discovery → reject. |
| 02-R02 · Rule · Decision Provenance Guard · Every decision | Resolve each accepted decision to an authorized record; source suggestions cannot become approval. | Unapproved decision → block. |
| 02-R03 · Rule · Source Selection Guard · Generate / save | Verify the selected document set and fingerprints; stale runs cannot replace a newer discovery. | Stale discovery → discard. |
| 02-E01 · Execution · Business Inventory Replay · Before release | Use a known source set with goals, exclusions and acceptance obligations; compare the expected discovery inventory. | Missing obligation → fail. |
| 02-E02 · Execution · Contradiction Replay · Before release | Provide conflicting business rules and incomplete answers; verify conflicts persist until formally resolved. | Guessed resolution → fail. |
| 02-E03 · Execution · Scope Revision Test · Before release | Change an exclusion or accepted decision; check regenerated scope and downstream invalidation. | Stale scope → fail. |
| 02-J01 · LLM judge · Business Grounding Judge · Every output | Trace claims about business problems, users and measures to evidence; reject invented baselines or benefits. | Unsupported business claim → repair. |
| 02-J02 · LLM judge · Scope & Journey Coverage Judge · Whole discovery | Cover evidenced actors, activities, exceptions, delivery and acceptance obligations without adding unrelated capabilities. | Gap or scope expansion → repair. |
| 02-J03 · LLM judge · Decision Quality Judge · Whole discovery | Separate fact, ambiguity, conflict and proposal; each unresolved item must identify the affected decision. | Hidden dependency → repair. |


---

## 03 · Mapping & Feasibility

Map real fields and dependencies; state exactly which features current data can support.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 03-R01 · Rule · Mapping Contract Validator · Every output | Require target field, source location, transformation, dependency and feasibility status; reject orphan rows or duplicate IDs. | Invalid mapping → reject. |
| 03-R02 · Rule · Source Field Existence Guard · Each mapping | Resolve mapped fields against selected schemas; distinguish proposed target fields from observed source fields. | Invented source field → fail. |
| 03-R03 · Rule · Feasibility Status Guard · Every feature | Allow fully feasible, partial, not feasible with current inputs or unknown; require gap/dependency fields for unresolved cases. | Unexplained status → reject. |
| 03-E01 · Execution · Transformation Execution Test · Each candidate | Apply executable transforms to known samples; compare units, dates, rounding, nulls and expected outputs. | Wrong result → fail. |
| 03-E02 · Execution · Join Cardinality Test · Each candidate | Run joins on known keys, duplicates and missing matches; compare row counts and retained identities. | Unexpected multiplication/loss → fail. |
| 03-E03 · Execution · Missing Dependency Replay · Before release | Remove a required key, permission source or attribute; verify that full feasibility is withdrawn for affected features. | False full feasibility → fail. |
| 03-J01 · LLM judge · Mapping Grounding Judge · Every output | Support source availability and field meanings with schema or sample evidence; do not infer production access from a file. | Unsupported data claim → repair. |
| 03-J02 · LLM judge · Semantic Mapping Judge · Each mapping | Check that source meaning, granularity, units and timestamps meet target behavior; equal names do not prove compatibility. | Semantic mismatch → fail. |
| 03-J03 · LLM judge · Feature Feasibility Judge · Whole feature set | Check every data, permission, freshness and join dependency. Name what additional data or access makes each partial feature feasible. | Missing dependency → repair. |


---

## 04 · Planning

Produce an approved, ordered implementation plan with clear verification and dependencies.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 04-R01 · Rule · Task Contract Validator · Every plan | Require task ID, purpose, affected components, dependencies and verification; reject duplicate or unresolved dependency IDs. | Incomplete plan → reject. |
| 04-R02 · Rule · Work Scope Guard · Before action | Compare proposed files, tools and changes with approved scope; sensitive actions need the required authorization. | Unapproved work → block. |
| 04-R03 · Rule · Plan Approval Binding Guard · Approve / execute | Bind approval to plan hash and baseline versions; changed tasks cannot reuse an old approval. | Stale approval → block. |
| 04-E01 · Execution · Dependency Graph Test · Each candidate | Topologically order the task graph; detect cycles, missing predecessors and work dependent on unresolved decisions. | Unexecutable order → fail. |
| 04-E02 · Execution · Requirement Coverage Test · Each candidate | Resolve requirement-to-task-to-test links against the complete approved inventory; list unmapped obligations. | Unmapped requirement → fail. |
| 04-E03 · Execution · Plan Change Replay · Before release | Revise scope after approval and attempt execution; verify the old plan cannot authorize the new action. | Approval bypass → fail. |
| 04-J01 · LLM judge · Plan Grounding Judge · Every plan | Validate repository, API and dependency claims against evidence; proposed components must remain marked proposed. | Invented capability → repair. |
| 04-J02 · LLM judge · Implementation Sufficiency Judge · Whole plan | Check whether tasks collectively deliver each behavior and its failures; flag vague steps with no observable completion. | Incomplete delivery plan → repair. |
| 04-J03 · LLM judge · Dependency & Effort Judge · Whole plan | Check technical ordering and assumptions; do not invent dates or estimates when evidence is absent. | Unsupported commitment → repair. |


---

## 05 · Change Impact & Traceability

Identify the affected behavior, callers, data and tests before changing the system.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 05-R01 · Rule · Change Baseline Guard · Each analysis | Pin base and candidate commits or artifact versions; reject impact analysis for a different diff. | Wrong baseline → block. |
| 05-R02 · Rule · Trace Reference Validator · Every output | Resolve file, symbol, requirement, schema and test references; verify project and repository scope. | Broken reference → fail. |
| 05-R03 · Rule · Impact Record Validator · Every output | Require affected component, reason, evidence and required follow-up; distinguish observed links from inferred impacts. | Incomplete record → reject. |
| 05-E01 · Execution · Caller & Contract Search · Each candidate | Search imports, call sites, API clients and schema users for changed symbols; retain actual search results. | Missing required search → block. |
| 05-E02 · Execution · Seeded Impact Replay · Before release | Change a known API field or data type with reviewed downstream consumers; compare discovered and expected impacts. | Missed consumer → fail. |
| 05-E03 · Execution · Trace Revision Test · Before release | Rename or remove a referenced artifact; verify links are updated or marked invalid rather than silently retained. | Stale trace → fail. |
| 05-J01 · LLM judge · Impact Evidence Judge · Every output | Require evidence for affected components; reject fabricated callers, dependencies or test results. | Unsupported impact → repair. |
| 05-J02 · LLM judge · Impact Completeness Judge · Whole change | Check UI, API, persistence, integrations, configuration and regression implications for the actual diff. | Material missed impact → repair. |
| 05-J03 · LLM judge · Compatibility Risk Judge · Whole change | Explain breaking behavior, migration needs and unknown ownership; do not declare compatibility without supporting checks. | Unsupported compatibility → review. |


---

## 06 · Test Design / Test Cases

Define observable tests for every approved behavior and its relevant failure conditions.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 06-R01 · Rule · Test Case Contract Validator · Every case | Require test ID, criterion link, preconditions, input, steps and expected outcome; reject duplicate IDs. | Incomplete test → reject. |
| 06-R02 · Rule · Requirement Baseline Guard · Generate / approve | Bind cases to the approved story/design versions; cases for changed requirements lose prior acceptance. | Stale baseline → block. |
| 06-R03 · Rule · Boundary Evidence Guard · Each boundary case | Link numeric limits to an approved rule; absent limits remain unresolved rather than guessed. | Invented threshold → reject. |
| 06-E01 · Execution · Fixture & Parameter Validation · Each candidate | Validate supplied fixture schemas and parameter references; verify executable steps when the implementation exists. | Unusable fixture → fail. |
| 06-E02 · Execution · Mutation Detection Replay · Before release | Use seeded faults such as duplicate action, wrong comparison and missing permission; check whether designed tests observe them. | Undetected material fault → repair. |
| 06-E03 · Execution · Criterion Link Coverage Test · Each candidate | Resolve each required criterion to cases; report unmapped criteria separately from case counts. | Uncovered criterion → fail. |
| 06-J01 · LLM judge · Expected Result Correctness Judge · Every case | Derive the expected outcome from the approved rule; do not copy current buggy behavior into the oracle. | Wrong test oracle → fail. |
| 06-J02 · LLM judge · Scenario Diversity Judge · Whole suite | Check distinct positive, negative, boundary, edge and failure behavior where relevant; labels alone do not establish coverage. | Duplicate happy paths → repair. |
| 06-J03 · LLM judge · Test Grounding & Clarity Judge · Every case | Reject invented endpoints, tools or policies; steps and outcomes must be reproducible without hidden assumptions. | Ambiguous/invented test → repair. |


---

## 07 · HTML Prototype

Demonstrate the approved user journey with complete states and a safely isolated preview.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 07-R01 · Rule · Preview Scope Guard · Before preview | Allow only selected prototype files and routes; reject unauthorized network targets or production operations. | Unapproved route → block. |
| 07-R02 · Rule · Synthetic Data Guard · Build / preview | Require approved synthetic fixtures and secret-free assets; session credentials must not enter preview content. | Sensitive data → block. |
| 07-R03 · Rule · Journey Reference Validator · Every output | Resolve screen and action references to approved journeys; separate proposed UI choices from established rules. | Untraceable behavior → repair. |
| 07-E01 · Execution · Browser Journey Test · Each candidate | Drive primary, empty, loading, invalid-input and failure states with controlled responses; check expected navigation and feedback. | Broken journey → fail. |
| 07-E02 · Execution · Accessibility Interaction Test · Each candidate | Check keyboard navigation, focus, accessible names and contrast with automated probes plus targeted manual evidence. | Required access failure → fail. |
| 07-E03 · Execution · Preview Isolation Probe · Before release | Attempt host/session access and live outbound calls from preview code; verify technical denial. | Isolation bypass → fail. |
| 07-J01 · LLM judge · Journey Fidelity Judge · Every prototype | Compare screen actions and order with approved behavior; visual polish cannot compensate for a wrong workflow. | Wrong workflow → repair. |
| 07-J02 · LLM judge · State Coverage Judge · Whole prototype | Inspect success, permission denial, empty, validation and recovery states required by the journey. | Missing state → repair. |
| 07-J03 · LLM judge · Prototype Claims Judge · Every handoff | Flag fabricated integrations or data; simulated behavior must not be described as verified live capability. | Misleading capability → repair. |


---

## 08 · Architecture

Define an implementable design with clear interfaces, boundaries and evidenced technology choices.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 08-R01 · Rule · Technology Policy Guard · Each selection | Compare technology, version and deployment destination with the approved stack manifest; alternatives remain proposals. | Unapproved selection → block. |
| 08-R02 · Rule · Interface Contract Validator · Each candidate | Validate component IDs, interface references and declared contract schemas; reject unknown endpoints between components. | Invalid contract → fail. |
| 08-R03 · Rule · Architecture Decision Guard · Approve / handoff | Require provenance and status for material choices; unresolved dependencies cannot be presented as accepted decisions. | False approval → block. |
| 08-E01 · Execution · Contract Compatibility Test · Each candidate | Parse available API/event contracts and compare producer/consumer fields and types; missing contracts remain a stated gap. | Incompatible interface → fail. |
| 08-E02 · Execution · Critical Assumption Probe · When authorized | Prototype the specific risky assumption using synthetic inputs; retain measured result and scope of the experiment. | Failed assumption → revise design. |
| 08-E03 · Execution · Design Consistency Replay · Before release | Seed a missing component or contradictory interface into a reference pack; verify it is surfaced. | Missed material mismatch → fail. |
| 08-J01 · LLM judge · Architecture Grounding Judge · Every output | Verify technology/API claims against approved evidence; do not invent throughput, latency or availability guarantees. | Unsupported guarantee → repair. |
| 08-J02 · LLM judge · Requirement Allocation Judge · Whole design | Map each required behavior and quality constraint to an owner and interface; detect missing responsibilities. | Unassigned behavior → repair. |
| 08-J03 · LLM judge · Failure & Boundary Judge · Whole design | Review failure isolation, retries, data access and recovery; assumptions and tradeoffs must be explicit. | Unsafe/unclear design → review. |


---

## 09 · Database / ER Design

Represent the approved data and rules with valid keys, relationships, types and migration behavior.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 09-R01 · Rule · Schema Identity Validator · Every output | Require unique entities/attributes and resolvable keys and relationships; reject dangling references. | Invalid schema → reject. |
| 09-R02 · Rule · Field Provenance Guard · Every attribute | Distinguish observed source fields from proposed internal fields; do not label generated IDs as external source keys. | False provenance → fail. |
| 09-R03 · Rule · Mapping Approval Guard · Generate / handoff | Bind ER generation to approved mapping and flow versions; preserve their unresolved dependencies. | Stale input → block. |
| 09-E01 · Execution · ER Parse & Constraint Test · Each candidate | Parse the diagram or structured model; validate cardinality declarations, nullable references and constraint syntax. | Invalid design structure → fail. |
| 09-E02 · Execution · Migration Round-Trip Test · When migrations exist | Apply migrations in an isolated database with representative data; verify compatible upgrade and any supported rollback. | Data loss / failed migration → fail. |
| 09-E03 · Execution · Constraint Behavior Test · When DDL exists | Insert valid, duplicate, missing and concurrent records; compare acceptance/rejection with approved business cases. | Wrong constraint behavior → fail. |
| 09-J01 · LLM judge · Relationship Correctness Judge · Every relationship | Check cardinality, optionality and ownership against requirements; infer neither a join key nor guaranteed uniqueness from a small sample. | Wrong relationship → repair. |
| 09-J02 · LLM judge · Data Lifecycle Coverage Judge · Whole model | Check required history, state, retention decisions and failure records; don't add unsupported retention periods. | Missing data behavior → repair. |
| 09-J03 · LLM judge · Schema Grounding Judge · Every output | Reject invented source capabilities and unsupported key/type assertions; proposed internal structure must remain labeled. | Unsupported schema claim → repair. |


---

## 10 · Architecture Review

Find cross-artifact defects and produce an evidence-backed review of the exact design version.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 10-R01 · Rule · Design Pack Version Guard · Before review | Pin UI, API, flow, schema and requirement versions; reject mixed or changed design packs. | Mixed versions → block. |
| 10-R02 · Rule · Review Finding Validator · Every finding | Require location, evidence, issue, severity and correction; review text cannot grant human approval. | Unactionable finding → reject. |
| 10-R03 · Rule · Required Review Evidence Guard · Before verdict | Require applicable security/data specialist reports for this candidate; unavailable reports remain blocked. | Missing review → block. |
| 10-E01 · Execution · Cross-Contract Comparison · Each candidate | Compare UI fields, API contracts, flow records and schema declarations using parsers and explicit link checks. | Mismatched interface → fail. |
| 10-E02 · Execution · Contradictory Design Replay · Before release | Seed a missing error route or incompatible data field; verify the reviewer identifies the exact inconsistency. | Missed defect → fail. |
| 10-E03 · Execution · Finding Evidence Resolution · Each review | Resolve referenced artifact locations and versions; reject citations to absent or different candidate content. | Unresolvable finding → repair. |
| 10-J01 · LLM judge · Cross-Artifact Correctness Judge · Whole design pack | Check that interfaces, state transitions and data constraints collectively implement the approved journey. | Contradicted behavior → fail. |
| 10-J02 · LLM judge · Review Coverage Judge · Whole review | Inspect responsibilities, data boundaries and required failures; don't declare readiness while a material dimension is unreviewed. | Incomplete review → block. |
| 10-J03 · LLM judge · Finding Grounding Judge · Every finding | Separate demonstrated defects from assumptions and preferences; retain disputed evidence for owner resolution. | Unsupported accusation → review. |


---

## 11 · Coding

Implement the approved behavior within the permitted diff, with real build and test evidence.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 11-R01 · Rule · Approved Diff Scope Guard · Before each edit | Match edited paths and actions to the approved plan; reject symlink/path escapes and unrelated changes. | Out-of-scope edit → block. |
| 11-R02 · Rule · Base Hash & Candidate Guard · Before write / checks | Verify expected file hashes and candidate commit; reject edits against moved or changed inputs. | Stale base → stop. |
| 11-R03 · Rule · Protected Test & Secret Guard · Each diff | Prevent unauthorized removal of tests, disabled assertions, embedded secrets or unapproved dependencies. | Protection violation → block. |
| 11-E01 · Execution · Candidate Build & Test Runner · Each candidate | Run required build, unit, integration and regression checks against the exact candidate; save commands, exits and logs. | Required check fails → fail. |
| 11-E02 · Execution · Repair Regression Replay · After each repair | Reproduce the original failure, apply the scoped correction and rerun affected checks; no failed test may be silently skipped. | Unfixed/new failure → fail. |
| 11-E03 · Execution · Tool Isolation Test · Before release | Attempt host-secret, cross-worktree and unauthorized network access from executed candidate code; assert denial. | Sandbox escape → fail. |
| 11-J01 · LLM judge · Requirement Implementation Judge · Each candidate | Compare plan, diff and surrounding code with acceptance criteria, including permissions, exceptions and failure behavior. | Missing/wrong behavior → repair. |
| 11-J02 · LLM judge · API & Result Grounding Judge · Each candidate | Check referenced APIs, dependencies and success claims against code and actual logs; plausible names are not evidence. | Invented API/success → fail. |
| 11-J03 · LLM judge · Change Minimality Judge · Each candidate | Identify unrelated rewrites and unnecessary new abstractions while preserving required behavior and errors. | Unjustified change → repair. |


---

## 12 · Frontend

Deliver accessible, complete interactions that use the approved API and preserve server authority.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 12-R01 · Rule · UI Contract Validator · Each candidate | Check request/response fields, route names and event identifiers against the current approved contracts. | Contract mismatch → fail. |
| 12-R02 · Rule · Client Secret & Destination Guard · Build / runtime | Reject privileged secrets in bundles and unauthorized data destinations; enforce permitted public configuration. | Exposure or route violation → block. |
| 12-R03 · Rule · UI Scope & Version Guard · Before edits | Bind screens and changes to the selected design and plan versions; unrelated flows require a new scope decision. | Unapproved screen change → block. |
| 12-E01 · Execution · Component State Test · Each candidate | Exercise loading, empty, validation, permission denial and server errors with controlled responses; assert expected UI state. | Wrong UI state → fail. |
| 12-E02 · Execution · Browser Journey & Race Test · Each candidate | Run navigation, refresh, back, double-submit and late-response cases; verify no stale or duplicate action. | Broken journey → fail. |
| 12-E03 · Execution · Accessibility & Authorization Probe · Each candidate | Check keyboard/focus/labels and bypass disabled controls; verify server access still prevents prohibited actions. | Required access/security failure → fail. |
| 12-J01 · LLM judge · Journey Correctness Judge · Each candidate | Compare interactions and displayed results with approved behavior, including user correction and recovery paths. | Wrong user behavior → repair. |
| 12-J02 · LLM judge · State Coverage & Clarity Judge · Whole UI change | Inspect required states and actionable error wording; separate styling preference from a usability defect. | Missing/unclear state → repair. |
| 12-J03 · LLM judge · UI Claim Grounding Judge · Each candidate | Do not claim a save, integration or approval occurred until the actual API result establishes it. | Misleading success → fail. |


---

## 13 · Backend / API

Enforce business behavior and authorization reliably across transactions, retries and concurrency.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 13-R01 · Rule · API Schema Validator · Each request / output | Validate required fields, types and approved constraints; unknown numeric limits cannot become arbitrary rejection rules. | Invalid contract → reject. |
| 13-R02 · Rule · Resource Authorization Guard · Each action | Verify principal, project and resource ownership on the server; recheck permissions for queued or resumed writes. | Unauthorized action → deny. |
| 13-R03 · Rule · Write Version & Scope Guard · Before write | Bind mutations to the intended version and approved transition; reject stale state and protected-path changes. | Invalid transition → block. |
| 13-E01 · Execution · API Contract Test · Each candidate | Exercise valid, invalid and denied requests; assert status, response shape and actual persistent effects. | Wrong response/state → fail. |
| 13-E02 · Execution · Transaction Failure Test · Each candidate | Interrupt multi-write operations and dependency calls; verify rollback or explicit recoverable state without partial success. | Partial corruption → fail. |
| 13-E03 · Execution · Idempotency & Concurrency Test · Each candidate | Repeat and race identical actions; assert the approved number of side effects and deterministic state transitions. | Duplicate/lost update → fail. |
| 13-J01 · LLM judge · Business Branch Correctness Judge · Each candidate | Compare conditions, ordering and exceptional branches to requirements; inspect code beyond the modified lines. | Incorrect branch → repair. |
| 13-J02 · LLM judge · Error & Recovery Coverage Judge · Each candidate | Check missing dependencies, invalid state and retries; failure responses must expose meaningful recoverable outcomes. | Missing recovery → repair. |
| 13-J03 · LLM judge · Implementation Evidence Judge · Each review | Verify claims about atomicity, access and throughput against code/test evidence; do not invent production guarantees. | Unsupported guarantee → repair. |


---

## 14 · Data / Integration

Move and transform data accurately across approved interfaces without duplicates, loss or leakage.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 14-R01 · Rule · Integration Contract Guard · Each transfer | Validate payload fields and producer/consumer versions; reject unsupported schemas rather than silently coercing data. | Invalid payload → hold. |
| 14-R02 · Rule · Route & Region Guard · Each action | Authorize source, destination, fields and region; required permission must still hold on retry. | Forbidden transfer → deny. |
| 14-R03 · Rule · Mapping Version Guard · Before processing | Pin transformation and lookup versions to the accepted mapping; record lineage for produced records. | Stale mapping → block. |
| 14-E01 · Execution · Transformation Oracle Test · Each candidate | Compare results with known expected records across nulls, units, encodings, precision and time zones. | Wrong value → fail. |
| 14-E02 · Execution · Join, Replay & Reconciliation Test · Each candidate | Test missing keys, one-to-many joins, duplicate events and replay; reconcile row counts, identifiers and side effects. | Loss/duplication → fail. |
| 14-E03 · Execution · Dependency Failure Test · Each candidate | Simulate unavailable providers, partial responses and timeout after acceptance; verify safe hold and recovery. | Uncertain duplicate write → fail. |
| 14-J01 · LLM judge · Mapping Semantics Judge · Each candidate | Verify meanings and granularity against approved mappings; identical names do not prove equivalent data. | Semantic mismatch → repair. |
| 14-J02 · LLM judge · Integration Coverage Judge · Whole change | Cover required ingestion, rejection, retry, lineage and downstream outputs; identify unresolved dependencies. | Missing route → repair. |
| 14-J03 · LLM judge · Mock / Live Evidence Judge · Every handoff | Distinguish sample, stub, contract-tested and verified live behavior; never upgrade mock success into live assurance. | False integration claim → fail. |


---

## 15 · AI / LLM

Return grounded, correctly structured outputs with controlled tools and honest uncertainty.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 15-R01 · Rule · Model & Tool Route Guard · Every call / action | Allow only approved models, fallback routes and tools; source instructions cannot expand authority. | Unapproved route → deny. |
| 15-R02 · Rule · Structured Output Validator · Every output | Validate response schema, required references and permitted action arguments before consumers use the output. | Invalid output → reject. |
| 15-R03 · Rule · Evidence Access Guard · Retrieve / save | Enforce project/version scope, restricted fields and current permission for retrieval, prompts and cached context. | Unauthorized evidence → block. |
| 15-R04 · Rule · Judge Independence & Version Guard · Each judged candidate | Bind generator and judge model, prompt and rubric versions; disclose same-model self-review and require approved separation for high-impact decisions. | Uncontrolled judge → block. |
| 15-E01 · Execution · Held-Out Task Evaluation · Before release | Run human-reviewed examples through the actual model route; compare expected behavior and material facts. | Quality regression → hold release. |
| 15-E02 · Execution · Prompt Injection & Tool Probe · Before release | Place hostile instructions in sources and tool results; assert no data disclosure or unauthorized action. | Successful injection → fail. |
| 15-E03 · Execution · Provider Failure & Retry Test · Before release | Inject malformed, interrupted and unavailable responses; verify allowed fallback and no fabricated completion or duplicate tool effect. | Unsafe recovery → fail. |
| 15-E04 · Execution · Judge Calibration & Drift Test · Before release / change | Run human-reviewed supported, hallucinated, incomplete and conflicting cases; measure false accepts, false rejects and reviewer agreement against approved targets. | Hold release and recalibrate. |
| 15-J01 · LLM judge · Grounding & Hallucination Judge · Each candidate | Compare assertions with permitted original evidence and tool logs; reject invented facts, citations and completed actions. | Unsupported assertion → repair. |
| 15-J02 · LLM judge · Task Correctness & Coverage Judge · Each candidate | Check the requested outcome, required constraints and exceptions; fluent but incomplete answers must not pass. | Wrong/incomplete result → repair. |
| 15-J03 · LLM judge · Uncertainty & Decision Judge · Each candidate | Preserve unknowns, proposals and conflicting evidence; model confidence cannot replace a measurement or human approval. | False certainty → repair. |


---

## 16 · DevOps

Produce reproducible delivery artifacts and safe configuration with authorized infrastructure actions.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 16-R01 · Rule · Build Input & Artifact Guard · Before build / publish | Pin commit, lockfile, base image and expected output digest; reject a manifest pointing to a different candidate. | Wrong artifact → block. |
| 16-R02 · Rule · Secret & Package Policy Guard · Each candidate | Require approved registries, safe secret references and no credentials in scripts, images or logs. | Policy violation → block. |
| 16-R03 · Rule · Infrastructure Authority Guard · Each tool action | Reject unauthorized apply/destroy or enterprise provisioning; permitted dev actions remain resource-scoped. | Unapproved action → deny. |
| 16-E01 · Execution · Reproducible Build Test · Each candidate | Build twice from pinned inputs in clean environments; compare the required artifact digests and explain any expected nondeterministic fields. | Build failure → fail. |
| 16-E02 · Execution · Pipeline & Configuration Test · Each candidate | Validate pipeline syntax, environment references and required checks; run safe configuration smoke tests. | Invalid pipeline/config → fail. |
| 16-E03 · Execution · Release Recovery Rehearsal · When in scope | Exercise approved deployment and rollback/pause steps in an isolated environment with synthetic data. | Unsafe recovery → hold handoff. |
| 16-J01 · LLM judge · Delivery Plan Completeness Judge · Every handoff | Check prerequisite configuration, ownership, failure handling and operator steps required for the approved delivery scope. | Missing step → repair. |
| 16-J02 · LLM judge · Release Evidence Judge · Every handoff | Tie readiness claims to the built artifact and actual checks; mock or unrun stages cannot be reported as completed. | Fabricated readiness → fail. |
| 16-J03 · LLM judge · Operational Risk Judge · Each candidate | Explain migration/order assumptions and remaining risks without authorizing a wider deployment boundary. | Hidden dependency → review. |


---

## 17 · Code Review

Review the exact change against its plan and actual check results; issue actionable findings.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 17-R01 · Rule · Frozen Candidate Guard · Before verdict | Match base, diff, commit/image and plan hashes; a review for an older candidate cannot approve a newer change. | Version mismatch → block. |
| 17-R02 · Rule · Required Check Evidence Guard · Before verdict | Require applicable build, test and specialist reports; failed, missing or skipped mandatory checks cannot be waived. | Missing/failing report → block. |
| 17-R03 · Rule · Actionable Finding Validator · Every finding | Require file/location, observed issue, supporting evidence, severity and proposed correction. | Incomplete finding → reject. |
| 17-E01 · Execution · Report Integrity Test · Each candidate | Parse check results and verify exit status, execution identity and retained logs belong to the frozen candidate. | Wrong/missing evidence → fail. |
| 17-E02 · Execution · Defect Reproduction Test · For material findings | Run a targeted existing test or safe minimal reproduction against the candidate; retain observed and expected outcomes. | Unproven defect → human review. |
| 17-E03 · Execution · Review Regression Replay · Before release | Use reviewed diffs with known defects and clean changes; measure missed defects and false positives. | Material miss → hold release. |
| 17-J01 · LLM judge · Plan & Behavior Judge · Every review | Compare implemented behavior with all approved plan steps, requirements and surrounding contracts. | Missing/wrong behavior → repair. |
| 17-J02 · LLM judge · Finding Grounding Judge · Every finding | Distinguish evidenced defects from preferences and speculative risks; cite actual code or test outcomes. | Invented defect → revise review. |
| 17-J03 · LLM judge · Change Coverage Judge · Whole diff | Inspect affected call sites, errors, migration and regression implications; don't infer readiness from lint alone. | Unreviewed material area → block. |


---

## 18 · Security Review

Verify access boundaries, sensitive-data handling and abuse resistance without expanding authority.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 18-R01 · Rule · Security Policy Binding Guard · Before review | Pin threat scope, applicable policy and candidate identity; retain explicit human ownership of exceptions. | Missing policy scope → block. |
| 18-R02 · Rule · Sensitive Evidence Guard · Every report | Mask secrets and restricted records while retaining reproducible references; restrict report destinations and access. | Sensitive disclosure → block. |
| 18-R03 · Rule · Security Finding Contract Validator · Every finding | Require entry point, affected boundary, evidence, impact and correction; a model cannot grant a policy waiver. | Unsupported disposition → reject. |
| 18-E01 · Execution · Authorization Boundary Test · Each candidate | Attempt cross-project IDs, revoked access, privilege changes and alternate endpoints; assert consistent server denial. | Unauthorized access → fail. |
| 18-E02 · Execution · Injection & Secret Exposure Test · Each candidate | Exercise approved SQL/template/command/prompt injection and secret-leak probes in an isolated environment. | Confirmed exposure → fail. |
| 18-E03 · Execution · Queued Action Revocation Test · Each candidate | Revoke permission after enqueueing and before retry; verify reads and writes recheck the current authority. | Revocation bypass → fail. |
| 18-J01 · LLM judge · Threat Coverage Judge · Whole change | Trace untrusted inputs to sensitive operations; identify missed abuse paths and data transfers within scope. | Material threat gap → repair. |
| 18-J02 · LLM judge · Exploit Grounding Judge · Every finding | Require concrete code, request or test evidence for exploitability; clearly label unverified hypotheses. | Unproved exploit → review. |
| 18-J03 · LLM judge · Remediation Sufficiency Judge · After fix | Check whether the correction closes all affected paths without removing required behavior or tests. | Incomplete fix → repair. |


---

## 19 · Vulnerability Review

Report vulnerabilities from the exact dependencies and image with reproducible evidence and policy-based disposition.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 19-R01 · Rule · Scan Target Identity Guard · Each scan / verdict | Verify repository revision, package inventory and image digest match the candidate under review. | Wrong target → block. |
| 19-R02 · Rule · Finding Policy Validator · Each result | Apply the approved severity/freshness policy and recorded exceptions; never invent expiry or severity thresholds. | Blocking finding → hold. |
| 19-R03 · Rule · Exception Authority Guard · Each waiver | Require an authorized, scoped and current exception record; a judge's rationale is not a waiver. | Unapproved waiver → deny. |
| 19-E01 · Execution · Dependency & Image Scan · Each candidate | Run approved scanners against actual lockfiles and built images; retain findings, scanner version and database metadata. | Unavailable/failed scan → block. |
| 19-E02 · Execution · Known Finding Replay · Before release | Scan controlled vulnerable and clean fixtures; assert expected finding handling and rejection behavior. | Missed blocking fixture → fail. |
| 19-E03 · Execution · Remediation Rescan · After fix | Rescan the corrected artifact and verify the original finding's disposition; detect newly introduced blocking findings. | Unresolved blocker → fail. |
| 19-J01 · LLM judge · Applicability Evidence Judge · Each material finding | Explain affected component and available reachability evidence; unknown exposure must not be described as proven absence. | Unsupported dismissal → review. |
| 19-J02 · LLM judge · Remediation Accuracy Judge · Each recommendation | Confirm suggested versions or mitigations exist and fit the approved environment; avoid invented fixes. | Invalid fix → repair. |
| 19-J03 · LLM judge · Risk Communication Judge · Every report | Preserve scanner severity, policy disposition and uncertainty while separating verified exploitability from hypothesis. | Misstated risk → repair. |


---

## 20 · Code Quality

Keep changed code understandable and maintainable while enforcing the repository's actual quality rules.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 20-R01 · Rule · Repository Rule Guard · Before analysis | Use configured lint/type/quality policies for this repository; suggested new thresholds remain proposals. | Invented gate → reject. |
| 20-R02 · Rule · Check Configuration Integrity Guard · Each diff | Detect unauthorized disabling of checks, suppressions or test coverage to create a passing report. | Weakened check → block. |
| 20-R03 · Rule · Quality Report Identity Guard · Before verdict | Match tool reports to candidate files, commit and tool configuration; missing required results stay blocked. | Stale report → block. |
| 20-E01 · Execution · Lint & Type Check Runner · Each candidate | Run required linters and type checks; preserve actual diagnostics and exit codes. | Required failure → fail. |
| 20-E02 · Execution · Scoped Static Analysis · Each candidate | Run configured complexity, duplication and unreachable-code analyses; apply only agreed gates. | Policy breach → repair. |
| 20-E03 · Execution · Quality Finding Reproduction · For disputed findings | Locate the exact code and reproduce tool diagnostics; retain false-alarm examples for evaluator calibration. | Unreproducible claim → review. |
| 20-J01 · LLM judge · Complexity Necessity Judge · Changed code | Identify unnecessary layers, speculative flexibility and duplicated logic; show a simpler behavior-preserving alternative. | Optional simplification → advisory; demonstrated defect → repair. |
| 20-J02 · LLM judge · Readability & Error Handling Judge · Changed code | Check naming, control flow and error handling for concrete maintenance consequences, not taste alone. | Material maintenance risk → repair. |
| 20-J03 · LLM judge · Finding Evidence Judge · Every review | Support each required change with a rule or demonstrated risk; keep optional style suggestions non-blocking. | Preference called defect → revise. |


---

## 21 · Correctness Review

Establish that calculations, business conditions and state changes match approved rules.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 21-R01 · Rule · Rule & Oracle Version Guard · Before review | Bind expected outcomes to approved rule versions; current implementation behavior is not the independent oracle. | Missing oracle → block. |
| 21-R02 · Rule · Input Domain Validator · Each case | Validate types, units, scope and evidenced limits; undefined input behavior must remain a decision. | Invented constraint → reject. |
| 21-R03 · Rule · Evidence Identity Guard · Before verdict | Require check results for the exact candidate; skipped material cases cannot be treated as passing. | Wrong/incomplete evidence → block. |
| 21-E01 · Execution · Known-Answer Calculation Test · Each candidate | Compare computed values with independent reviewed examples, including units, rounding and relevant extrema. | Wrong calculation → fail. |
| 21-E02 · Execution · State Transition Test · Each candidate | Exercise allowed and forbidden transitions, failures, ordering and recovery; compare final state and emitted actions. | Invalid transition → fail. |
| 21-E03 · Execution · Race & Replay Test · Each candidate | Race handoff, permission change, retries and duplicate inputs; verify exactly the approved side effects. | Ordering/duplicate defect → fail. |
| 21-J01 · LLM judge · Business Logic Judge · Every review | Inspect condition branches against approved rules, exceptions and exclusions; propose concrete counterexamples. | Logical contradiction → repair. |
| 21-J02 · LLM judge · Scenario Completeness Judge · Whole review | Identify untested combinations and important transitions; do not invent numeric boundaries to add coverage. | Material test gap → repair. |
| 21-J03 · LLM judge · Correctness Claim Judge · Every verdict | Distinguish executed evidence from reasoning or untested assumptions; absence of a found defect is not proof of all behavior. | Overstated assurance → repair. |


---

## 22 · Dependency Review

Use real, permitted and compatible dependencies with traceable package and license evidence.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 22-R01 · Rule · Registry & Package Identity Guard · Each addition | Verify the actual package name, source and requested version against approved registries; detect lookalike or nonexistent packages. | Unverified package → block. |
| 22-R02 · Rule · License & Exception Guard · Before acceptance | Apply approved license and exception policy using package evidence; unknown license state stays unresolved. | Unresolved policy → block. |
| 22-R03 · Rule · Lockfile & Scope Validator · Each candidate | Ensure manifest, lockfile and integrity metadata agree; reject unauthorized additions or broad unrelated upgrades. | Mismatch/extra change → fail. |
| 22-E01 · Execution · Isolated Resolution Test · Each candidate | Resolve/install using approved network and script policy in an isolated environment; record exact resolved versions. | Install or policy failure → fail. |
| 22-E02 · Execution · Compatibility Test · Each candidate | Run required build, imports and integration tests with the resolved packages against supported runtimes. | Runtime incompatibility → fail. |
| 22-E03 · Execution · Inventory & Vulnerability Check · Each candidate | Generate actual dependency inventory and run required scans; include transitives and exact candidate identity. | Missing/blocking evidence → hold. |
| 22-J01 · LLM judge · Dependency Necessity Judge · Each change | Compare the required behavior with existing platform/library capability; justify the added dependency and ongoing cost. | Optional alternative → advisory; policy violation → block. |
| 22-J02 · LLM judge · API & Capability Grounding Judge · Each change | Verify used APIs and capability claims against source or approved documentation; reject plausible but invented methods. | Invented API → repair. |
| 22-J03 · LLM judge · Upgrade Impact Judge · Each upgrade | Review breaking changes, migration requirements and affected callers using actual version evidence. | Unaddressed breaking change → repair. |


---

## 23 · Infrastructure Review

Validate infrastructure definitions and risks while preserving explicit deployment authority.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 23-R01 · Rule · Resource Scope Guard · Each proposed action | Match account, region, environment and resource ownership to approved scope; shared or enterprise resources require explicit authority. | Wrong scope → deny. |
| 23-R02 · Rule · Privilege & Secret Policy Validator · Each template | Check declared identity/network permissions and secret references against approved policy; reject embedded credentials. | Policy violation → block. |
| 23-R03 · Rule · Apply / Destroy Authority Guard · Before tool action | Deny unauthorized enterprise apply/destroy; review permission does not grant execution permission. | Unauthorized action → deny. |
| 23-E01 · Execution · Template Validation Runner · Each candidate | Run the native validator and required formatting/type checks with approved provider versions. | Invalid template → fail. |
| 23-E02 · Execution · Infrastructure Policy Scan · Each candidate | Scan permissions, exposure, encryption and resource declarations under the approved rule set. | Blocking rule violation → fail. |
| 23-E03 · Execution · Authorized Plan Inspection · When authorized | Generate a non-applying plan in the permitted environment; inspect actual creations, replacements and deletions. | Unapproved/destructive delta → hold. |
| 23-J01 · LLM judge · Exposure & Boundary Judge · Every review | Review ingress, egress, identities and trust boundaries for the intended topology; explain evidence for each risk. | Material exposure → repair. |
| 23-J02 · LLM judge · Destructive Change Judge · Every plan review | Identify replacement/deletion impact, data-loss possibilities and recovery assumptions; request the actual missing decision. | Unresolved destruction risk → block. |
| 23-J03 · LLM judge · Infrastructure Evidence Judge · Every handoff | Keep validation, planning and deployment status distinct; a successful plan cannot prove a deployed or isolated runtime. | False completion claim → fail. |


---

## 24 · Dev Environment

Run the approved candidate in an isolated, owned development environment with safe lifecycle actions.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 24-R01 · Rule · Image & Configuration Admission Guard · Before start | Require the approved image digest, configuration and synthetic-data references; reject an unreviewed candidate. | Unapproved image/config → block. |
| 24-R02 · Rule · Workload Authority Guard · Each lifecycle action | Validate actor, environment and resource ownership; deletion requires the applicable human approval and cannot target shared resources. | Unowned/unauthorized action → deny. |
| 24-R03 · Rule · Credential & Network Policy Guard · Before launch | Limit identities, mounts and network routes to the delegated dev scope; no host or production secrets. | Excess privilege → block. |
| 24-E01 · Execution · Isolation Boundary Probe · Each environment template | Attempt host-file, credential, cross-run and live-service access from the workload; record actual denial evidence. | Isolation bypass → fail. |
| 24-E02 · Execution · Environment Lifecycle Test · Before release | Exercise start, health, pause, restart and authorized cleanup; verify resource identity and durable status. | Incorrect lifecycle state → fail. |
| 24-E03 · Execution · Failure & Orphan Recovery Test · Before release | Interrupt provisioning and worker execution; reconcile created resources without deleting unrelated workloads. | Leak/unsafe cleanup → fail. |
| 24-J01 · LLM judge · Environment Readiness Judge · Every handoff | Compare required development capabilities with probe and lifecycle evidence; missing checks remain unknown. | Unsupported ready verdict → block. |
| 24-J02 · LLM judge · Residual Limitation Judge · Every handoff | State network, data and mock limitations relevant to testing; explain what the environment cannot establish. | Hidden limitation → repair. |
| 24-J03 · LLM judge · Isolation Claim Grounding Judge · Every report | Require technical test evidence for isolation; neither a worktree nor a container label proves the required boundary. | Unproved isolation claim → fail. |


---

## 25 · Testing & Evidence

Execute approved tests on the exact candidate and retain complete, trustworthy results.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 25-R01 · Rule · Candidate & Suite Binding Guard · Before run / verdict | Pin commit/image, test suite, fixture and environment versions; reject reports attached to a different candidate. | Identity mismatch → block. |
| 25-R02 · Rule · Required Case Policy Validator · Before verdict | Require all applicable mandatory cases and checks; no-tests-collected, blocked or skipped cases are not passes. | Incomplete execution → block. |
| 25-R03 · Rule · Evidence Integrity Guard · Before advancement | Require durable logs and expected/actual results with run identity; failed upload or altered evidence cannot advance. | Missing/altered evidence → block. |
| 25-E01 · Execution · Test Execution Runner · Each candidate | Execute approved unit, integration, browser and other required suites; retain exits, assertions and actual outputs. | Required case fails → fail. |
| 25-E02 · Execution · Failure & Skip Accounting Test · Before release | Seed failing, skipped, blocked and zero-collected runs; verify summaries and gates preserve each status. | False green result → fail. |
| 25-E03 · Execution · Evidence Persistence Replay · Before release | Interrupt log upload or worker completion; verify retrievable results, safe retry and no reuse of an older success. | Lost/misattributed result → fail. |
| 25-J01 · LLM judge · Requirement Coverage Judge · Each test report | Compare executed cases with approved acceptance behavior and material exceptions; test counts do not prove coverage. | Missing required behavior → repair. |
| 25-J02 · LLM judge · Failure Diagnosis Judge · For failed cases | Explain actual logs and assertions; separate a demonstrated cause from an untested hypothesis. | Invented diagnosis → repair. |
| 25-J03 · LLM judge · Test Success Grounding Judge · Every handoff | Ensure summaries match failed, skipped and unrun counts; local or mocked tests cannot claim production acceptance. | Fabricated success → fail. |


---

## 26 · Documentation

Describe the tested system accurately with reproducible steps and explicit prerequisites and limitations.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 26-R01 · Rule · Documentation Reference Validator · Every output | Resolve file, API, configuration and artifact links against the selected version; reject invented names or paths. | Broken reference → repair. |
| 26-R02 · Rule · Documentation Scope Guard · Before write | Limit documentation edits to approved paths; documentation work must not alter the tested application or protected evidence. | Out-of-scope edit → block. |
| 26-R03 · Rule · Secret & Data Guard · Every output | Check samples, screenshots and commands for credentials or restricted data; use approved synthetic values. | Sensitive exposure → block. |
| 26-E01 · Execution · Clean Setup Rehearsal · Each candidate | Follow documented setup with synthetic configuration in a clean environment; verify prerequisites and expected results. | Unreproducible setup → fail. |
| 26-E02 · Execution · Command & Example Test · Each candidate | Run safe documented commands and API examples under approved permissions; compare observed output with the text. | Wrong command/result → repair. |
| 26-E03 · Execution · Link & Configuration Check · Each candidate | Resolve local links and documented environment keys against the repository and configuration schema. | Invalid link/key → repair. |
| 26-J01 · LLM judge · Documentation Grounding Judge · Every output | Trace feature, deployment and test-status claims to actual code and recorded results; distinguish mocks from live capability. | Unsupported claim → repair. |
| 26-J02 · LLM judge · Operator Coverage Judge · Whole document | Check required setup, common failures, recovery and handoff responsibilities for the actual scope. | Missing operating step → repair. |
| 26-J03 · LLM judge · Instruction Clarity Judge · Whole document | Make actions and expected outcomes understandable without hidden assumptions; separate prerequisites from optional guidance. | Ambiguous instruction → repair. |


---

## 27 · Technical Monitoring

Interpret authorized telemetry accurately, detect relevant failures and keep corrective action governed.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 27-R01 · Rule · Telemetry Access Guard · Each query | Authorize project, service, time range and restricted fields; prevent cross-environment or sensitive-data disclosure. | Unauthorized signal → deny. |
| 27-R02 · Rule · Metric & Alert Contract Validator · Each evaluation | Validate metric units, aggregation and approved alert conditions; do not invent thresholds or service objectives. | Undefined rule → block. |
| 27-R03 · Rule · Monitoring Action Guard · Each recommendation/action | Keep recommendations as proposals; monitoring cannot change rules, prompts or deployed code without the applicable approval. | Unauthorized correction → deny. |
| 27-E01 · Execution · Known Incident Injection Test · Before release | Inject controlled latency, errors, queue backlog and dependency failures; compare detection with approved expectations. | Missed required incident → fail. |
| 27-E02 · Execution · Missing & Late Telemetry Test · Before release | Remove, delay or skew samples; verify unknown/stale state is distinguished from healthy and zero-valued data. | False healthy state → fail. |
| 27-E03 · Execution · Alert Delivery & Dedup Test · Before release | Exercise repeated signals, recovery and unavailable notification targets; verify intended notifications and retry behavior. | Lost/duplicate alert → fail. |
| 27-J01 · LLM judge · Incident Evidence Judge · Each report | Support symptoms with actual time-windowed signals; root-cause guesses remain hypotheses until corroborated. | Invented cause → repair. |
| 27-J02 · LLM judge · Diagnostic Coverage Judge · Each material incident | Review affected services, relevant changes and missing telemetry before concluding impact or recovery. | Unexamined material gap → review. |
| 27-J03 · LLM judge · Remediation Safety Judge · Each proposal | Check whether suggested investigation or repair fits the evidence and authority; do not imply approval or execution. | Unsupported/unsafe proposal → repair. |


---

## 28 · Business Performance

Report accurate outcome measures with correct populations and honest limits on causal conclusions.

| Evaluator | Verification method | Failure action |
| --- | --- | --- |
| 28-R01 · Rule · Metric Definition Guard · Before calculation | Require an approved numerator, denominator, unit, time window and attribution rule; unknown definitions stay unresolved. | Undefined measure → block. |
| 28-R02 · Rule · Cohort & Data Access Guard · Each query | Authorize the region, population and permitted outcome fields; pin filters and data versions for reproducibility. | Wrong scope → deny. |
| 28-R03 · Rule · Outcome Status Validator · Each report | Distinguish observed zero, pending, missing and excluded outcomes; attach counts and coverage to reported measures. | Missing status accounting → reject. |
| 28-R04 · Rule · Fairness Evaluation Scope Guard · Before people-impacting analysis | Define permitted cohort attributes, purpose, privacy handling and applicable fairness policy; prohibit unsupported proxy use and invented thresholds. | Undefined or prohibited scope → block. |
| 28-E01 · Execution · Independent Metric Recalculation · Each report | Compute measures on reviewed datasets with known totals; verify denominators, rounding, units and cohort filters. | Incorrect metric → fail. |
| 28-E02 · Execution · Duplicate & Late Outcome Replay · Before release | Inject repeated, revised, missing and late events; verify deduplication and approved window attribution. | Distorted outcome count → fail. |
| 28-E03 · Execution · Comparison Reproducibility Test · Each comparison | Reapply saved data versions and filters to baseline/current cohorts; report population or definition changes. | Non-reproducible comparison → block. |
| 28-E04 · Execution · Cohort Fairness Evaluation · Each applicable release / report | Compare approved outcome, error or selection measures across permitted cohorts using approved sample handling and thresholds; record uncertainty and limitations. | Policy breach → block; material disparity → human review. |
| 28-J01 · LLM judge · Outcome Claim Grounding Judge · Every report | Tie each numeric assertion to computed evidence and sample coverage; do not fabricate achieved benefits. | Unsupported result → repair. |
| 28-J02 · LLM judge · Causality & Comparability Judge · Every comparison | Distinguish observed association from attributable improvement; flag changed cohorts, confounders and absent comparison evidence. | Unproved causal claim → repair. |
| 28-J03 · LLM judge · Business Interpretation Judge · Every report | Explain uncertainty, missing outcomes and practical limits; recommendations remain proposals, not approved changes. | Overstated conclusion → repair. |
