# AIAE business acceptance test

## Branch Appointment Register

The pilot tests a branch operator's ability to record appointments, apply the approved booking rules, and leave an audit trail. The project uses a sample brief and fictional records. The exercise covers project setup through a Build ready for approval. One designated QA reviewer acts on the workspace approvals during this pilot. Clerk and supervisor permissions are tested separately in the application itself.

The live pilot started on 14 December 2026 at 8:44 pm IST. [Open the QA project](http://localhost:5189/systems/634e63b3-61da-4308-8689-28ae8b5366f0)

| What a business user should experience | How we will check it | Result |
| --- | --- | --- |
| One project is created from the brief | Submit the same request twice and verify one project and one preparation run | Passed. The duplicate created no extra project or preparation run. |
| The Context Package is ready to review without a questionnaire | Open the draft and check it against the brief | Passed. The first draft reached approval and used the recorded 45-day rule. |
| Approving a stage moves the work forward | Approve each draft and verify that the next stage starts with the right information | Passed through the implementation plan. Data Design used the approved brief, and plan approval started Build automatically. |
| Design and prototype reflect how the branch works | Check the operator journey, booking rules, access controls, audit trail and proposed Azure deployment | Passed after revision. The browser verified local submission times, date boundaries, clerk permissions and supervisor decisions. |
| Routine generation problems resolve without asking the owner to apply a fix | Check whether work resumes automatically and whether a reviewer sees anything beyond ordinary approvals | Passed in Requirements and Field Mapping. AIAE recovered from a review formatting error and a provider interruption, then reached the normal approvals. |
| The finished Build contains the planned work | Verify each task has an outcome and every mandatory Build acceptance case passed | In progress. Build started with five tasks covering all six requirements. The plan includes every mandatory case. |

### Business rules checked in the pilot

- Accept a valid appointment on the 45th calendar day in India time. Reject an appointment on the 46th day without saving it.
- Give only authorized branch operators access and end their sessions after the approved inactivity period.
- Keep the appointment reference and local timestamp in the audit trail. Keep the customer alias and appointment purpose out of the logs.
- Show where the application would run in Azure and how it would be monitored. Confirm the staging-only checks are listed for the later environment.

### Success criteria

The owner reviews and approves proposed work. AIAE carries forward the approved information and recovers from supported generation and scheduling problems. Mandatory checks stay in place. The pilot passes when a verified candidate reaches Build approval. Live deployment and formal business sign-off are outside this pilot.

### Checks completed before the pilot

The application and browser regression suites passed. A separate repair rehearsal verified that a candidate with a fix still has to pass the original acceptance tests. One browser check timed out when suites were running together and passed in the full serial browser run.

### Recovery when work overlaps

QA reproduced an interrupted request that could stay stuck behind a document refresh waiting for approval. The worker now resumes interrupted work while keeping that refresh in its usual place. The repeat test and 58 related checks passed. A separate test with two workers confirmed that an unrelated project can proceed while work on the same project version waits its turn. Chat remains available while project work is in progress.

### Time to the first review

The Context Package reached approval in 1 minute 26 seconds with 2 AI requests and 14,462 reported tokens. The earlier run of the same brief took 2 minutes 47 seconds with 5 requests and 32,523 tokens. This pilot's first stage used 56% fewer tokens. The earlier run included a coverage repair. The full Build comparison is pending.

The requirements review recovered on its own when its first response cited the right wording with a different address format. The extra review used 18,246 reported tokens. A follow-up check confirmed the revised reviewer accepts the correct citation on its first response while rejecting quotes from other requirements. The live pilot continues with the worker it started on.

The Data Design provider stopped responding during a review. AIAE retried and reached Field Mapping approval. The first repeated draft used 12,011 reported tokens. In a follow-up test, the new recovery path reused the saved draft and obtained a fresh review with one draft request across both attempts.

The first deployment map mentioned the virtual network in a connection label. QA requested a visible boundary at the architecture review. The revised map shows HTTPS ingress into the virtual network and AKS, a private PostgreSQL path, workload access to Key Vault, and application and cluster monitoring. The follow-up architecture review rules now check for the visible network before presenting the draft for approval.

The first prototype displayed a 9:13 pm IST submission as 3:43 pm. QA paused the pilot's downstream work and requested a revision through the application. The first correction pinned the clock to the example in the feedback. QA requested a second correction and verified the new version at two different submission times, including just after midnight in India. Both date boundaries passed, clerks had no decision controls, and a supervisor could decline only after entering a reason. The Build still has to verify actual application log timestamps separately.

### Before Build

The approved plan covers all six requirements. It assigns 24 of the 25 acceptance cases to planned work. The optional check for the operator provisioning tool remains open, and the Azure staging check is scheduled after deployment. The completed stages before Build used 1,918,472 reported tokens, about 17% fewer than the earlier run of the same brief. That count includes the prototype revisions and test-data work interrupted by QA.

Build recovered automatically from an unusable readiness response and proceeded to verification without asking the reviewer to choose a provisioning tool. The readiness request sent the source wording twice. The follow-up change removes about 48 KB of repeated wording and unrelated test data from this pilot's saved request inputs. That saving is measured in request size and has yet to be measured in live token usage.

### Build in progress

AIAE saved the first task's work and continued automatically when the combined acceptance review found test setup issues. One supervisor check tried to use a local tool unavailable in the test environment. A separate warning treated two files in different folders as a conflict. QA tested that runner directly and confirmed both files can load independently.

The combined acceptance review then passed, and the first task reached the automated code checks. The first repair reduced the reported issues and cleared both backend and frontend type checks. AIAE repaired the remaining code-quality issues without asking the owner to intervene. A signed-in browser showed Build in progress while dependent tasks waited. At 9:50 pm IST, the first task passed 10 checks, including all four sign-in, session and access acceptance cases. AIAE then began checking that those tests detect a deliberately introduced fault. [Open the Build board](http://localhost:5189/systems/634e63b3-61da-4308-8689-28ae8b5366f0/build/tasks)

The retry for the last known code-quality issue used 13 AI requests and 623,080 reported tokens before checking the code again. A follow-up test verified that a retry with the same diagnosed source can start with a targeted edit and still run the original checks. The live run has yet to measure the savings from that change.

The first task is complete. AIAE began the appointment submission task by running its acceptance cases against the saved application. It can reuse working features when those checks and the independent review confirm they meet the plan.

Two audit checks found the appointment but could not match the passing log check to its test record. Automatic retries alternated between two names for the same test. A separate recovery error then stopped Build while reopening the appointment task. QA reproduced both issues with the saved results and corrected AIAE's evidence matching and recovery. The follow-up suite passed 86 checks. At 10:02 pm IST, QA restarted the isolated worker and resumed from the same approved plan using the existing project. The privacy and audit checks remain required.

The resumed appointment task passed all 18 automated checks on the saved application, including the 12 acceptance cases in scope. Both audit checks passed. AIAE completed the task after code review and moved to checking the appointment register and India time display.

The appointment register passed 21 automated checks, including 15 acceptance cases. AIAE completed its review and began checking supervisor decisions with the earlier sign-in, booking and audit checks still in scope.
