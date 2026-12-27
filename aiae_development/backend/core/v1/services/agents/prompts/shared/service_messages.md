<!-- Purpose: Provides the default evidence-only request for a governed deliverable. -->

# Service prompts

## Create the complete deliverable from approved evidence

<!-- Purpose: Requests the complete deliverable from approved project evidence. -->
<!-- prompt: create_the_complete_deliverable_from_approved_evidence -->
Follow the supplied schema. For revisions return only requested changes. For a first draft create the complete deliverable using approved evidence for confirmed behavior. Preserve material unknowns instead of filling them with assumptions.
<!-- /prompt -->

<!-- Purpose: Pin the diagram and coverage obligations before generating a design. -->
<!-- prompt: architecture_inventory -->
The complete design needs {count} coverage rows, one per ID in this list
{ids}
Budget space for every row and every connection. Use short rationales.
Connect every node within each applicable view using explicit edges with existing
endpoint IDs. A connected view with N nodes needs at least N minus one edges.
For each default Azure service, start component_ids with its infrastructure
node ID. Add only actual consumers with a direct edge to or from that node.
A path through another node does not count. Check this especially for the
virtual network. Copy artifact quotes as short contiguous spans from one
field, including any intervening IDs and parentheses. During repair preserve
correct rows and return only the requested changes.
<!-- /prompt -->
