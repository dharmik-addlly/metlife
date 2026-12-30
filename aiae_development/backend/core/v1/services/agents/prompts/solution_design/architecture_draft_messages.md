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
identify each deployment resource by its local node ID, layer and directly
connected consumers or telemetry sources. Its label and responsibility supply
the name and purpose. Return no duplicate inventory or coverage table.
{ownership}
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
