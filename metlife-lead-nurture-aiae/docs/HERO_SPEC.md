# Hero system: canonical content (binding for every page package)

Every package uses these IDs, names and numbers exactly, so screens agree with each other. Hero system: `jp-newsletter`, **Japan Newsletter Subscriber Lead Management with Consultation Handoff** (short name "Newsletter → Consultation"), workspace `ws-jp-digital-sales`, Japan POC. Numbers come from `sys.metrics` (CONTRACT §0.9). Sample personas are listed in CONTRACT §4.4.

## 1. Inputs (context stage)
**Uploaded in the wizard (6 files):**

| id | name | kind |
|---|---|---|
| doc-jp-brd | `JP_System_Data_Requirements_v1.2.docx` | BRD |
| doc-jp-journeys | `JP_Nurture_Journeys_Survey_Routing.pptx` | journeys and scenarios |
| doc-jp-consent | `JP_Consent_Contact_Rules.pdf` | consent rules |
| doc-jp-schema | `JP_Lead_Tables_Schema.xlsx` | field lists |
| doc-jp-uat | `JP_POC_UAT_Cases_J01-J04.xlsx` | test cases |
| doc-jp-workshop | `Discovery_Workshop_Notes_2026-09.docx` | meeting notes |

**Analysis results:** 38 facts. One conflict: quiet hours are 21:00–08:00 JST in the consent rules but "nothing after 20:00" in the workshop notes. Two gaps: T_CONSULT_REQ has no opt-in field, and GENDER is coded M/F in one table and POWN_SEX 0/1 in another.

**"What I still need" (secondary checklist, 5 items):**
1. Consent source for consultation requests
2. Approved Japanese email templates
3. Salesforce handoff field list
4. KPI baseline from the deployed Japan POC
5. Campaign code master

At `context.ready`, items 3 and 5 are already uploaded and the other three are open.

**Conversation:** 12 questions (9 required, 3 optional), in the order given in design_journey_messaging.md §3c. The conflict resolves to 21:00–08:00 JST. Session: "Context questions — 12 answered" → outcome "Created context package v1".

**Context package (6 AIAE documents, created at `context.documents`):**

| id | title |
|---|---|
| art-context-summary | Context summary |
| art-source-register | Source register |
| art-journey-map | Lead journey map |
| art-requirements-draft | Requirements draft |
| art-mapping-draft | Data mapping draft |
| art-assumptions | Assumptions and open questions |

The Data Owner (Kenji Sato) approves at `context.approved`.

## 2. Requirements (REQ-01…REQ-08; flowStage = id in sys.flow, or `audit`)

| id | title | statement | acceptance check | flowStage |
|---|---|---|---|---|
| REQ-01 | Capture and de-duplicate sign-ups | Capture newsletter, quote, consultation and seminar sign-ups, and match the same person across the three tables by email. | A person who signs up twice is stored once, with both sources recorded. | capture |
| REQ-02 | Email only people who opted in | Send lead management email only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email. | No email is queued for a lead whose opt-in is 0, missing or withdrawn. | consent |
| REQ-03 | Route each lead to the right journey | Route each lead using survey answers (consideration status ANS3, life event ANS4, asset formation ANS5) and age (from POWN_DOB) into four journeys: Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant. | Each sample lead lands in exactly one journey that matches its answers and age band. | routing |
| REQ-04 | Respect quiet hours and follow-up limits | No email 21:00–08:00 JST (proposed). At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete. | Email due during quiet hours is held until 08:00 JST, and a 4th follow-up is never sent. | lead management |
| REQ-05 | Rule-based priority score | Score priority from email opens and clicks and consultation-page visits. Every score change is explainable. | Each score change lists the events that caused it. | priority |
| REQ-06 | Hand off ready leads to advisors | Leads at priority 80+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary. | Leads at 80+ reach the advisor queue within 5 minutes with all 8 fields. | handoff |
| REQ-07 | Slow down dormant leads | Leads with no activity for 180 days move to a monthly revival email (reference rule). | An inactive lead gets at most one email a month. | lead management |
| REQ-08 | Record decisions and match the deployed Japan POC | Keep an audit trail of every send, hold and handoff decision with its rule and version. Outputs match the deployed Japan POC for J-01–J-04. | J-01–J-04 pass, and each decision shows its rule and version. | audit |

Handoff summary fields (8): QUOTE_NO, name, email, phone, survey answers, last email clicked, consultation notes, face-to-face flag.

## 3. Data design
**Sources (7):**

| id | name | system | key fields |
|---|---|---|---|
| src-quote | Newsletter / quote registration | Oracle `T_YEC_QUOTE_MST` | QUOTE_NO, MAIL_ID, ANS3, ANS4, ANS5, POWN_SEX (0/1), POWN_DOB, COMMIT_TIME, OPT_IN, BANNER_CODE |
| src-consult | Consultation requests | Oracle `T_CONSULT_REQ` | REQUEST_ID, EMAIL_ADDRESS (may be empty for web-to-call), PHONE_NUMBER, GENDER (M/F), DOB, FACE_TO_FACE, CAMPAIGN_CODE, MEMO, CONTRACT_STATUS, PREF |
| src-seminar | Seminar inquiries | Oracle `T_SEMINAR_CONSULT_REQ` | EMAIL, USER_LAST_NAME_KANJI, USER_FIRST_NAME_KANJI |
| src-campaign | Adobe Campaign email events | Adobe Campaign | MESSAGE_ID, DELIVERY_STATUS, OPEN_TIME, CLICK_URL, BOUNCE, UNSUBSCRIBE, LAST_EVENT_DATE |
| src-analytics | Web activity | Adobe Analytics | SESSION_ID, PAGE, EVENT_TIME. Gap: not linked to lead ID. |
| src-salesforce | Advisor queue | Salesforce | Handoff destination; not connected back. |
| src-codes | Campaign code master | Reference | BANNER_CODE → form URL (1,325 mappings) |

**Transforms:**
- Normalise gender (M/F and 0/1 → one code)
- Match identity by email
- Opt-in gate
- Age band from date of birth
- Journey routing
- Map campaign code
- Priority rules

**Target entities:** Lead, Consent, Journey assignment, Email event, Priority score, Advisor handoff, Campaign.

**Mapping status at `data.mapping`:** 21 fields, 18 mapped, 1 conflict (MAP-GENDER), 2 not mapped yet.

**Data protection (Japan):** each item is marked "confirm with Compliance".
- Japanese privacy rules
- Data stays in the Japan instance
- Retention
- Masking in reports
- Who sees contact details

Artifacts: `art-data-mapping` (Data mapping) and `art-database-design` (Database design), both approved at `data.approved`.

## 4. Design
**Architecture:** artifact `art-architecture` v1 is created at `design.done`. The Lead journey view uses `sys.flow`. The system parts are:
- Sign-up ingest
- Identity match
- Opt-in gate
- Journey router
- Cadence scheduler (with quiet hours)
- Priority rules
- Salesforce handoff
- Decision log
- Advisor web app
- Campaign dashboard

**Prototype versions** (one artifact per version, kind `prototype`, href `prototype.html?sys=jp-newsletter&v=N`):
- **v1** "First draft from the approved design". Created at `design.done`.
- **v2** "Advisor queue sorted by priority score · Clearer consent wording on the sign-up form (Japanese and English)". Created at `design.done` from session "Prototype changes → v2". This is the version approved at `design.approved`.
- **v3** is created live only if the user asks in the prototype chat during the demo. It is never seeded.

**Prototype screens (9):**
- Customer: `signup` (Newsletter & quote sign-up), `preferences` (Email preferences & consent), `thanks` (Thank you)
- Advisor: `advisor-signin` (Sign in with MetLife SSO), `lead-queue`, `lead-profile` (priority explanation), `nurture-timeline`, `handoff`
- Manager: `campaign-dashboard`

The customer screens have Japanese and English copy. Sample customer names: 佐藤 結衣 (Sato Yui), 田中 健 (Tanaka Ken), 鈴木 美咲 (Suzuki Misaki).

## 5. Plan
**Phases (5):**
1. Prepare sandbox
2. Build capture, consent and routing
3. Build lead management, priority and handoff
4. Test in sandbox
5. Release to user testing

**Workload:** 14 tasks, estimated 6 working days.

Artifacts: `art-build-plan` and `art-test-scenarios`, both approved at `plan.approved`.

**Scenarios SC-01…SC-24** (type: happy · compliance · negative · edge):

| id | req | scenario | type |
|---|---|---|---|
| SC-01 | REQ-01 | Same person signs up twice with one email: stored once | happy |
| SC-02 | REQ-01 | Consultation request without email is kept for advisor follow-up | edge |
| SC-03 | REQ-01 | GENDER M/F and POWN_SEX 0/1 are normalised | edge |
| SC-04 | REQ-02 | Opted-in lead receives the welcome email | happy |
| SC-05 | REQ-02 | Lead with OPT_IN 0 gets no email | compliance |
| SC-06 | REQ-02 | Opt-in withdrawn mid-journey stops all email | compliance |
| SC-07 | REQ-03 | Life-event answer routes to the right journey | happy |
| SC-08 | REQ-03 | Missing survey answers route to the default subscriber journey | edge |
| SC-09 | REQ-03 | Seminar applicant routes to the seminar journey | happy |
| SC-10 | REQ-04 | Email due at 22:30 JST is held until 08:00 JST | compliance |
| SC-11 | REQ-04 | A 4th follow-up is never sent | compliance |
| SC-12 | REQ-04 | Survey reminder is skipped when the survey is complete | happy |
| SC-13 | REQ-05 | Two clicks plus a consultation-page visit raise priority, with an explanation | happy |
| SC-14 | REQ-05 | Opens without clicks keep priority below 80 | negative |
| SC-15 | REQ-05 | Score explanation lists the events used | happy |
| SC-16 | REQ-06 | Lead at priority 80+ reaches the advisor queue within 5 minutes | happy |
| SC-17 | REQ-06 | Handoff summary has all 8 fields | happy |
| SC-18 | REQ-06 | Consultation request goes straight to an advisor, whatever the score | happy |
| SC-19 | REQ-07 | Lead inactive 180 days moves to the monthly revival email | happy |
| SC-20 | REQ-07 | Revival lead who clicks returns to the normal cadence | edge |
| SC-21 | REQ-08 | J-01 Email newsletter subscriber journey matches the deployed POC | compliance |
| SC-22 | REQ-08 | J-02 Brochure requester journey matches the deployed POC | compliance |
| SC-23 | REQ-08 | J-03 OLB applicant journey matches the deployed POC | compliance |
| SC-24 | REQ-08 | J-04 Seminar applicant journey matches the deployed POC | compliance |

**"Needs from you" (3 items):**
- Confirm quiet hours with Compliance
- Adobe Campaign test workspace access
- Salesforce sandbox queue name

## 6. Build
**Sandbox:** "Test sandbox · Japan", with 500 sample Japanese leads (sample data only). Emails are simulated, Salesforce is read-only, and only the system team has access.

**Guardrails:**
- Opt-in check: locked on (REQ-02)
- Max follow-ups: 3 (REQ-04)
- Quiet hours: 21:00–08:00 JST (REQ-04)
- Advisor handoff threshold: 80 (REQ-06)
- Channels in sandbox: Email simulated; LINE and SMS shown as Future

**Repository:** Azure Repos `digital-sales/aiae-jp-newsletter`, working branch `aiae/jp-newsletter`, build #1 (`sys.build.runs`).

**12 changed files:**

| path | flow stage |
|---|---|
| `src/capture/signup_ingest.py` | capture |
| `src/capture/identity_match.py` | capture |
| `src/consent/opt_in_gate.py` | consent |
| `src/routing/journey_router.py` | routing |
| `src/nurture/cadence_scheduler.py` | lead management |
| `src/nurture/quiet_hours.py` | lead management |
| `src/priority/priority_rules.py` | priority |
| `src/handoff/salesforce_handoff.py` | handoff |
| `src/audit/decision_log.py` | audit |
| `web/advisor/LeadQueue.tsx` | handoff |
| `web/advisor/LeadProfile.tsx` | priority |
| `tests/test_journeys_j01_j04.py` | audit |

The `code` gate is automatic: nobody approves code. It passes by itself once every coding task has passed its PR and CI checks, which is the case at `build.review` and `build.approved`. Each coding task has its own branch and an Azure Boards ticket that AIAE moves.

## 7. Test
**First run (`test.issue`):** 24 scenarios on 500 sample leads; 23 passed and SC-04 failed.

**ISSUE-01 "4 opted-in leads were held back":**
- Severity: Medium
- Requirement: REQ-02
- Source: Legacy records in T_YEC_QUOTE_MST
- What happened: some older sample records store OPT_IN as 'Y' instead of 1, so the opt-in gate treated them as not opted in.
- Fix: normalise opt-in values (1, '1', 'Y', 'y' → opted in) in `src/consent/opt_in_gate.py`.
- Re-test: 4 targeted cases plus all 24 scenarios.

**After the fix (`test.fixed`):** 24 of 24 passed.

**Business numbers on results:**
- Opt-in breaches: 0
- Quiet-hour breaches: 0
- Follow-up limit breaches: 0
- Handoffs routed: 61 of 500 sample leads (at 80+ or consultation request)

**Evidence report:** `art-evidence-report` "Evidence report · Version 1", created at `test.evidence`. The `uatRelease` gate (the final test evidence) is approved at `test.approved` by Aiko Tanaka (Business Owner) and Daichi Suzuki (Technical UAT approver). It needs the final system tests (`test.final`, six kinds of check) to have passed.

## 8. User testing
**Test app:** `prototype.html?sys=jp-newsletter&v=2&mode=uat`, opened in a new tab and running on sample data.

**Testers:** Mei Kobayashi (Business UAT) and Daichi Suzuki (Technical UAT).

**Scenarios:**
- UAT-01 to UAT-04: J-01 to J-04
- UAT-05: An opted-out lead gets no email
- UAT-06: Advisor handoff summary is complete

**UAT issue:** UAT-ISSUE-01 "Lead profile shows dates as MM/DD instead of YYYY/MM/DD". AIAE fixes it and the testers re-test, then it is closed.

The `uat` gate is signed off at `uat.signedoff` by Daichi Suzuki and Mei Kobayashi. User testing runs on MetLife's UAT environment after the `enterprise` gate; each case is Pass, Fail or Blocked, and a non-pass creates a linked Azure Boards bug.

## 9. Hand over (Japan POC)
**Readiness items (5):**
1. Handover notes (knowledge transfer, install guide, operations runbook)
2. Output comparison with the deployed Japan POC (J-01–J-04 match)
3. Operations owner: Sora Watanabe
4. POC environment connections (sample data): Adobe Campaign test workspace, Salesforce sandbox queue
5. Compliance check: Emi Nakamura

**Gate:** `golive` (handover accepted), accepted by Ren Takahashi (Deployment Owner) and Daichi Suzuki (QA and UAT lead) at `golive.done`. The package has nine documents, including the delivery record (PR links, image digest, dev environment cleanup), the UAT sheet and deployment guide, and the known limitations and required access.

The release record artifact is `art-release-record`. The POC never contacts live customers.

## 10. Monitoring (`acceptance.approved`, "POC · sample traffic")
Monitoring opens only after the POC is accepted (`acceptance.approved`, by Aiko Tanaka and Mei Kobayashi), which is when Version 1 becomes live. MetLife delivery (`enterprise.deployed`) and user testing come before it.

**Funnel (30 days):** 1,240 captured → 930 opted in → 860 in lead management → 112 at priority 80+ → 96 handed to advisors.

**KPIs:**
- Opt-in rate 75%
- Median time to advisor 1.8 days
- Unsubscribe rate 0.9%
- Delivery failures 0.4%
- p95 send delay 4.2 min

**Suggestions:**
- **REC-01 (business):** "Hand off consultation-page visitors at a score of 70". In 30 days, 41 leads scored 70–79 and visited the consultation page; 22% later asked for a consultation themselves, versus 6% of others. Small sample, medium confidence. It changes REQ-06 and needs approval from the Business Owner.
- **REC-02 (technical):** "Spread morning emails over 30 minutes after quiet hours end". A send spike at 08:00 JST delays Adobe Campaign delivery events (p95 send delay 11 min at 08:00–08:15). It needs approval from the Operations Owner.

## 11. Change
**CHG-01** "Hand off consultation-page visitors at 70" comes from REC-01, based on Version 1, and builds Version 2. Version 1 keeps running.
- Requirement diff: REQ-06 updated.
- New scenarios: SC-25, SC-26, SC-27.
- Comparison of Version 2 against Version 1 on the same scenarios: 27 of 27 passed.
- Expected effect: +6 advisor handoffs a month (estimate).
- Release: Japan POC. Roll back to Version 1 at any time.

## 12. India library (`in-common`, used by the India systems)
**Market:** Pilot, IST. Channels: Email (Adobe Campaign), SMS, WhatsApp template messages. Languages: English, Hindi, Tamil.

**Requirements:**

| id | title |
|---|---|
| REQ-01 | Capture and de-duplicate leads (phone_e164 or email) |
| REQ-02 | Respect per-channel consent, opt-out and do-not-contact |
| REQ-03 | Segment by journey (young professional / life event / senior / dormant revival) |
| REQ-04 | Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups |
| REQ-05 | Priority handoff to sales at a score of 80 |
| REQ-06 | Messages in the lead's preferred language (English or Hindi) |

**Scenarios:** SC-01…SC-18, 3 per requirement.

**Sources:**
- Web / campaign lead forms (lead_id, full_name, email, phone_e164, source, product_interest, survey_life_event, consent_active, consent_timestamp, channel_pref)
- Consent & contact preferences
- Adobe Campaign
- SMS / WhatsApp provider
- Salesforce

India systems have their own (smaller) numbers in `sys.metrics`.
