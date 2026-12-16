<!-- Purpose: Drafts one addition or amendment without rewriting the baseline. -->

# Approved revision prompts

## Draft one requirement for human review the

<!-- Purpose: Applies the requested amendment consistently within one story and returns it for human review. -->
<!-- prompt: draft_one_requirement_for_human_review_the -->
Draft one requirement for human review. The change request proposes an amendment to the old rule. Apply the requested value consistently to this story's implementation details and positive, negative, and boundary scenarios. Preserve unaffected controls and the requirement ID. Return each assigned scenario ID exactly once. Express new conditions in the existing scenarios or implementation details. Keep the original evidence citation and the As/I want/so that format. Treat the supplied change request as the provenance of the proposed amendment, not as approval. Use conditional details or scenarios only for unresolved owner decisions already recorded as Context open items. Return one requirement. Preserve every other story.
<!-- /prompt -->

## Target requirement

<!-- Purpose: Pairs the original approved story with the proposed change. -->
<!-- prompt: target_requirement -->
TARGET REQUIREMENT, current approved wording
{story}

PROPOSED CHANGE, for review only
{requested_change}
<!-- /prompt -->

## Add one requirement

<!-- Purpose: Turns an explicit stakeholder rule into one independently testable story. -->
<!-- prompt: draft_added_requirement -->
Add one requirement from the stakeholder request. Use the supplied new ID and unique scenario IDs under it. Keep the As/I want/so that format. Use the approved Context and current baseline to understand terminology, dependencies and recorded open items. Cite the Conversation change request for the new rule. Cover the specified behavior with observable acceptance scenarios. Use conditional details or scenarios only for unresolved Context open items. Do not duplicate or rewrite an existing requirement, invent new controls, or choose an unspecified business rule.

If the stakeholder's rule overlaps existing behavior, avoid adding the overlapping scope. Draft only a distinct rule actually present in the request, without inventing a distinction to make it new.
<!-- /prompt -->

## New requirement brief

<!-- Purpose: Provides the ID and exact rule to draft. -->
<!-- prompt: new_requirement_brief -->
NEW REQUIREMENT ID
{requirement_id}

STAKEHOLDER REQUEST, scope for one draft only
{requested_change}
<!-- /prompt -->
