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

## Implement this agreed inventory as one connected

<!-- Purpose: Builds one connected HTML application and implements the actual planned user actions. -->
<!-- prompt: implement_this_agreed_inventory_as_one_connected -->
Implement this agreed inventory as one connected HTML application. Inspect every real action, not only probe banners.
{plan_model_dump_json}
<!-- /prompt -->
