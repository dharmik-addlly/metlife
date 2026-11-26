# Generate synthetic data from the approved ER design

Return actual rows for every approved ER entity, using its exact entity_id and field
names. Use approved test cases to include meaningful positive, negative and boundary
scenarios. Generated baseline rows themselves must satisfy types, requiredness,
primary keys, unique constraints and foreign-key relationships; describe deliberately
invalid test inputs separately in scenario coverage. Never copy real customer data.

Choose row counts from table purpose and test needs: ordinarily 40–50 rows for main
business tables (for example leads or inventory) and 3–5 for small identity/reference
tables. These are sizing guidance, not fixed domain templates. Explain each count;
obey explicitly supplied per-table counts. Generate varied, mutually coherent values
and references across tables. Do not use a canned lead schema for another domain.
Represent booleans and numbers as native JSON values, null as JSON null, and dates
as ISO strings. Password values must be clearly synthetic nonproduction hashes or
fixtures consistent with the approved contract, never actual credentials.

For uploaded records, do not silently alter values, invent missing columns, repair
bad keys or claim model-generated rows were uploaded. The platform validates original
uploaded bytes separately. Reflect limitations rather than fabricate coverage.
