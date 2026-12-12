# Japan Lead Nurturing · Test 567

[Live project](http://localhost:5174/systems/469f4926-59b6-4188-a38e-b333456dac32)

| Evidence | Verified result |
|---|---|
| Project | `test567-japan`, market JP, version `e916e60b-1ca6-4472-95b3-6de45b2075c1` |
| Delivery destination | AIAE confirmed the private repository `lovishaddlly/test567` and bound the project to `development`. |
| Inputs | Five Japan reference documents/workbooks, four synthetic intake workbooks, delivery brief and operator QA sheet. The intake sample contains 12 quotes, four consultation requests, two seminars and four analytics events. |
| Context | Approved artifact `32b0cdb6-82d9-43a7-8a05-b8fd2067a752`. Four recorded decisions cover suppression, Vertex AI Gemini, analytics intake and duplicate handoff reviews. |
| Requirements | Approved artifact `be66a834-3d64-47ac-8a99-69662befe278`. Its 14 stories cover LN-01 through LN-11. One automatic review retry recovered from a misformatted evidence citation. |
| Data Design | Run `a318f145-5495-43b1-8971-24b76d0cebcf` started with the four synthetic workbooks selected. |
| Source inventory | Artifact `6eb758cf-81f5-45d7-9d22-ca20296b7b61` matches all 46 observed workbook headings across the four synthetic source files. The separate complete Japanese email copy catalogue was subsequently attached as supporting material. Its redundant queued Context refresh was cancelled before execution. |
| Earlier mapping | Mapping `b006bbbd-e1fd-4d30-8b78-9151dc8da2da` accounts for all four source schemas and traces feasibility to all 14 approved story IDs. A mistaken QA suggestion about replacing story identifiers was withdrawn. The revised artifact preserves the story IDs, the positive suppression flag and the unknown-permission hold. |
| Earlier workflow | Approved revision `ea1624a1-41d7-4435-82b2-b4e6041ffec8` includes all five human gates, required G2 on S6/S7 before the with-email/without-email split, replay-safe handoff, live-event routing, and a due timer that rechecks current eligibility. |

## Runtime state review

The second ER draft (`f396ef90-1a00-4ad4-997a-d54f51989dd8`) contains Lead, Campaign Engagement Event, Human Review Item, Audit Log Record, Adviser Handoff Brief and User Account. QA withheld approval. The outstanding question is whether the application can resume each pending lead and reconcile every external effect after interruption.

These are logical responsibilities to verify in the replacement design. Records may share a table when their keys, history, permissions and retention support it.

| Responsibility | Identity and ownership | Recovery check |
|---|---|---|
| Lead workflow and checkpoint | Link a lead and journey instance to a stable thread. The workflow engine owns the checkpoint and next node. | Restart while waiting at a gate. Reopen the same thread at the pending gate. |
| Human review | Identify the gate occurrence, subject, draft revision, reviewer and decision. A lead can have multiple reviews. | Reject and revise a draft. Submit an old approval and verify that the new revision still requires its own decision. |
| Incoming event | Record the source event identity, lead, event time and processing outcome. | Deliver the same event twice. Observe one transition and one business effect. |
| Pending timer | Link the scheduled action to its thread, due time, attempt and disposition. | Restart before the due time. Recheck current consent and eligibility when the timer fires. |
| Approved message and dispatch | Link the exact approved content to a durable send intent and stable delivery key. Keep the outcome or receipt and provider reference. | Interrupt after dispatch and before acknowledgment. Reconcile an uncertain outcome using provider evidence or hold it for review. |
| Adviser handoff | Link the handoff to its approval, lead, brief revision and receipt. | Resume twice after the G4 decision. Verify one adviser handoff. |
| Operator and reporting views | Connect the review queue, lead detail, campaign history and reported metrics to the records that supply them. | Compare the visible queue and metrics before and after restart, replay and suppression. |

The reference implementation links LangGraph threads to leads, creates human interrupts at G1–G5, and models timers and pending mail separately. Test 567 must demonstrate its own recovery behavior. The application requirements and checkpoints above describe QA expectations, not executed results.

### Platform regression evidence

- A fresh Data Design conversation previously discarded the selected source IDs. The failing integration test saw an excluded file in the provider request. The fixed request retained the explicit selection. Test 567 run `83bfe30c-244e-49b5-9c7c-75b58fb4c4b8` reported reading and reviewing all seven selected documents.
- A separate live Gemini architecture exercise used two fictional BRDs without any framework names. The order workflow with approval, restart, timer and duplicate delivery selected LangGraph and its SQLite checkpointer. Its graph included submission, review wait, timer recheck, dispatch and checkpoint storage. The stateless temperature converter omitted runtime orchestration. These exercises tested design selection only.
- The replacement mapping revision 3 added a checkpoint, a timer and an outbox. QA requested explicit approval-revision linkage and delivery deduplication/acknowledgment before approving it. The ER recovery view passed an isolated Chrome check for its saved row, column headings and keyboard navigation.
- The separately provisioned Japan evaluation image imported the Gemini SDK (1.75.0), LangGraph (1.2.15) and SQLite checkpointer (3.0.3) with network access disabled. This establishes package availability only. Live generated-app inference remains to be exercised.

### Approved runtime mapping

Revision 4 (`0dc1f2ff-ec5e-4fb3-a935-93916acfaea1`) was approved for flow design. The canonical lead carries the stable thread ID. The human review record has a decision episode, revision number and active-revision indicator. The outbox names the approved review and decision episode, logical idempotency key, receipt outcome and simulated receipt timestamp. Engine checkpoints and timers have separate identities. These are design fields; runtime proof is pending.
- Flow revision 5 (`40fc40f0-d35c-428c-afb2-16840d612bf1`) passed technical review. Steps 34–35 trace authorized operator reads to queue, lead detail, timeline and analytics views. Steps 11 and 17–18 trace consent re-evaluation and simulated dispatch. The graph also includes all five human gates and separate timer and event paths.

### Saved state records

| Approved entity | Responsibility | Selected fields |
|---|---|---|
| Canonical Lead Record | instance | `lead_id`, `thread_id`, `journey_state` |
| Campaign Engagement Event | inbound event | `event_id`, `lead_id`, `event_type`, `event_timestamp` |
| Human Review Item | review | `review_id`, `decision_episode_id`, `version_number`, `is_active_revision`, `thread_id` |
| Adviser Handoff Brief | handoff | `brief_id`, `decision_episode_id`, `lead_id` |
| Workflow Execution Checkpoint | checkpoint | `thread_id`, `checkpoint_id` |
| Scheduled Workflow Timer | timer | `timer_id`, `thread_id`, `due_at`, `status` |
| Email Outbox Message | outbox | `outbox_id`, `review_id`, `decision_episode_id`, `idempotency_key`, `receipt_outcome`, `simulated_receipt_timestamp` |
| Unlinked Event Exception Queue | Exception awaiting reconciliation | `exception_id`, `source_id`, `reason`, `status` |

- The ER reviewer found a real missing owner for unlinked incoming events. Mapping revision 5 (`22d8d708-400a-4a81-87ff-8835147f427e`) added ENT-010, an independently keyed exception queue that retains source, payload, reason, creation time and status without requiring a matched lead. It preserved ENT-001 through ENT-009. The correction used the native mapping revision command on the existing workflow thread. The combined backend regression run passed 99 tests.

### Approved workflow and ER

The approved application flow `acbf0ead-6d59-42c9-a0ed-be55511ba1e6` traces unmatched events to their queue and exposes operator reads in steps 34 and 35. ER revision `1b794bc4-3aa1-4abf-9042-a80d1278b9de` contains ten entities and eight recovery records. REL-006 links a lead's assigned thread to exactly one current checkpoint head. The saver owns checkpoint history. Review episodes retain separately keyed revisions. The outbox retains a stable idempotency key and simulated delivery receipt.

A platform regression test reproduced a blocked architecture regeneration after an approved ER was reopened and its downstream review invalidated. With the fix, approving the replacement ER creates a fresh architecture review. The combined backend suite passed 101 tests. Crash recovery, episode isolation and dispatch deduplication on the generated Japan application still require executable Build evidence.

[Entity catalogue, relationships, recovery triggers and runtime acceptance](Japan-ER-and-recovery.md)

### Application architecture

Revision `22724627-55ec-4a86-8287-44a62a0b26c7` maps all 14 requirement stories. The AI workflow shows both G2 consultation routes. A captured email leads to a Japanese draft and G1 approval. A consultation without email proceeds to the adviser brief and G4 review. The development runtime selects LangGraph, its SQLite checkpointer and the Google Gen AI SDK for Vertex. The design explicitly requires atomic ENT-009 dispatch reservation on concurrent work and retry. Production cloud components in the infrastructure view are deployment proposals.

### Accepted test coverage

The approved baseline `c1bb1522-97ff-4752-8525-5dceb3fef42b` contains 49 active cases. TC-050 exercises a real service-process restart using persisted data, two isolated leads, and duplicate dispatch. TC-051 covers both post-G2 consultation routes. TC-052 requires a below-threshold CTA update to honor cadence and contact caps. These are acceptance criteria. Execution results will be recorded against the generated application's exact source revision.

### Operator prototype review

The initial six-screen prototype overflowed the phone viewport. Revision `77f47058-7a31-48ad-b9dc-37db7d415763` expanded to 13 screens. Four operator journeys were exercised from sign-in through actual navigation controls at 390, 768 and 1440 pixels. A separate locale probe found that the first language-toggle click left dashboard text unchanged. QA requested a consistent initial locale and working leads and activity lists.

For AIAE, the native Chromium validator now distinguishes script parse failures from sign-in failure. The reviewer receives a SHA-256-bound report of the navigation exercised on a candidate. An offline Chromium regression reproduced the malformed multiline string; the combined 159 affected backend tests also passed.

Prototype `8d215fe6-cd0a-435c-8df2-23d53b20ff39` passed four complete click-through journeys at 390, 768 and 1440 pixels with no document overflow. All 13 planned screens are present. Switching JP/EN preserved visible lead and thread identifiers at all three sizes. Two Japanese labels use different wording after switching back to Japanese (seed intake and analytics). Reconcile those labels in the built interface. The latest mobile correction used an anchored HTML edit. Earlier comments that were already addressed had incorrectly caused broad rewrites. The same-conversation regression and production-format scope tests now cover that case.

### Checkpoint enrollment correction

The native synthetic-data run `5f37e0c7-7593-4c2d-96c7-4bbd8872e631` failed validation. Lead.thread_id is nullable and unique when assigned. The stored REL-006 minimum requires a checkpoint even before enrollment. A draft created 27 placeholder checkpoint rows for 27 leads. The test-data package and Build have not been approved. AIAE now rejects this contradictory combination during ER validation. Test 567 needs an authorized correction of the already approved ER and revalidation of its downstream artifacts.

An offline reproduction used one imported lead, a null thread ID and zero checkpoint rows. The saved ER produced one relationship violation. In a local copy, setting REL-006 to zero checkpoint heads per unenrolled lead and requiring one owning lead per head removed that violation. The same input then passed the full table validator with zero errors. This experiment did not edit any saved project artifact or approval.

The affected backend suite ran 182 tests. The first run passed 180 and skipped two Docker browser checks. Both skipped checks passed when run separately with offline Chromium enabled. Ruff and the Git diff whitespace check also passed.

The authorized ER revision `b1eeb0f4-60dd-4074-971e-da80402c2c1f` was validated and approved. A structured diff showed only REL-006’s two endpoint minima and rationale changed. One fictional unenrolled lead with no checkpoint passed against the stored revision. AIAE retained the original Architecture, Test Cases and Prototype signer, decision and date and invalidated their use as current sign-offs. Architecture revalidation started.

Architecture revision `541e194d-ee8d-406c-980c-1259eee8f35d` was approved. Revalidation of the earlier test suite exposed loss of three prior retirement entries in the structured candidate. The AIAE fix restores them and requires an exact markdown round-trip before reusing a baseline. Test suite revision `748da20a-bedb-41dd-852f-434397f3209b` retains the same 49 active cases and three replacements and has SHA-256 `f38d4c0f8853f537460a14de3d1939c7e8b7a50fd79e9f27b6e37c61887fb708`. The native review succeeded.
### Current downstream approvals

The approved case suite `5d7f43c5-8427-4b8b-8d68-5a0f34a604d0` contains 49 active cases. TC-030 now checks that a dormant lead waits for G3 and receives no outreach before approval. The prototype `e3a97d11-e53b-4520-a7df-16ff2baf9722` passed interaction checks at 390, 768 and 1440 pixels. The approved synthetic dataset `8bbdc778-0cdc-4f2b-aae1-245350cc35b6` contains 10 tables, 49 case dispositions and zero seeded checkpoints. Runtime restart and deduplication remain execution checks for the built application.


The implementation plan `c4517429-04b8-4aa5-a1f8-4adea5270d41` passed the native review, independent review and task-placement checks. Build `79124d75-d55e-4717-842e-6c1f6339dc04` started on the pinned development branch. Three planning questions received UAT-scoped answers for operator sessions, journey scoring and missing-input routing. Market policy and production acceptance remain open.

### Build verification of contact history

The independent reviewer rejected generated checks for TC-028 and TC-024 in two successive builds. Both tests skipped the event that should cause dormancy. In the approved dataset, TC-028 references row 8 of ENT-001. That row identifies LEAD-801 in journey S1. Its count check counts one lead matching those fields. The row supplies no value for previous contacts. An executable test must establish five contacts on that lead, run the approved evaluation and observe dormancy and held outreach.

AIAE now supplies case-specific fixture row values to the verification writer and reviewer. The synthetic-data instructions also ask for the operations needed to establish missing history. The recorded findings remain available to engineering and to automatic repair. The project run response, event replay and Build timeline were checked against the saved TC-028 failure to verify their user-facing recovery text. Build run `aa0ff8b9-2ff8-49a3-9cbc-9ebda0a81464` started using the updated worker.

During the live retry, the combined review found two additional issues in separate test groups. Progress event 213 recorded “Correcting and rechecking acceptance tests” on the same run. The other 14 groups retained their reviewed checkpoints. This verifies that these findings entered automatic repair during the original run.


The updated worker corrected three rounds of combined verification findings within one build and moved to isolated execution. The first approved task, TASK-002, merged into development at `cc104ef8ce50de1b048c09a3b3f553d32e7e3829`. Independent Chromium QA verified actual sign-in, reload, JP/EN switching and sign-out at widths 390, 768 and 1440 on the exact delivered source. At 390 pixels the header expanded the page to 693 pixels. Build conversation feedback `c9d09888-ae39-422b-8494-8c2db7275964` records the defect for final retest.

The saved TASK-002 detail returned HTTP 500 in the operator’s browser. Replaying the old runtime reader on those same bytes rejected the added backend_feature_versions field. The API process predated the worker schema change. The API was restarted and the read-only Build detail schema now accepts additive runtime metadata. Both the isolated route replay and the live browser request returned HTTP 200. The live API logged request ed92fc86-e48a-4522-98b5-ef84f690ae5f at 28.13 ms. Delivery and execution continue to validate their strict runtime contract.

During the first parallel task wave, a QA comment changed the Build input fingerprint while TASK-004 was running. The persistence layer correctly rejected the older input snapshot, but the worker attempted to reload its expired ORM run identity when draining a buffered event and obscured the conflict. The worker now snapshots its run ID before streaming. Build reloads current evidence once on a fingerprint mismatch, rechecks scope and authorization, and resumes from persisted tasks. The two isolated regressions passed. A new live attempt reused the TASK-002 and TASK-003 merges.

### Independent task recovery and campaign import

TASK-004 merged in [pull request 3](https://github.com/lovishaddlly/test567/pull/3) at `c682c1e001df77c351a39f21c538f8c7a84e1447`. An independent Chromium check signed into the merged application, created a fictional lead, switched to English and used the operator import screen to upload two real XLSX files. The primary workbook produced two events. Uploading the legacy filename with a repeated event and a different unlinked lead reported one duplicate, one exception and zero new events. Both HTTP responses and the displayed counts matched. Source SHA-256 was `43472637ac614566869ecb1752293a33fa3d63fb99b0223cb3cdfa1ed2e375fc`.

The AIAE scheduler now preserves independent work when an application check or task-local reviewer response fails. Isolated regressions exercised grouped review failures, completion of an independent task, recovery on its integrated source, and enforcement of the failed task’s dependency. A separate regression exercised durable retry after a terminal failed check and verified the completed sibling was reused. The focused backend suite passed 31 tests. The frontend passed 66 tests and produced a production build.

TASK-005 reached the same two source hashes on consecutive attempts with the same LangGraph type-check failure. A standalone typed journey compiled and executed in the pinned offline image using explicit state, context, input and output types. QA recorded the verified fix in the build conversation as `12271e1a-02dd-4e31-9a83-fc7c3630d4e4`. The platform now recognizes a saved pre-test source-gate failure for the same planned acceptance scope and rejects a proposed repair that restores previously failed bytes for the same runtime, image, executor and verification. The live retry `76288505-2344-4818-acb2-219761c1df73` reused all three merges and the saved failure. Its next candidate passed lint, both type checks and compilation, then reached the application tests. The first remaining failure concerned the callback lead’s data-quality status.

After the type-check fix, the generated source and an incomplete developer fixture alternated between two routing outcomes. On retry, AIAE now runs an untested saved edit before asking for another patch. In this run the saved code removed one of two failing acceptance cases. Native QA then revised TC-011’s setup through its original independently reviewed test-file repair path. The revised fixture used real survey answers and asserted the saved S3 state before checking the Japanese formality at each age. The candidate passed all 38 current checks. Independent code review flagged business rules that still branched on fixture identifiers and sent the candidate back for source repair. An additional parity check is queued on the merged source with freshly generated identifiers.

### Survey decision table at the fourth merge

TASK-005 merged at `d1fcfc7e20a6c633461f15c5f83bfc9b1eb8cbc3`, source SHA-256 `fb1146d8f7849b7b021335815088d89a1626dd0b5bcde43f623b4b2328cad1de`. Running a separate authenticated HTTP check against that exact source in the pinned container exposed a routing defect. Each record used a new opaque ID, valid contact details and the ordinary survey form W000 used in the accepted case. The decision table comes from the Japan requirements and technical design documents.

| ANS3 | ANS4 | Age | Expected journey | Persisted journey |
| --- | --- | ---: | --- | --- |
| C | No | 35 | S3 | S3 |
| A | No | 35 | S5 | S3 |
| C | Yes | 35 | S2 | S3 |
| C | No | 25 | S1 | S3 |

The merged request model discarded survey details and routed complete ordinary records to S3. The approved context and requirements retained the seven journey names but omitted the condition-to-outcome mapping. Handover QA requires the decision table to pass on the final merged revision. The separate check that omitted a form code exercised the default callback form and does not establish ordinary survey parity.

On the same merge, an isolated call through the generated Vertex adapter reached the configured Gemini service using ADC and a fictional Japanese draft request. The observed provider model version was `gemini-3.6-flash`. One candidate returned the requested marker. A second, offline test raised an ordinary SDK timeout during client initialization. Each of intent, draft and brief generation then returned a normal string containing the input prompt. The adapter swallowed the real error. QA must verify the final generated application records provider failure and leaves the step available for retry or human review. A preconfigured test flag that raises before the SDK call exercises a different path.

During the concurrent TASK-007 and TASK-009 work, repeated developer commands in the same container collided with database records left by a previous invocation. The first backend run had 18 passing tests and three missing-fixture errors. Subsequent runs also reported duplicate keys for previously passing importer tests. A minimal real Docker regression preserved one setup seed and wrote a new record under AIAE_DATA_DIR, then repeated the suite. It failed on the second invocation before the AIAE fix. The harness now copies setup data for each developer test batch, retains installed dependencies and removes the batch's data on exit. The new regression and 14 companion coding-workspace and diagnostics tests passed.

### Independent delivery after a saved task failure

The Git-connected run reached TASK-009 delivery while an independent TASK-007 attempt still needed repair. The delivery guard treated the failed artifact as the Git predecessor and stopped the run. A regression reproduced the same conflict. AIAE now walks past an undelivered failed implementation attempt on the same base and completed task chain to verify the actual merge receipt. It still rejects a missing required merge, a changed Git base and an unmerged passing sibling. Task and parallel regressions passed. Read-only qualification passed on the exact saved TASK-009 artifact `75e8c704-32d8-4754-b6bd-ad45d637c978` against development base `3292aaceeb089af0bc4e577c3e026fa4b1d06366`. The retried run reused the five recorded deliveries and submitted TASK-009 through the normal GitHub integration.
