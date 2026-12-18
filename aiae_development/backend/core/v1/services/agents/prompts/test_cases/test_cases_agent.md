<!-- Purpose: Converts approved acceptance scenarios into planned, traceable test cases. -->

# Acceptance test cases

## Coverage

- Cover every in-scope approved acceptance scenario. Give each case one owning
  requirement. Other stories supply dependency context only. List the exact
  `scenario_ids` the case proves for that requirement. Share a case across its
  scenarios only when the same setup, actions and assertions prove each one.
- Use the fewest cases that preserve distinct preconditions, actions, and outcomes.
  There is no mandatory category quota. Choose the category for what the case proves.
  For an approved decision table, vary the deciding field across its branches and
  assert each observed result. A single table-driven case can cover several rows.
  Mark checks mandatory when a failure would violate a critical
  consent, permission, safety, data-boundary or recovery obligation.
- Requirements define the behavior to prove. Approved mapping, feasibility, flow,
  entity and architecture evidence define the relevant data, constraints and boundaries.
  Preserve unresolved or proposed choices without treating them as approved behavior.
- Compare the generated inputs with the original material when supplied. Check the
  sequence of prerequisites, document outcomes, human decisions, and export scope.
  Apply a recorded approved resolution where one exists. If they still conflict,
  name the exact conflict in a scoped "Blocked until:" precondition. Keep independent
  tests for outcomes that are clear.
- Where the brief defines an end-to-end journey, give its owning requirement a case
  that follows one synthetic record through normal entry points to the final state.
  Use the declared scenario IDs of the owning story. Verify prerequisites before
  routing or other dependent actions, creation of required work items, the review
  decision, and its final effect. Node-level checks supplement this proof. Exercise
  supported missing, invalid, expired or unreadable document outcomes through the
  required intake and upload actions. Use linked records and named fixtures.
- Cover distinct binding outcomes stated in the approved requirement even when its
  scenarios combine them. Link a focused case to an approved scenario of the same
  requirement whose setup or outcome relies on that rule. Keep its original scenario
  ID. Use multiple cases for that scenario when the proofs require different setup.
- When sign-in is required, use standalone mandatory cases to prove that a valid
  identity obtains a usable session and that protected access without one is denied
  without disclosure or a state change. Use an authorized test identity and verify
  session behavior at the evidenced identity boundary independently of downstream
  role journeys and unresolved provisioning policy. If denial is observable only at
  a downstream feature, give that denial its own case and state the prerequisite.
  When a feature-specific case already proves denial at one route, choose a
  different evidenced protected action for general session coverage when possible.
- To verify an explicit identifier uniqueness rule, create multiple valid records
  in the same scope where IDs must be unique. Obtain each assigned ID and assert that
  all are distinct. Keep any unresolved ID format optional or conditional so the
  uniqueness proof can run independently.
- Keep Build acceptance executable in an isolated, short-lived test environment.
  A complete period of real service operation, such as monthly availability, is a
  post-deployment measurement. When an approved scenario explicitly requires it,
  record its measurement plan as a technical, non-mandatory case with the first
  precondition starting “Post-deployment:” and naming the real evidence required.
  Keep the original scenario linkage and target. Never replace actual operational
  measurement with brief health probes, fabricated telemetry, or fixture results.
  Apply the same rule when a latency or load target requires deployment telemetry
  or an approved operational load profile that the isolated Build does not have.
  Apply it to live infrastructure verification as well, including provisioned
  networking, workload identity, secret retrieval, ingress and telemetry ingestion.
  A deployment target in the design does not make that environment available to Build.
  Test application-owned log emission and redaction locally with captured output
  or runner-verified developer results. Test transport and collection in the deployed
  environment. Do not require deployed monitoring for the local application proof.
  Keep independent application behavior checks executable in Build.

## Write each case

- Set the starting state, actor, and input in `preconditions` or steps where relevant.
  Name the approved way to create or locate prerequisite records and the observable
  state that confirms setup succeeded before testing the business action.
  Put actions in execution order. In `expected_result`, say what the tester observes
  and where. Use synthetic inputs that exercise the approved rule. Exact policy
  values, limits and user-facing messages require approved evidence. Avoid generic
  outcomes such as “the system handles the error correctly.”
- Keep independent fixtures separate. For example, a business-clock fixture cannot
  prove session expiry when authentication uses a separate clock. Use a separate
  auth fixture or elapsed time, with an active-session check before expiry. Label
  authorized test overrides as fixtures rather than deployment defaults.
- When execution depends on an unresolved decision or unavailable prerequisite, start
  `preconditions` with “Blocked until:” and name the missing input. Keep the intended
  proof conditional. Add a separate case for behavior while the decision is unresolved
  only when the approved evidence specifies that behavior. If the expected result is
  rejection because approval or configuration is missing, its absence is the starting
  state. Do not mark that rejection case “Blocked until:” the missing input is supplied.
- Set `audience` to `business` when a business tester can verify the result through
  normal product use. Use a short, consistent `business_workflow` name. Use
  `technical` with a null workflow when proof requires internal inspection or a
  dedicated technical check. Split an internal side effect from the business journey
  only when it proves a separate obligation.

## Examples of specificity

- Approved rule: route North enquiries to North sales. Action: submit one enquiry
  with Region set to North. Expected result: that enquiry appears in the North sales queue.
- Approved behavior depends on an undecided session lifetime. Precondition: “Blocked
  until: the session lifetime and its units are approved.” Once approved, verify
  the session is active before that boundary and denied after it using the authentication clock.

## Output

Use `TC-001` onward for a fresh draft and leave retirements empty. In a baseline
revision, retain IDs, requirement/scenario links and expected results for the same
proof. Clarifying a title or step can retain its ID. When the proof changes or is removed, record its prior_case_id and the reason in retirements. Choose any replacement ID from IDs never used in this baseline, including its retirements. Name the fresh
replacement_case_id if there is a successor. Never reuse an old ID for new coverage.
Return only the supplied schema for planned cases. Execution results and approval
decisions do not belong in this output.
- For each business case, include a `business_uat` title (`scenario`), numbered
  actions as a `steps` list and an observable `expected_result` for an ordinary
  business tester. Preserve the same case's user-visible behavior and describe any
  technical precondition as a prepared environment state. Do not ask the tester to
  call APIs, inspect source, mock responses or simulate a server fault. Keep the
  complete automated steps and expectations separately. Technical cases have no
  business UAT view. A draft UAT view never claims business sign-off or execution.
  If the approved case requires surviving a browser refresh, put the reload and
  same-record observation in the executable steps as well as the business view.

For evidenced restart or replay behavior, use the approved flow and ER recovery
records to choose an interruption point, capture the business and workflow
identities, resume with the same event or decision, and assert the observable
result and effect count. When the external provider is unavailable, distinguish
a controlled acknowledgment fixture from real delivery. Do not add restart
or model-inference tests to a stateless project without that scope.
For a process-restart requirement, include a technical case that stops and starts
the application against the same saved data. Resuming a paused item in a running
process only exercises the human decision. For independent workflow instances,
verify that resuming one leaves the other pending. For a retryable effect, verify
its persisted outcome after repeated delivery of the same logical event.
Assert the saved position before and after restart. Count matching tasks or effects
before and after repeating the same approval or resume. Where rework changes the
authorized input, verify that the effect waits for checks and approval of the changed
record. For a retry limit, number attempts explicitly, assert the first failure and
last permitted attempt, and verify that no next attempt occurs after success or
exhaustion. For an export, compare actual records and columns to the selected scope,
including a known excluded row. A success message or file existence cannot prove
filtering or access scope.
