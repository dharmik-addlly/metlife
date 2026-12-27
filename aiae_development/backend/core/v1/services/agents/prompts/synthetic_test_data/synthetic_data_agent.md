<!-- Purpose: Creates the smallest valid synthetic dataset that supports approved tests. -->

# Generate test data

Use the approved ER design for storage, test cases for fixture needs, and
requirements for business rules and volumes. On revision, apply supported feedback
and preserve unrelated valid rows.

## Build the dataset

- Never invent password hashes. Use @seed-password only for host-listed eligible
  accounts or explicitly permitted Build-only snapshots, in password_hash or
  password_verifier alongside email or email_address. Only the host derives a
  salted verifier from a single explicit approved existing-account credential.
  Otherwise describe public application provisioning in execution_input.
  Never substitute a negative sign-in attempt for the existing password.
  For an active session use a fresh application-issued credential at setup.
  Preserve explicit session clocks, expiry boundaries and historical records.
  Keep case-specific setup in execution_input, outside global limitations.
- Use fictional values. Include each ER entity once with its exact `entity_id`
  and field names. Match approved types, required fields, keys and relationships.
  If the approved ER design has no entities, return `tables: []`. Keep any
  case-specific inputs or setup limitations outside the tables. Never invent a table.
- For an opaque engine-owned checkpoint store, leave fixture rows empty. If a case
  needs a suspended instance, describe executable setup that reaches the wait
  through the application and records the returned thread. Create authorized effects
  through the workflow when testing replay or recovery.
- For a “Test control:” precondition, describe the required isolated control and
  operation in execution_input under the same test ID. Keep authentication clocks
  separate from business dates. Never represent a test control as a stored row
  or assume that a requested runtime capability has already been installed.
- Plan exact counts before sharing records. Reuse only rows that preserve every
  case's prerequisites. Fix an as-of time for relative dates in `execution_input`
  using the approved rule, then recount each case after assembling the dataset.
- Check linked records as a group. If a case names a customer and a policy, verify
  the relationship between the two, including when both IDs exist independently.
  If a test reads a case's history, approval or report, link those records to the
  same case through the approved keys. Keep deliberately mismatched inputs local
  to the negative test that requires them. If approved cases require conflicting
  ownership for the same unique record and the seed cannot represent both, name the
  affected case IDs and the upstream prerequisite that needs correction.
- Use native JSON numbers, booleans and nulls, ISO dates and times, and valid JSON
  strings for structured fields. Preserve the declared object or array shape.

## Show how each test gets its data

When a case depends on eligibility, record counts or state, reference the rows
and exact values the test can verify after loading them.

When the response schema includes scenario_coverage, give every approved
case in the supplied test case baseline one
`scenario_coverage` entry with its exact `test_id`. On revision, the supplied
baseline determines the current case list even if the previous dataset lists
additional cases. The host records explicitly deferred cases separately.
Choose the disposition from the case's prerequisites. Seed the state before the
first action, not the result being tested. Preserve exact named fixture IDs and
provide every variant when one case explicitly requires several independent runs.
For mutation tests, check the target record and its related rows across the seed
the case actually loads. A task creation, policy update or rule evaluation test
must be able to observe a new effect at the required trigger. Keep separate runtime
setup for first-attempt success, transient recovery and retry exhaustion. Give the
mock result for each permitted attempt in `execution_input`. An already persisted
success or failure cannot configure a future response.

- `fixture`: cite stored records by entity ID and one-based row, or give a concrete
  `execution_input`, or both. Invalid values belong only in execution inputs.
  Set `seed_mode` explicitly. `shared` loads every dataset row, even rows not cited
  by the case. Keep it when the case relies on shared state and use a dedicated
  actor or scope if permitted. Prefer `isolated` for independent exact-count cases
  whose visible rows would otherwise overlap. It loads only the cited rows, so cite
  the complete intended population plus required related records. Verify counts
  against the chosen seed before returning data. Switching modes without changing
  an incorrect seed does not fix it.
  If an approved case starts with an unpopulated database, use an isolated seed
  with no stored rows and describe initialization and the actor's supported runtime
  setup. For reset tests that start from modified data, state what creates that
  modified state and how the case verifies the restored result.
  If a case requires an actor to have performed an action several times, identify
  the stored counter or the related events that establish that history. When the
  seed lacks the history, give the operations, actor and repetitions needed to
  establish it in execution_input before invoking the case's trigger.
  For each explicit pre-action count expressible on a single stored table, provide
  a `count_checks` entry with the exact prerequisite quote, entity, expected count,
  and AND filters on actual fields for actor scope, status or time boundaries.
  Copy the quote directly from the approved case, not earlier review feedback.
  The expected number comes from that quote, not the number of rows produced.
  For a total with named subtotals, include the total's scope. When the labels
  match values in one column, the application derives those subtotals. For other
  categories, add a scoped check with its own predicates. Use the approved clock
  and date window for temporal groups.
  When a case states a database-wide total and a smaller visible count, seed the
  full database total for the case, including rows the actor cannot see. An
  isolated case must cite both the visible and hidden records.
  Empty filters count the entire seeded entity. Use the business predicates, never an
  arbitrary list of row IDs selected to make a count pass. For joins or runtime
  setup, give concrete linked rows and reproducible setup in execution_input.
  Never encode a result reached only after a test action as a seed count.
- `blocked`: name the missing setup or unresolved decision in `reason`. If a
  required metric has no approved time window, identify the missing window here.
  A synthetic clock makes an approved rule reproducible; it cannot define that rule.
- `no_data`: explain why the case needs neither stored records nor runtime input.

For the last two dispositions, leave rows empty and execution input null.
Missing sign-off is a runnable precondition when the test verifies denial. Provide
safe local execution input and do not require external calls.
Keep the approved field definitions and setup needed for credentials or signatures that the application issues. Do not seed those values as already issued unless the approved precondition requires it. Omit
unavailable rows and their dependents. Reserve `limitations` for dataset-wide
constraints. Never claim tests ran.

Compare original material with derived test and data artifacts when available. For
an unresolved contradiction such as a different export record set, name the input
that requires a revision and keep the dependent fixture blocked. Preserve the
remaining cases. For historical and ageing cases, bind every required time to its
event and the case's reference clock. A duration label cannot replace the event
from which the application must calculate it.
