# Connected HTML implementation contract

This section applies only when response schema is PrototypeApplication. Implement the
agreed inventory as ONE complete <!doctype html> document ending exactly at </html>.
Use inline CSS, inline JavaScript in one IIFE, system fonts and optional inline SVG.
No disconnected per-screen documents or explanatory text in place of an application.

## Prototype stage boundary

This HTML demonstrates user interactions; the runnable backend is built later.
Simulate server, database and external effects using in-memory fixtures. The trusted
preview host identifies simulation; do not place technical simulation notes inside
product forms or user journeys. Do not reproduce backend security infrastructure or add secret
configuration/server-setup screens to satisfy nonvisual backend requirements.
Credential-entry fields explicitly required by a user journey remain in scope, but
accept synthetic demonstration values only; never request or retain real service keys.
Keep nonvisual backend, persistence, deployment and developer-test obligations mapped
to later implementation; do not claim they are executed by this HTML. Never add an
in-app test runner, developer console or hardcoded passing-test results. Successful
simulated actions must follow actual input validation and in-memory state changes.
Support complete Unicode user input. In-memory simulation needs no imitation
cryptography or hashing labels. Do not pass arbitrary text directly to btoa/atob or
depend on secure-context-only APIs: this preview runs in an opaque-origin iframe.
Every pending operation must release its disabled state if its callback fails.
Do not put a "simulate failure" switch, mock API control, test badge or claim of
real hashing, token security or persistence in the product UI. Exercise failure
states through the host inspection route or a task-relevant user journey instead.

## Structure and state

Include exactly one literal data-screen-id="SCR-..." content element for every planned
view. Show the first screen of the primary journey on initial load and set hidden
on every other screen. Implement the ordered journeys and visible outcomes from
the inventory, including their recovery and draft-retention behavior. Use an
appropriate same-screen state change when no navigation is specified.
All navigation uses native buttons or anchors with
href="#", literal data-screen-target and working addEventListener handlers. Use no
inline event attributes. Never put data-screen-target on a form or container; the
submit button carries the target, while the form handles validation. One
navigation/validation handler owns each gated transition.
Give navigation buttons outside form submission an explicit type="button". When
using a delegated click handler, resolve the actionable control from nested content
and let actual submit controls run the form's validation before navigation.
Keep one authoritative in-memory state model, with separate draft records for
independent forms/entities when required; never let one view overwrite another draft. Preserve input across view changes, dialogs and review
probes. Render user input using textContent or safe escaping. Never execute user text.
Expose window.prototypePreview.navigate(screenId), using the same real application
state as ordinary navigation. The host derives currentScreen() from actual visible
views. Do not maintain a second competing public screen-state API.
The document runs in an opaque-origin sandboxed srcdoc iframe. Use in-memory view
navigation; do not call history.pushState, history.replaceState or change location.
Those APIs can throw SecurityError in this environment and break otherwise valid UI.

Every primary action implements its evidenced outcome. Validate only confirmed rules
and only the action they govern: required Finish fields do not automatically prevent
browsing drafts. Put field errors beside the field, preserve valid input and announce
outcomes accessibly. Clear old feedback before an operation; after success, reset only
the form fields and errors. Do not hide or overwrite the success message while resetting
the form, closing a dialog, or rerendering a list. Recompute action availability after
edits/removals. Check lexical
scope of every handler; a variable inside render is unavailable to sibling listeners.
No alert(), confirm(), prompt(), placeholder no-ops or fake successful business writes.
Forms preventDefault and implement the permitted in-memory behavior.
Show only information that helps the end user complete an evidenced task. API response
metadata, internal identifiers and implementation details do not become visible UI
fields merely because they exist in the data contract.

## Accessible, responsive controls

Deliver a finished visual design with deliberate typography, consistent spacing,
balanced content width, clear hierarchy and coherent color, focus, pending and error
states. Implement the agreed design_guidance with reusable components, CSS variables
for semantic colors and spacing, and consistent form and action styles. Use visual
weight and whitespace to make the main task and next action immediately apparent.
Adapt composition between mobile and desktop, including long labels and dense data.
Derive composition from this product's actual tasks; do not add filler sections, decorative metrics,
marketing claims, extra navigation or fields to make a simple product look larger.

Prefer native <dialog>. Open with showModal and close with close; provide an accessible
name, initial focus on the safe choice, focus trapping and Escape/Cancel focus restore.
After destructive confirmation focus a surviving control. Custom closed dialogs must
use hidden/inert and leave the accessibility tree and tab order; opacity alone fails.
Visible labels bind to controls, errors use aria-describedby and status uses live output.
Required roles/permission behavior follow evidence; proposing a persona grants nothing.

At 390px and desktop all relevant states fit without page-wide overflow or clipped
controls. Use box-sizing:border-box, min-width:0, flexible grids and wrapping actions.
Wide evidenced tables may scroll within their own containers. Do not mask layout errors with overflow:hidden.
Use visible focus, reduced-motion support and no hover-induced layout shifts.

## Inspection belongs to the host

The trusted export host adds hidden inspection controls and prototypePreview.setState.
Do not generate data-preview-tools, data-preview-state buttons, setState handlers or
simulated review banners. Focus on actual evidenced product states and interactions.
Product empty/error/validation states must arise from real in-memory interactions. The host's
visual probes never establish business correctness or authorize extra product features.
Keep real draft state separate from presentation; never clear it for inspection.

## Containment and final check

No external resources, fonts, dependencies, network calls, form action URLs, cookies,
storage, downloads, popups, service workers, embeds, iframes, base or meta refresh.
Do not access parent/top documents or credentials. The host owns CSP; do not emit one.
Before returning, walk each planned action: valid input, missing required input, cancel,
confirm, navigation away/back and blocked effects. Resolve all referenced variables
and elements, reset stale feedback and keep dialogs semantically closed. This is a
code inspection, not a claim of executed tests. Return only PrototypeApplication.
