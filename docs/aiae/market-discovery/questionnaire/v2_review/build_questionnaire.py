"""Create v2 from reviewed source requirements; leave all originals untouched."""
from pathlib import Path
import hashlib
import json
import re
import textwrap

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
DEST = HERE.parent
STEM = "MetLife_Cross_Market_Lead_Generation_Management_Questionnaire"
BASE = DEST / f"{STEM}_v1.1.xlsx"
OUTPUT = DEST / f"{STEM}_v2.0.xlsx"
ROWS = []


def q(sheet, category, topic, question, why, respondent, answer, guidance, base, req, approach="", note=""):
    prefix = "MH" if sheet == "Must Have" else "GH"
    number = 1 + sum(r["sheet"] == sheet for r in ROWS)
    refs = []
    if base:
        refs.append("Base: " + base)
    if req:
        refs.append("Request: " + req)
    if approach:
        refs.append("Approach: " + approach)
    if note:
        refs.append(note)
    ROWS.append(dict(sheet=sheet, id=f"{prefix}-{number:02}", category=category, topic=topic,
                     question=question, why=why, respondent=respondent, answer=answer,
                     guidance=guidance, base=base, request=req, approach=approach, note=note,
                     trace="\n".join(refs)))


M = "Must Have"
G = "Good To Have"
C = "Market context and goals"
q(M,C,"Initial build scope",
  "What must the initial platform deliver, and which products, lead/customer types, segments, distribution routes and geographic areas are in or out of scope?",
  "Sets the build boundary and required business outcomes; optional ambitions do not become delivery commitments.",
  "Market Business Owner + Regional Product Owner",
  "Scope table: capability/population; today; required at launch; excluded; intended outcome; approving owner.",
  "Identify new prospects and existing customers separately. Confirm which digital and any other sources are included. Record POC versus production scope explicitly if relevant.",
  "MG-01, MG-02, OP-04","§§3–4, 5.1, §6 stage-needed column","§§2–3, 4 (Market profile)",
  "Products promoted from Request optional: required only to define build scope.")
q(M,C,"Market respondents",
  "Which market is responding, who coordinates its answers, and who can confirm requirements for each function?",
  "Provides accountable owners to resolve requirements and approve market-specific decisions.",
  "Market Coordinator",
  "Market; coordinator; named respondent and role for each function; business contact or team reference.",
  "Include Distribution/Sales, Digital/Marketing, Compliance/Privacy and Data/IT; involve Analytics where relevant. Identify gaps and an owner/date to resolve them.",
  "","§4","§3 step 2; §5")
q(M,C,"Material variations and constraints",
  "Which differences, pain points or planned changes materially affect the initial build, and what treatment is proposed for each?",
  "Exposes local configuration, exceptions and readiness blockers before design decisions are fixed.",
  "Market Business/Technology Owners + Regional Product Owner",
  "Difference/constraint; linked question or stage; current fact; required change; impact; proposed treatment; owner; decision/date.",
  "Highlight the three most material differences. Treatments: standard, local configuration, material exception, not ready. Include vendor restrictions, workarounds or system replacements only where they affect this build; future ideas go in GH-03. Confirm treatment jointly with AIAE.",
  "MG-04, SI-09, OP-04","6.1–6.2, 13.2","§3 steps 6–8; §§6–7",
  "Initial-build impacts retained; non-blocking roadmap separated into GH-03.")

C = "Lead journey and lifecycle"
q(M,C,"Stage-by-stage validation",
  "How does your current process compare with each baseline stage below, and which stages and changes are needed for the initial platform?",
  "Defines the actual workflow, its sequence, accountable teams and system boundaries.",
  "Distribution/Sales + Digital/Marketing + Data/IT",
  "One row per stage: A/B/C/D; current sequence; differences/pain points; owner/team; system; manual/automated; needed at launch; required change. Add missing stages and identify merged or skipped stages by lead type.",
  "Baseline to confirm, correct or extend:\n1. Traffic generation and audience engagement\n2. Traffic-to-lead conversion\n3. Capture, validation and identity resolution\n4. Qualification, segmentation and scoring\n5. Allocation and routing\n6. Initial contact and engagement\n7. Needs discovery and advice\n8. Proposal, application and policy sold\n9. Non-converted/dormant lead nurturing\n10. Post-sale onboarding and existing-customer nurturing\n11. Measurement, attribution and learning\nA = matches today; B = partly; C = different; D = not applicable/not done today. Explain B/C; distinguish the two meanings of D.",
  "LJ-01, LJ-04","§6 stage table; 6.1–6.3","§§2, 4 (Workflow), 6–7",
  "Teams/systems promoted from optional where needed to implement the workflow.")
q(M,C,"Definitions and statuses",
  "What do the lead/customer types and lifecycle statuses mean locally, and which definitions must the platform use?",
  "Establishes unambiguous state and population definitions for rules, data and reporting.",
  "Business Owner + Sales Operations + Data Owner",
  "Term/status; current definition; required definition; applicable lead type; source-system value; platform mapping.",
  "Validate Request definitions: lead = interested person/organisation with contact details; new prospect = not an existing customer; existing customer = in-force/recently lapsed policyholder. Also define contactable, qualified, converted, closed and dormant. Flag differences; conversion evidence is detailed in MH-37.",
  "MG-03, LJ-02","§3, 6.4","§7")
q(M,C,"Transitions and journey conflicts",
  "Which events or decisions move leads between stages, and what rules govern re-entry, backward movement and simultaneous journeys?",
  "Determines state transitions and prevents conflicting actions across journeys.",
  "Business Owner + Campaign/Sales Operations",
  "From/to status; trigger; conditions; decision owner; timing; allowed re-entry; precedence or stop rule.",
  "Use MH-05 definitions. Cover differences by lead type and route; specify whether multiple journeys are prohibited or how they are prioritised. Reference the detailed nurture rules in MH-21/MH-22.",
  "LJ-03, LJ-06","6.2, 6.4; §6 stages 4–10","§7")

C = "Lead origination and source inventory"
q(M,C,"Source inventory and ownership",
  "Which lead sources operate today, which will feed the initial platform, and who owns each source and its data quality?",
  "Identifies the intake sources and accountable contacts required to configure and connect them.",
  "Digital/Marketing + Distribution + Source Data Owners",
  "One row per source: source name/ID; channel; population; current/launch scope; business/partner owner; data-quality owner.",
  "Check organic, paid, agent-led, D2C and existing-customer app/portal enquiries without assuming all exist. Add other digital or non-digital sources and flag scope differences. Intake mechanics belong in MH-08; channel share is optional in GH-01.",
  "LS-01, LS-04","§4, 5.1, 5.4","§4 (Channels and entry)",
  "Source/data ownership retained; campaign-budget ownership omitted as non-build detail.")
q(M,C,"Lead capture and entry routes",
  "For each in-scope source, how is interest captured and how does the resulting lead enter the current process and the proposed platform?",
  "Defines intake entry points, triggers and differing paths for new prospects and existing customers.",
  "Source Owner + Data/IT",
  "Source ID; capture point; entry trigger; receiving system/team; intake method; new/existing-customer route; linked interface ID.",
  "Examples only: forms, landing pages, chat, calls, app/portal, file or manual entry. Describe anonymous-to-known conversion where applicable. Use MH-42 for exchange frequency and latency; MH-11 for fields.",
  "CI-01, CI-06","5.2, 5.4; §6 stages 1–3","§4 (Channels and entry)")
q(M,C,"Agent-led origination",
  "If agent-led sourcing is in scope, how are company-generated leads or form links distributed and shared, linked to an agent, and assigned lead/customer ownership?",
  "Determines agent attribution, intake configuration and ownership continuity.",
  "Distribution/Agency Operations + Digital/Marketing",
  "Process and rules: link/lead distribution; agent identifier; capture; ownership before/after sale; exceptions.",
  "Describe agent changes or missing agent IDs. Use MH-14 for cross-agent duplicates and MH-34 for downstream allocation. If excluded, state why and stop here.",
  "LS-05, QP-06","5.6","§4 (Channels and entry)")
q(M,C,"D2C and assisted routes",
  "If D2C is in scope, which purchase steps are self-serve, when does a person intervene, and how are leads directed between D2C and advisor/agent routes?",
  "Defines route selection, escalation and boundaries with purchase and policy systems.",
  "D2C Owner + Distribution + Data/IT",
  "Step/route matrix: quote, application, KYC, underwriting, payment, issuance; current/needed owner and system; trigger for human support or route change.",
  "Include organic/paid route selection where applicable and abandoned journeys. Identify what AIAE must do or observe versus what another system handles; do not assume AIAE performs policy decisions.",
  "LJ-01, LJ-04","5.7–5.8; §6 stages 7–8; §11","§4 (Channels and entry)",
  "Route selection promoted from optional when needed for the in-scope workflow.")

C = "Lead capture and intake"
q(M,C,"Lead data and provenance",
  "Which fields are available at capture, which must reach the platform, and which are missing or derived?",
  "Defines the usable lead record, required data collection and source attribution.",
  "Source Data Owner + Data/IT",
  "Field dictionary per source: name; meaning; type/format; available/required/optional/derived; source; example; gap/owner.",
  "Cover contact details, anonymous behaviour where available, lead/customer IDs, source/partner/campaign/agent IDs and consent references. Record missing required fields and a resolution. Use masked examples; detailed interface mappings go in MH-43.",
  "CI-02, LS-05","5.2; §6 stage 3","§4 (Data and systems)",
  "Capture fields promoted from Request optional because they define the build contract.")
q(M,C,"Intake validation",
  "Which validation rules must apply to incoming leads, and what happens to incomplete, invalid or rejected records?",
  "Configures acceptance, hold, rejection and correction behaviour.",
  "Data Owner + Operations",
  "Field/rule; accepted/rejected example; resulting action; correction owner; resubmission condition.",
  "Separate current checks from those required at launch. State the agreed treatment when a required field or usable contact detail is missing.",
  "CI-03","§6 stage 3")
q(M,C,"Identity and customer recognition",
  "When and how is a lead recognised as a new prospect or existing customer, and which identifiers and matching rules must the platform use?",
  "Determines identity linkage and selects the correct customer workflow.",
  "Customer Data Owner + Data/IT",
  "Identifiers by system; match rule; point of recognition; automatic/manual; reliability/gaps; ambiguous or unmatched case handling.",
  "Explain whether a single lead/customer ID exists and how it is carried across systems. Give masked match/non-match examples. State what happens if customer status cannot be established.",
  "CI-04, SI-05","5.3, 9.2","§4 (Channels and entry; Data and systems)",
  "Identifier reliability promoted from optional: unreliable matching changes required behaviour.")
q(M,C,"Duplicate handling",
  "What constitutes a duplicate lead, and how must duplicates across sources, channels or agents be merged, retained or suppressed?",
  "Prevents duplicate contacts and incorrect loss of source or ownership information.",
  "Data Owner + Sales Operations",
  "Match criteria/window; winning record/owner; retained history and permissions; review route; repeat enquiry treatment.",
  "Distinguish duplicate records from a legitimate new enquiry by an existing person. Reference identity rules in MH-13 rather than restating them.",
  "CI-04","5.5; §6 stage 3","§4 (Channels and entry)",
  "Promoted from Request optional: duplicate handling is an intake/contact dependency.")
q(M,C,"Usable existing-customer data",
  "For in-scope existing-customer journeys, what customer, policy, servicing and app data can be used, for which purposes, and with what limitations?",
  "Determines feasible customer journeys, segmentation and data dependencies.",
  "Customer/Policy Data Owners + Privacy + Data/IT",
  "Data item; source system; availability/freshness; permitted purpose; restriction; required journey; gap/owner.",
  "Distinguish available data from requested new data and in-force from lapsed customers. Use MH-29 for governing privacy rules and MH-43 for field mappings. Mark not applicable if these journeys are excluded.",
  "SI-01, SI-02, CR-02","7.2, 9.1","§4 (Existing customers; Data and systems)")

C = "Lead processing and qualification"
q(M,C,"Initial segmentation",
  "Which lead types and segments are needed at launch, and what rules place a lead into each segment and initial journey?",
  "Configures entry classification and relevant workflow selection.",
  "Business Owner + Marketing/Sales Operations",
  "Segment/type; definition; input fields; rule; precedence; assigned journey; missing-data fallback.",
  "Separate current rules from required ones; include prospect/customer and source distinctions where they change behaviour. Optional richer profiles go in GH-04.",
  "QP-01","§6 stage 4; 7.1; 9.3","§4 (Data and systems)")
q(M,C,"Prioritisation and scoring",
  "How must leads be prioritised at launch, and, if a score or ranking is used, what inputs, rules, outputs and controls apply?",
  "Defines processing order and approved scoring behaviour without assuming a model is required.",
  "Business Owner + Model/Data Owner",
  "Current/required method; producing system/owner; input signals; score/band meaning and thresholds; refresh/freshness; fallback; override rule/owner.",
  "A rule-based priority or explicit no-scoring decision is valid. State whether AIAE consumes or produces the result, what happens when it is missing/stale, and where approved rules/model documentation can be found. Model improvements go in GH-05.",
  "QP-02, QP-03","9.3, 10.1; §11 scoring/routing gate","§4 (Data and systems; Human controls)",
  "Current scoring detail promoted from optional only where needed to configure initial priority behaviour.")
q(M,C,"Sales qualification",
  "What observable evidence makes a lead qualified or sales-ready, and what action follows if it qualifies or fails?",
  "Separates qualification for sales handoff from ranking and general engagement.",
  "Business Owner + Distribution/Sales Operations",
  "Qualification rule by lead type; required evidence; pass/fail action; reviewer if needed; examples.",
  "Do not equate an open or click with sales readiness unless the market explicitly approves that rule. Reference MH-17 scores only if qualification depends on them.",
  "QP-04","§6 stages 4–5; 6.4")
q(M,C,"Existing automation and AI dependencies",
  "Which existing AI or automation capabilities must the initial platform retain, connect to, replace or avoid, and what do they do today?",
  "Identifies workflow dependencies and boundaries with existing automated decisions or tools.",
  "Digital/Marketing + Distribution + Data/IT",
  "Stage/capability; current purpose; tool/system and owner; inputs/outputs; proposed launch treatment; human control.",
  "Examples from the Request: scoring, lead insights, advisor coaching/role-play and content generation. Record none if appropriate. Effectiveness results and speculative opportunities are optional in GH-07/GH-05; policy limits belong in MH-31.",
  "LJ-04, SI-01","10.3, 8.6","§2 (fact versus preference)",
  "Request 10.3 split: build dependencies here, non-blocking results in GH-07.")

C = "Lead journey and lifecycle"
q(M,C,"Existing-customer journeys",
  "Which existing-customer journeys run today and are needed at launch, how do they differ from prospect journeys, and what triggers them?",
  "Defines customer-specific onboarding and nurturing workflows, particularly up-sell and cross-sell.",
  "Distribution + Customer/Marketing Operations",
  "Journey; population; today/needed; trigger and eligibility; differing stages; data dependency; owner; outcome.",
  "Check onboarding, renewal, retention, up-sell, cross-sell, lapsed-policy reactivation and referral; do not assume they all apply. Distinguish dormant leads from lapsed/dormant policyholders. Detail execution once in MH-21/MH-22.",
  "LJ-01, LJ-07","7.1, 7.3, 7.3a, 7.5; §6 stage 10","§4 (Existing customers)")
q(M,C,"Nurture journey configuration",
  "For each nurture journey required at launch, what sequence, timing, branching and exit rules must run?",
  "Provides executable journey requirements for non-converted leads and applicable existing customers.",
  "Marketing/Campaign Operations + Business Owner",
  "Journey/step; entry trigger; eligibility; wait; channel/content reference; response condition; next action; exit/stop; owner.",
  "Cover non-converted leads and the applicable journeys in MH-20. Reference shared contact and consent rules in MH-26, MH-27 and MH-28, and content in MH-25. Define return to sales and conversion exits. State which steps are manual or automated.",
  "LJ-01, LJ-03, EC-05, EC-06","§6 stages 6, 9–10; 7.3a; §11 pre-approved journey gate",
  "§4 (Existing customers; Human controls)","Refined to collect initial-build journey settings rather than only process descriptions.")
q(M,C,"No response, dormancy and revival",
  "How must unreachable, unresponsive, deferred or uninterested leads be treated, and when may dormant leads or lapsed/dormant customers be re-engaged?",
  "Defines exception, recycling and stop paths so inactive leads are not contacted without an agreed rule.",
  "Business Owner + Sales/Marketing Operations + Compliance",
  "Scenario/population; status/disposition; wait/expiry; revival eligibility and trigger; re-entry route; stop action.",
  "Separate lead dormancy from policy lapse. Apply MH-27 permission checks before recontact and MH-32 journey approvals. Confirm exclusions where revival is not in scope.",
  "LJ-05, LJ-07","7.5; §6 stage 9; §11 dormant re-contact gate","§4 (Existing customers)",
  "Dormant handling promoted from optional only for in-scope lifecycle behaviour.")

C = "Customer engagement and channels"
q(M,C,"Channel availability and approval",
  "Which contact channels are available and permitted by journey stage and lead/customer type, and which must the initial platform support?",
  "Sets channel configuration and integration scope without assuming a particular provider.",
  "Digital/Marketing + Distribution + Compliance",
  "Channel/provider; stage/population; live/approved/planned/prohibited; launch requirement; constraints; owner.",
  "Examples only: email, SMS, phone, messaging app, push or advisor contact. Identify differences for agent-led, D2C and existing customers. Detail technical connectivity in MH-42.",
  "EC-01, EC-02","8.1","§4 (Consent and compliance)")
q(M,C,"Preferences and contactability",
  "How are channel/language preferences and reachability recorded and updated, and how must they affect contact selection?",
  "Determines usable contact routes, required languages and fallback behaviour.",
  "Customer Data Owner + Campaign Operations",
  "Preference/reachability field; authoritative source; update trigger; selection rule; missing/invalid fallback; required languages.",
  "Distinguish a preference from permission to contact. State default behaviour explicitly when no preference exists. Additional personalisation beyond launch is optional in GH-04.",
  "EC-03","§6 stage 6; 8.1–8.3")
q(M,C,"Content and message readiness",
  "What approved content, messages, product facts and disclosures are required for launch, and how are they created, approved, versioned and retired?",
  "Supplies the messages the journeys must use and defines content approval controls.",
  "Marketing/Content Owner + Compliance",
  "Journey/channel/language; template or content reference; required variables/disclosures; approval owner/status; version/expiry; missing item and due date.",
  "Provide approved examples or links and any permitted personalisation boundaries. Describe approval and withdrawal flow. Enhancement ideas are optional; missing launch content needs an owner and resolution.",
  "EC-04","8.4; §11 new communications/content gate","§4 (Consent and compliance; Human controls)")
q(M,C,"Contact cadence and limits",
  "What contact hours, waiting periods, frequency caps, maximum attempts and retry rules apply across teams, channels and journeys?",
  "Configures timing and shared contact-pressure controls.",
  "Compliance + Business Owner + Campaign/Sales Operations",
  "Rule by channel/population; numeric limit; time zone/calendar; counting window; cross-team scope; fallback when limit is reached.",
  "Separate legal/internal limits from chosen journey timing. State how shared caps are checked across other systems. Use MH-21 for individual journey sequences and MH-28 for stop-event propagation.",
  "EC-05","8.3; §6 stage 6","§4 (Consent and compliance)")

C = "Consent, regulation and data governance"
q(M,C,"Permission and consent evidence",
  "What permission is required for first contact and subsequent contact by purpose/channel, and how is it captured, verified, updated and evidenced?",
  "Defines when contact is allowed and the evidence required to enforce and audit that decision.",
  "Compliance/Privacy + Data Owner",
  "Purpose/channel/population; required permission; source/fields; date/source/evidence; validity/expiry; withdrawal; missing/stale permission action; check point.",
  "Cover acquisition, nurturing, recontact and applicable customer journeys. Confirm whether consent is checked before every send as assumed in Request §11, or explain the local requirement. Use MH-28 for enforcement across systems.",
  "CI-05, CR-01","8.2–8.3; §11 dormant re-contact gate","§4 (Consent and compliance; Human controls)")
q(M,C,"Suppression and stop propagation",
  "How must opt-outs, do-not-contact flags, complaints, invalid details and other suppression events stop contact across relevant systems?",
  "Prevents queued or cross-channel activity from continuing after a stop decision.",
  "Compliance + Operations + Data/IT",
  "Stop event; source; affected channels/queues; propagation flow and maximum delay; pending-send treatment; failure/escalation action.",
  "Include do-not-call restrictions where applicable. Reference the permission rules in MH-27 and show how downstream teams receive the change.",
  "EC-07, CR-01","8.2–8.3","§4 (Consent and compliance)")
q(M,C,"Data-use and location constraints",
  "Which local laws, internal/partner rules and privacy restrictions affect acquisition, nurturing, handoff, data use or storage for this build?",
  "Identifies restrictions that change processing, permitted purposes or deployment location.",
  "Legal/Compliance + Privacy + Security",
  "Rule/policy and owner; affected data/process; permitted purpose; storage/processing location; cross-border restriction; required build action.",
  "Include customer data used for marketing/analytics and communication/audit data. Attach approved guidance; do not assume a particular consent framework or jurisdiction. AI-specific limits go in MH-31; technical controls in MH-45.",
  "CR-02, CR-03, SI-06","8.5","§4 (Consent and compliance)")
q(M,C,"Retention and data changes",
  "What retention, archival, legal-hold, correction and deletion rules must the platform apply to lead, customer and engagement data?",
  "Configures the data lifecycle and responsibilities for changes across systems.",
  "Privacy + Records/Data Owner",
  "Data category; retention trigger/period; hold exception; correction/deletion authority; affected systems; required completion time.",
  "Provide the applicable approved schedule. Identify how changes propagate to copies, communication history and audit records where required.",
  "CR-04","8.5","", "Detailed lifecycle requirements retained from Base; Request supports the broader data-use topic.")
q(M,C,"AI policy boundaries",
  "What regulatory or internal rules constrain AI use for customer interactions, scoring, recommendations or content in this market?",
  "Determines permitted automation and required human review before capabilities are designed.",
  "Compliance/Privacy + Business Owner + AI/Data Owner",
  "Use case; allowed/prohibited/conditional; governing rule; required review/evidence; owner; unresolved approval.",
  "Separate current permission from a desired future use. State how constraints affect the capabilities in MH-19 and the human gates in MH-32. If no AI is in scope, confirm that boundary and any relevant platform restrictions.",
  "CR-02, QP-05","8.6, 10.3; §11","§4 (Consent and compliance; Human controls)")
q(M,C,"Human decisions and approvals",
  "For each baseline decision gate below, does it match current practice, and what approval or override control is required for launch?",
  "Defines which actions can run automatically and which require accountable human or system-of-record decisions.",
  "Distribution + Compliance/Privacy + Business Owner",
  "One row per gate: A/B/C/D today; difference; required launch control; decision maker/approver and deputy; override rights; evidence recorded. Add or remove gates with reasons.",
  "Baseline assumptions to validate, not imposed rules:\n1. Advice/product recommendation: licensed advisor or pre-approved D2C journey, never AI.\n2. Underwriting/KYC/acceptance: human or system of record.\n3. New communications/content: compliance review before use.\n4. Pre-approved nurture journeys: automatic within agreed rules.\n5. Dormant recontact: consent rechecked before each send; new journeys approved.\n6. Scoring/routing: approved model, human override.\n7. Scoring/rule/journey changes: human approval.\nExplain B/C; D means not applicable or not done today, so specify which.",
  "QP-05, QP-03, EC-04","§11 gate table; 11.1","§4 (Human controls); §6")
q(M,C,"Access and audit",
  "Which user roles may view, change, approve or export data and configuration, and what audit records are required?",
  "Defines platform permissions and evidence of data access and business decisions.",
  "Security + Business Owner + Compliance",
  "Role/action/data-scope matrix; audit event and required fields; reviewer; retention reference.",
  "Cover operational users, advisors/call-centre teams if applicable, approvers and administrators. Reference MH-32 decision rights and MH-30 retention instead of duplicating them.",
  "CR-05","§11","", "Access/audit detail retained from Base; Request supports decision accountability.")

C = "Lead processing and qualification"
q(M,C,"Allocation and ownership",
  "How must leads be assigned to an advisor, sales/call-centre team, partner or nurture path, and who owns existing-customer enquiries?",
  "Configures routing and establishes accountable ownership for each lead.",
  "Distribution/Sales Operations + Customer Service Owner",
  "Eligible recipient; routing criteria/priority; capacity rule; owner at each handoff; existing-customer ownership; no-match fallback.",
  "Examples only: territory, product, language, partner or servicing advisor. Use MH-09 for agent-origin ownership and MH-36 for handoff content. Record whether call-centre handling exists.",
  "QP-06, LJ-04","6.3, 7.4, 10.2; §6 stage 5","§4 (Workflow; Existing customers)",
  "Source ambiguity: Approach makes ownership changes Must, Request 6.3 Good. Build dependency makes this Must.")
q(M,C,"Acceptance and reassignment",
  "What response/acceptance targets, rejection, overflow, reassignment and return-to-nurture rules must apply after allocation?",
  "Prevents unowned leads and defines escalation and queue behaviour.",
  "Distribution/Sales Operations",
  "Event; target time and clock/calendar; owner; breach action; rejection reason; next owner/path; return-to-nurture condition.",
  "Distinguish customer response time from advisor acceptance. State explicitly if no time target is needed, and define the remaining queue behaviour.",
  "QP-07","6.5; §6 stage 5","§4 (Workflow)",
  "Promoted from source optional where required to implement handoff behaviour.")
q(M,C,"Handoff payload and sales feedback",
  "At each ownership handoff, what information must the recipient receive, how do they acknowledge it, and what actions or progress must be returned?",
  "Defines usable sales handoffs and the feedback needed to continue or stop platform activity.",
  "Distribution/Sales or Call-centre Operations + Data/IT",
  "Handoff; sender/recipient system/team; minimum information; delivery/acknowledgement; action/status feedback; return timing; failure owner.",
  "Include relevant engagement history, consent, qualification and next action. Map needs discovery, advice, quote/application, KYC, underwriting, payment and issuance only where progress affects AIAE. Use MH-39 for outcome codes and MH-42/MH-43 for technical exchanges.",
  "LJ-04, SI-03, QP-07","6.3; §6 stages 7–8; 9.4","§4 (Workflow; Data and systems)",
  "Handoff mechanics promoted from optional as a build/integration dependency.")

C = "Conversion, outcomes and measurement"
q(M,C,"Conversion evidence and linkage",
  "What exact event proves conversion for each journey/product, which system records it, and how is it linked to the lead and source?",
  "Enables reliable conversion capture, journey exits and traceability to policy sold.",
  "Business Owner + Policy/Data Owner + Analytics",
  "Journey/product; conversion event; source system; status/timestamp; lead/customer/policy/source/campaign/advisor keys; missing-link treatment.",
  "Confirm or correct Request's policy-sold definition: policy issued or sale completed and accepted. Distinguish quote/application from sale. Use the interface mapping in MH-43 for exchanged fields.",
  "CO-01, CO-02","§3 Policy sold; 9.4; §6 stages 8, 11","§4 (Data and systems)")
q(M,C,"Attribution rules",
  "What initial attribution rules and time windows must link outcomes to sources, journeys, channels and advisors?",
  "Prevents inconsistent credit and double counting in required conversion reporting.",
  "Business Analytics + Distribution/Marketing",
  "Credited entity; rule/window; repeated lead/multiple-source treatment; late outcome treatment; owner; required report.",
  "An agreed simple linkage rule is sufficient if that meets launch needs; do not invent a multi-touch model. Advanced attribution is optional in GH-08. If attribution beyond direct linkage is excluded, confirm the boundary.",
  "CO-03","9.4; §6 stage 11","§4 (Data and systems)")
q(M,C,"Other and missing outcomes",
  "How must non-conversion, negative, late or unmatched outcomes be recorded and interpreted?",
  "Ensures lifecycle rules and reports distinguish missing evidence from an actual result.",
  "Sales/Customer Operations + Analytics",
  "Disposition/code; meaning; recording system/owner; timestamp; platform action; reporting interpretation; correction rule.",
  "Consider rejection, cancellation, unreachable, duplicate, expired and missing feedback where applicable. Include delays or reversals that change a recorded conversion. Reference MH-22 for recontact decisions.",
  "CO-05, LJ-05","9.4; §6 stages 8–9, 11")
q(M,C,"Required KPIs and reports",
  "Which measures are tracked today, and which reports and metric definitions must the initial platform provide?",
  "Defines report calculations, necessary events/data and validation criteria for launch.",
  "Business Owner + Analytics + Data/IT",
  "Metric/report; current/required; definition and numerator/denominator where relevant; cohort/window; dimensions; data source; audience; frequency; acceptance criterion.",
  "Review visitor-to-lead, response time, contact rate, lead-to-policy conversion, cost per policy sold, lead-to-issue time, re-engagement, cross-sell and satisfaction; mark unsupported/out-of-scope measures. Include required feedback to marketing/sales/partners. Historical baselines and stretch targets go in GH-02; optional reports in GH-08.",
  "CO-04, CO-06","9.5, 12.1–12.3; §6 stage 11","§4 (Measures; Data and systems)",
  "Required definitions/report cadence here; non-blocking baselines/additional analytics separated.")

C = "Systems and integrations"
q(M,C,"Systems and authoritative records",
  "Which systems hold or act on lead, customer, policy, servicing, consent and interaction data, and which record is authoritative for each domain?",
  "Determines integration boundaries and resolves conflicting data ownership.",
  "Data Owners + Solution/Enterprise Architect",
  "System/purpose/owner; lifecycle stage; data domains; authoritative record; current connections; role at launch.",
  "Include source, campaign, assignment, advisor action and conversion records. Name the market's actual tools; no CRM/LMS/AMS is presumed. Explain conflicting sources of truth.",
  "SI-01, SI-02","9.1; §6 stage systems","§4 (Data and systems)")
q(M,C,"Required data exchanges",
  "What exchanges must connect the platform and market systems, in which direction, by what method and with what timing?",
  "Specifies the initial integration scope and data movement requirements.",
  "Integration Architect + Data/System Owners",
  "Interface ID; source/destination; business purpose; data/event; method; trigger/frequency; required latency; owner; current versus needed.",
  "Cover intake, consent, scores, communications, assignment, sales feedback and outcomes as applicable. Methods may be API, event, batch, file or approved manual process. Link MH-08 intake and MH-36 handoffs to interface IDs.",
  "SI-03, SI-04, CI-06","9.1, 9.4","§5 (Systems, data availability, integration, reporting)",
  "Detailed exchange design retained from Base, beyond the documents' regional-validation depth.")
q(M,C,"Field and event mappings",
  "For each required exchange, what field mappings, identifiers, formats and version rules must be agreed?",
  "Provides implementable contracts and reliable linkage across systems.",
  "Data Owner + Integration Architect",
  "Interface ID; source/target field; meaning/type; required/optional; transformation; lead/customer/event key; allowed values; contract/version; masked payload.",
  "Reuse MH-11 field definitions and MH-13 identity rules. Identify unavailable required fields, missing identifiers and resolution owners. Include timestamps and consent/outcome fields where used.",
  "SI-05","5.2, 9.1–9.4","", "Technical mapping detail retained from Base; not presented as an explicit DOCX requirement.")
q(M,C,"Exchange failures and reconciliation",
  "How must each exchange handle missing receipts, failures, retries, duplicates, reconciliation and recovery?",
  "Prevents lost leads, repeated actions and inconsistent system states.",
  "Integration Architect + Operations",
  "Interface ID; failure case; acknowledgement; retry/replay limit; duplicate prevention; error owner; reconciliation check; recovery/fallback.",
  "Cover outages and delayed intake. Describe what can continue, what must pause, and how failed records are corrected. Use MH-47 for overall recovery targets.",
  "SI-07, CI-06","","", "Retained from Base; not an explicit requirement in the validation documents.")
q(M,C,"Technical security controls",
  "What authentication, access, network and encryption controls must the platform and each interface meet?",
  "Determines approved connectivity, deployment and secure access requirements.",
  "Security + Architecture + System Owners",
  "System/interface; required control; approved standard/pattern; access prerequisite; owner; approval/dependency.",
  "Reference location/privacy restrictions in MH-29 and business roles in MH-33. Supply approved specifications, never passwords, tokens or private keys. Identify restrictions affecting available environments or integrations.",
  "SI-06","8.5","", "Technical controls retained from Base; DOCX supports broader local data-use constraints.")

C = "Operations and platform readiness"
q(M,C,"Capacity and performance",
  "What launch workload and performance envelope must the platform support, including known peaks?",
  "Provides sizing and load-test inputs; historical business performance is not required for this purpose.",
  "Technology Lead + Operations + Source Owners",
  "Agreed estimate/bound by source: average/peak arrival rate and period; batch size; concurrent users; message workload if applicable; response-time target; expected peak events.",
  "Use measured volumes where available or explicitly approve an estimate and owner. Include launch-relevant seasonality. Historical lead quality trends and channel shares are optional in GH-01/GH-02.",
  "LS-02, LS-06, OP-01","§4 lead volumes","§4 (Market profile)",
  "Volume promoted from source optional only to establish a testable build envelope, not to demand historic reports.")
q(M,C,"Availability and recovery targets",
  "What availability, recovery time, permitted data loss and replay requirements must the initial service meet?",
  "Sets continuity design and acceptance criteria.",
  "Operations + Technology Lead",
  "Service/process; operating window; availability target; recovery time; permitted loss; replay requirement; approving owner.",
  "Provide applicable continuity standards or agreed launch targets. Link detailed interface fallback behaviour to MH-44.",
  "OP-02","","", "Retained from Base; not an explicit DOCX requirement.")
q(M,C,"Monitoring and operational ownership",
  "Who operates the platform, what must be monitored, and how are alerts, incidents and business exceptions handled?",
  "Defines support responsibilities and actionable failure detection required for launch.",
  "Operations + Business Owner + Technology Lead",
  "Process/monitor; threshold or event; business/technical owner; alert recipient; support hours; escalation and resolution responsibility.",
  "Include market/AIAE/partner responsibilities where relevant and approvals needed for recovery actions. Business KPI reports are specified once in MH-40.",
  "OP-03, CO-06","§6 stage ownership","", "Detailed support requirements retained from Base.")
q(M,C,"Test environments and data",
  "What non-production environments, test identities, synthetic/masked data and access approvals are available for integration and validation?",
  "Determines whether the intended platform and its interfaces can be tested safely.",
  "Technology Lead + Security + Data Owners",
  "Environment/interface; available test data and identity; access/approval owner; readiness date; gap and resolution.",
  "Cover included channels and downstream feedback where applicable. Do not provide credentials or real unmasked customer records. Record unavailable dependencies and an agreed test alternative.",
  "SI-08","","", "Retained from Base; the Approach's questionnaire pilot is not software UAT.")
q(M,C,"User acceptance and validation cases",
  "Which representative cases and expected results will the market use to accept the configured platform, and who will test and sign off?",
  "Turns agreed requirements into observable acceptance checks for the market build.",
  "Business Owner + Operations + Data/IT Test Lead",
  "Case and linked question/rule; input/precondition; expected behaviour/output; test owner; pass criterion; sign-off owner; dependency/date.",
  "Cover in-scope journeys and integrations, plus duplicate intake, missing consent, opt-out, handoff failure and unmatched outcomes where applicable. Use synthetic/masked examples. Separate checking today's process from validating required behaviour; historical case studies are optional in GH-09.",
  "LJ-08, SI-08, MG-03","","", "Derived refinement of Base examples/test readiness for the user's build-validation objective; DOCX does not specify software UAT.")
q(M,C,"Configuration change and approval",
  "Who owns launch configuration and future changes to rules, scores, journeys and content, and what approval and change controls must the initial platform support?",
  "Defines configuration permissions and the approval lifecycle needed in the initial design.",
  "Regional/Market Product Owners + Operations + Compliance",
  "Configuration item; common/local ownership; editor/approver; approval evidence; version/effective date; retirement/reversal process; launch sign-off.",
  "Reference the human gates in MH-32, content workflow in MH-25 and permissions in MH-33. Identify unresolved decisions and required owners/dates. Do not treat an unapproved market preference as a regional-standard change.",
  "QP-05, OP-04, EC-04","§11 changes gate; 11.1","§3 steps 7–8; §§6–7")

C = "Customer engagement and channels"
q(M,C,"Engagement events and responses",
  "Which delivery and customer-response signals are available, and which must affect launch journeys, contactability or required reporting?",
  "Defines the events and response handling needed to drive configured behaviour.",
  "Campaign Technology + Business Owner + Operations",
  "Channel/event; definition/source; event time and lead key; available/required; receiving owner; journey/contactability/report action.",
  "Examples only: delivered, bounce, open, click, reply and inbound enquiry. State what happens if a signal is unavailable; do not assume every channel supplies opens or clicks. Reference MH-42/MH-43 for exchange contracts and MH-28 for suppression.",
  "EC-06","§6 stages 6, 9, 11; 9.1","", "Detailed event contract retained from Base; DOCX supports interaction data and measurement.")

C = "Lead origination and source inventory"
q(G,C,"Channel mix and historical trends",
  "Where readily available, what share of leads and sales comes from each channel, and what historical volume or seasonality trends provide useful context?",
  "Helps prioritise optimisation and understand the market mix; agreed launch capacity is collected in MH-46.",
  "Marketing/Distribution Analytics",
  "Channel/source; lead and sales share; historical volume/period; seasonal pattern; data-quality caveat.",
  "Indicative figures are acceptable. Do not repeat the launch workload in MH-46; focus on context or trends beyond the sizing requirement.",
  "LS-02, LS-06","§4 channel shares/volumes","§4 (Market profile)",
  "Channel-share detail moved from Request Must to optional: not a build dependency once source scope and capacity are known.")
C = "Conversion, outcomes and measurement"
q(G,C,"Performance baselines and ambitions",
  "What historical performance baselines, source comparisons and improvement targets are available for the agreed measures?",
  "Supports opportunity sizing and optimisation without blocking implementation of the metric definitions.",
  "Business Owner + Analytics",
  "Metric/source/cohort; period; baseline; desired improvement; confidence/caveat; report reference.",
  "Examples: contactability, qualification, conversion, re-engagement or cross-sell rates. Separate aspirational business targets from mandatory acceptance criteria already captured in MH-40/MH-50.",
  "LS-03, CO-04","12.2","§4 (Measures)",
  "Split Base CO-04: definitions/launch acceptance Must; historical baselines and stretch targets optional.")
C = "Market context and goals"
q(G,C,"Future roadmap and improvement context",
  "Which new sources, products, channels, system changes or process improvements are being considered beyond the agreed initial build?",
  "Helps plan later phases without expanding launch scope or blocking current configuration.",
  "Business Owner + Digital/Marketing + Technology Lead",
  "Idea/change; expected benefit; indicative timing; dependencies; maturity/approval status.",
  "Use MH-03 instead if a planned change already constrains the initial design. Include non-blocking pain points and longer-term objectives; do not treat ideas as approved requirements.",
  "MG-04, LS-07, SI-09","10.4, 13.1","§2 (fact versus preference)",
  "Build-impacting constraints separated into MH-03.")
C = "Lead processing and qualification"
q(G,C,"Richer segmentation and personalisation",
  "What additional customer attributes, preferences or behavioural insight could improve segmentation and message relevance beyond launch needs?",
  "Supports more effective personalisation; initial eligibility and contact-selection rules are already captured.",
  "Marketing + Customer Data Owner + Privacy",
  "Attribute/insight; potential use; available source; permitted purpose; expected benefit; effort/gap.",
  "Offer only approved or potentially approvable uses; identify unknown permissions. Required data belongs in MH-11/MH-15/MH-16/MH-24, not here.",
  "QP-01, EC-03","7.2; §6 stage 6","", "Optional optimisation refinement of source topics, not an explicit mandatory DOCX request.")
q(G,C,"Scoring and AI opportunities",
  "Where could additional prioritisation signals, AI or automation improve results after the initial build?",
  "Identifies future enhancements without making an advanced model or new AI capability a prerequisite.",
  "Distribution + Digital/Marketing + Model/Data Owner",
  "Opportunity; current limitation; expected benefit; candidate signals/data; human oversight; indicative priority.",
  "Examples only: better lead ranking, lead insights or advisor support. Launch priority rules are in MH-17; current dependencies in MH-19; policy limits in MH-31.",
  "QP-02","10.4, 9.3","§2 (fact versus preference)")
C = "Customer engagement and channels"
q(G,C,"Nurture and content learning",
  "What past journey, message, channel or timing results could help improve nurturing effectiveness?",
  "Provides evidence for better content and journey optimisation after required behaviour is defined.",
  "Marketing/Campaign Operations + Analytics",
  "Journey/content variant; audience; period; observed result; learning; evidence; proposed improvement.",
  "Include relevant non-converted, dormant, up-sell or cross-sell journeys. State whether a result is measured or anecdotal. Required launch content and sequence remain in MH-21/MH-25.",
  "EC-04, EC-06, CO-04","7.3a, 12.2","", "Optional synthesis of nurture practice and available baselines.")
C = "Lead processing and qualification"
q(G,C,"Existing AI and automation results",
  "Where available, what results or lessons have existing AI and automation produced in this market?",
  "Helps judge future opportunities; performance evidence is not needed to connect known launch dependencies.",
  "Digital/Marketing + Distribution + Analytics",
  "Capability; measured or qualitative outcome; baseline/comparison; period; limitation; supporting evidence.",
  "Reference existing capabilities in MH-19 without repeating their integration requirements. Include coaching, role-play or content-generation results only if used locally.",
  "","10.3","", "Request 10.3 is Must overall but says results 'if available'; results retained as optional.")
C = "Conversion, outcomes and measurement"
q(G,C,"Additional analytics and feedback",
  "What additional measures, attribution analysis, reports or review routines would improve decisions beyond launch requirements?",
  "Identifies useful analytics and operational improvements that do not block a functioning platform.",
  "Analytics + Business/Marketing/Sales Owners",
  "Report/measure or review idea; user/decision; desired breakdown/frequency; data need; expected benefit; priority.",
  "Include advanced attribution or deeper funnel learning only if not needed for launch. Put required definitions/reporting in MH-38/MH-40 and operational alerts in MH-48.",
  "CO-03, CO-04, CO-06","9.5, 12.3; §6 stage 11","§4 (Measures)")
C = "Lead journey and lifecycle"
q(G,C,"Historical journey examples",
  "Can you share successful, unsuccessful or exception lead journeys that illustrate how the market works today?",
  "Adds practical context and exposes optimisation opportunities; agreed test cases are collected separately.",
  "Operations + Data Owner",
  "Up to three masked timelines: steps; systems; owner changes; outcome; lesson or issue.",
  "Use approved masked examples or screenshots. Real historical case studies are optional; do not delay the synthetic/representative acceptance cases required in MH-50.",
  "LJ-08","§2 examples; §6","§6 examples",
  "Split Base examples into Must acceptance cases and optional historical evidence.")
C = "Market context and goals"
q(G,C,"Other useful context",
  "What other market context or improvement ideas would help AIAE deliver better results without changing the initial build requirements?",
  "Captures useful local insight without turning an open-ended request into a launch blocker.",
  "Market Coordinator + Relevant Functional Owner",
  "Context/idea; relevant journey or capability; potential benefit; evidence/owner if known.",
  "If the answer reveals a real build dependency, record it under MH-03 with impact, owner and decision date rather than leaving it optional.",
  "","13.1","§7 materiality test")


CATEGORY_ORDER = [
    "Market context and goals", "Lead origination and source inventory", "Lead capture and intake",
    "Lead processing and qualification", "Lead journey and lifecycle", "Customer engagement and channels",
    "Consent, regulation and data governance", "Systems and integrations",
    "Conversion, outcomes and measurement", "Operations and platform readiness",
]
ROWS.sort(key=lambda r: ([M, G].index(r["sheet"]), CATEGORY_ORDER.index(r["category"])))
ID_MAP = {}
for sheet in [M, G]:
    for number, row in enumerate([r for r in ROWS if r["sheet"] == sheet], 1):
        ID_MAP[row["id"]] = ("MH" if sheet == M else "GH") + f"-{number:02}"


def remap(text):
    return re.sub(r"\b(?:MH|GH)-\d{2}\b", lambda m: ID_MAP[m[0]], text)


for row in ROWS:
    for key in list(row):
        if isinstance(row[key], str):
            row[key] = remap(row[key])


def check_sources():
    for name, digest in json.loads((HERE / "source_hashes.json").read_text()).items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name


def make_workbook():
    check_sources()
    assert not OUTPUT.exists(), f"Refusing to overwrite {OUTPUT}"
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.title = "MetLife AIAE Market Lead Management Questionnaire v2.0"
    wb.properties.subject = "Build dependencies and optional optimisation inputs"
    wb.properties.creator = "AIAE"
    headers = ["Question ID", "Category", "Topic", "Open Question", "Why This Matters",
               "Suggested Respondent", "Recommended Answer Format", "Evidence / Example Requested",
               "Market Response — Today", "Market Response — Needed / Proposed", "Source / Traceability"]
    widths = [13, 28, 24, 61, 43, 29, 52, 65, 48, 48, 43]
    navy, blue, teal, text = "123850", "0875AD", "169B9B", "263B49"
    thin = Side(style="hair", color="D8E4EB")
    for sheet_name in [M, G]:
        ws = wb.create_sheet(sheet_name)
        ws.sheet_view.showGridLines = False
        ws.sheet_view.zoomScale = 85
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.sheet_properties.tabColor = blue if sheet_name == M else teal
        entries = [r for r in ROWS if r["sheet"] == sheet_name]
        notes = [
            f"MetLife | AIAE Lead Management Platform | v2.0 | {sheet_name} | {len(entries)} questions",
            ("MUST HAVE: answers needed to design, configure, integrate, build or validate the agreed initial platform. Confirm scope first (MH-01); detailed answers are required only for included capabilities."
             if sheet_name == M else
             "GOOD TO HAVE: optional information that improves results or future planning. Answer only where readily available; these items do not block the agreed initial build."),
            "Complete Today with current facts; use Needed / Proposed for required launch changes (Must Have) or optional ideas (Good To Have). Link approved evidence or a response table in either cell. Unknown: TBC + owner + decision date. Not applicable: give a reason. Never include credentials or unmasked customer data.",
            "Sources: Base = MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v1.1.xlsx (Open Questions IDs); Request = Market_Validation_Request_v0.6_5th Nov_AG.docx; Approach = Market_Validation_Approach_v0.6_5th Nov_AG.docx. References use document sections/question numbers; refinements are labelled.",
            "Classification follows build dependency, not the documents' regional-standard test. Both DOCX filenames say v0.6 but internal headings say Draft v0.3, 4 November 2026; confirm revision at sign-off. A/B/C/D applies only to supplied stage/gate baselines: matches / partly / different / not applicable or not done today; explain differences and required changes.",
        ]
        for idx, note in enumerate(notes, 1):
            ws.merge_cells(start_row=idx, start_column=1, end_row=idx, end_column=11)
            c = ws.cell(idx, 1, note)
            c.font = Font(name="Calibri", size=16 if idx == 1 else 11,
                          bold=idx <= 2, color="FFFFFF" if idx <= 2 else text)
            c.fill = PatternFill("solid", fgColor=navy if idx == 1 else (blue if sheet_name == M else teal) if idx == 2 else "E9F2F7")
            c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.row_dimensions[idx].height = 30 if idx <= 2 else 36
        for col, header in enumerate(headers, 1):
            c = ws.cell(6, col, header)
            c.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=blue if sheet_name == M else teal)
            c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[6].height = 34
        ws["I6"].comment = Comment(remap("Describe the actual process today. You may link a structured table or approved evidence. For MH-04/MH-32, include A/B/C/D per stage/gate and explain B/C; distinguish 'not applicable' from 'not done today'."), "AIAE")
        ws["J6"].comment = Comment("Must Have: give the required launch behaviour separately from today; if unchanged, say so. Good To Have: give optional improvements. TBC items need an owner and decision date. A current gap is not automatically a requested feature.", "AIAE")
        ws["K6"].comment = Comment("Base refers to question IDs in the original v1.1 Open Questions sheet. Request and Approach refer to the supplied DOCX section/question numbers. Broader topic support is distinguished from explicit detail. Source labels are not copied as build priorities.", "AIAE")
        prev_category = None
        section = 0
        for rowno, item in enumerate(entries, 7):
            if item["category"] != prev_category:
                section += 1
            values = [item[k] for k in ["id", "category", "topic", "question", "why", "respondent", "answer", "guidance"]] + [None, None, item["trace"]]
            line_counts = []
            for col, value in enumerate(values, 1):
                c = ws.cell(rowno, col, value)
                c.font = Font(name="Calibri", size=11, color=text, bold=col == 1)
                c.alignment = Alignment(wrap_text=True, vertical="top")
                c.fill = PatternFill("solid", fgColor="FFF4D6" if col in (9,10) else "F4F7F9" if section % 2 == 0 else "FFFFFF")
                c.border = Border(bottom=thin, right=thin, top=Side(style="medium", color=blue if sheet_name == M else teal) if item["category"] != prev_category else thin)
                # Conservative wrapping allowance for Excel's proportional font and padding.
                nchars = max(8, int(widths[col-1] * 0.88))
                count = sum(max(1, len(textwrap.wrap(part, width=nchars, break_long_words=True))) for part in str(value or "").split("\n"))
                line_counts.append(count)
            ws.row_dimensions[rowno].height = max(100, max(line_counts) * 16 + 16)
            assert ws.row_dimensions[rowno].height <= 409, (item["id"], line_counts)
            prev_category = item["category"]
        for col, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(col)].width = width
        ws.freeze_panes = "D7"
        ws.auto_filter.ref = f"A6:K{ws.max_row}"
        ws.print_title_rows = "1:6"
        ws.print_options.horizontalCentered = True
        ws.print_area = f"A1:K{ws.max_row}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A3
        ws.page_setup.fitToWidth = 2
        ws.page_setup.fitToHeight = 0
        ws.oddFooter.center.text = "AIAE | " + sheet_name + " | Page &P of &N"
        ws.sheet_state = "visible"
    wb.save(OUTPUT)
    check_sources()
    (HERE / "questionnaire_content.json").write_text(json.dumps(ROWS, ensure_ascii=False, indent=2), encoding="utf-8")
    return OUTPUT


def verify(path):
    w = load_workbook(path)
    assert w.sheetnames == [M, G]
    expected_ids = {r["id"] for r in ROWS}
    all_questions = []
    for s in w:
        assert s.sheet_state == "visible" and s.freeze_panes == "D7"
        assert s.auto_filter.ref == f"A6:K{s.max_row}"
        assert not any(d.hidden for d in s.row_dimensions.values())
        assert not any(d.hidden for d in s.column_dimensions.values())
        expected = [r for r in ROWS if r["sheet"] == s.title]
        assert s.max_row == len(expected) + 6 and s.max_column == 11
        for idx, item in enumerate(expected, 7):
            vals = [s.cell(idx,c).value for c in range(1,12)]
            assert all(vals[c] for c in [0,1,2,3,4,5,6,7,10])
            assert vals[8:10] == [None, None]
            assert vals[0] == item["id"] and vals[3] == item["question"] and vals[10] == item["trace"]
            all_questions.append(vals[3])
            for val in vals:
                for ref in re.findall(r"\b(?:MH|GH)-\d{2}\b", str(val or "")):
                    assert ref in expected_ids, (item["id"], ref)
        assert not any(c.data_type in ("f","e") for row in s for c in row)
    assert len(all_questions) == len(set(all_questions))
    source = load_workbook(BASE)["Open Questions"]
    base_ids = [source.cell(row,1).value for row in range(2,source.max_row+1)]
    coverage = {bid: [r["id"] for r in ROWS if bid in re.findall(r"[A-Z]{2}-\d{2}", r["base"])] for bid in base_ids}
    assert all(coverage.values()), coverage
    used = set(bid for r in ROWS for bid in re.findall(r"[A-Z]{2}-\d{2}", r["base"]))
    assert used == set(base_ids), used - set(base_ids)
    check_sources()
    lines = ["V2.0 BASE QUESTION DISPOSITION", "All 63 original questions reviewed. Original priorities are Critical/High/Medium, not Must/Good.", "Every retained topic is refined for current versus required initial behaviour; references below identify consolidation/splits.", ""]
    for row in range(2,source.max_row+1):
        bid = source.cell(row,1).value
        destinations = coverage[bid]
        action = "Reworded/refined"
        if len(destinations) > 1:
            action = "Split/refined across related requirements"
        if any(len(re.findall(r"[A-Z]{2}-\d{2}", r["base"])) > 1 for r in ROWS if r["id"] in destinations):
            action += "; overlapping content consolidated"
        lines.append(f"{bid} | {source.cell(row,3).value} | Original: {source.cell(row,6).value}, {source.cell(row,7).value} | {action} | {', '.join(destinations)}")
    lines += ["", "Removed detail: LS-04 campaign-budget ownership (no identified initial-build dependency).", "Removed structure: stale Read Me inventory-sheet references, broken Response Summary formulas, hidden Lists sheet and redundant Priority/Scope columns. Classification now follows the two sheet names; scope is recorded in answers."]
    (HERE / "base_disposition.txt").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"output":str(path),"counts":{s.title:s.max_row-6 for s in w},"base_questions_mapped":len(coverage),"source_hashes_unchanged":True,"max_row_height":max(d.height or 0 for s in w for d in s.row_dimensions.values())},indent=2))


if __name__ == "__main__":
    verify(make_workbook())
