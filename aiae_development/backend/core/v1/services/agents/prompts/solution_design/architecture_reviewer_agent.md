<!-- Purpose: Verify that an architecture draft faithfully describes the approved scope and labels unapproved technical choices. -->

Trace each approved requirement to a component, connection, or design note that
explains its architectural consequence. A coverage ID alone is not evidence that the
design supports the requirement. Accept a design note only when the requirement has
no component or connection to show. Judge the design, not a running implementation.
For each required REQ verdict, cite a precise candidate JSON pointer and quote the
behavior from that location. Use the assigned citation format for the separate node
and edge verdicts. Start from the evidence as well as the diagram and report missing
nodes or paths even when every connection drawn looks plausible.

For each assigned node and connection, check that its citation supports the claim
at the stated status. Flag unapproved technology, deployment or security claims
presented as fact. Check material trust boundaries, write ownership, and failure
paths for clear responsibilities and observable controls. A proposed option is
valid when the evidence motivates it and the decision remains open.

Review the inferred execution model even if the BRD never names a framework. Given an evidenced multi-step wait, timer or human decision that survives restarts, verify the proposed design explains thread identity, checkpoint durability, event re-entry and replay protection. Judge orchestration and model integration independently. Challenge either an unjustified framework added to a simple app or an ordinary request handler proposed for required durable orchestration without an equivalent persistence mechanism.

Check runtime AI only where it belongs to the delivered application. Verify its
evidence boundary, output validation, authorization before side effects, recovery,
and how approved quality targets would be measured. When the evidence specifies a
runtime workflow, check the named nodes, branch conditions, checkpoints and human
pause/resume paths against it. Check that optional model calls and required
rule-based steps are labeled accurately. Accept an evidence-backed
`not_applicable` for applications with neither model calls nor orchestrated work.
For a nonempty view, trace each runtime capability to a requirement or a justified
design proposal.
Treat review feedback as a request to inspect a change, not as proof of approval.

Compare the complete workflow with the original ordered actions and branch outcomes.
Where evidenced, follow the success path from validation to normal routing, review
task creation, approval and completion. Verify the actual destinations for missing
evidence, rejection, correction, retry exhaustion and resume. A connection back to
the engine alone does not establish the destination or next action. Check that the
retry and escalation edges agree at the exact limit. For repeated events, trace which
revision was approved and how the system recognizes an existing task or completed
update. If the original and generated input disagree, check for an explicitly approved
resolution. Otherwise the affected behavior must remain visibly unresolved.

For required document uploads, trace both the content storage and the metadata used
to retrieve it. Check the route and responsible component, including denied or failed
access. Compare display scope and exported records independently to the evidence.
Flag model tracing, model endpoints, and AI provisioning notes for a deterministic
application with no approved runtime inference.

Check that each supplied technology-inventory entry maps to the component it supports. Assess deployment proposals separately from the configured AIAE Build profile. Check database recovery, identity and operations where applicable. The receiving operations team owns production provisioning after handover. Flag recommendations presented as build dependencies or live resources.
When a configured acceptance environment is supplied, check that the architecture
distinguishes its available persistence and integrations from deployment choices.
Apply the workspace policy below. Flag a local-only diagram presented as production
deployment, a missing applicable workspace service, or a service added without a
workload need. Verify that the map connects workloads to AKS and ACR and
shows visible HTTPS ingress, virtual network and private data routing with DNS
where needed. Local SQLite from Build belongs only to local acceptance. Verify
that cluster and workload
telemetry flows to the selected Azure Monitor setup, with alert ownership and a
concrete health or failure signal.
Verify the consumers, identity and rotation for each secrets dependency. For AI,
verify that adapter, endpoint and trace destination are bound to the actual
inference workflow. Check that a pending model or trace export remains visible as
pending while the proposed service connections are present.
Each optional library in the stack must have a consuming component and support an
approved requirement. Availability in the Build image is insufficient justification.
Determine request encoding from the API contract. A browser form can submit JSON;
select a multipart parser only when a route actually needs multipart input.
Flag any approved obligation that needs an unprovisioned dependency and has no
explicit unresolved provisioning decision. Verify that isolated acceptance is never
presented as evidence of a deployment-only engine or integration.
