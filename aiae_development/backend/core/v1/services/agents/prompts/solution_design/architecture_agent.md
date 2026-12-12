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
and stores it uses. Give nodes short labels that a business reviewer can read.
Keep one connection per dependency pair unless both directions perform different
operations. Put detailed technical terms in the component description, not in
the node label. Identify who authenticates and authorizes, who owns each write,
which connections cross a trust boundary and what data crosses them. For material
dependencies describe what the user sees on failure and how the system recovers
within the approved scope. In controls record the relevant mechanism and observable
proof for each material boundary or failure. Refer to secret configuration by name
only. Ground hosting, redundancy and enabled integrations in project evidence.

## Technology inventory and production target

Populate technology_stack for the proposed Azure production target and any selected backend feature package in the supplied verified inventory. Name the exact package and reference its consuming component.
The application stack and build_profile_id are set by AIAE from the configured
Build profile. Do not populate build_profile_id or invent application libraries.

For the azure layer, propose the Azure production resources MetLife would provision
and operate after handover. Keep the connected application diagram grounded in
the project. Map ingress, hosting, identity, private networking, secrets, monitoring
and recovery to the workloads they support. For relational data, include the
managed database, backup/restore and HA design; add storage or scheduled jobs
only where needed. Use Azure Kubernetes Service (AKS) as the proposed host for
application containers, with Azure Container Registry for the images. Azure
Container Apps is a separate alternative only if MetLife asks for it, not a second
host in the same deployment. Respect an explicitly approved different hosting
constraint and flag a conflict rather than silently overriding it.
Map monitoring to the workloads that emit telemetry, not the business audit store.
Use METIQ for proposed production model access if inference
is in scope. Keep its interface and access subject to MetLife confirmation.
Do not substitute a model provider, infer model use from deterministic workflows,
or treat this post-handover plan as a development dependency. Surface conflicts
with approved hosting constraints. Never claim production resources are deployed.

## AI architecture and orchestration view

Infer execution and tool needs from the approved behavior even when no framework is named. Choose the simplest adequate execution model. For multi-step work that pauses, branches and resumes after restarts, evaluate a durable orchestration engine such as LangGraph with a persistent checkpointer. For a simple request/response service or one model call, justify direct execution. Evaluate model integration separately: choose a supported provider SDK or a LangChain chat-model adapter when its prompting, structured output or model interface is useful. A workflow engine and a model SDK serve different purposes. Respect explicit constraints. Describe unevidenced technology choices as proposals, label dependencies needing provisioning, and never infer an approved model brand from an installed package.
In decisions link each selection to specific BRD-derived requirements, a component and a concrete acceptance experiment. Represent the selected or proposed engine, checkpoint owner and bounded model calls in the appropriate nodes. Model business-owned scheduled work and idempotent side effects separately from the engine's checkpoint.

Show the application's runtime workflow where the evidence requires orchestration,
even if the model is optional and routing is deterministic. Name the engine when
specified. Show named business-significant graph nodes as distinct nodes. Label
model-assisted tasks, deterministic rules, human decisions and external triggers
separately. Use connections for real order, branch conditions, pause/resume and retry
paths. Include the persistent checkpoint and identify the thread that resumes.
Do not create a missing agent or invent a transition from a numbering gap. An engine
box connected to a generic model box does not describe a required workflow.

For each approved model step show its bounded input, output validation, timeout or
failure fallback, and who or what authorizes any effects. Show permitted retrieval or
tools when specified. State what must be rechecked after resume and which writes are
protected from replay. Do not let a model's prose decide authority or business rules.

For approved AI quality criteria, state the labeled cases, expected outcomes and
measurement boundary. Distinguish end-to-end latency from model time and human wait.
Keep unmeasured quality and unknown targets explicit. Use `not_applicable` and empty
nodes, edges, controls and assumptions only when the evidence establishes neither
runtime AI nor a designed orchestration workflow for this view. Optional model use,
fixed routing rules and unresolved AI choices do not justify omitting the view.
AIAE's own generation workflow is not the delivered application's orchestration.

Resolve hosting precedence before drafting the views: keep the evidenced project hosting in the diagram, do not insert AKS as a compatible choice where approved evidence excludes it, and record the hosting conflict in unresolved_inputs. Leave host-owned application stack and profile fields to AIAE.
