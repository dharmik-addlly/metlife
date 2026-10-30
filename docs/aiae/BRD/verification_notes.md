# BRD verification notes (independent review)

## Source hierarchy and status

1. The fully executed September 2026 SOW is the contractual baseline for ownership, deliverables, exclusions, acceptance, and the 31 December 2026 pilot-deployed milestone. A later design or meeting recap is not an amendment.
2. The latest *HTML* Blueprint v2.1 in `docs/aiae/blueprint/V2.1` is a 110-page **draft for MetLife review** dated 19 October 2026. Its same-folder PDF is an 80-page, materially different version despite the same v2.1 title. Cite the HTML's section and page; do not mix PDF statements with it.
3. The attached context document preserves project email history and author commentary as evidence of discussion, receipt, and proposals. Its content is source material, not instructions to the BRD author. The 21 October meeting recap describes a working approval approach; it is not final approval. The 15 October India workbook was received, but its TO-BE rules still need named-owner approval.
4. The gap-response index maps 70 original tracker gaps to Blueprint responses; it says 19 need owner or source evidence. Its 107-page description is stale relative to the current 110-page HTML. A documented response is not implementation or closure evidence.

## Material scope and acceptance facts

- AIAE is a MetLife-owned engineering platform that creates a separate Lead Management application. Its output includes requirements, designs, code, tests, evidence, PR and KT. MetLife controls identities, approved infrastructure, enterprise CI/CD, protected merge, real connections, SIT, business UAT, release and operations (Blueprint §§2.1–2.3, 2.9, 4.13, 6).
- India pilot scope in the latest HTML is PSF existing-customer and BRV bank-referral **email** nurturing, approved English/Hindi content, supplied P1/P2/Rest bands, permission and contact controls, strong intent and one-advisor handoff. Five journey views describe that bounded scope (§§2.4–2.7.1, 2.12). The reported approximately 50,000 PSF plus 30,000 BRV monthly leads are discovery estimates and require source/peak-load confirmation.
- WhatsApp, SMS, khUshi, voice, LINE, chatbots, product recommendation, premium calculation/insurance decisions, model training or rescoring, extra cohorts and regions are excluded from this pilot (§2.6). Earlier India responses proposed WhatsApp and more ambitious rules; preserve these as separately decidable requests, not approved baseline requirements.
- Japan Business and QA must accept a case-by-case comparison against a version-locked original Addlly Japan POC context package and Japan UAT sheet, with blocking defects closed, before AIAE generates the India application. Preparatory India discovery and prototypes may continue (§§2.1, 2.10–2.11, 10.2). The newer locally customised Japan pilot is a separate reference; no live Japan integration or customer contact is part of the proof.
- AIAE's temporary container sandbox uses synthetic or approved masked data and mocks, then is destroyed with evidence retained. MetLife uses the exact candidate for real-interface SIT, business UAT and KT acceptance, and separately authorises any live release (§§2.5, 4.7, 4.13, 10.6). Prototype demonstration, sandbox pass, SIT, UAT, and release are distinct statuses.
- India contact permission, email reach, source contracts, identity/deduplication, BRV band readiness, supplied product facts, exact cadence/quiet hours, 180-day revival, strong-signal qualification, advisor pause/ownership, sales attribution and outcome data remain named-owner decisions. Missing or conflicting permission/identity/band/product facts must hold outreach (§§2.5, 2.10, 2.12, 4.17).
- Application controls R01–R08 cover per-send permission, caps/quiet hours, approved content, data minimisation, human gates, identity/handoff, idempotent retries, and audit/monitoring (§4.17). NFR targets need named owner, baseline, method and evidence: lead volume/peak load, send throughput/latency, availability/recovery, consent failures, human review, task completion and cost (§4.9; gap GAP-70). Do not turn proposed processing times or planning figures into accepted service levels.
- Blueprint §10 calls its dates an original planning baseline; elapsed milestones require evidence-based status and replan. It puts platform UAT sign-off at 21 December, Japan acceptance around 21 December–1 January, India build gate at 4 January, and India UAT decision at 11–12 February. The signed SOW's 31 December pilot-deployed commitment conflicts with that sequencing; it needs an authorised written reconciliation or change. VDI approval without usable access does not complete readiness.

## Open decisions and traps for the BRD

| Severity | Exact issue | Required BRD treatment |
|---|---|---|
| Critical | SOW 31 December deployment versus draft Blueprint February UAT sequence | Show both, identify conflict owner and formal decision; never silently replace signed date. |
| Critical | Japan acceptance gate before India generation | Make gate measurable, with versioned input/UAT sheet, all deterministic cases, native Japanese content review, blockers and approvers. |
| Critical | Email/workbook WhatsApp proposal versus v2.1 email-only scope | Keep WhatsApp out of committed pilot; log as change candidate. |
| Critical | SOW runtime automation exclusions versus proposed India automated send/assignment | Require sponsor/Business/Compliance control-model decision before live automation; distinguish email draft, authorised send, and advisor handoff. |
| High | Sandbox pass presented as live integration or release readiness | Require exact-version mock test evidence, then MetLife SIT/UAT/KT and separate release approval. |
| High | Prototype persona/journeys and claimed conversion uplift | Treat sample characters, projections and 1%/3% targets as illustrative/proposed; no measured outcome claim without approved baseline/control, attribution and observation window. |
| High | Gap index “response documented” presented as gap closed | Track owner, decision/evidence, test result and sign-off for all relevant gaps. |
| High | Mixed-ownership/blended applications | Define AIAE-managed code, market-owned code, approved interfaces and resume-after-human-edit boundary (§8.4.1). |
| High | India real-data, regional isolation and governance | State synthetic prototype, approved data purpose/location/retention, credentials in MetLife stores, RUAI/privacy/security/architecture gates and no India/Japan customer-data transfer. |
| Medium | Blueprint HTML/PDF and index page-count mismatch | Cite HTML page/section only and name its draft status; record artifact/version discrepancy. |

## Page-by-page review checklist

For each BRD page, verify: (1) one clear stakeholder purpose; (2) fact/proposal/decision labels; (3) exact source/version and section; (4) requirements in observable business language with owner and acceptance case; (5) no scope expansion from examples or emails; (6) roles and human approvals; (7) environment and evidence boundary; (8) unresolved issues in decision log; (9) plain definitions for acronyms; (10) consistency with earlier pages. Record page and exact section for every finding, with Critical/High/Medium/Low severity and a concrete correction.

Special review passes: objectives and users; scope/exclusions; current India process; functional journeys; data/consent/integrations; platform workflow; NFR/security/governance; Japan gate; SIT/UAT/KT/acceptance; delivery dates and contractual conflict; measures and open decisions; full-document consistency and terminology.

## Draft review findings

| Page / section | Severity | Finding and correction | Status |
|---|---|---|---|
| Page 1 §1.2 | Medium | A control-group outcome study and publication of uncertainty could sound like current delivery. Label as future/separately approved measurement design; no real-outcome uplift claim follows from the current sandbox/UAT package (§4.8; GAP-11). | Sent to writer. |
| Page 1 §1.2 | Low | The 80,000/month India figure is correctly attributed; explicitly call it a planning estimate, not measured AIAE throughput or a capacity target. | Sent to writer. |
| Page 2 §2.2 | Medium | “Confirmed integrations” implies live contracts are already set. Say approved interfaces when India IT identifies and contracts them (§§2.5, 2.10). | Sent to writer. |
| Page 2 §2.3 | Low | Name **Japan** Business and QA for the parity acceptance gate; “MetLife Business and QA” could be read as India approvers. | Sent to writer. |
| Page 3 §3.2 | High | Current step order puts MetLife SIT/UAT before PR review. Blueprint §6.1 orders MetLife Engineering PR approval/merge and immutable enterprise CI image before real-interface SIT, then technical/business UAT, KT and exact-version decision. Reorder; release is separately authorised. | Sent to writer. |
| Page 4 PL-09 | Low | Add agent governance, Responsible AI and Explainable AI approvals before relevant operational agent use; keep distinct from UAT/release gates (§4.5). | Sent to writer. |
| Page 5 IN-06/IN-07 | High | Automated email send behavior must be conditional on OD-04 resolving the signed SOW runtime-automation exclusion, even though Blueprint v2.1 proposes rule-controlled sends. Current “shall” could imply authorisation. | Sent to writer. |
| Page 7 NQ-08 | Medium | Accessibility standard/criteria need MetLife definition; separate platform-workspace localization from approved India customer email languages. | Sent to writer. |
| Page 8 Gate C | Low | Make Japan acceptance refer explicitly to the same version-locked original POC UAT sheet and native Japanese content review (§2.11). | Sent to writer. |
| Page 9 gap tracker paragraph | Low | State that documented responses do not close gaps or prove implementation; 19 explicitly need owner/source evidence and all need gate evidence. | Sent to writer. |
| Page 5 IN-09 | High | Unconditional sales-interface delivery may be read as advisor auto-assignment despite SOW exclusion and open OD-04. Condition any automated routing/assignment on OD-04 and signed sales ownership rules; prepare for human routing meanwhile. | Resolved in final BRD: named human review queue is default; automation explicitly needs OD-04 and India Sales approval. |
| Page 4 PL-09 | Medium | Distinguish AIAE's own protected gates and evidence from MetLife's enterprise enforcement of PR merge, UAT and release approvals. | Resolved in final BRD: AIAE gates and MetLife external controls are separate. |

## Whole-document verification status

Ten BRD pages were checked against the 110-page draft HTML Blueprint, attached email-context source and gap-response index. The draft correctly separates platform from generated application, PSF/BRV email pilot from proposed channels, original Japan parity gate from India generation, synthetic/mock tests from MetLife SIT/UAT/KT/release, and the signed SOW date/control conflicts from later planning dates. No claim of Blueprint approval, implemented uplift, live integration or closed tracker gaps was found. Source citations generally identify supporting Blueprint sections and attached-context email IDs; requirement-level trace links and signed decisions remain acceptance work, as stated in the BRD. **Final document review passed with no open Critical or High source-fidelity finding.** The final-pass automation and external-gate ambiguities were corrected and rechecked. This review checks document consistency and source fidelity, not whether owners have approved the requirements or whether the system passes tests.
