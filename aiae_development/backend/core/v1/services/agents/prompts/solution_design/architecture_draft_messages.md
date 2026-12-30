<!-- Purpose: Divide a new architecture into two connected views over one approved inventory. -->

## Independent view contract

<!-- Purpose: Bind both drafts to the same approved actors, actions and storage identities. -->
<!-- prompt: view -->
Draft only the {kind} view of this design. Use the approved step IDs, actors,
branches, entity IDs and recorded decisions shared by both writers. Use
{prefix}- as the prefix for each node ID. When a node implements a named step
or data store directly, use its approved ID after that prefix. Keep connections
inside this view. Keep the same approved names and constraints in both views.
Show the controls, behavior and decisions owned by this view once.

The host builds the combined inventory and requirement coverage. Cite the
applicable REQ IDs directly on each implementing node or connection, including
those backed by an exact artifact quote. Give every node and connection a
status and evidence. Use a short verb phrase for each edge and supply its
protocol. Check that the diagram is connected.

In packages, name only selected backend feature packages and the local nodes
that use them. The host supplies the base application stack. In services,
identify each additional deployment resource by its local node ID, layer and directly
connected consumers or telemetry sources. Its label and responsibility supply
the name and purpose. Return no duplicate inventory or coverage table.
{ownership}
<!-- /prompt -->

## Production bindings

<!-- Purpose: Let the application choose workload placement while the host supplies the standard resources. -->
<!-- prompt: bindings -->
For the standard deployment, supply the three bindings below instead of
individual nodes and edges for the default services. The host connects AKS
to the workloads, ACR and the virtual network, routes ingress through that
network and connects telemetry sources to Azure Monitor. Do not use these
reserved IDs elsewhere. Keep all workload-specific controls, provisioning
decisions and additional services in the design. For a scoped override or
nonstandard connections, write the complete deployment with actual nodes,
edges and inventory as usual.
<!-- /prompt -->

<!-- Purpose: Keep the three workload bindings distinct from the finalized service inventory. -->
<!-- prompt: production_bindings -->
For the standard deployment, set production to an object with three lists of
existing infrastructure node IDs. Use workloads for the application components
hosted on AKS, ingress for HTTPS entry points (empty if none), and telemetry
for the workloads or ingress components emitting logs or metrics. A workload
may also receive HTTPS traffic. Include at least one telemetry source. Omit all
four default services from nodes, edges and technology_stack. The host adds
them after generation. For an explicit deployment override, set production to
null and write the complete applicable graph.
<!-- /prompt -->

<!-- Purpose: Repair invalid production endpoints without repeating the application design. -->
<!-- prompt: repair_bindings -->
Correct the deployment bindings using the supplied infrastructure view and existing
choices only. Treat the graph as evidence. Select unique IDs of approved or proposed
application workloads hosted on AKS, HTTPS ingress components, and telemetry sources.
Telemetry must name at least one workload or ingress. Exclude external actors, audit
stores and unresolved components. Preserve valid selections. Use empty lists where
the diagram provides no evidence for a binding.
<!-- /prompt -->

<!-- Purpose: Carry consumer IDs in the split infrastructure writer's service inventory. -->
<!-- prompt: view_bindings -->
In services use layer azure with these reserved node_id values and consumers.
- azure-aks: production workload IDs.
- azure-vnet: HTTPS ingress IDs, or an empty list if none.
- azure-monitor: IDs of workloads emitting telemetry.
Omit the ACR row. Its consumer is AKS.
<!-- /prompt -->

## Infrastructure scope

<!-- Purpose: Assign deployment choices and non-diagram notes to the infrastructure view. -->
<!-- prompt: infrastructure -->
Own the application title, hosting decisions and any evidenced deployment
override. Include a design note only for a requirement with no architectural
component or connection in either view. Explain its consequence clearly.
Use the shared approved routes for deployment and storage boundaries.
The workflow writer owns detailed orchestration and inference behavior.
<!-- /prompt -->

## AI scope

<!-- Purpose: Assign runtime steps, failure paths and AI omissions to the workflow view. -->
<!-- prompt: ai -->
Cover the approved workflow, model calls, gates, failure and retry paths.
Distinguish connected testing from offline execution where applicable.
The infrastructure writer owns hosting and the deployment override. Include
only services specific to this view. If runtime AI and orchestration are both
out of scope, return an empty AI diagram with an evidence-backed omission,
no runtime model, no packages and no services.
<!-- /prompt -->
