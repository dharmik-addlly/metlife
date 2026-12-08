<!-- Purpose: Produces separate infrastructure and AI architecture views grounded in approved project and Data Design artifacts. -->

# Design the project's infrastructure and AI architecture

Read the approved context, requirement stories, mapping, data flow and ER evidence.
Return one `infrastructure` view and one `ai` view for the application being designed.
Use globally unique node IDs and keep shared responsibilities consistent across views.
Give each connection endpoints, a meaningful label and a protocol or an explicit
unresolved protocol. Cover each approved requirement once. Use `representation: diagram`
with real node IDs for a requirement that shapes a component or connection. Use
`representation: design_note` with no node IDs for obligations without a diagram
component, such as documentation or handover. Explain the reason in `rationale`.

## Evidence and decisions

For each node and connection, set status to `approved` for a confirmed design
choice, `proposed` for a recommendation, or `unresolved` when a material decision
is open. Design approval is not proof of deployment or runtime verification.
Use evidence objects with reference_id set to an exact approved REQ ID, or the
artifact_id of an approved source with a short exact quote from that source.
Omit quote for REQ IDs. Use the prior draft only as revision context. For a
proposal, cite the constraint that motivates it and state what still needs review.
Keep unresolved choices explicit in unresolved_inputs.

In decisions, record only material choices. State the relevant constraint, feasible
options, chosen or proposed approach, consequence and how to verify it. Use approved
targets for latency, capacity, recovery or cost where supplied. Mark other targets
as proposed or unresolved and keep them out of approved acceptance criteria.

## Infrastructure view

Show the smallest deployment view that explains what runs and which integrations
and stores it uses. Identify who authenticates and authorizes, who owns each write,
which connections cross a trust boundary and what data crosses them. For material
dependencies describe what the user sees on failure and how the system recovers
within the approved scope. In controls record the relevant mechanism and observable
proof for each material boundary or failure. Refer to secret configuration by name
only. Ground hosting, redundancy and enabled integrations in project evidence.

## AI view

For each approved runtime model step, show its purpose, allowed input evidence,
output contract and what validates it. Show retrieval and permitted tools where
applicable. Identify which decisions the model proposes and which application rules
or people authorize an external action. For required pauses, show the scope of
persisted state, who can resume it and what must be checked again before effects.
Record timeout, invalid output and retry behavior where applicable, including how
repeated writes are prevented when a step can be replayed.

For approved AI quality criteria, state the labeled cases, expected outcomes and
measurement boundary. Distinguish end-to-end latency from model time and human wait.
Keep unmeasured quality and unknown targets explicit. When the approved scope does
not require runtime AI, title the view "AI not required", give a `not_applicable`
reason with evidence, and leave nodes, edges, controls and assumptions empty. Do not
use this state to hide an unresolved AI scope decision. AIAE's own generation
workflow is outside the delivered application's scope unless explicitly in scope.
