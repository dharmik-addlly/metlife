<!-- Purpose: Defines how a connected preview implements the reviewed screen plan. -->

# Connected prototype behavior

Use the assigned screens, actions and design from the reviewed plan. Implement
shared behavior once and use it across every affected screen. For a scoped
repair, shared_navigation describes surrounding routes and access, while the
assigned screens contain the controls to repair. Requirements govern behavior,
approved mappings govern data, and architecture governs system boundaries. Apply
screen-prefixed feedback to that screen and directly affected transitions. Preserve
unrelated behavior, drafts and screen IDs. For a screen-specific revision, copy
unrelated screen containers verbatim. Limit shared script or style changes to
the selected screen and its directly affected transitions.

## Observable behavior

Every click in the reviewed checks must select exactly one visible control.
Give repeated navigation links and page buttons distinct selectors even if
they open the same screen. Use stable IDs on repeated records and preserve
those IDs through edits, archiving and restoration.
For item_text, render the expected field as its own visible element within
the correct row. If the check reads an identifier, show the identifier and
title in separate elements. Always render the actual record values.

Implement every planned interaction, including those outside the sampled tests.
Bind each rendered action to a handler with its role, precondition, state change
and observable outcome. Share handlers and render repeated controls from data.
Keep one in-memory application state for records, derived counts, role visibility
and any approved application history. A successful action updates every affected view that shows the record.
For connected previews use the runtime below for shared state and navigation.
Bind screen actions once and read the current state inside each handler.
Never show a success message when no state changed.
After a successful write that navigates away, render its confirmation on the
destination after the new view loads. Share alert and status rendering across
alternate views of the same records, including lists and boards. When the
plan supports both creation and editing, update the selected ID in edit mode.
Validate edits against the selected record's original business dates. When a
limit is relative to creation, use the stored creation date on edits and the
creation event for new records. Preserve unchanged values and precision.
Enforce permissions on optional fields at creation as well as during edits.
Before saving an approval or edit, match subject, destination and version
against the authoritative record. Repeat at execution and retry. Apply batch
decisions only to eligible records. Preserve excluded records.
Derive pass counts from explicit outcomes and required repeat evidence in
event order. Never infer success from a substring or a historical pass.
Count distinct transactions where required. Match detail filters, reporting
units and time windows. Missing times are unavailable, zero is valid.

Apply only the behaviors in scope. Resolve actions and links against the selected
record and version. Block missing targets and offer a safe return. Never substitute
a sample ID. Enforce the same access checks on navigation, shortcuts, router and
handlers. Keep permitted reads available. Guard each write by role, permission,
assignment, decision type and current state, including explicit overrides.
Keep the pending assignee distinct from the eventual decision maker.
For assigned work, bind the assignee when the work is queued. Before every
decision require the current user's exact assignment, permitted role, pending
status and current version. Missing assignment must block the action. Apply
the same check to alternate buttons and group members.
Use one execution guard for manual, scheduled, batch and resumed actions.
Compute windows from the business clock and timestamps, never from status text.
Check the local time window and due instant before any send or counter change.
Use the same clock for the displayed schedule and the actual effect.
Recheck required approvals, due time, eligibility, limits and prior execution
per record. A denied attempt preserves pending work unless policy cancels it.
When eligibility depends on linked records, check both references
on the selected record and other records that refer to it. Show per-record
results beside the action, separate from lifecycle
state. Keep selections by ID across filters, count hidden selections and
offer Clear. Disable empty submissions, guard repeat clicks and preserve the
last receipt. On a decision, lock the completed version, announce the outcome
and link to the new pending version if one exists. Show the affected scope
before confirming a shared or irreversible change. In confirmation dialogs
focus the safe choice, contain Tab, support Escape and restore focus.

For review workflows, show the original request alongside the proposal. Support
permitted edits, retain rejection reasons on the reviewed version and show the
approved recovery. Distinguish acceptance, assignment and completion. When new
evidence supersedes work, retire its timer and queue entry, preserve history
and show who acts next.

- Keep the approved order of checks, routing, task creation, approval and effects.
  Where the evidence requires it, show held or failed prerequisites before routing.
  An ineligible sample must reach its own status and available next action.
- Apply a decision only to an eligible record awaiting that decision. Track the
  reviewed snapshot or action in the in-memory demo. Repeating a completed action
  must leave its result and effect count unchanged. Where automatic retries are in
  scope, simulate retries from fixture state and show the attempt sequence and
  final result with no extra operator click per attempt.
- For reports, distinguish time-filtered activity from current state when required.
  Label both scopes and verify each with an empty reporting period.
- Make search, filter and sort controls change the same data shown in queues and
  any export preview. Show the scoped rows and fields before export. Keep audit
  display separate where the evidence does.
- Explain the demo boundaries where they affect the journey. Demo sign-in selects
  a sample identity. Mock decisions and writes affect preview data. For a reviewed browser check with a reload step, use the host's
  window.prototypeFixture API. At startup await prototypeFixture.read() and
  restore the approved fictional fields, falling back to initial fixtures on null.
  On a simulated commit await prototypeFixture.save(snapshot) before showing
  success. Never write localStorage, sessionStorage, indexedDB, or
  document.cookie calls—not even inside try/catch fallbacks. Save only the
  fictional fields needed for recovery. Keep credentials,
  identity/session tokens and transient controls out of the snapshot. All other
  previews start fresh on reload. Closing the preview always clears its fixture. Keep real authentication and restart verification in the
  executable product tests.

For editable flows:

- Keep unsaved input per record or form in memory across internal navigation,
  or warn before leaving and offer to stay or discard explicitly. Do not lose
  edits on a menu click, drill-through, or return to list. Key drafts by
  identity and record. Resolve aliases to one account. Check its current access
  before rendering or acting. On revocation, sign-out, expiry or switch, clear form values,
  selections, messages and private DOM before another user can see them.
  Enforce approved inactivity limits with elapsed time, a scheduled expiry
  and a guard before each protected action. Reset only for genuine activity.
  Cancel obsolete timers. The browser advances time without user input.
  Never claim a simulated expiry when no timer exists. Discard only on a
  deliberate action. Keep drafts separate across records and review roles.
- On invalid submit, keep the draft and explain what to fix next to each invalid
  field. Associate the message with the input, mark it invalid, and move focus
  to the first invalid field. Announce non-field errors and saved results without
  stealing focus. Clear resolved errors on correction and allow a retry.
- For destructive actions, name the record and consequence before confirmation.
  Provide a clear Cancel action and a separate destructive button.
  Do not delete from the first click. Describe the actual reset behavior of the reviewed journey.
  Cancel changes nothing and restores focus. After a save or a review decision,
  show the new status in place and preserve the user's list filters on return.

Use one eligibility check for individual, batch and scheduled actions subject
to the same rule. When eligibility depends on related records, follow the actual
reference direction, including records pointing to the current one. Recheck
before committing a delayed action.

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
When the plan has shared destinations, place their links in one labelled
`nav[data-primary-nav]` outside the screen containers. Give each a literal
data-screen-target and mark the current section with aria-current. Use the
planned navigation pattern. If a menu collapses, wire its toggle with
aria-controls and aria-expanded. Close it on navigation and restore toggle
focus on Escape. Reset scroll and focus the new heading on navigation.
Unless shared_navigation is true, put each targeted action (even sign-out)
inside its origin screen. Include literal `data-screen-target` in dynamic row
templates too. Use a native button or an anchor with
`href="#"`. Use explicit button types and `addEventListener` for handlers. When a
submit button declares a destination, let the form's submit handler validate,
update state and then navigate. A delegated navigation click handler must skip
form submitters before calling preventDefault or navigating.
If the journey starts at sign-in, provide a labelled `data-demo-account`
button that fills the approved form with synthetic values without submitting.
Keep its account ID consistent with browser selectors and the credential lookup.
Use `data-demo-role` for the journey actor's name. If several buttons have the
same role, exactly one account ID must match the actor name to resolve the tie.
Validate the required credentials on submit by click or Enter. For password
sign-in, a wrong password must leave the form open with a visible error.
Keep controls required by the plan's `browser_checks` reachable in their planned order.
For record-based journeys, show representative synthetic data where it belongs.
Give the sample records realistic names, varied statuses and linked details,
including one actionable item. Keep the sample account, list, filters, detail
views and counts on the same state. For each successful sample action, seed
its actual prerequisites, including matching approval records, receipts and
versions. Keep negative examples separate. Use dates relative to a consistent
preview clock so overdue and upcoming states remain demonstrable.

Expose `window.prototypePreview.navigate(screenId)` through the same navigation
state used by the UI. Use only in-memory navigation and storage. The opaque-origin
sandbox does not permit access to parent/top documents, browser storage, cookies,
the browser History API or external requests/resources. Omit frames, popups, downloads, service
workers, CSP, base tags and meta refresh. Render user text safely and support
Unicode. Keep host controls, internal IDs and test notes out of product copy.

## Interaction quality

Use the user's design and approved components first. Apply explicit visual
feedback to its target and preserve existing design decisions elsewhere.
All styling suggestions below are defaults for unspecified details. On
system_status screens the monitoring guidance takes priority over generic
decoration, spacing, motion and icon suggestions. Preserve accessibility,
approved behavior and offline operation across all themes.

Place <!--aiae:brand--> once beside the product name in a shared, always
visible header, including sign-in. It embeds the offline MetLife mark.
Size with --brand-height (24–44px). Keep its proportions and colors, clear
space and a contrasting surface. Keep private navigation separate. Never
draw another logo or substitute an action icon. Carry the same identity,
typography, control styling and spacing through every screen. Adapt these
to the user's theme. Default to slate surfaces, navy text and #0b57ae
actions. Reserve logo blue #0090da and green #a4ce4e for accents.

Put <!--aiae:layout--> in head before product CSS for hidden, focus, reduced
motion, 44px phone actions and optional status spans with
data-tone="warning|danger|success|neutral" (override --tone-*-ink/--tone-*-bg when using
a dark or bespoke theme so contrast stays >=4.5:1).
For fresh previews you may put <!--aiae:shell--> after layout to reuse
accessible baseline mechanics for body, headings, labels, form controls,
tables (.table-wrap), tabs, dialogs, .badge, .empty-state, .app-shell, .card,
.field, .btn, .btn-primary, .btn-danger, .btn-sm, .btn-row and .feedback with
data-feedback="error|success". Use .top-bar and .nav-actions for a compact
header. When using the shell, map the approved design to --accent,
--accent-hover, --accent-soft, --accent-ink, --bg, --surface, --surface-subtle,
--ink, --ink-muted, --border, --font-sans, --font-display, --radius and
--shell-width in product CSS where appropriate. For a distinct custom design
omit the shell slot. Keep all navigation, permissions and state handling in the app.
Hide private navigation AND its trigger until sign-in. Show each global action
once. Collapse before translations wrap. Put phone account details in the menu.
When the nav panel is hidden, collapse its grid column. Center the sign-in form
in the available space and keep the submit action in reach on short screens.

Make the first decision clear without instructions. Lead with the subject,
current state and one useful action at every width. Use crisp domain-native
copy and specific button verbs (never "Acme Corp", "John Doe", "Welcome back!",
"Dashboard Overview", "Quick Stats", or vague "Submit"/"Action").
Explain a hold with its reason and next owner. Keep evidence beside decisions.
After a change reflect it on return, including lists, counts and history.
Preserve filters and selection. Design calm empty and empty-filter states with
a simple icon, clear next step and "Clear filters" recovery when filtered.

Treat layout hooks as strictly optional semantic helpers, never a mandatory
page template: vary composition to fit the product (split inbox/inspector,
guided single-column canvas, lane/board triage, side-by-side comparison,
hairline operational ledger, or clean editorial workspace). Mark the main
action data-aiae-primary. Use data-aiae-metrics only when compact label/value
summaries genuinely help (prefer hairline-divided inline strips over boxed KPI
tiles). Use data-aiae-filters for search, a primary filter and details for
secondary filters while keeping tested controls visible. For detail use
data-aiae-detail with two children, work first and supporting facts second.
For ordered workflows use ol data-aiae-steps with li aria-current="step" on
the current step. Name completed, current and waiting states in text from
actual data. Keep branches and optional steps truthful. Use local times. Name
row actions by record. Label scroll regions.

Craft a modern, domain-specific UI using shared CSS variables for surface
polarity, expressive brand accent, semantic tones, spacing (4/8px rhythm),
density and subtle elevation. Pair curated offline OS font stacks matched to
the domain (e.g., editorial Georgia/"Iowan Old Style"/serif with clean sans;
crisp "Inter"/"Segoe UI"/system-ui with monospace IDs and tabular numerals).
Prefer tonal surface shifts, hairline dividers and generous whitespace over
nested bordered boxes, cookie-cutter metric tiles or decorative gradients. Use
uniform inline SVG icons (16–18px, 1.5px stroke, viewBox="0 0 24 24",
currentColor, aria-hidden="true" when paired with text) — never raw emoji for
UI chrome. Add lightweight inline SVG micro-visuals (progress rings, bar
comparisons, timeline rails) where they genuinely aid scanning. Reserve
shadows for elevated layers, dialogs and popovers. Use smooth ~150ms
transitions on tabs, dialogs, drawers and rows, plus sticky contextual
headers/footers on long forms.

Wrap every field including generated selects in a visible label or match
for to a unique id. Name icons. Keep keyboard focus visible and out of hidden
menus. Pair each fill with readable ink in EACH theme (4.5:1, large 3:1).
Show status text and hover, pressed, selected, busy (transitional pending
feedback on simulated actions) and disabled states.

## Conditional capabilities

### file-import
For required uploads, include the actual file control and show captured file metadata, checklist outcomes and retry feedback without pretending to upload or persist a file in a real store. When importing records, read the selected file in its declared format before validating headers. For XLSX, read binary data with `file.arrayBuffer()`, locate the worksheet through the ZIP central directory and workbook relationships, and parse XML cells (shared/inline strings, sparse columns, numbers) offline via `DecompressionStream('deflate-raw')` and `DOMParser`. Bound decompressed size, reject malformed files explicitly, await parsing, discard stale results on reselection, and never substitute fixtures for a failed upload.

### intake-rules
For repeat/conflict intake, share the current demo's intake between forms and imports. If recovery fixtures are needed, use both runtime and intake controls. Start with empty records and history for clean intake; populate recovery records and linked state only after explicit setup selection and reset everything together (including the identity index). Preserve real repeats in one demo, keep recovery writes isolated from normal imports, and never let a prior failure seed override a normal import of the same ID. Compare all declared input fields before applying defaults or editing state, preserve conflicting evidence, and apply withdrawals before repeats/conflicts where required (cancelling outstanding work while retaining earlier receipts).

### i18n
When language switching is required, use one translation key for each UI string with a value in every supported language. For flat catalogs use a top-level `I18N` object keyed by locale and `data-i18n` on labels so the browser can check missing translations. Route options, placeholders, accessible labels, validation, feedback, badges, counts, chart labels and populated/empty views through the same lookup on every render. Keep internal values, source text, emails, selections, decisions and drafts intact. Set document language and show language names in their own language.

## One standalone application

Deliver a single offline HTML document with inline styles, scripts and sample
data. The host runs the reviewed browser checks through the actual controls.
Omit separate guided tours, scripted demos and test harnesses. Preserve stable
selectors from the reviewed plan. Render exact text assertions in their own
elements, with explanations and metadata alongside. Derive outcomes from the
same state used by ordinary clicks and key presses.
Keep the final asserted result visible at phone width. Wrap or stack the
record, outcome and action together when a table would hide a required field.

For each browser check, use the same selectors and field values. A "value"
assertion reads the live control value. "idle_seconds" advances the browser
clock externally. Never add a test-only button, delay or bypass.
When email input is required, validate it even on novalidate forms.

## Optional native controls

For repeated controls you may place these exact HTML comments once before
the app script. AIAE inlines the selected functions into the offline file.
Keep styling, authorization, filters and business rules in your app.

- `<!--aiae:runtime-->` provides `previewRuntime({create, canVisit, render})`.
  Call once after the screen markup. `create(mode)` returns fresh in-memory
  records, session, draft state and helpers for the selected demo. Undefined mode
  is the normal first load. `canVisit(state, id)` returns a boolean for the
  current actor and selected record. Allow the public entry on initial load.
  `render(state, id)` updates the affected views, menus, counts and messages.
  It runs immediately, so use its arguments instead of referring to the runtime
  variable in this callback. A null id means no permitted screen is available.
  Read `runtime.state` inside callbacks. After an authorized action use
  `runtime.refresh()` or `runtime.navigate(id)` to redraw, recheck access,
  and update visibility. The latter returns false for denied or unknown IDs.
  The runtime exposes only navigate to the host and handles heading focus,
  scroll and aria-current. Bind clicks and submit handlers in the app.
  Use `runtime.reset(mode)` only for an authorized isolated demo reset.
  Recreate all scenario data inside create. With both controls, pass the
  intake configuration as the runtime's `intake` option. The runtime passes a
  fresh helper to `create(mode, intake)` on each reset. Store it in state and
  use the current state in both input paths. Seed only the selected demo.
- `<!--aiae:table-->` provides `previewTable(tbody, records, row => [textOrNode, ...], row => row.id)`. Replaces rows, sets data-key, treats strings as text. Pass DOM nodes for actions.
- `<!--aiae:errors-->` provides `previewErrors(form, messagesByInputName)`. Use unique input IDs and matching elements with the ID plus "-error". Clears old errors, focuses the first invalid field and returns true when valid.
- `<!--aiae:decision-->` provides `await previewDecision(dialog)`. Use a named native dialog with form method="dialog" and buttons with values "cancel" and "accept". Only accept returns true. Recheck permissions and selected version before applying the action.
- `<!--aiae:intake-->` provides `previewIntake({fields, key, subject, withdrawn})`.
  Supply every normalized scalar input name, the unique submission key, optional
  verified subject field and optional withdrawal predicate. Seed existing originals
  once with `intake.accept(row)`. After authorization and validation use that same
  call for both entry paths. It returns `{kind, original, person, blocked}` with
  kind new, repeat or conflict. Prioritize blocked before routing. Return the saved
  result for repeats, retain conflicts from `intake.conflicts()` and pause affected
  work. Call `intake.withdraw(person)` for authorized withdrawals. Update all linked
  records and views in the app. Recreate the instance only on isolated demo reset.

## Before returning

Silently trace the main journey from a fresh load through an actual control to
the visible result. For applicable paths, trace invalid input, backing out with
a draft, a destructive cancel, and a corrected retry. Check applicable sample records, keyboard order and narrow layout
against the implementation. Treat those checks as static unless the host provides
actual browser results. An inspection overlay or guided tour is not browser proof
of the application workflow. Fix concrete defects before returning. Keep the
implementation compact. Follow the requested response schema. For an initial
`PrototypeApplication`, return the complete HTML document including its closing
`</html>`. For `PrototypeApplicationRevision`, return only the base hash and
targeted edits. The resulting document must meet the same checks.
