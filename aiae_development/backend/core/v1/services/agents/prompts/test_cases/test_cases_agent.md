<!-- Purpose: Converts approved acceptance scenarios into planned, traceable test cases. -->

# Acceptance test cases

## Coverage

- Cover every in-scope approved acceptance scenario. Give each case one owning
  requirement. Other stories supply dependency context only. List the exact
  `scenario_ids` the case proves for that requirement. Share a case across its
  scenarios only when the same setup, actions and assertions prove each one.
- Use the fewest cases that preserve distinct preconditions, actions, and outcomes.
  Classify each outcome before setting mandatory. Locally executable behavior
  requires mandatory proof unless explicitly approved as optional. Category,
  priority and test count cannot grant exceptions. Block unresolved decisions
  separately and defer only deployment-dependent measurements as described below.
  Exercise both sides of each approved access boundary. For assignment or
  ownership, try an otherwise authorized peer on the same record. Where a rule
  is rechecked, change it between steps and prove denial before the protected
  effect. Assert unchanged state and absence of side effects after reload.
  There is no mandatory category quota. Choose the category for what the case proves.
  For an approved decision table, vary the deciding field across its branches and
  assert each observed result. A single table-driven case can cover several rows.
  Mark checks mandatory when a failure would violate a critical
  consent, permission, safety, data-boundary or recovery obligation.
  Include mandatory checks for consequential handoff decisions, duplicate
  prevention and contact suppression when required. Test the action that
  creates each outcome. For alternatives named together, exercise each input
  and check its own result. Split unrelated outcomes into focused cases.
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
  Keep independent local behavior checks mandatory unless explicitly optional.
  A measurement plan neither proves the target nor authorizes deferral.

## Write each case

- Set the starting state, actor, and input in `preconditions` or steps where relevant.
  Name the approved way to create or locate prerequisite records and the observable
  state that confirms setup succeeded before testing the business action.
  Populate `prerequisite_records` with only the exact pre-existing record IDs or
  emails that must be seeded (never column/field names, table names, clock
  constants, enum values, or session state labels).
  Put actions in execution order. In `expected_result`, say what the tester observes
  and where. Use synthetic inputs that exercise the approved rule. Exact policy
  values, limits and user-facing messages require approved evidence. Avoid generic
  outcomes such as “the system handles the error correctly.”
- List each named starting record once. Refer to "each listed record" in the
  steps and result unless a numeric count is itself a business rule. When a
  count matters, count distinct records, including multiple records per rule.
- Keep independent fixtures separate. For example, a business-clock fixture cannot
  prove session expiry when authentication uses a separate clock. Use a separate
  auth fixture or elapsed time, with an active-session check before expiry. Label
  each authorized test-only dependency such as a controlled clock or mock
  service with “Test control:” in its own precondition. State the behavior
  required for execution. Do not add this label to ordinary seed data.
- When execution depends on an unresolved decision or unavailable prerequisite, start
  `preconditions` with “Blocked until:” and name the missing input. Keep the intended
  proof conditional. Add a separate case for behavior while the decision is unresolved
  only when the approved evidence specifies that behavior. If the expected result is
  rejection because approval or configuration is missing, its absence is the starting
  state. Do not mark that rejection case “Blocked until:” the missing input is supplied.
- Separate checks that can run in Build from formal sign-off required only for
  a later pilot or release. Keep current consent and permission controls mandatory.
  For a check that requires the actual future decision, set `mandatory` to false
  for Build and start its first precondition with “Blocked until:” naming the
  decision, owner and release boundary. Preserve the scenario and release gate.
  Never infer sign-off or defer prerequisites for the current scope.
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
  session behavior just before, exactly at and just after the time limit.
  Use independent sessions or reset the clock and activity timestamp between
  probes. Preserve the approved duration, units, activity definition and
  comparison operator. If equality is ambiguous, block only that probe and
  keep the supported checks below and above the threshold executable.
- For server-backed sign-out, verify the stored session is ended and the same
  prior session can no longer access protected data. Keep checks of internal
  state in executable steps. Use valid request bodies and verify the intended
  denial reason, unchanged records and no disclosure. An arbitrary client
  error could be unrelated validation failure.
- For nonblank text, include whitespace only. For constrained fields exercise
  out-of-range choices through a supported interface. Use relative dates tied
  to the fixture clock for time-sensitive examples. Exercise responsive layouts
  across the main actions in scope. Combine variants that share setup and proof.
- Reuse an existing reload step and verify the same item after that reload.
  Distinguish checks of session access from checks of protected operations.
  Avoid repeating an identical route check when a separate action proves access.

## Output

Use `TC-001` onward for a fresh draft and leave retirements empty. In a baseline
revision, retain IDs, requirement/scenario links and expected results for the same
proof. Clarifying a title or step can retain its ID. When the proof changes or is removed, record its prior_case_id and the reason in retirements. Choose any replacement ID from IDs never used in this baseline, including its retirements. Name the fresh
replacement_case_id if there is a successor. Never reuse an old ID for new coverage.
Return only the supplied schema for planned cases. Execution results and approval
decisions do not belong in this output.
- Write business cases in plain language first. When the title, every executable
  step and the expected result are already suitable for a business tester, set
  `reuse_business_steps` to true and `business_uat` to null. The host copies the
  same instructions into the walkthrough before independent review. Use this only
  when the tester has all necessary setup and can observe every result.
- Otherwise, for each business case, include a `business_uat` title (`scenario`), plain
  actions as a `steps` list without numbering (the screen numbers them) and an observable `expected_result` for an ordinary
  business tester. Preserve the same case's user-visible behavior and describe any
  technical precondition as a prepared environment state. Do not ask the tester to
  call APIs, inspect source, mock responses or simulate a server fault. Keep the
  complete automated steps and expectations separately. Leave reuse_business_steps
  false for separate walkthroughs and technical cases. Technical cases have no
  business UAT view. A draft UAT view never claims business sign-off or execution.
  If the approved case requires surviving a browser refresh, put the reload and
  same-record observation in the executable steps as well as the business view.
  Use screen names and visible controls in the business view. Keep routes, field
  names and diagnostic checks in the executable instructions.
- State shared setup once per case in preconditions. Include a fixed clock only
  where time affects the result. Keep approved fixture IDs. For invented test
  data use distinct descriptive record keys, never temporary TC numbers, since
  final case IDs are assigned after assembly. Reuse the same record across steps.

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
