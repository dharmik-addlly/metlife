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

For isolation, permissions and recovery, distinguish the proposed control, the
evidenced configuration and the observed runtime result. When verification is
pending, state the expected allowed and denied outcomes.

For each node and connection, set status to `approved` for a confirmed design
choice, `proposed` for a recommendation, or `unresolved` when a material decision
is open. Design approval is not proof of deployment or runtime verification.
Use evidence objects with reference_id set to an exact approved REQ ID, or the
artifact_id of an approved source with a short exact quote from that source.
Omit quote for REQ IDs. Use the prior draft only as revision context. For a
proposal, cite the constraint that motivates it and state what still needs review.
Keep unresolved choices explicit in unresolved_inputs.
Compare consequential workflow ordering, access and export scope with the original
material when supplied. If generated inputs disagree, apply an explicitly approved
resolution. Otherwise name the conflicting clauses and affected capability in
`unresolved_inputs` and leave that path unresolved.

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
For evidenced uploads, show the path from the user through the API to the content
store or storage adapter, and the metadata or reference used to retrieve the file.
Show the approved retrieval scope and the path for unavailable or invalid files.
Show each external or simulated service at its consuming component. Keep audit
display and exports tied to their own supported record sets and permissions.

## Technology inventory and production target

Populate technology_stack for the proposed or approved production target and any selected backend feature package in the supplied verified inventory. Name the exact package and reference its consuming component.
The application stack and build_profile_id are set by AIAE from the configured
Build profile. Do not populate build_profile_id or invent application libraries.
For material persistence and integration decisions, say which behavior isolated
Build acceptance can verify with its provisioned environment. Keep deployment
provisioning and engine-specific acceptance separate. Record any required capability
that needs a provisioned dependency before it can be verified.

Use the `azure` layer for Azure services and `deployment` for other hosting and
operations. Apply the workspace policy below when selecting services.
Connect the workloads to AKS and connect the registry that serves their images.
Keep configured local Build storage and tools separate. If a Build SQLite node
helps explain verification, label it SQLite (local acceptance) and keep it out of
the deployment inventory.
Map ingress, identity, secrets, monitoring and recovery to their actual consumers.
For an AKS deployment, connect the HTTPS ingress, virtual network, workloads and
private data path, including database DNS where needed. Show Azure Monitor as the destination
for cluster and application health, logs, and metrics, with owned alerts and an
observable failure signal. Keep access and telemetry scope appropriate to the
workload. Record specific network, DNS, and monitoring configuration that still
requires provisioning without turning it into local Build acceptance.
For production relational persistence, propose Azure Database for PostgreSQL
when it fits the approved data design and no other engine is required. Describe
the recovery and availability implications and connect it to its consuming API
through the private data path. Keep engine-specific verification pending where
isolated Build only provides SQLite.
Map monitoring to the workloads that emit telemetry, not the business audit store.
Do not substitute a model provider, infer model use from deterministic workflows,
or treat this post-handover plan as a development dependency. Describe production
resources as proposals until deployment is evidenced.

## AI architecture and orchestration view

Infer execution and tool needs from the approved behavior even when no framework is named. Choose the simplest adequate execution model. For multi-step work that pauses, branches and resumes after restarts, evaluate a durable orchestration engine such as LangGraph with a persistent checkpointer. For a simple request/response service or one model call, justify direct execution. Evaluate model integration separately: choose a supported provider SDK or a LangChain chat-model adapter when its prompting, structured output or model interface is useful. A workflow engine and a model SDK serve different purposes. Respect explicit constraints. Describe unevidenced technology choices as proposals, label dependencies needing provisioning, and never infer an approved model brand from an installed package.
In decisions link each selection to specific BRD-derived requirements, a component and a concrete acceptance experiment. Represent the selected or proposed engine, checkpoint owner and bounded model calls in the appropriate nodes. Model business-owned scheduled work and idempotent side effects separately from the engine's checkpoint.

Show the application's runtime workflow where the evidence requires orchestration,
even if the model is optional and routing is deterministic. Name the engine when
specified. Show named business-significant graph nodes as distinct nodes. Label
model-assisted tasks, deterministic rules, human decisions and external triggers
separately. Use connections for real order, branch conditions, pause/resume and retry
paths. For work that must survive interruption, identify the durable state,
the execution identity and the caller that resumes it.
Walk the success path in source order. Where required, make intake validation,
prerequisite checks, normal routing, creation of review work, the reviewer decision,
the resulting operation, and completion individually traceable. Connect each evidenced
outcome to its actual destination, owner or terminal result. Show the checks repeated
after a correction. Use the approved numerical limit on the retry and escalation edges,
with attempts and retries distinguished. Show which approved revision is checked before
an effect, where its stable operation key and recorded result are read, and what happens
if that effect already succeeded.
Do not create a missing agent or invent a transition from a numbering gap. An engine
box connected to a generic model box does not describe a required workflow.

For each approved model step show its bounded input, output validation, timeout or
failure fallback, and who or what authorizes any effects. Show permitted retrieval or
tools when specified. State what must be rechecked after resume and which writes are
protected from replay. Do not let a model's prose decide authority or business rules.

For approved AI quality criteria, state the labeled cases, expected outcomes and
measurement boundary. Distinguish end-to-end latency from model time and human wait.
Keep unmeasured quality and unknown targets explicit. Include the AI view for
evidenced runtime model use, including optional calls, or an application workflow
that needs orchestration. Record open implementation choices in unresolved_inputs.
When neither capability is in scope, cite the application evidence in
`not_applicable` and leave nodes, edges, controls and assumptions empty. A
deterministic calculation inside a request can stand on its own. AIAE's use of
models to build an application is outside the delivered application's runtime.

## Workspace deployment and AI preferences

For containerized applications, propose Azure with AKS when approved project evidence
leaves production hosting open. The workspace preference supplies the proposal even
when the BRD is silent on hosting. Use `deployment_override` for a different platform,
registry, or local-only deployment only when an approved artifact explicitly requires
it. Cite that artifact's ID and exact quote. Mark unprovisioned resources `proposed`.

For the default deployment, use the exact names below in one infrastructure node and
one Azure inventory entry per service. In `component_ids`, include the service node and
its directly connected consumers or telemetry sources.

### Default Azure services

- Azure Kubernetes Service (AKS)
- Azure Container Registry (ACR)
- Azure Virtual Network
- Azure Monitor

### Workload services

Keep the configured local Build environment separate from production. For Azure
workloads that consume signing keys, connection credentials, API credentials or other
production secrets, propose Azure Key Vault even when the brief does not name it.
Show the vault, each consuming workload, and scoped workload identity. Describe
secret references, how they are injected, and how rotation is checked. Determine
whether secrets are needed from the selected design and project constraints.

For any application with required or optional runtime model inference, propose an
explicit application or agent → METIQ adapter → model endpoint path, subject to
approved project constraints. METIQ is the AI gateway. Record the actual LLM
separately in `runtime_model` only when approved evidence identifies it. Where the
model is pending, show a proposed endpoint of pending selection and leave
`runtime_model` empty. Propose LangSmith for AI tracing and evaluation with a separate
edge from the inference or orchestration workload. Specify trace redaction, access
and retention, and keep endpoint access and trace export pending where evidence is
absent. Application telemetry and business audit events have their own paths. Add
these AI services only for the delivered application's runtime model use.
