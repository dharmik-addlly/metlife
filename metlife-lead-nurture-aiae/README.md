# AIAE Lead Nurturing: clickable prototype (v2)

A static, multi-page prototype of **AIAE Lead Nurturing** (AIAE = AI-first Adaptive Engineering), the MetLife workspace
where people create, change and monitor lead nurturing systems for **Japan** and **India**. AI agents do the groundwork,
and named people approve every step.

The demo follows one hero system, *Japan Newsletter Subscriber Nurture with Consultation Handoff*, from sign-in to
monitoring and its first change:

context → requirements → data → design and prototype → plan → build → test → user testing → hand over → monitor → change

Everything uses sample data. Nothing connects to MetLife systems or customers. The app bar's single
"Demo environment" badge says so.

## Open it

1. Double-click `index.html`. Use Microsoft Edge or Google Chrome. There is no server or install, and it works from `file://`.
2. Click **Demo tour** (bottom-right of every page), or press **Alt+Shift+T**, to present it step by step.

For localhost, run `python3 dev/serve.py --port 5175` and open `http://127.0.0.1:5175/`.
This loopback-only preview server disables browser caching so reloads pick up edits.

Each page URL holds its state, so any screen can be opened directly. For example:
`context.html?sys=jp-newsletter&at=context.questions` opens the context conversation with the hero system fast-forwarded to that point.

## Demo tour

The tour has 72 steps in 16 chapters (the **Full** track) and a 21-step **Short** track that takes about 10 minutes.
Every one of the 30 screens in the old prototype is covered. Each step:

- opens the right page and state;
- puts a spotlight on what to look at;
- shows the narration, presenter notes and the product-owner feedback that step answers.

| Key | Action (when the tour panel is open and you are not typing in a field) |
|---|---|
| Page Down or → | Next step (presenter clickers send Page Down) |
| Page Up or ← | Previous step |
| Home | Back to the first step |
| Esc | Hide the panel |
| ? | Keyboard shortcuts |
| Alt+Shift+T | Show or hide the tour panel (works any time) |
| Alt+Shift+R | Reset the demo data (asks first; works any time) |

The **…** menu in the tour panel has these options:

- Restart from the first step
- View as first-time user
- Reset demo data
- Hide or show the spotlight
- Keyboard shortcuts
- Design system (internal), which opens `dev/styleguide.html`

URL parameters:

| Parameter | Effect |
|---|---|
| `tour=<n>` | Open step n |
| `demo=1` | Open the tour panel |
| `track=short` | Use the Short track |

Other keys in the app: **Ctrl+K** or **/** opens search, **Esc** closes menus and drawers, and **?** shows all shortcuts.

## Reset the demo

Any of these restores the sample data:

- **Help → Reset demo**, in the app bar
- **Reset demo data**, in the tour panel
- **Alt+Shift+R**
- Adding `?reset=1` to any URL

State is kept in this browser's `localStorage` and falls back to `window.name`, then to memory.

Useful URL parameters:

| Parameter | Effect |
|---|---|
| `firstrun=1` | First-time user view |
| `returning=1` | Returning user view |
| `at=<checkpoint>` | Fast-forward the system to that point |
| `ws=ws-in-digital-marketing` | India workspace |
| `speed=fast` or `speed=instant` | Run AI agents faster |
| `freeze=1` | Keep AI agents on their first step |
| `sim=loading`, `sim=empty` or `sim=error` | Show a view's loading, empty or error state |
| `coach=0` | No first-visit tips |
| `nostore=1` or `nostore=2` | Use `window.name` or memory instead of `localStorage` |

## Folder map

```
index.html … change.html, prototype.html   18 thin pages: <body data-page="…"> + one <script src="assets/js/load.js">
assets/css/
  tokens.css base.css components.css diagram.css   design tokens and components (cascade layers, prefix c- and d-)
  shell.css                                        app frame and demo tour (prefix s-)
  pages/<page>.css                                 one file per page (prefix p-<page>-)
assets/js/
  load.js        injects every script in order (classic scripts, works on file://)
  core.js        namespace, utilities, registries, stage/route registry, store, navigation, actions, boot, selftest
  model.js       lifecycle: stages, gates, approvals, progress %, next step, fast-forward checkpoints
  jobs.js        simulated AI agents (steps, cancel, resume after reload, speed, failure simulation)
  components.js  AIAE.ui: buttons, tags, cards, tabs, tables, states, overlays, decision bar …
  chat.js        AIAE.chat: one "AIAE" persona, stage-scoped threads, never approves
  a11y.js        focus trap, roving tabindex, live announcements
  shell.js       app bar, sidebar with lifecycle rail, system header, view tabs, page header, Files and Ask AIAE drawers
  tour.js        demo tour engine (pill, panel, spotlight, keyboard)
  data/          seed and content: markets, people, workspaces, systems, stage content, glossary,
                 coach.js (first-visit tips), assistant.js (Ask AIAE replies), tour-steps.js (the tour)
  widgets/       icons, charts, diagram engine, document viewer, lead-flow lanes, mapping canvas, ERD,
                 architecture viewer, prototype player, diff viewer
  pages/<page>.js  one page module per page (views, actions, forms)
dev/
  smoke.js       headless file:// tester (Chrome or Edge)
  check.js       static checker
  styleguide.html  every component state (internal)
  tests.html     runtime and model tests
docs/            build contract, approved plan, design specs, old-screen audit
```

## Check your work

Static checks (files, links, banned patterns and words, tour steps and old-screen coverage):

```
node dev/check.js            # readable report; exit code 1 on errors
node dev/check.js --quiet    # errors and summary only
node dev/check.js --json
```

It reports **errors** for:

- missing files, or links to pages that don't exist
- `import`/`export`, `type="module"`, `fetch(`, `XMLHttpRequest` or external URLs
- `!important`, or an inline `style="…"` that sets anything other than a CSS custom property
- inline event handlers
- emoji or glyph icons
- denylisted words, or "project" in UI strings
- invalid tour steps, or old screens the tour doesn't cover

It reports **warnings** for `data-tour` targets that are not in a page module yet.

Headless smoke test over `file://` (console errors, overflow, dead controls, bad links, missing tour targets, external requests):

```
node dev/smoke.js --port 9300 --fresh --shots dev/shots/me index.html "context.html?sys=jp-newsletter&at=context.questions"
node dev/smoke.js --port 9300 --width 1024 --height 768 systems.html
node dev/smoke.js --port 9300 --eval "AIAE.tour.activeTarget()" "context.html?sys=jp-newsletter&at=context.questions&tour=17&demo=1"
node dev/smoke.js --port 9300 --fresh --eval "window.AIAE_TESTS" dev/tests.html
```

Each page prints `ok: true` when it is clean. Use a different `--port` for each parallel run.

## Rules every page follows

These are summarised from `docs/CONTRACT.md`:

- Japan and India only. Japan is a proof of concept: "Hand over", email through Adobe Campaign, LINE and SMS shown as Future. India is a pilot: "Go live (pilot)", WhatsApp template messages only.
- Say "lead nurturing system", never "project". Say "Version 1", "sample data", "user testing" and "priority score (rule-based)". Times carry JST or IST.
- Approve buttons appear only in the sticky decision bar. Chat never approves.
- No code appears anywhere before the first build exists.
- Colour rule: AI proposes in violet, people decide in blue, approved is green.
