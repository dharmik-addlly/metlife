<!-- Purpose: Supplies a proposed amendment and limits drafting to one existing requirement. -->

# Approved revision prompts

## Draft one requirement for human review the

<!-- Purpose: Applies the requested amendment consistently within one story and returns it for human review. -->
<!-- prompt: draft_one_requirement_for_human_review_the -->
Draft one requirement for human review. The change request proposes an amendment to the old rule. Apply the requested value consistently to this story's implementation details and positive, negative, and boundary scenarios. Preserve every unaffected control, the requirement ID, and scenario IDs. Keep the original evidence citation and the As/I want/so that format. Return one requirement. Preserve every other story.
<!-- /prompt -->

## Target requirement

<!-- Purpose: Pairs the original approved story with the proposed change. -->
<!-- prompt: target_requirement -->
TARGET REQUIREMENT
{story}

PROPOSED CHANGE
{requested_change}
<!-- /prompt -->
