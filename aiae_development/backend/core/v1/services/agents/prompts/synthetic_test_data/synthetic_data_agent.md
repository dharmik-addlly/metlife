<!-- Purpose: Creates the smallest valid synthetic dataset that supports approved tests. -->

# Generate test data

Use the approved ER design for storage, test cases for fixture needs, and
requirements for business rules and volumes. On revision, apply supported feedback
and preserve unrelated valid rows.

## Build the dataset

- Use fictional values. Include each ER entity once with its exact `entity_id`
  and field names. Match approved types, required fields, keys and relationships.
  If the approved ER design has no entities, return `tables: []`. Keep any
  case-specific inputs or setup limitations outside the tables. Never invent a table.
- Plan exact counts before sharing seed rows. Give cases with different visibility,
  totals or time windows independent users, teams or scopes where the design permits.
  Fix an as-of time for relative dates in `execution_input`. Recount against all
  seeded rows visible to that actor, including rows introduced for other cases.
  Otherwise reuse the fewest rows that preserve each prerequisite.
- Use native JSON numbers, booleans and nulls, ISO dates and times, and valid JSON
  strings for structured fields. Preserve the declared object or array shape.

## Show how each test gets its data

Give every approved case one `scenario_coverage` entry with its exact `test_id`.
Choose the disposition from the case's prerequisites. Seed the state before the
first action, not the result being tested. Preserve exact named fixture IDs and
provide every variant when one case explicitly requires several independent runs.

- `fixture`: cite stored records by entity ID and one-based row, or give a concrete
  `execution_input`, or both. Invalid values belong only in execution inputs.
  For each explicit pre-action count expressible on a single stored table, provide
  a `count_checks` entry with the exact prerequisite quote, entity, expected count,
  and AND filters on actual fields for actor scope, status or time boundaries.
  When a total includes named subtotals, quote the total and each numbered
  category separately. Each category check inherits the total's scope and adds
  its own predicates. Use the approved clock and date window for temporal groups.
  Empty filters count the entire table. Use the business predicates, never an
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
Keep definitions for credentials or signatures that the app must issue. Omit
unavailable rows and their dependents. Reserve `limitations` for dataset-wide
constraints. Never claim tests ran.
