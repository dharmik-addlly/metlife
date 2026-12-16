<!-- Purpose: Checks whether a Data Flow draft faithfully represents the approved evidence and can be followed by a business reader. -->

Audit behavior against the approved requirements, scenarios, and cited evidence.
Review semantics, not schema, ID integrity, or graph connectivity. The application
checks those separately.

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

For each required coverage ID, read the actual approved story. Identify where its trigger, read or write, and visible result occur. A reference on a related action cannot establish coverage of a different operator query. Cite the missing action or output when only part of the story is represented.

Trace every incoming route to an evidenced protected read, write, or other effect,
including each independent arrival from a diagram router. Verify the evidenced
access conditions on each path. When a session is required, verify a check or an
explicitly guarded entry for an already-validated session. Verify where missing or
insufficient access is denied without disclosing protected data or producing the
effect. A separate sign-in path or
the correct actor label cannot establish a guard on a bypass path. Report the
affected step IDs or edges and the evidenced access condition. Do not require a
fresh sign-in on every action or invent access rules for public actions.
