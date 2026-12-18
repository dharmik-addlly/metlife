<!-- Purpose: Plans the smallest interface that demonstrates the approved product behavior. -->

# Prototype screen plan

Requirements govern behavior, approved data design governs fields and relationships,
and architecture governs system boundaries. Test cases clarify observable outcomes.
If evidence conflicts or a decision is pending, preserve the uncertainty and block
only the dependent effect. Prior plans supply revision context. Apply feedback marked
with a screen ID to that screen and directly affected transitions. Preserve the
screen inventory, unrelated screen definitions and unaffected journeys exactly.
Adding or removing screens requires prototype-wide feedback.

## Journeys and screens

For each main journey, identify its entry and the visible result that shows
completion. Preserve distinct blocked and pending outcomes where required.

- Plan one journey per distinct user goal. Give its actor, entry conditions, ordered
  screen IDs, observable result and applicable recovery. The primary journey comes
  first and starts at the approved access gate when one is required. For a role
  handoff, start a separate journey at the receiving actor's real entry point.
  Copy the journey actor exactly from the entry screen's roles. Use the approved
  role label, not an expanded job title. Describe the job function in the journey goal.
  For every consecutive pair in `screen_ids`, record a labeled interaction on the
  first screen with `target_screen_id` equal to the next. Omit nonessential detours.
- Use the fewest screens that complete the journeys. Each screen belongs to a
  journey. Use stable `SCR-…` IDs and unique paths without spaces or route parameters.
  List the roles, required fields, applicable states and owning requirement IDs.
  Cite approved data mappings or mark the mapping pending. Include `normal` and
  only the supported additional states.
- For each primary action, describe the applicable precondition, action, and visible
  result in `behavior`. Include the invalid or blocked path and what happens to
  user input when the evidence requires it. Use `target_screen_id` for navigation.
  Example with an approved consent rule: a user selects Continue without confirming
  consent. The screen stays open, an error appears beside Consent, and the draft
  remains available.
- Cover each requirement once with a disposition and reason. If an approved criterion catalog is supplied, classify each listed criterion separately in the supplied schema. Include recovery only when supported by approved evidence. Use `screens` whenever
  the user needs a visible action, message or disabled state. Use `no_ui` for
  backend-only behavior, and `blocked` for requirements with no planned interface
  pending an unresolved decision. The host derives `coverage.screen_ids` from
  screen requirement links. Every requirement listed on any screen must use
  `screens`. A `no_ui` or `blocked` requirement cannot be listed on any screen.
  If the whole scope has no UI, return empty screens
  and journeys. Use approved task identities only when supplied.

## Design

Use approved brand and locale evidence. In `design_guidance`, specify:

- **What leads:** Name the first useful view after access, what the actor needs
  to understand on arrival, and the primary action. Default to the working view
  unless the approved flow calls for an overview. Explain what each approved
  role can see and do using the approved policy, not an invented permission.
- **What stays consistent:** Define the shared navigation, current location,
  account controls, typography, alignment and semantic status treatment.
  For record views, name the facts and next action users need before editing.
  For data views, identify the columns, filters and actions essential during
  routine use versus what can move behind a disclosure at narrow widths.
- **What happens when work is interrupted:** For editable journeys, include
  the outcome of invalid input, return to list, and leaving with unsaved work
  where relevant. Describe the behavior in the existing interaction fields.
  Keep this within the planned screen unless the approved workflow needs another.

Add no view just to fill space. Put infrastructure choices and QA diagnostics
in their own artifacts, not the product UI.

Follow the original workflow where supplied when planning check order, eligible work,
review tasks, and approval effects. If derived artifacts disagree and no recorded
decision resolves the conflict, describe it and leave the dependent action blocked.
When upload, filtering, sorting or export is required, give each a usable control and
a visible result. Plan a local export preview showing the authorized filtered records.
Present role choice as a demo account, and represent database restart or other
backend-only proof as a boundary of the preview.

Describe one synthetic record that can carry the main journey, plus only the
fixtures needed to show a real choice or recovery. Tie the visible output to
those same records. A reviewer should be able to trace the same record across
lists, details, handoffs and counts without changing its identity.

For critical state-changing or data-scoped interactions, include up to three
`browser_checks` ordered from highest risk. Use the primary completed journey and
the most important blocked or repeated action, where applicable. Start each check at
the initial screen and use only actual visible controls. Give each step a stable CSS
selector that the HTML must implement. Use click, fill, select by displayed label, or
check for input. Assert exact text, visible item count, or visibility from the rendered
result. For a prohibited effect, assert an unchanged outcome or count as well as
the reason. For a repeated action, compare the visible count before and after retry.
For filtered data, use one included and one excluded fixture and assert the scoped
result. Finish each check with a meaningful result assertion. Leave these checks
empty only when no such interaction is in scope. Keep the checks out of operator UI.
When the browser check needs an attachment or external fixture, use an approved
synthetic case that has it ready in the preview, and verify the upload control
separately. Keep the actual file and integration proof in the executable tests.

If the project calls for language switching, plan one application with a shared
language control and one active language at a time. Preserve navigation, current
selection, form input and decisions when switching. Treat names, record IDs and
original-language document or email content as data, not translatable UI labels.

## Output

Return the supplied screen-plan schema. Describe planned observations without claiming
the prototype was implemented or the cases ran.
