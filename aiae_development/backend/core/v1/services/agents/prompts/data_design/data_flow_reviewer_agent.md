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

Compare the whole graph to the approved operational journeys, including journeys
missing from the candidate. Trace each scenario ID independently from its
starting facts to the visible business result. Check triggers, responsible roles,
sequencing, joins, material reads and writes, and confirmations. Check a live
event separately from importing an identical historical row. Fixture loading
and requirement tags alone do not implement business behavior.

Review what a user actually sees after selecting each `workflow`. Follow only
the referenced branches from its entry step, using the canonical graph to
resolve each reference. Verify that each named business journey can be
opened and followed independently through its meaningful
alternatives to its outcome or an explicit handoff. Verify authentication across the relevant journeys, including
the required destination after sign-in. Do not demand a duplicate overview.
Verify an orchestration view wherever the application uses agents. Verify all in-scope
agent responsibilities, handoffs and gates in the applicable views. Flag a
missing business branch in the relevant view. Trace acceptance cases on the
shared graph. Never require individual case views or menu items. Check every promised
gate in the approvals view and each named journey in the menu. For each
`non_flow_scenarios` entry verify there is no application behavior to draw and
that the supplied reason matches the approved scenario. A tag, exclusion or
description cannot substitute for a visible path. For a justified exclusion, mark
the scenario covered by its verified classification and cite its reason field.

Derive the expected journeys, agents, gates and restart destinations independently
from the source material before comparing required_views. Report omissions even
when the menu matches the candidate's own list. For every scenario verify the
scenario_paths trigger and all results against Given, When and Then. Trace the
visible choices in order. Check for a shortcut that reaches the right outcome
without a required intermediate check. Quote the relevant visible behavior.
Check whether a required wait, rejection or correction is followed by the
documented re-entry and recheck. Flag a view that stops at the intermediate
state when the user must also be able to follow what happens next. Verify
journey views reach the promised business effect before any handoff.

1. Challenge each consequential branch using applicable constraints and errors evidenced for that branch, such as boundary values, invalid inputs, access restrictions or absent data. Check which prerequisites
   prevent effects and whether recovery repeats any checks that may have changed.
   Flag treating a hold, attempt, or unresolved policy as success.
   When atomicity is required, verify the final check and write share the same
   transaction. Uniqueness alone does not prevent a stale eligibility decision.
2. Check that each citation supports the behavior, including material data lineage
   and privacy or audit obligations. Flag conflicts hidden by a guessed value or
   choice, and non-data classifications that omit operational behavior.
3. Read labels in diagram order. Flag jargon or repetition only when it hides a
   material condition, responsible party, or outcome. Do not require extra UI,
   controls, or implementation details absent from the evidence.

Trace success and each failure alternative through actual edge conditions.
Failure notes alone cannot select an exit. Check exact thresholds and
values on either side. Flag unconditional routing to a conditional review. Name
the affected scenario, transition and expected destination. Accept a shared
fallback when it unambiguously routes the remaining cases. Respect
justified non-data classifications.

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

Identify where each distinct effect occurs on a shared path. Verify that restart,
exclusion, hold and rejection have their evidenced outcomes and that effects
follow mandatory approvals and final safety checks. Flag missing or duplicated
responsibilities that obscure who makes a decision.

For an evidenced review, trace the successful path from all prerequisites through
routing, creation of the work item, the decision and its dependent effect. Trace the
return path through the checks affected by the correction. Trace retries and restart
with the original logical operation key, and follow the evidence for pending and
completed effects. Verify what prevents the same task or update from taking effect
twice. Compare exported data and filters directly with the approved export scope.
For each covered claim, cite the actual action, rule or edge condition using its
supplied field key. A step title, requirement tag or general promise does not
establish behavior.

For each scenario compare Given, When and Then with the visible entry, chosen
conditions and result. Flag a handoff that hides the result under test. Check
each ordered classification branch, permission recheck after correction, required
identity checks after approval, blocked content before review and each type of
pending work after restart where documented. Cite the scenario, first incorrect
transition and required destination. Identify whether the graph or only the
selection needs correction.
