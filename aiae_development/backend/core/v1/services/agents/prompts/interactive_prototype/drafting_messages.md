<!-- Purpose: Requests a complete screen inventory and then an interactive implementation of the agreed screens. -->

# Drafting prompts

## Identify the user s goals and journeys

<!-- Purpose: Derives the required screen inventory from approved user goals, journeys, and requirements. -->
<!-- prompt: identify_the_user_s_goals_and_journeys -->
Derive the screen inventory from approved goals and journeys. Account for every requirement using the plan's coverage dispositions. Add screens only where visible work is needed.
<!-- /prompt -->

## Approved criterion catalog return each criterion id

<!-- Purpose: Requests one evidence-backed disposition per approved criterion and links it to the appropriate screens. -->
<!-- prompt: approved_criterion_catalog_return_each_criterion_id -->
Approved criterion catalog: return one record per supplied criterion_id and no other IDs. Include requirement_id, AI-selected disposition, screen_ids and rationale for each. Omit copied criterion text and task_ids; the host binds their exact approved values.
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

For each material defect, name the affected journey or screen, cite the approved behavior, and identify the missing or unsupported planned effect.
For each approved requirement, quote the specific planned interaction, user-visible
state or reason for no UI. Compare the plan to original evidence for order, eligibility,
required document actions, approval and data scope. Verify that the browser checks for
critical interactions use realistic linked samples and assert the business result or
the blocked effect. Flag missing checks for evidenced critical visible actions such as
approval, gated updates or data export. Navigation alone does not prove the work completed.
<!-- /prompt -->

## HTML review

<!-- Purpose: Gates preview readiness against observable defects and exact review feedback. -->
<!-- prompt: application_review -->
Review the actual HTML and behavior against the approved plan. Report
release-blocking defects only when supported by the candidate and in scope:

- A primary journey cannot be completed using visible controls and supplied
  sample data. Trace the control through its handler, guard, state update
  and visible result. Follow a single sample record across affected views.
  Block incorrect permissions, inconsistent records and false success.
- An applicable recovery path loses work silently, fails to show and link
  the field error, prevents correction, or performs a change after Cancel.
  Check keyboard focus for the first invalid input and return from dialogs.
- The planned work or primary action is buried under decorative reporting,
  repeated navigation, an undifferentiated form on a review-first screen,
  or stacks of secondary controls on a phone. Block unreadable essential
  text, clipped actions, page-level overflow, or reliance on hover or color
  for essential information. At 390px, check that primary text, control
  labels and important values are at least 14px unless a supplied visual
  standard specifies otherwise. Secondary metadata can be smaller.
- An approved locale switch omits dynamic text or loses the active record,
  edits or decisions.

For each required REQ verdict, quote the relevant markup or handler from `/html`.
Walk the actual success, blocked and repeated paths. Check whether validation and
document/policy eligibility guard routing and review. Check that a decided record
cannot be approved or processed again where at-most-once behavior is required.
Check that the sort order changes, export preview uses the active filters and allowed
columns, and upload actions change the document state. Distinguish simulated local
behavior from real authentication, persisted checkpoints, and production exports.
Use a reported browser check only for the action and assertion it actually ran.

For a screen-scoped change, apply these checks to that screen and affected
transitions. Flag changes to unrelated behavior, but do not require a redesign
of an untouched screen to pass a targeted correction. For each blocker, cite
the screen, specific control or markup and failing outcome. Give a local fix.
Do not reject on taste or require unapproved new screens. Do not infer browser
execution from static code, host inspection states or a tour script.

If no rendered evidence is supplied, label any viewport conclusion as static and block only when the markup or styles prove the defect. Do not assume clipping or count a static trace as a browser run.
When supplied, navigation-check.json records the transitions exercised on these
exact HTML bytes. Reconcile suspected startup errors with that observed result.
Review untested actions and viewport behavior separately.
<!-- /prompt -->
