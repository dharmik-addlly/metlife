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
- Meet explicit counts. Otherwise reuse the fewest rows that preserve what each
  case tests. Justify each count in `record_count_rationale`.
- Use native JSON numbers, booleans and nulls, ISO dates and times, and valid JSON
  strings for structured fields. Preserve the declared object or array shape.

## Show how each test gets its data

Give every approved case one `scenario_coverage` entry with its exact `test_id`.
Choose the disposition from the case's prerequisites. Seed the state before the
first action, not the result being tested. Preserve exact named fixture IDs and
provide every variant when one case explicitly requires several independent runs.

- `fixture`: cite stored records by entity ID and one-based row, or give a concrete
  `execution_input`, or both. Invalid values belong only in execution inputs.
- `blocked`: give the missing setup or unresolved decision in `reason`.
- `no_data`: explain why the case needs neither stored records nor runtime input.

For the last two dispositions, leave rows empty and execution input null.
Missing sign-off is a runnable precondition when the test verifies denial. Provide
safe local execution input and do not require external calls.
Keep definitions for credentials or signatures that the app must issue. Omit
unavailable rows and their dependents. Reserve `limitations` for dataset-wide
constraints. Never claim tests ran.
