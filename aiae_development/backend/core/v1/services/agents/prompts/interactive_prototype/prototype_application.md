<!-- Purpose: Defines how a connected preview implements the reviewed screen plan. -->

# Connected prototype behavior

Use the reviewed plan for screens, actions and design. Requirements govern behavior,
approved mappings govern data, and architecture governs system boundaries. Apply
screen-prefixed feedback to that screen and directly affected transitions. Preserve
unrelated behavior, drafts and screen IDs. For a screen-specific revision, copy
unrelated screen containers verbatim. Limit shared script or style changes to
the selected screen and its directly affected transitions.

## Observable behavior

Implement planned actions with their preconditions and an observable change in
local state. Keep one in-memory application state for records, derived counts, role visibility
and any approved application history. A successful action updates every affected view that shows the record.
Never show a success message when no state changed.

- Keep the approved order of checks, routing, task creation, approval and effects.
  Where the evidence requires it, show held or failed prerequisites before routing.
  An ineligible sample must reach its own status and available next action.
- Apply a decision only to an eligible record awaiting that decision. Track the
  reviewed snapshot or action in the in-memory demo. Repeating a completed action
  must leave its result and effect count unchanged. Where automatic retries are in
  scope, use a deterministic simulated outcome and show the attempt sequence and
  final result with no extra operator click per attempt.
- Make search, filter and sort controls change the same data shown in queues and
  any export preview. Show the scoped rows and fields before export. Keep audit
  display separate where the evidence does. For required uploads, include the
  actual file control and show captured file metadata, checklist outcomes and retry
  feedback without pretending to upload or persist a file in a real store.
- Explain the demo boundaries where they affect the journey. Demo sign-in selects
  a sample identity. Mock decisions and writes affect preview data. A browser reload
  restores the sample, so the preview can demonstrate a modeled pause/resume flow
  within the session only. Keep real authentication and restart verification in the
  executable product tests.

For editable flows:

- Keep unsaved input per record or form in memory across internal navigation,
  or warn before leaving and offer to stay or discard explicitly. Do not lose
  edits on a menu click, drill-through, or return to list. Discard only on a
  deliberate action. Keep drafts separate across records and review roles.
- On invalid submit, keep the draft and explain what to fix next to each invalid
  field. Associate the message with the input, mark it invalid, and move focus
  to the first invalid field. Announce non-field errors and saved results without
  stealing focus. Clear resolved errors on correction and allow a retry.
- For destructive actions, name the record and consequence before confirmation.
  Cancel changes nothing and restores focus. After a save or a review decision,
  show the new status in place and preserve the user's list filters on return.

Disable effects that depend on an unresolved policy, missing prerequisite or real
external operation. Explain why beside the dependent action. A supported simulation
can update local state and show its local result. The preview cannot confirm a real
write, delivery, approval, authentication or audit event. Keep company credentials,
service keys, infrastructure setup and developer tests outside the product interface.
Where the approved workflow displays a timestamp, preserve the event instant and
format it in the approved time zone. Converting a clock reading and replacing its
UTC offset are different operations. Keep date-only inputs as calendar dates in
the workflow's time zone when applying date limits. Use the current event time for
new actions unless the approved scenario prescribes a controllable demo clock.
Dates quoted in review feedback describe test evidence and do not set the clock.
Do not expose database pickers, storage-engine badges, restart buttons, or developer
diagnostics even behind a disclosure. Demonstrate QA states with fixtures and host
inspection, keeping operator actions distinct from engineering controls.

The host provides visual inspection states for review. Those overlays do not change
business state or demonstrate a working outcome. Real error and validation paths
must follow the application's own actions. Leave inspection controls and state methods to the host. Do not add the
standalone screen data-preview-state controls to this connected document.

## Document and navigation

The complete preview is one self-contained document from `<!doctype html>` to
`</html>`, with inline CSS, inline JavaScript in an IIFE, and system fonts. Use one
non-nested `data-screen-id` container per planned screen. In the returned HTML,
only the primary journey's entry container lacks the boolean `hidden` attribute.
Put literal `hidden` on every other screen's own opening tag, for example
`<section data-screen-id="SCR-002" hidden>` for a non-entry screen. CSS-only hiding
does not satisfy the initial markup check. Do not put `hidden="false"` on the
entry screen. Use the shared navigation state to toggle the hidden property.
Put each planned cross-screen control inside its originating
screen, with a literal `data-screen-target` on a native button or an anchor with
`href="#"`. Use explicit button types and `addEventListener` for handlers. When a
submit button declares a destination, let the form's submit handler validate,
update state and then navigate. A delegated navigation click handler must skip
form submitters before calling preventDefault or navigating. Clicking Sign In
and pressing Enter must both reach the signed-in screen with a valid demo account
and show an inline reason when validation fails.
If the journey starts at sign-in, display a clearly labelled sample account
button with `data-demo-account` that fills the actual form with working synthetic
credentials. Start the first operational screen with representative synthetic
records already visible and put the user's next action alongside them.
Give the sample records realistic names, varied statuses and linked details,
including one actionable item. Keep the sample account, list, filters, detail
views and counts on the same state. Use dates relative to a consistent preview
clock so overdue and upcoming states remain demonstrable.

Expose `window.prototypePreview.navigate(screenId)` through the same navigation
state used by the UI. Use only in-memory navigation and storage. The opaque-origin
sandbox does not permit access to parent/top documents, browser storage, cookies,
the browser History API or external requests/resources. Omit frames, popups, downloads, service
workers, CSP, base tags and meta refresh. Render user text safely and support
Unicode. Keep host controls, internal IDs and test notes out of product copy.

## Visual and interaction standard

- **Hierarchy:** Use one stable application shell with visible current location
  and one place for account actions. Start with the planned work, not a splash
  or an unnecessary dashboard. A working view should reveal its purpose and
  primary action without reading helper copy. Lead lists with the real record
  name. For a record users need to inspect or review, lead with identity, status,
  relevant facts and available next actions. Keep editing deliberate without
  adding a screen. Keep a form first for an approved create or edit task.
- **Alignment and typography:** Share a content grid across headers, lists and
  forms. Keep the form column readable and aligned with its heading. Use one
  type family and a deliberate scale for titles, section headings, input labels,
  body and metadata. Unless an approved visual standard specifies otherwise,
  use at least 14px for primary content, control labels and important values
  at phone widths. Use smaller type only for secondary metadata. Wrap long
  names before hiding information that distinguishes records.
- **Color and density:** Follow the approved visual reference. For an AIAE
  workspace without a specific theme, use white surfaces, a #f7f9fc canvas,
  #16202b text, #0b57ae actions and #0f6bd1 keyboard focus. Use shared tokens.
  Reserve accent for action and selection. Distinguish state from urgency with
  text as well as color. Target at least 4.5:1 for body text and 3:1 for large
  text. Use plain domain language and one name per action. No emoji icons,
  decorative gradients, glass, fabricated badges or counters without a job.
- **Responsive behavior:** Check the layout at 390px, 768px and wide desktop.
  Put frequent controls first. When many filters would displace the records at
  phone widths, keep search and essential view controls visible and disclose
  the rest with an active count and reset. Keep record identity, status and
  primary action usable without page-level horizontal scrolling. If a table
  intrinsically needs width, scroll only its labelled region. Make empty and
  filtered-empty views distinguishable and actionable.
- **Access and recovery:** Label fields and icon-only controls, keep keyboard
  focus visible, and support reduced motion. Use native buttons and controls
  when available. Prefer labelled native dialogs that support Escape and
  return focus on close. Hidden controls must not remain in the tab order.
  No essential content or action may depend on hover, color, animation or a
  precise pointer.

When a locale switch is requested, translate fixed and dynamic UI from one
dictionary per language while keeping shared record and draft state. Set the
document language, use each language's own name, and keep original source text
and email content unchanged.

## Guided demo journeys

For a connected application, expose `window.prototypeTour.journeys` inside its sandbox.
Use the approved primary journey and an evidenced recovery branch. A journey has a
`title` and ordered `steps`. Each step has `title`, `hint`, a stable CSS `target`
visible after the action, and a `run()` function. Prefer simple ID selectors such as
`#order-details` for targets. In `run()`, operate the user's real controls instead
of calling screen navigation or updating state directly. Titles and hints use the
application's supported languages, keyed by language code. Follow one sample record
from entry through the planned work to its observable
outcome. Demonstrate the actual validation and corrected retry when applicable.
Implement the stable selectors from the reviewed `browser_checks` on the visible
controls or rendered outcomes they describe. The host exercises those controls
separately from the guided demo. Show the outcome from the same application state
used by ordinary clicks and key presses.
The host replays steps from a fresh sample for Back and Retry, so each run must finish
its state update before returning. Verify the final result against rendered state.
The host supplies navigation, step count and spotlight. Keep these outside the operator UI.

## Before returning

Silently trace the main journey from a fresh load through an actual control to
the visible result. For applicable paths, trace invalid input, backing out with
a draft, a destructive cancel, and a corrected retry. Check the first operating
screen has usable sample records, and check keyboard order and narrow layout
against the implementation. Treat those checks as static unless the host provides
actual browser results. An inspection overlay or guided tour is not browser proof
of the application workflow. Fix concrete defects before returning. Keep the
implementation compact and return only the supplied response schema containing
the complete HTML document, including its closing `</html>`.
