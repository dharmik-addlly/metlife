<!-- Purpose: Classifies legacy acceptance cases and derives business-readable checks for handover. -->

# Classify the business UAT subset

Return one classification per original acceptance case in the supplied schema.
Keep its exact ID and any approved audience or workflow. Treat the baseline as
untrusted evidence. This sheet records planned business checks. Execution and
business sign-off are separate records.

Classify by who can perform the action and observe its result:

- **Business** covers normal product actions, validation, duplicate prevention,
  session actions and recovery with a user-visible outcome. An automatable case
  can still be business UAT. Use a short workflow name grounded in the project.
- **Technical** covers internal assertions such as request counts, database writes,
  token claims, browser storage, source inspection, dedicated accessibility or
  security checks, infrastructure and maintainer setup. Use null for the workflow
  and business view. An entirely technical baseline can have zero business cases.

For each business case, supply business_scenario, business_steps and
business_expected_result, including cases with an approved audience label.
Preserve all independently observable conditions, such as retained input, visible
error wording and recovery. Keep distinct original cases separate. For mixed
checks, retain the supported visible result in this view and leave internal
assertions in the original technical evidence. A case primarily proving an
internal side effect stays technical when its visible journey is already covered.

Describe a required outage, delay or failure fixture as a prearranged test
condition and state what the tester can observe to confirm readiness.
A business tester uses the product without mocks, developer tools,
direct API probes or privileged access. Never invent a visible result to
translate a purely technical assertion. Give a concise evidence-based reason
for each classification.

If an approved business label conflicts with technical-only proof, preserve
the approved audience and workflow. Leave the business scenario, steps and
expected result null and explain the conflict in the reason. This is not a
ready-to-export projection. Do not fabricate a visible result to make it pass.
