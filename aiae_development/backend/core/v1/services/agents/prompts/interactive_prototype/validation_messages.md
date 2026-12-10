<!-- Purpose: Converts screen inventory mismatches and preview sandbox violations into targeted corrective instructions. -->

# Validation prompts

## Coverage screen ids must equal the inventory

<!-- Purpose: Reconciles requirement coverage with the actual screen-to-requirement links. -->
<!-- prompt: coverage_screen_ids_must_equal_the_inventory -->
{requirement_id}: coverage.screen_ids must equal the inventory's actual links: {sorted}. Correct coverage or the incorrect screen requirement links.
<!-- /prompt -->

## Disposition

<!-- Purpose: Corrects a coverage disposition that conflicts with linked screens or required disabled controls. -->
<!-- prompt: disposition -->
{requirement_id}: disposition={disposition} conflicts with inventory screen links {sorted}. Required disabled controls still constitute UI: use screens with matching IDs. Only genuinely nonvisual requirements use no_ui/blocked.
<!-- /prompt -->

## Journey

<!-- Purpose: Aligns a journey's actor with the actors allowed on its screen. -->
<!-- prompt: journey -->
Journey {goal} must use one of {screen_id}'s exact role labels: {roles}.
Do not add a role to grant access just to satisfy the journey.
<!-- /prompt -->

## Criterion for

<!-- Purpose: Corrects criterion links that do not match the target view's requirements and tasks. -->
<!-- prompt: criterion_for -->
Criterion for {requirement_id}, tasks {task_ids}, cites {key}, whose requirements are {requirement_ids} and task_ids are {task_ids_2}. Correct the exact view links or remove that view from this criterion.
<!-- /prompt -->

## Data screen target

<!-- Purpose: Moves a navigation target from a container to an accessible native control. -->
<!-- prompt: data_screen_target -->
data-screen-target={value} is on <{tag}>. Remove that attribute from forms and other containers; put it only on a native button or anchor with href='#' and a working keyboard-operable handler.
<!-- /prompt -->

## Browser storage and cookies are unavailable in

<!-- Purpose: Replaces unavailable browser persistence with in-memory preview state. -->
<!-- prompt: browser_storage_and_cookies_are_unavailable_in -->
Browser storage and cookies are unavailable in the opaque-origin preview sandbox. Keep simulated records and sessions in memory; do not add credential or server-setup screens.
<!-- /prompt -->

## Return a complete styled html document with

<!-- Purpose: Requests missing elements needed for a complete styled HTML document. -->
<!-- prompt: return_a_complete_styled_html_document_with -->
Return a complete styled HTML document with a title. Missing tags: {sorted_missing_tags}.
<!-- /prompt -->

## Start with the html doctype no preceding

<!-- Purpose: Removes preceding markup or commentary so the document starts with an HTML doctype. -->
<!-- prompt: start_with_the_html_doctype_no_preceding -->
Start with the HTML doctype; no preceding markup or commentary.
<!-- /prompt -->

## End at the closing html tag no

<!-- Purpose: Removes trailing markup or commentary after the closing HTML tag. -->
<!-- prompt: end_at_the_closing_html_tag_no -->
End at the closing html tag; no trailing commentary or JSON. The current document ends with: {html__120}
<!-- /prompt -->

## Browser alert confirm prompt calls are unavailable

<!-- Purpose: Replaces unavailable native browser dialogs with accessible feedback inside the prototype. -->
<!-- prompt: browser_alert_confirm_prompt_calls_are_unavailable -->
Browser alert/confirm/prompt calls are unavailable in the sandbox. Implement inline feedback or an accessible HTML dialog instead.
<!-- /prompt -->

## Initial html must contain literal data preview

<!-- Purpose: Adds the required preview state controls to the initial HTML. -->
<!-- prompt: initial_html_must_contain_literal_data_preview -->
Initial HTML must contain literal data-preview-state controls for all seven states. Missing: {states}. Do not create these controls only in JavaScript.
<!-- /prompt -->

## Implement every planned cross screen navigation control

<!-- Purpose: Implements all planned controls for movement between screens. -->
<!-- prompt: implement_every_planned_cross_screen_navigation_control -->
Implement every planned cross-screen navigation control.
<!-- /prompt -->

## Add the missing literal data screen target

<!-- Purpose: Adds literal screen targets to missing navigation controls while preserving inputs and validation. -->
<!-- prompt: add_the_missing_literal_data_screen_target -->
Put the real button or link for each listed action inside its originating screen in the initial HTML, with the listed literal data-screen-target. Keep its inputs and validation connected.
{join_missing_controls}
<!-- /prompt -->
