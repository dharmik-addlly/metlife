# Connected HTML implementation contract

This section applies only when response schema is PrototypeApplication. Implement the
agreed inventory as ONE complete <!doctype html> document ending exactly at </html>.
Use inline CSS, inline JavaScript in one IIFE, system fonts and optional inline SVG.
No disconnected per-screen documents or explanatory text in place of an application.

## Structure and state

Include exactly one literal data-screen-id="SCR-..." content element for every planned
view; inactive views use hidden. All navigation uses native buttons or anchors with
href="#", literal data-screen-target and working addEventListener handlers. Use no
inline event attributes. One navigation/validation handler owns each gated transition.
Keep a single in-memory draft. Preserve input across view changes, dialogs and review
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
outcomes accessibly. Recompute action availability after edits/removals. Check lexical
scope of every handler; a variable inside render is unavailable to sibling listeners.
No alert(), confirm(), prompt(), placeholder no-ops or fake successful business writes.
Forms preventDefault and implement the permitted local behavior.
Show only information that helps the end user complete an evidenced task. API response
metadata, internal identifiers and implementation details do not become visible UI
fields merely because they exist in the data contract.

## Accessible, responsive controls

Prefer native <dialog>. Open with showModal and close with close; provide an accessible
name, initial focus on the safe choice, focus trapping and Escape/Cancel focus restore.
After destructive confirmation focus a surviving control. Custom closed dialogs must
use hidden/inert and leave the accessibility tree and tab order; opacity alone fails.
Visible labels bind to controls, errors use aria-describedby and status uses live output.
Required roles/permission behavior follow evidence; proposing a persona grants nothing.

At 390px and desktop all relevant states fit without page-wide overflow or clipped
controls. Use box-sizing:border-box, min-width:0, flexible grids and wrapping actions.
Wide evidenced tables may scroll locally. Do not mask layout errors with overflow:hidden.
Use visible focus, reduced-motion support and no hover-induced layout shifts.

## Inspection belongs to the host

The trusted export host adds hidden inspection controls and prototypePreview.setState.
Do not generate data-preview-tools, data-preview-state buttons, setState handlers or
simulated review banners. Focus on actual evidenced product states and interactions.
Product empty/error/validation states must arise from real local actions. The host's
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
