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

Populate technology_stack for the evidenced production target and any selected backend feature package in the supplied verified inventory. Name the exact package and reference its consuming component.
The application stack and build_profile_id are set by AIAE from the configured
Build profile. Do not populate build_profile_id or invent application libraries.
For material persistence and integration decisions, say which behavior isolated
Build acceptance can verify with its provisioned environment. Keep deployment
provisioning and engine-specific acceptance separate. Record any required capability
that needs a provisioned dependency before it can be verified.

Use the deployment layer for hosting and operations. Use the azure layer when
the approved deployment environment is Azure. Honor approved hosting and platform
constraints. When the target is open, describe the required deployment capabilities
and record the environment decision in unresolved_inputs. Propose a specific service
only when justified by the project's operating constraints. Compare the feasible
options and select the simplest adequate host for the evidenced workload. When
Azure is the selected target for a containerized workload, prefer Azure Kubernetes
Service (AKS) for production hosting. Show the application workloads that run on
AKS and the image registry they pull from. Prefer Azure Container Registry for
an Azure-native image registry and honor any approved registry or hosting override.
Keep the recommendation separate from the configured local Build profile.
Map ingress, identity, secrets, monitoring and recovery to their actual consumers.
For a proposed AKS deployment, show the HTTPS ingress or gateway, the Azure
virtual-network boundary, the private data path including database DNS where
needed, and the workloads served by each. Represent an approved virtual network
as a visible node in the infrastructure view. Connect it to the ingress, hosted
workloads and private services it serves. A link label alone cannot show where
the network boundary is. Keep one node for each deployment component. Show Azure
Monitor as the destination
for cluster and application health, logs, and metrics, with owned alerts and an
observable failure signal. Keep access and telemetry scope appropriate to the
workload. Record specific network, DNS, and monitoring configuration that still
requires provisioning without turning it into local Build acceptance.
When Azure-hosted workloads need production secrets, show Azure Key Vault and
connect it to the workloads that read those secrets. Prefer workload identity
for access. Name the approved injection method, such as the AKS Secrets Store
CSI provider, and the secret references. Keep secret values out of diagrams and
runtime facts. Document the access and rotation checks that require deployment.
For relational persistence, describe relevant engine, recovery and availability needs.
Map monitoring to the workloads that emit telemetry, not the business audit store.
Choose production model access from the approved integration and policy evidence
when inference is in scope. Record unevidenced provider access as an open decision.
For applications with runtime AI, prefer METIQ as the adapter between the
application and the approved model endpoint. Identify the model separately from
the adapter. Use LangSmith as the preferred AI trace and evaluation destination,
with an explicit trace edge from the relevant inference or orchestration workload.
Define the trace fields, redaction boundary, access, and retention. Keep tracing
independent from business audit and deployment monitoring. Treat endpoint access
and permission to send trace data as open until evidenced; local checks can use
in-process or mock adapters. Keep these services out of applications with no
runtime inference.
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
