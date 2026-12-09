<!-- Purpose: Requests a complete screen inventory and then an interactive implementation of the agreed screens. -->

# Drafting prompts

## Identify the user s goals and journeys

<!-- Purpose: Derives the required screen inventory from approved user goals, journeys, and requirements. -->
<!-- prompt: identify_the_user_s_goals_and_journeys -->
Identify the user's goals and journeys from the approved workflow, then design the complete screen inventory. Account for every requirement.
<!-- /prompt -->

## Approved criterion catalog return each criterion id

<!-- Purpose: Requests one evidence-backed disposition per approved criterion and links it to the appropriate screens. -->
<!-- prompt: approved_criterion_catalog_return_each_criterion_id -->
Approved criterion catalog: return each criterion_id once with requirement_id, AI-selected disposition, screen_ids and rationale. Omit copied criterion text and task_ids; the host binds their exact approved values.
{tasks_items}
<!-- /prompt -->

## Screen plan review

<!-- Purpose: Checks that the inventory covers approved work and preserves open decisions. -->
<!-- prompt: inventory_review -->
Compare the plan with the approved evidence. For each material journey, check the
entry actor, data, actions, visible outcome and applicable recovery. Reject missing
required work, premature success, unsupported fields or navigation, and incorrect
nonvisual coverage. Check that design guidance specifies hierarchy, responsive layout
and feedback that serve the work. Report conflicting evidence and unresolved decisions.
<!-- /prompt -->

## HTML review

<!-- Purpose: Checks real preview behavior against the plan and exact review feedback. -->
<!-- prompt: application_review -->
Review the actual HTML against the reviewed plan and evidence. For each primary
action, trace the control on its originating screen to its handler, guard, state
change and visible result. Check applicable invalid, blocked, retry and cancel paths,
including preservation of drafts. For screen-specific feedback, verify the requested
screen and affected transitions and flag unrelated behavior changes when the evidence
supports that finding. Cite the relevant control or handler for each defect.

Check readable layout, keyboard use and accessible feedback. Evaluate in-memory
behavior within the preview boundary. Visual probes supply no proof of business
outcomes. Live backend operations, persistent storage and developer tests belong to
the build stage. Static review does not establish browser execution.
When a language switch is requested, check that it covers dynamic actions and
messages as well as fixed labels, sets document language, and preserves all
in-progress state and source text. Flag page-wide overflow at narrow widths.
<!-- /prompt -->
