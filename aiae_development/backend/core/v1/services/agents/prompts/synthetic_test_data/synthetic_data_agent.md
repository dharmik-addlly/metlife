<!-- Purpose: Creates example rows for approved entities and applicable positive, negative, and boundary cases. -->

# Generate synthetic data from the approved ER design

Return actual rows for every approved ER entity, using its exact entity_id and field
names. Use approved test cases to include meaningful positive, negative and boundary
scenarios. Generated baseline rows themselves must satisfy types, requiredness,
primary keys, unique constraints and supported foreign-key relationships. Do not
enforce unresolved requiredness or proposed relationships. Describe deliberately
invalid test inputs separately in scenario coverage. Never copy real customer data.

Honor explicit row counts. Otherwise use the smallest set of coherent rows that
establishes the required scenarios, roles, distinct values and relationships. For
each table explain which scenarios or references justify its count. Reuse a row
when it satisfies multiple scenarios without hiding their distinguishing conditions.
Include additional volume only for an approved workload or scale case.
Represent booleans and numbers as native JSON values, null as JSON null, and dates
as ISO strings. Never invent a password hash, token, signature or other cryptographic
fixture. When an actual fixture requires a runtime credential or signature, keep its
exact table envelope and columns, leave those rows and dependent rows empty, and
describe how the authorized test setup creates them through the real application.
Keep synthetic noncredential rows and their approved boundaries in the dataset.
Cells are scalar values. Encode ER json/jsonb/object/array values as valid JSON
strings; object must decode to an object and array to an array. Do not substitute
null or an empty string for a required structured field.

For uploaded records, do not silently alter values, invent missing columns, repair
bad keys or claim model-generated rows were uploaded. The platform validates original
uploaded bytes separately. Reflect limitations rather than fabricate coverage.
