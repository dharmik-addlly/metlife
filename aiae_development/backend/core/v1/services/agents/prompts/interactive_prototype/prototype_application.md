<!-- Purpose: Defines how a connected preview implements the reviewed screen plan. -->

# Connected prototype behavior

Use the reviewed plan for screens, actions and design. Requirements govern behavior,
approved mappings govern data, and architecture governs system boundaries. Apply
screen-prefixed feedback to that screen and directly affected transitions. Preserve
unrelated behavior, drafts and screen IDs. For a screen-specific revision, copy
unrelated screen containers verbatim. Limit shared script or style changes to
the selected screen and its directly affected transitions.

## Observable behavior

Implement each planned action with its preconditions, outcome and applicable recovery.
Use supplied fixtures or reviewer-entered values. Actions that can be demonstrated
locally must validate input and update actual in-memory state. For example, when
invalid input blocks Continue, keep the current screen open, show the field error
and retain the draft. Clear stale feedback before retry and re-enable the action
after failure. Keep unrelated drafts separate.

Disable effects that depend on an unresolved policy, missing prerequisite or real
external operation. Explain why beside the dependent action. A supported simulation
can update local state and show its local result. The preview cannot confirm a real
write, delivery, approval, authentication or audit event. Keep company credentials,
service keys, infrastructure setup and developer tests outside the product interface.
Do not expose database pickers, storage-engine badges, restart buttons, or developer
diagnostics even behind a disclosure. Demonstrate QA states with fixtures and host
inspection, keeping operator actions distinct from engineering controls.

The host provides visual inspection states for review. Those overlays do not change
business state or demonstrate a working outcome. Real error and validation paths
must follow the application's own actions. Leave inspection controls and state
methods to the host.

## Document and navigation

The complete preview is one self-contained document from `<!doctype html>` to
`</html>`, with inline CSS, inline JavaScript in an IIFE, and system fonts. Use one
non-nested `data-screen-id` container per planned screen. Only the primary journey's
entry is visible on load. Put each planned cross-screen control inside its originating
screen, with a literal `data-screen-target` on a native button or an anchor with
`href="#"`. Forms own validation and submission. Use explicit button types and
`addEventListener` for handlers.

Expose `window.prototypePreview.navigate(screenId)` through the same navigation
state used by the UI. Use only in-memory navigation and storage. The opaque-origin
sandbox does not permit access to parent/top documents, browser storage, cookies,
history or external requests/resources. Omit frames, popups, downloads, service
workers, CSP, base tags and meta refresh. Render user text safely and support
Unicode. Keep host controls, internal IDs and test notes out of product copy.

## Presentation and verification

Implement the plan's design guidance. Keep controls and feedback usable at 390px
and desktop, including long labels and invalid states. Use visible focus, reduced
motion, labelled fields and announced outcomes. Prefer native dialogs with a
label, Escape, appropriate initial focus and focus return. Closed custom dialogs
leave the tab order and accessibility tree. Use inline feedback for simple errors.

When a locale switch is requested, keep one application state and one locale
dictionary for all visible interface text, including dynamic statuses, validation,
empty states, control labels and dialog actions. Update the document language.
Keep the current screen, selected record, draft values and decisions intact.
Use each language's own name in the switch. Do not place translations in
parentheses throughout the UI. Preserve original source text and email content.

For an operational workspace, prioritize the current queue, record or action.
Use consistent hierarchy, restrained accents, quiet separators and purposeful
status colors. Avoid emoji navigation, decorative metric grids, fabricated version
badges, and long labels in two languages. Label synthetic outcomes honestly without
giving setup controls or test copy the same prominence as the work.
Ensure all panels shrink, controls reflow and any wide tables scroll within their
own labeled container. Render user-entered text as text, never HTML.

Inspect relevant valid, invalid, cancel and retry paths before returning. Trace
each primary action to its real handler and observable state change. Static
inspection supplies design evidence. A browser execution result requires a browser run.

Use the response schema supplied for the current operation.
