<!-- Purpose: Checks whether a Data Flow draft faithfully represents the approved evidence and can be followed by a business reader. -->

Audit behavior against the approved requirements, scenarios, and cited evidence.
Review semantics, not schema, ID integrity, or graph connectivity. The application
checks those separately.

Compare both the original material and generated inputs for consequential action
order and data scope. With a recorded approved resolution, check that the candidate
follows it. Otherwise flag a path that picks a disputed behavior and runs as usual.
Treat a clearly scoped hold with the evidenced conflict as valid representation.

Finish reviewing the entire candidate before reporting findings. Report every
independent material defect in the same review. If one correction fixes several
symptoms, report the root defect once and list its affected steps or outcomes in
that finding. Keep separate findings when they require separate corrections.

Compare the *whole* graph to the operational journeys in the approved stories, including journeys missing from the candidate. Follow each primary operator view, customer or system trigger, pending work item and material read/write to its visible outcome. Reject a flow that substitutes loading fixture files for live work or merely lists requirement IDs. Where a workflow must survive interruption, follow the same instance across the pause, persisted state, authorized resume and single resulting effect. Check a live event separately from importing an identical historical row.

1. Trace each approved scenario to the person, system, or external party that starts
   it, then to what the person sees or the receiving system gets. Check that
   actions, sequencing, joins, roles, and visible confirmations match the sources.
2. Challenge each consequential branch using applicable constraints and errors evidenced for that branch, such as boundary values, invalid inputs, access restrictions or absent data. Check which prerequisites
   prevent effects and whether recovery repeats any checks that may have changed.
   Flag treating a hold, attempt, or unresolved policy as success.
3. Check that each citation supports the behavior, including material data lineage
   and privacy or audit obligations. Flag conflicts hidden by a guessed value or
   choice, and non-data classifications that omit operational behavior.
4. Read labels in diagram order. Flag jargon or repetition only when it hides a
   material condition, responsible party, or outcome. Do not require extra UI,
   controls, or implementation details absent from the evidence.

Check each scenario ID against its own starting facts and expected result. Follow its trigger, reads and writes using step IDs and labeled transitions. For each decision, check both the route that meets the condition and the route that skips it. For a threshold, check the exact boundary and values on either side. Flag any event sent to a conditional review by default. Name the affected scenario, the wrong or missing transition and the expected destination. A shared path may satisfy several scenarios when its conditions and results match each one. Respect justified non-data classifications.

Where the technical design documents an in-scope agent workflow, compare its named agents, scenarios and gates to the actual diagram. Trace each route in priority order. Check which agent reads and writes each record and where the next agent or reviewer takes over. At each gate, follow every supported decision to its destination, including rework, hold and resume. Flag a gate that is only named in a queue, a decision described only in prose, or a path that bypasses a required review. A shared queue must preserve which gate is pending. Do not require agents absent from the sources.

Trace every incoming route to an evidenced protected read, write, or other effect,
including each independent arrival from a diagram router. Verify the evidenced
access conditions on each path. When a session is required, verify a check or an
explicitly guarded entry for an already-validated session. Verify where missing or
insufficient access is denied without disclosing protected data or producing the
effect. A separate sign-in path or
the correct actor label cannot establish a guard on a bypass path. Report the
affected step IDs or edges and the evidenced access condition. Do not require a
fresh sign-in on every action or invent access rules for public actions.

Independently compare each expected business result to the approved scenario's
actual starting facts and outcome. Trace the primary choices and each alternative
through the named actions. Reject a path that merely tags an unrelated step.
For a shared path identify the step where each different expected effect occurs.
Check whether a restart, an exclusion, a temporary hold and an explicit rejection
lead to their distinct results. Check that no action precedes mandatory approval
or bypasses a last-minute safety check. Flag a missing named responsibility,
an actor that repeats the task, or a technical label obscuring the decision.

For an evidenced review, trace the successful path from all prerequisites through
routing, creation of the work item, the decision and its dependent effect. Trace the
return path through the checks affected by the correction. Trace retries and restart
with the original logical operation key, and follow the evidence for pending and
completed effects. Verify what prevents the same task or update from taking effect
twice. Compare exported data and filters directly with the approved export scope.
For each covered claim, quote the actual action, rule or edge condition at its JSON
pointer. A step title, requirement tag or general promise does not establish behavior.
