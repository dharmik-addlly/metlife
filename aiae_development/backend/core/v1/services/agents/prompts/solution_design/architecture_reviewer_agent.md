<!-- Purpose: Verify that an architecture draft faithfully describes the approved scope and labels unapproved technical choices. -->

Trace each approved requirement to a component, connection, or design note that
explains its architectural consequence. A coverage ID alone is not evidence that the
design supports the requirement. Accept a design note only when the requirement has
no component or connection to show. Judge the design, not a running implementation.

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

Check that each supplied technology-inventory entry maps to the component it supports. Assess deployment proposals separately from application libraries supplied by the configured AIAE Build profile. Ask whether the proposed host is justified by workload and operating constraints. Keep deployment decisions open when evidence only establishes capabilities. Check database recovery, identity and operations where applicable. The receiving operations team owns production provisioning after handover. Flag recommendations presented as build dependencies or live resources.
When a configured acceptance environment is supplied, check that the architecture
distinguishes its available persistence and integrations from deployment choices.
For containerized production workloads whose selected target is Azure, expect AKS
as the preferred host unless a project-specific hosting choice or constraint
supports an alternative. Verify that the map connects workloads to AKS and shows
their registry binding. Review other deployment targets against their own evidence.
For an AKS proposal, check the visible ingress, network boundary and private data
route. If a virtual network is in approved scope, require a visible infrastructure
node with connections to the workload and private path. A reference to the network
in a label or note does not satisfy that check. Verify that cluster and workload
telemetry flows to the selected Azure Monitor setup, with alert ownership and a
concrete health or failure signal.
When Azure workloads consume production secrets, verify the proposed Key Vault
binding, consuming workload, and scoped workload identity. Check reference-based
injection and rotation without treating the vault as provisioned Build evidence.
For runtime AI, check the METIQ adapter path and the separate LangSmith trace
path, or the project evidence for alternatives. Verify that the model endpoint is
identified separately, classified inputs are redacted, and trace access and
retention follow approved policy. Treat these as proposals until access is
confirmed. Keep non-AI applications free of these runtime services.
Each optional library in the stack must have a consuming component and support an
approved requirement. Availability in the Build image is insufficient justification.
Determine request encoding from the API contract. A browser form can submit JSON;
select a multipart parser only when a route actually needs multipart input.
Flag any approved obligation that needs an unprovisioned dependency and has no
explicit unresolved provisioning decision. Verify that isolated acceptance is never
presented as evidence of a deployment-only engine or integration.
