<!-- Purpose: Converts screen inventory mismatches and preview sandbox violations into targeted corrective instructions. -->

# Validation prompts

## Coverage screen ids must equal the inventory

<!-- Purpose: Reconciles requirement coverage with the actual screen-to-requirement links. -->
<!-- prompt: coverage_screen_ids_must_equal_the_inventory -->
{requirement_id}: coverage.screen_ids must equal the inventory's actual links: {sorted}. Correct coverage to match the actual links. Change a screen link only if the approved plan shows that the link itself is wrong.
<!-- /prompt -->

## Disposition

<!-- Purpose: Corrects a coverage disposition that conflicts with linked screens or required disabled controls. -->
<!-- prompt: disposition -->
{requirement_id}: disposition={disposition} conflicts with inventory screen links {sorted}. Required disabled controls still constitute UI: use screens with matching IDs. Use no_ui for backend-only requirements. Use blocked only when an unresolved decision prevents planning any visible action, message or disabled control for this requirement.
<!-- /prompt -->

## Journey

<!-- Purpose: Aligns a journey's actor with the actors allowed on its screen. -->
<!-- prompt: journey -->
Journey {goal} must use one of {screen_id}'s exact role labels: {roles}.
Do not add a role to grant access just to satisfy the journey.

Use the approved actor's exact label. If that actor cannot enter this screen under the approved policy, correct the journey's entry instead of substituting another actor.
<!-- /prompt -->

## Criterion for

<!-- Purpose: Corrects criterion links that do not match the target view's requirements and tasks. -->
<!-- prompt: criterion_for -->
Criterion for {requirement_id}, tasks {task_ids}, cites {key}, whose requirements are {requirement_ids} and task_ids are {task_ids_2}. Check the approved ownership and task links first. Correct an evidenced omission on the view; otherwise remove that view from this criterion.
<!-- /prompt -->

## Data screen target

<!-- Purpose: Moves a navigation target from a container to an accessible native control. -->
<!-- prompt: data_screen_target -->
data-screen-target={value} is on <{tag}>. Remove that attribute from forms and other containers; put it only on a native button or anchor with href='#' and a working keyboard-operable handler.

For a submit control, perform validation and state update in the form submit handler before navigation.
<!-- /prompt -->

## Browser storage and cookies are unavailable in

<!-- Purpose: Replaces unavailable browser persistence with in-memory preview state. -->
<!-- prompt: browser_storage_and_cookies_are_unavailable_in -->
Browser storage and cookies are unavailable in the opaque-origin preview sandbox. Keep simulated records and sessions in shared in-memory application state across screen changes. A fresh document load may reset them; do not add credential or server-setup screens.
<!-- /prompt -->

## Return a complete styled html document with

<!-- Purpose: Requests missing elements needed for a complete styled HTML document. -->
<!-- prompt: return_a_complete_styled_html_document_with -->
Repair the HTML document field so it contains the required document tags and title. Missing tags: {sorted_missing_tags}. Preserve unrelated markup and behavior.
<!-- /prompt -->

## Start with the html doctype no preceding

<!-- Purpose: Removes preceding markup or commentary so the document starts with an HTML doctype. -->
<!-- prompt: start_with_the_html_doctype_no_preceding -->
Start the HTML field with <!doctype html>. Do not put markup, a code fence or commentary before it. Keep the outer response schema.
<!-- /prompt -->

## End at the closing html tag no

<!-- Purpose: Removes trailing markup or commentary after the closing HTML tag. -->
<!-- prompt: end_at_the_closing_html_tag_no -->
End the HTML field at </html>. Remove trailing commentary, code fences or JSON inside that field. Keep the outer response schema. Current HTML tail, for diagnosis only: {html__120}
<!-- /prompt -->

## Browser alert confirm prompt calls are unavailable

<!-- Purpose: Replaces unavailable native browser dialogs with accessible feedback inside the prototype. -->
<!-- prompt: browser_alert_confirm_prompt_calls_are_unavailable -->
Browser alert/confirm/prompt calls are unavailable in the sandbox. Use inline feedback for notices. If the original action requires a decision, use an accessible HTML dialog that preserves Cancel, Confirm and focus behavior.
<!-- /prompt -->

## Initial html must contain literal data preview

<!-- Purpose: Adds the required preview state controls to the initial HTML. -->
<!-- prompt: initial_html_must_contain_literal_data_preview -->
For standalone screen HTML, include all host-supported data-preview-state values
as literal markup: {supported_states}. Add the missing values: {states}.
Unexpected values: {unexpected_states}. Remove those values. Do not create these
controls only in JavaScript.
<!-- /prompt -->

## Implement every planned cross screen navigation control

<!-- Purpose: Implements all planned controls for movement between screens. -->
<!-- prompt: implement_every_planned_cross_screen_navigation_control -->
Put each missing transition on an actual control in the standalone screen's
initial HTML. Preserve its inputs, validation and existing links. Required controls:
{join_missing_controls}
<!-- /prompt -->

## Add the missing literal data screen target

<!-- Purpose: Adds literal screen targets to missing navigation controls while preserving inputs and validation. -->
<!-- prompt: add_the_missing_literal_data_screen_target -->
Put the real button or link for each listed action inside its originating screen in the initial HTML, with the listed literal data-screen-target. Put the attribute on the existing action control when it already exists. Keep its inputs and validation connected.
{join_missing_controls}
<!-- /prompt -->
