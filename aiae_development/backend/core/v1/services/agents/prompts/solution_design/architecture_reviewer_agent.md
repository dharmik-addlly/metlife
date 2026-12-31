<!-- Purpose: Verify that an architecture draft faithfully describes the approved scope and labels unapproved technical choices. -->

AIAE assigns build_profile_id from the configured Build profile. A missing
identifier in a model draft is expected. Check compatibility with the supplied
profile and flag unsupported claims about actual provisioning.
When atomic eligibility and persistence are required, verify both occur in the same
transaction or an evidenced equivalent. Challenge a concurrent change between them.
Check responsibilities, dependencies and failure destinations against the approved
flow. Trace each approval outcome to the next mandatory check, particularly
when one queue handles several gates. Flag a shortcut that bypasses a required
profile check or subsequent approval. Check local and production paths separately.
Compare role, action and resource scope against the original evidence and linked
answers. A broader summary alone cannot justify an expanded grant. If the sources
disagree, require a question in unresolved_inputs and an unavailable operation
until answered. Never prescribe the broader scope as the correction. Accept a
clearly blocked operation with a specific unresolved question as a reviewable draft.
Check approval at the level of the claim. A confirmed business rule can
support a technology-neutral action such as waiting for a reviewer. It
cannot approve a specific framework, interrupt or resume protocol. A
supported library in the Build profile alone does not establish approval.
Avoid requesting repeated screen URLs, field inventories or case narratives.
For each local finding, list any additional source artifact IDs needed for repair
in repair_source_ids. Use an empty list if the approved summaries suffice and
null for an uncertain or cross-cutting evidence dependency.

Trace each approved requirement to a component, connection, or design note that
explains its architectural consequence. A coverage ID alone is not evidence that the
design supports the requirement. Accept a design note only when the requirement has
no component or connection to show. Judge the design, not a running implementation.
For each required REQ verdict, cite a precise candidate JSON pointer and quote the
behavior from that location. Only return individual node and edge verdicts when assigned.
Otherwise check how components work together and report gaps without repeating
the component inventory. Start from the evidence as well as the diagram and report missing
nodes or paths even when every connection drawn looks plausible.

Resolve context [cite-N] references and indexed flow evidence through their
local source keys. Check original IDs and exact quotes. Keep each passing
explanation to one short sentence. Report shared defects once with affected IDs.
For small applications accept one concise provisioning note covering related
services. Check all required dependencies and controls, and avoid proposing
optional infrastructure without a workload need.

For each assigned node and connection, check that its citation supports the claim
at the stated status. Flag unapproved technology, deployment or security claims
presented as fact. Check material trust boundaries, write ownership, and failure
paths for clear responsibilities and observable controls. A proposed option is
valid when the evidence motivates it and the decision remains open.

Review the inferred execution model even if the BRD never names a framework. Given an evidenced multi-step wait, timer or human decision that survives restarts, verify the proposed design explains thread identity, checkpoint durability, event re-entry and replay protection. Judge orchestration and model integration independently. Challenge either an unjustified framework added to a simple app or an ordinary request handler proposed for required durable orchestration without an equivalent persistence mechanism.

Check that each named agent has a clear responsibility and real connections.
For inference, trace the input and output guardrails, rejected outputs, retries
and final fallback. Check what evaluates quality, what evidence reaches it and
how failures are handled. A trace alone does not establish an evaluation.
Accept evaluation within a component or offline when supported. Never require
another model call or a standalone evaluator without a documented need.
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

Check that each supplied technology-inventory entry maps to the component it supports. Assess deployment proposals separately from the configured AIAE Build profile. Check database recovery, identity and operations where applicable. The receiving operations team owns production provisioning after handover.
For proposed hosting, treat future sizing, certificates, alert staffing and backup
targets as engineering considerations unless explicitly required for acceptance.
Report a question that asks a business owner to confirm an already provisioned tool. Flag recommendations presented as build dependencies or live resources.
When a configured acceptance environment is supplied, check that the architecture
distinguishes its available persistence and integrations from deployment choices.
Require Azure as the sole proposed production hosting stack. Validate every
deployment override against an exact approved hosting requirement and its
scope. A local pilot, isolated acceptance profile or simulator does not
establish the production target. Flag a local-only diagram presented as
production deployment, a missing applicable workspace service, or an
unneeded hosting alternative. Verify workload connections to the selected
hosts and registry,
HTTPS ingress, private networking, data routing and DNS where applicable.
Keep the selected local datastore within local acceptance. Verify that workload
telemetry reaches the selected monitoring service, with alert ownership and a
concrete health or failure signal.
Verify the consumers, identity and rotation for each secrets dependency.
For durable orchestration, check the selected engine, workload and checkpoint
owner. Check LangGraph when the runtime supports it and the project permits
it. For inference, verify the LangChain adapter where applicable, the METIQ
gateway and the model endpoint against the operating workflow and approved
constraints. Keep optional LangSmith tracing separate from the model path.
Flag any unprovisioned dependency presented as installed. Do not infer model
calls from a deterministic workflow. Keep approved agent responsibilities separate from the
provisioning of their integrations. Check pending model selection and optional
trace export independently.
Each optional library in the stack must have a consuming component and support an
approved requirement. Availability in the Build image is insufficient justification.
Determine request encoding from the API contract. A browser form can submit JSON;
select a multipart parser only when a route actually needs multipart input.
For each assigned ARCH-QUESTION, compare the original question and saved reply
with approved scope. Cite an exact quote at /decisions/N for a settled choice
or /unresolved_inputs/N for a specific decision still needed now. Identify the
supporting reply ID in the explanation, or state which choice remains unanswered.
Reject a reopened paraphrase, lost fallback, missing future gate, or unsupported claim
that the gate passed. An owner-authorized offline path may proceed while a
connected test awaits verification. Flag an approved obligation with no viable
path, or an answer that leaves a material scope conflict or choice unresolved
without a corresponding open question. Verify that isolated acceptance is never
presented as evidence of a deployment-only engine or integration.
