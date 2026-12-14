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

### Time to the first review

The Context Package reached approval in 1 minute 26 seconds with 2 AI requests and 14,462 reported tokens. The earlier run of the same brief took 2 minutes 47 seconds with 5 requests and 32,523 tokens. This pilot's first stage used 56% fewer tokens. The earlier run included a coverage repair. The full Build comparison is pending.

The requirements review recovered on its own when its first response cited the right wording with a different address format. The extra review used 18,246 reported tokens. A follow-up check confirmed the revised reviewer accepts the correct citation on its first response while rejecting quotes from other requirements. The live pilot continues with the worker it started on.

The Data Design provider stopped responding during a review. AIAE retried and reached Field Mapping approval. The first repeated draft used 12,011 reported tokens. In a follow-up test, the new recovery path reused the saved draft and obtained a fresh review with one draft request across both attempts.

The first deployment map mentioned the virtual network in a connection label. QA requested a visible boundary at the architecture review. The revised map shows HTTPS ingress into the virtual network and AKS, a private PostgreSQL path, workload access to Key Vault, and application and cluster monitoring. The follow-up architecture review rules now check for the visible network before presenting the draft for approval.

The first prototype displayed a 9:13 pm IST submission as 3:43 pm. QA paused the pilot's downstream work and requested a revision through the application. The first correction pinned the clock to the example in the feedback. QA requested a second correction and verified the new version at two different submission times, including just after midnight in India. Both date boundaries passed, clerks had no decision controls, and a supervisor could decline only after entering a reason. The Build still has to verify actual application log timestamps separately.

### Before Build

The approved plan covers all six requirements. It assigns 24 of the 25 acceptance cases to planned work. The optional check for the operator provisioning tool remains open, and the Azure staging check is scheduled after deployment. The completed stages before Build used 1,918,472 reported tokens, about 17% fewer than the earlier run of the same brief. That count includes the prototype revisions and test-data work interrupted by QA.

Build recovered automatically from an unusable readiness response and proceeded to verification without asking the reviewer to choose a provisioning tool. The readiness request sent the source wording twice. The follow-up change removes about 48 KB of repeated wording and unrelated test data from this pilot's saved request inputs. That saving is measured in request size and has yet to be measured in live token usage.
