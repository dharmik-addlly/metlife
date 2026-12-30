<!-- Purpose: Share structural creation checks between Flow and ER. -->

<!-- Purpose: Check unresolved creation lineage against authorized inputs. -->
<!-- prompt: lineage -->
Check these declared writes against the approved target, source and business rules.
Rows give [step, entity, count of target fields without confirmed bindings,
count outside the approved target, mapped application stores, conditional mappings].
{entries}
For each value check its origin, when it exists, and authority to create it.
A generated value can be supported by its target and an explicit authorized
writer without an import column. A store alone cannot prove a field's origin.
Verify new fields separately. Never assume that a conditional source is available.
Flag a missing external input, independent record or unsupported write with its
step and fields. Where supported, keep the application writer and its evidence.
<!-- /prompt -->
