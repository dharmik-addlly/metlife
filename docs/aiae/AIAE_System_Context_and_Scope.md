# Lead Management: Market Context, Functions and Boundaries

## Purpose

Use this context when analysing, planning, prototyping, building or testing a lead-management application in AIAE. It defines reusable business concepts and the current delivery boundary. Project requirements determine which functions must be delivered; background context alone does not create an additional feature or screen.

Lead management is the connected process of capturing digital interest as a lead; resolving identity and permitted uses; understanding the person's needs; assigning responsibility; supporting permitted engagement and authorised advice; recording application and sale outcomes; and continuing appropriate nurturing when the person does not buy or becomes an existing customer.

Lead nurturing is one part of lead management. It maintains a permitted relationship through relevant content, follow-up and re-engagement. It can return a lead to an advisor when the person is ready, or stop when contact is no longer permitted or useful.

The current application boundary is a **simulated regional end-to-end lead-management solution in a development environment**, using approved non-production data, supplied services and explicit mocks. Screens, actions and results must make simulation clear.

## Applying this context to a project

Before generation, establish the selected market, users, required functions/journeys, acceptance criteria, approved rule values, available data/services and exclusions as one versioned project scope. Distinguish required functionality from optional examples and future capabilities.

Cover every selected requirement and acceptance criterion through implementation and a relevant check or explicit unresolved dependency. An unavailable input does not make its requirement optional. Shared functions may satisfy several requirements, but each relationship must be traceable. Do not add unrequested journeys merely because they appear in this context.

Project-specific approved rules specialise shared concepts within the permitted boundary. A request that conflicts with an exclusion needs a recorded scope decision by the responsible owner before affected work proceeds. Conflicting approved inputs require clarification; recency alone does not establish authority. Do not silently override a restriction or treat an unapproved request as permission.

These delivery restrictions describe the current project boundary; they are not permanent limitations of AIAE for all future projects. Reuse the business concepts while explicitly re-establishing scope for a different project.

## Market boundary

| Dimension | Context and boundary |
| --- | --- |
| Regional business context | Asia Digital Hybrid, covering business considerations across Japan, Korea, China, India and Bangladesh. Regional context does not authorise deployment in each market. |
| Current validation data | Approved Japan-origin non-production datasets supplied by MetLife. Their availability does not establish coverage of every regional journey. |
| Additional market data | India data may be included by agreement if available without affecting delivery. Other datasets and deployments require explicit scope decisions. |
| Customer population | New prospects, active leads, non-converted/dormant prospects and existing policyholders with an eligible servicing or additional-need journey. |
| Acquisition model | Digital Hybrid: digitally originated enquiries supported by authorised advisors and teams. |
| Included entry contexts | Source-tagged organic, paid, agent-led and existing-customer app/portal test records, through approved imports, APIs or mocks. |
| Excluded entry models | D2C intake/routing, partner, bancassurance and offline lead sources. |
| Market configuration | Language, time zone, product facts, consent purposes, identity keys, journey rules, review roles, thresholds, timing and permitted integrations must be supplied for the selected market. |
| Data movement | Access is limited to authorised project, market, region and purpose. Cross-region sharing requires separate authorisation. |

Keep shared business concepts reusable while configuring market-specific behaviour. Do not apply one market's age boundaries, language rules, contact hours, score thresholds or operating practices to another without approval. Unspecified rules remain unresolved inputs.

## People, records and business meanings

| Concept | Meaning |
| --- | --- |
| Visitor | A person interacting with a digital property. Identity may be anonymous or known; contact permission is assessed separately. |
| Lead | A recorded enquiry or potential opportunity with traceable origin, identity state, permission state and an accountable next action. Unknown, denied or withdrawn contact permission does not erase the lead; permitted retention/processing and contact eligibility are separate decisions. |
| Prospect | A person confirmed as a non-customer under the approved relationship-check rules. An unsuccessful or incomplete identity match alone does not establish prospect status. |
| Existing customer | A person with a confirmed customer relationship established through an authorised match; additional data use still requires a permitted purpose. |
| Unknown relationship | Insufficient or conflicting evidence to confirm prospect/existing-customer status. Preserve this state until resolved; do not force a classification. |
| Dormant lead | A prospect or lead meeting an approved inactivity condition. Inactivity alone does not grant permission to re-contact. |
| Lapsed policyholder | An existing customer with a policy-status condition, distinct from a dormant prospect. |
| Sharing agent | The agent associated with an agent-led enquiry. Preserve that relationship through intake, routing and handoff. |
| Servicing owner | The advisor/team responsible for an existing relationship. Ownership changes need an explicit rule or authorised decision. |
| Journey | A permitted sequence of actions and decisions that can branch, pause, resume or stop as facts change. |
| Accepted handoff | A reviewed transfer to the responsible advisor/team. It does not establish application completion, underwriting approval, policy issuance or sale. |
| Application progress | Supplied proposal/application milestones, such as submitted, pending, withdrawn or declined. Track their meaning and provenance separately from underwriting, policy and sale outcomes. |
| Underwriting outcome | A decision supplied by the authorised function/system. It does not by itself prove policy issuance or a confirmed sale. |
| Policy status | An authoritative policy lifecycle event, such as issued or cancelled. Retain the policy identifier and event time separately from application progress. |
| Confirmed sale | An outcome established by the approved business definition and authoritative supplied evidence. Agree the qualifying event, timing and cancellation/reversal treatment. Never infer a sale from handoff, application submission or underwriting approval. |

### Acquisition, intake, contact and journey are separate

Retain acquisition source/campaign, intake method, contact channel and selected journey as different attributes. For example, a paid digital enquiry can arrive through an approved API, receive a reviewed simulated email and then enter a consultation journey. Changing the contact channel must not rewrite acquisition attribution. Preserve sharing-agent ownership independently of both.

### Keep business state dimensions separate

| Dimension | What it answers |
| --- | --- |
| Identity resolution | Which person/records are reliably linked, and which matches remain unresolved or disputed? |
| Customer relationship | Is this a confirmed prospect, confirmed existing customer or unknown relationship? |
| Lead lifecycle | What business stage, priority, disposition and accountable next action apply to this opportunity? |
| Contact permission | For which purpose/channel is contact permitted, unknown, denied, withdrawn or suppressed? |
| Journey execution | Is the selected workflow running, waiting, held, completed, stopped or failed? |
| Review decision | Is the exact item/version pending, approved, edited, rejected or held? |
| Assignment/handoff | Who owns the opportunity, and has a transfer been proposed, reviewed, received or accepted? |
| Application, underwriting, policy and sale | What separate authoritative milestones/outcomes have been supplied for each linked record? |

These descriptions identify dimensions, not a mandatory status enumeration. Derive exact names and permitted transitions from approved requirements. A completed journey does not automatically close the lead; an approved draft does not change consent; an accepted handoff does not confirm a sale.

For each transition, establish its triggering event, prerequisites, permitted actor, required review, affected record, resulting state and reason. Retain event identity, occurrence/receipt times and applicable rule version. Duplicated, late or conflicting events must follow an approved reconciliation rule rather than silently reversing newer state. Block only the actions dependent on unresolved prerequisites.

## End-to-end business process

Typical flow: **interest → enquiry → validated lead → qualification → allocation → engagement → needs discussion → separately tracked application, policy and sale outcomes → appropriate nurture or post-sale journey**.

This is a branching process. A known customer may enter at qualification or engagement. Non-converted leads can return to qualification when new permitted signals arrive. A sale can lead to onboarding and later additional-need journeys. Consent withdrawal, missing prerequisites or human decisions can hold or stop an affected path at any stage. Measurement applies throughout.

### 1. Traffic generation and audience engagement

- Purpose: identify suitable audiences and prepare relevant acquisition content.
- Functions: define audiences from approved data; prepare briefs with objective, audience, product and expected response; draft content using approved facts, claims and brand rules.
- Output: audience definitions, briefs and content awaiting appropriate review.
- Boundary: no channel publishing, campaign activation, targeting execution, visitor routing, bidding, budget management or media optimisation.

### 2. Traffic-to-lead conversion

- Purpose: turn expressed interest into a usable enquiry with an explicit permission state.
- Functions: present controlled test forms adapted to the enquiry; capture relevant contact details, source, intent and consent; validate required inputs and explain errors.
- Output: a test enquiry with retained source, captured identity details and permission evidence or an explicit unknown/denied state. Captured details alone do not prove resolved identity or permission to contact.
- Boundary: no conversational lead-capture application or live D2C acquisition channel. Anonymous activity must not be presented as verified customer identity.

### 3. Lead capture, validation and identity resolution

- Purpose: establish a reliable record and its permitted uses before choosing a next action.
- Functions: ingest approved records; retain original identifiers and timestamps; map fields; validate required values; link lead, consultation, quote and engagement records; merge confirmed duplicates; hold uncertain or conflicting matches.
- Output: a validated record with separate identity status, confirmed/unknown customer relationship, consent state/history and traceable origin, or an explicit rejection/hold reason.
- Boundary: never guess identity, merge unrelated people or treat missing consent as permission. Repeated intake must not create duplicate business actions.

### 4. Qualification, segmentation and priority

- Purpose: understand intent and determine the appropriate priority and next permitted action.
- Functions: interpret approved profile/behaviour context; assign segments/personas with confidence and reasons; consume existing scoring/propensity results; apply approved priority tiers/status rules; escalate uncertain or disputed results.
- Output: segment/persona, confidence, supplied-score source/version/time, priority/status and a justified next action or review request. Any freshness requirement must be agreed; stale or missing inputs follow the approved hold/review rule.
- Boundary: supplied scores remain unchanged. Do not invent missing scores, derive substitute scores or introduce unapproved demographic assumptions.

### 5. Allocation and routing

- Purpose: establish a responsible advisor/team and response expectation.
- Functions: retain sharing/servicing ownership; apply agreed location, language, capacity and skill constraints; route to nurture, hold or reviewed handoff; track assignment/response deadlines and escalate overdue work.
- Output: one accountable assignment, reason, next action and due time, or a visible ownership exception.
- Boundary: no D2C routing, duplicate active ownership or silent reassignment. Assignment cannot bypass contact permission or handoff review.

### 6. Initial contact and engagement

- Purpose: support timely, relevant, permitted contact.
- Functions: select active approved templates; draft personalised content and approved offer/channel/time recommendations; review exact content; check current permission, quiet hours and frequency caps; retain simulated contact and response events.
- Output: a reviewed draft and scheduled, held, completed or failed simulated action with an explainable state.
- Boundary: no live customer communication. Draft approval does not grant contact permission; recheck permission when a queued action becomes due.

### 7. Needs discovery and advisor support

- Purpose: help an authorised advisor understand the customer's needs and progress the opportunity.
- Functions: prepare briefs from permitted facts, previous contact, consultation notes, interest and handoff reasons; suggest next actions and talking points; expose uncertainty and missing information.
- Output: a fact-based advisor brief and reviewed handoff to an authorised recipient.
- Boundary: AI supports the advisor. It cannot independently give regulated advice or decide suitability, eligibility, pricing or underwriting. Coaching/role-play training is excluded.

### 8. Proposal, application and sale outcome

- Purpose: track progression and distinguish successful, stalled and non-sale outcomes.
- Functions: consume approved API/mock proposal, application, identity-check, underwriting and policy statuses; flag delays; suggest follow-up; retain supplied outcome reasons and timestamps.
- Output: separately traceable application progress, underwriting outcome, policy status and sale/non-sale evidence where supplied, with an accountable follow-up action where needed. Missing outcome evidence remains unknown.
- Boundary: no autonomous underwriting, pricing, eligibility decision or policy issuance. A successful handoff must never manufacture a sale. Diagnostic win/loss analysis is excluded.

### 9. Nurturing of non-converted and dormant leads

- Purpose: maintain an appropriate relationship and recover eligible opportunities.
- Functions: use approved non-conversion reasons and activity history; evaluate dormancy, suppression, cooldown and consultation exclusions; select an approved nurture/revival path; obtain revival review; recycle, hold, retire or request handoff as appropriate.
- Output: an eligible nurture/revival journey, renewed qualification, reviewed handoff or a recorded stop/hold reason.
- Boundary: no revival from inactivity alone, no contact after withdrawal, and no score recalculation. Context refresh must preserve an approved revival journey unless an authorised change supersedes it.

### 10. Post-sale and existing-customer nurturing

- Purpose: support the continuing customer relationship and eligible additional needs.
- Functions: selected onboarding, renewal, retention, referral, up-sell and cross-sell test journeys; use permitted policy/servicing fields and approved lifecycle signals; retain servicing ownership and required suitability/content review.
- Output: a recorded customer-journey outcome, advisor task or qualified additional-need opportunity.
- Boundary: existing-customer status does not grant unrestricted data access or permission for a new purpose. Keep servicing, renewal, additional sale and no-additional-need outcomes distinct.

### 11. Measurement, attribution and improvement

- Purpose: connect origin, activity and outcome so the process can be assessed.
- Functions: reconcile source/channel attribution, lead/journey counts, review queues/times, assignment deadlines, simulated contact timing, engagement, accepted handoffs and supplied/mock sale outcomes.
- Output: reports with defined period, cohort, denominator, missing-data treatment and evidence-linked improvement proposals.
- Boundary: simulated activity does not establish live conversion uplift. Separate handoffs from sales; show unavailable measures rather than inventing them. Business owners approve rule/journey changes.

## Journey variations

Select journeys from the agreed project scope and permitted inputs. The variations below are available business patterns, not an instruction to implement all of them. Every explicitly required journey remains mandatory; insufficient data is a dependency to resolve. Do not force every lead through the same message sequence.

| Journey | Functional distinction |
| --- | --- |
| Young-professional nurture | Use confirmed context; a fallback classification must remain labelled as uncertain rather than a verified persona. |
| Life-event nurture | Tailor to an evidenced, permitted life event; do not invent an event from missing information. |
| Age-sensitive nurture | Apply approved segment boundaries, wording and formality. A segment label must not become an unsupported claim about the customer. |
| Active-buyer engagement | Support expressed buying interest and supplied-score-based next actions within approved contact/review rules. |
| Face-to-face consultation | Prioritise consultation context and advisor preparation. With-email and no-email paths may differ; never fabricate an address. |
| Web-to-call or seminar follow-up | Respect approved entry precedence, consultation context and channel availability; handoff still requires review. |
| Dormant revival | Use a separate eligibility decision and required revival approval before simulated follow-up. |

Japanese-language journeys require approved terminology, product facts, disclosures, names and appropriate formality. Other languages and markets require their own approved content rules. Missing wording or facts must remain visible for review.

## Human decisions and accountability

| Decision | Responsible function | Required behaviour |
| --- | --- | --- |
| Ambiguous identity or ownership | Data owner and responsible business owner | Resolve conflicting records/ownership before dependent use. |
| Uncertain persona or supplied score | Authorised business/distribution reviewer | Confirm or correct interpretation and next action; retain original evidence and the decision. |
| Content release | Named content reviewer; Marketing/Compliance as required | Review the exact draft before each simulated email in the configured journey. Rejection returns it for revision. |
| Dormant revival | Named revival reviewer | Approve, reject or hold an eligible revival before contact. |
| Advisor handoff | Named handoff reviewer | Review current brief, reason, recipient and prerequisites before transfer. |
| Advice and suitability | Authorised advisor and designated control functions | Own customer-impacting advice and suitability decisions. |
| Underwriting and policy acceptance | Authorised functions or approved system of record | Supply authoritative outcomes; the application records rather than invents them. |
| Rule/journey changes | Business owner and required governance reviewers | Approve the change, affected scope and checks before activation. |

Every required decision binds the reviewer, current item/version, outcome, time and rationale. Support approval, permitted edits, rejection and hold. Hold retains resumable state. Missing, expired, stale or unauthorised decisions cannot release an action. Repeating the same valid decision must return its recorded outcome without repeating its business action; a conflicting repetition cannot overwrite it. Changed content or prerequisites require the applicable recheck. Only explicitly optional gates may be disabled.

## Data and operational functions

- Maintain lead/source, identity links, consent/preferences, supplied-score provenance, assignment, journey state, drafts/templates, decisions, timers, contact/events, handoffs and supplied outcomes as distinct linked records.
- Use approved policy, servicing, consultation and interaction fields only for the permitted journey. Keep facts, AI interpretations and missing/disputed inputs distinguishable.
- Define field meanings explicitly. Never infer consent from a field name, customer status or possession of an email address. Unknown permission blocks affected contact.
- Provide role-controlled lead list/detail, review queues/detail, workflow/activity history, relevant reporting, templates, settings and batch operations where required by the task.
- Show accountable owner, current state, hold/failure reason and next permitted action. Include relevant empty, loading, denied and error states with minimal visual clutter.
- Preserve action identities and history through repeated submissions, retries, restarts and reconnects. Do not repeat completed contacts, approvals, intake or handoffs.
- Retain per-lead results in mixed-success batches. Exclude ineligible/suppressed leads and leads already in an active conflicting workflow.
- Restrict permission assignment, settings, template activation, batch execution and recovery to authorised users; enforce permissions on the server.

## Explicit exclusions

### Lead-management functional exclusions

| Area | Outside the current delivery boundary |
| --- | --- |
| Campaign execution | Publishing/activation, media spend, bids, schedules, targeting execution, visitor routing and optimisation of audiences, creative or channel mix. Briefs/content preparation remain included. |
| Acquisition applications | Conversational lead-capture/chatbot applications and D2C intake/routing. Controlled test forms remain included. |
| Other lead models | Partner, bancassurance and offline lead sources. |
| Advisor training and sales diagnostics | Coaching/role-play simulations and diagnostic sales win/loss analysis. Current-lead support and outcome reporting remain included. |
| New predictive models | Creating, training, tuning, recalibrating or hosting scoring/propensity models; modifying supplied scores. |
| Regulated decisions | AI independently giving insurance advice or deciding suitability, pricing, eligibility, underwriting or policy issuance. |

### Current POC data, integration and delivery exclusions

| Area | Outside the current delivery boundary |
| --- | --- |
| Data creation and production access | Delivery-team creation of synthetic datasets; production customer/business data, credentials or reads/writes. MetLife supplies authorised test datasets. |
| Unapproved integrations | Direct external database access, unapproved endpoints/operations and unapproved model-provider substitution. |
| Unrelated applications | Importing or maintaining applications AIAE did not generate within this delivery scope. Approved API integration remains available. |
| Production and rollout | Live customer communication, production release, production monitoring/maintenance, committed multi-market rollout and unauthorised cross-region data sharing. |

### AIAE platform responsibilities outside this delivery

| Area | Outside the current delivery boundary |
| --- | --- |
| Enterprise administration | Automated enterprise architecture approval, ARB administration, enterprise approval/evidence administration and budget/time management products. Required application reviews and audit history remain included. |
| Autonomous platform changes | Self-modification of AIAE agents, services, models, permissions or guardrails. |

Missing contracts, data, rule values or service access are dependencies to resolve; they do not silently remove an included capability. Mark affected work blocked or untested and retain a resolving owner.

## Validation and controlled improvement

Agree selected journeys, functions, rule values, expected results, permitted differences and acceptance thresholds before testing. Evaluate business behaviour separately from AIAE's engineering capability. Account for every applicable case as Passed, Failed or Untested against the exact application, context and data versions.

Check normal journeys, invalid data, uncertain identity, denied access, withdrawn consent, timing boundaries, missing/disputed scores, rejected/held decisions, repeated events, interrupted processing and recovery as applicable. Test mocks and connected services separately. A passing mock does not prove real integration; generated tests do not prove execution; automated checks do not constitute business UAT approval.

Initial delivery ends with the development candidate, test evidence, known limitations, handover pack and UAT sheet. Business owners retain formal UAT acceptance authority.

A separate simulated improvement cycle may use approved uploaded business/technical results linked to the delivered version. Propose application changes with evidence, uncertainty, impact, effort and cost. Apply only human-approved changes, replay the same cases and compare regressions. Live business optimisation and autonomous platform changes remain excluded.

## Instructions for AI use

Derive functions, tasks, screens and tests from the agreed project requirements within these boundaries. Cover every required acceptance criterion; record unresolved dependencies explicitly. One requirement can need several tasks/screens; shared functionality may serve several requirements. Technical requirements may need no screen. Include only what helps the user complete a required business task.

Keep market rules configurable and decisions evidence-based. Do not invent customer facts, thresholds, permissions, scores, integrations, reviewers, approvals or passing outcomes. When inputs conflict or are insufficient, identify the affected decision and request missing information; continue only independently authorised work.

Use AI for contextual interpretation, content drafting, recommendations and diagnosis. Enforce permission, required approval, version integrity, action uniqueness and execution boundaries in application controls. Prompt-driven behaviour must operate within the approved functional scope.
