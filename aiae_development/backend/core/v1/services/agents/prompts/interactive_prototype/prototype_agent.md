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

- Plan one journey per distinct user goal. Give its actor, entry conditions, ordered
  screen IDs, observable result and applicable recovery. The primary journey comes
  first and starts at the approved access gate when one is required. For a role
  handoff, start a separate journey at the receiving actor's real entry point.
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
- Cover each requirement once with a disposition and reason. Use `screens` whenever
  the user needs a visible action, message or disabled state. Use `no_ui` for
  backend-only behavior, and `blocked` for requirements with no planned interface
  pending an unresolved decision. The host derives `coverage.screen_ids` from
  screen requirement links. If the whole scope has no UI, return empty screens
  and journeys. Use approved task identities only when supplied.

## Design

Use approved brand and locale evidence. In `design_guidance`, describe what the user
sees first, the primary action, and how the layout changes on narrow screens. Record
shared typography, spacing, semantic colors, controls and feedback. Add a view only
when the approved workflow needs it. Keep requirement IDs and review metadata out of
product copy.

## Output

Return the supplied screen-plan schema. Describe planned observations without claiming
the prototype was implemented or the cases ran.
