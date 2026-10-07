# AIAE Lead Nurturing v2: visual design system and complex component spec

This spec is read-only. Nothing was created or changed. Brand hex values are close approximations of MetLife's palette and should be checked against the MetLife brand portal. All contrast ratios below were calculated (WCAG 2.x). The chart palette and the flow-stage colour ramp were run through the dataviz validator and passed.

## 0. Design direction and IA corrections (visual lens)

**One colour rule across the app: "AI proposes (violet) · People decide (blue) · Approved (green)".**
- Violet is used only for things the AI does or suggests:
  - the AIAE avatar and "Drafted by AIAE" badges
  - agent progress
  - suggested mappings
  - "AI draft" status
- Blue is for human actions and primary buttons. Green is for approved or confirmed.
- Surfaces are quiet neutrals. Each view has one primary action. The data is the loudest thing on screen, not the chrome.
- MetLife Blue `#0090DA` (3.5:1 on white) and Green `#A4CE4E` (1.8:1) fail text contrast. Use them only as accents: logo, chart series 1, large icons, the brand leaf in illustrations.
- The interactive primary colour is `#0061A0` (6.53:1).

**Changes recommended to the draft IA:**
1. **Left sidebar has two modes.**
   - Workspace mode (systems, approvals, monitoring): global nav.
   - System mode (all stage pages): "← All systems", a mini system card, then the vertical lifecycle rail.
   - Global items stay reachable from the app bar: approvals bell, workspace switcher, search.
   - This avoids a nav column plus a rail column, which would cost 56 + 232px at 1280.
2. **One registry for stage and view names.** `AIAE.stages` in core.js holds `{id, label, page, hash, subSteps[{id,label,hash}], gate, approverRole}`. It drives rail labels, tab labels, H1, `document.title`, the tour list and coach marks. This removes the old problem of one screen having four names.
3. **A workspace is a region instance** (guardrail G04: Japan and India data never cross).
   - The portfolio shows only the current workspace's systems.
   - India systems appear after switching to "India · Digital Marketing". The switch shows a 600ms full-screen interstitial: "Switching to India instance…".
   - Drop the market filter from the portfolio. Use Stage, Journey, Channel and Owner filters instead.
   - The tour walks through the switch.
4. **Prototype player: replace the "Japan | India" switch with a language switch for the system's own market.**
   - Japan: 日本語 | English.
   - India: English | हिन्दी | தமிழ்.
   - A Japan system never renders India content.
5. **Rename the Context sub-views:** Analysis · Questions · AI documents.
6. **Share one diagram engine** (`diagram.js` / `diagram.css`) across the mapping canvas, lead-flow swimlane, architecture viewer and ERD. It covers pan/zoom, ports, routing and the minimum-text guard. Also add:
   - `charts.js` for monitoring charts.
   - `icons.js`, which injects the icon sprite at runtime. Chromium blocks external `<use href="x.svg#id">` on file://.
   - `a11y.js` for focus trap, roving tabindex and `announce()`.
7. **Approve buttons live only in the sticky decision bar.** The chat drawer links to the gate and never contains an Approve button.
8. **At most three regions visible at once:** sidebar + content + one drawer. Below 1440, opening the explorer closes the context panel.
9. **Add `styleguide.html`**, an internal page reachable only from the Demo tour panel. It shows every component state at 1440/1280/1024/768 and is the QA surface.
10. **CSS cascade layers.** tokens.css starts with `@layer tokens, base, components, diagram, shell, pages, utilities;` and every file wraps itself in its layer. No `!important`, no specificity fights.

## 1. Design tokens (tokens.css)

```css
:root{
 color-scheme:light;
 /* Brand (accent only) */
 --ml-blue:#0090DA; --ml-green:#A4CE4E; --ml-navy:#0A2240;
 /* Blue */
 --blue-25:#F4FAFE; --blue-50:#E8F4FC; --blue-100:#D3EAF8; --blue-200:#B5DBF3; --blue-300:#7FC1EA;
 --blue-500:#0090DA; --blue-600:#0075BE; --blue-700:#0061A0; --blue-800:#004E82; --blue-900:#003D66;
 /* Neutral (navy-tinted slate) */
 --n-0:#FFFFFF; --n-25:#FAFBFC; --n-50:#F5F7FA; --n-100:#EEF1F5; --n-200:#DFE5EC; --n-300:#C5CED9;
 --n-400:#8A96A5; --n-450:#7C8898; --n-500:#6B7685; --n-600:#5B6776; --n-700:#434E5C; --n-800:#2B3542; --n-900:#172231;
 /* Semantic */
 --success-50:#EAF6EE; --success-200:#B7DFC4; --success-600:#23863F; --success-700:#1B7A3D;
 --warning-50:#FFF5E0; --warning-200:#F5D48B; --warning-500:#E8A317; --warning-600:#B06A00; --warning-700:#8A5300;
 --danger-50:#FDECEA;  --danger-200:#F5B8B2;  --danger-600:#D92D20;  --danger-700:#B42318;
 --info-50:var(--blue-50); --info-200:var(--blue-200); --info-700:var(--blue-700);
 --ai-25:#FAF9FF; --ai-50:#F4F2FE; --ai-100:#E9E4FD; --ai-200:#D9D0FB; --ai-500:#7C66E8; --ai-600:#6E56CF; --ai-700:#5B3FC4;
 /* Roles */
 --text:var(--n-900); --text-2:var(--n-600); --text-3:var(--n-500); --text-disabled:var(--n-400); --text-on-solid:#fff;
 --bg-page:var(--n-50); --bg-surface:var(--n-0); --bg-subtle:var(--n-100); --bg-sidebar:var(--n-25); --bg-canvas:var(--n-25);
 --border:var(--n-200); --border-strong:var(--n-300); --border-input:var(--n-450);
 --primary:var(--blue-700); --primary-hover:var(--blue-800); --primary-active:var(--blue-900); --link:var(--blue-700);
 --focus:var(--blue-600);
 /* Identity */
 --market-jp:#0090DA; --market-in:#EB6834;             /* 8px dots and chart series only */
 --flow-1:#70B6E6; --flow-2:#3D9FDF; --flow-3:#0078BD; --flow-4:#0064A3; --flow-5:#004F85; --flow-6:#0A3560; /* ordinal, validated */
 --series-1:#0090DA; --series-2:#EB6834; --series-3:#1BAF7A; --series-4:#EDA100; --series-5:#E87BA4;            /* validated */
 /* Typography */
  --font-sans:"Segoe UI Variable Text","Segoe UI","SF Pro Text",-apple-system,BlinkMacSystemFont,"Inter",
    "Helvetica Neue",Helvetica,Arial,"Liberation Sans",system-ui,
    "Yu Gothic UI","Meiryo UI","Hiragino Sans","Noto Sans JP","Nirmala UI","Noto Sans Devanagari","Noto Sans Tamil",sans-serif;
  --font-mono:"Cascadia Mono","Cascadia Code",Consolas,"SF Mono",ui-monospace,Menlo,monospace;
  /* Typography roles — which family each text context uses */
  --font-role-heading:var(--font-sans); --font-role-body:var(--font-sans);
  --font-role-ui:var(--font-sans); --font-role-data:var(--font-mono);
 --fs-12:.75rem; --fs-13:.8125rem; --fs-14:.875rem; --fs-16:1rem; --fs-18:1.125rem; --fs-20:1.25rem; --fs-24:1.5rem; --fs-28:1.75rem; --fs-32:2rem; --fs-48:3rem;
 --lh-12:16px; --lh-13:20px; --lh-14:20px; --lh-16:24px; --lh-18:28px; --lh-20:28px; --lh-24:32px; --lh-28:36px; --lh-32:40px; --lh-48:56px;
 --fw-regular:400; --fw-medium:500; --fw-semibold:600;
 /* Spacing (4px base) */
 --sp-0-5:2px; --sp-1:4px; --sp-1-5:6px; --sp-2:8px; --sp-3:12px; --sp-4:16px; --sp-5:20px; --sp-6:24px; --sp-8:32px; --sp-10:40px; --sp-12:48px; --sp-16:64px;
 /* Radius */
 --r-xs:4px; --r-sm:6px; --r-md:8px; --r-lg:12px; --r-xl:16px; --r-full:999px;
 /* Elevation */
 --sh-xs:0 1px 2px rgba(10,34,64,.06);
 --sh-sm:0 1px 3px rgba(10,34,64,.08),0 1px 2px rgba(10,34,64,.04);
 --sh-md:0 4px 12px rgba(10,34,64,.10),0 2px 4px rgba(10,34,64,.04);
 --sh-lg:0 12px 32px rgba(10,34,64,.14),0 4px 8px rgba(10,34,64,.06);
 --sh-xl:0 24px 64px rgba(10,34,64,.20);
 --sh-up:0 -4px 12px rgba(10,34,64,.06);
 --ring:0 0 0 2px #fff,0 0 0 4px var(--focus);
 /* Z-index */
 --z-raised:1; --z-sticky:10; --z-decision:20; --z-shell:30; --z-drawer:40; --z-scrim:50; --z-modal:60; --z-popover:70; --z-toast:80; --z-coach:90; --z-tour:100;
 /* Motion */
 --dur-instant:80ms; --dur-fast:120ms; --dur-base:200ms; --dur-slow:280ms; --dur-slower:400ms;
 --ease-standard:cubic-bezier(.2,0,0,1); --ease-enter:cubic-bezier(0,0,0,1); --ease-exit:cubic-bezier(.3,0,1,1);
 /* Shell */
 --appbar-h:48px; --sidebar-w:248px; --sidebar-w-rail:56px; --sysheader-h:56px; --tabs-h:44px; --decision-h:64px;
 --shell-top:calc(var(--appbar-h) + var(--sysheader-h)); --content-top:calc(var(--shell-top) + var(--tabs-h));
 --w-chat:400px; --w-explorer:300px; --w-inspector:380px; --w-context:320px; --w-sheet:480px; --w-sheet-lg:640px;
 --w-reading:760px; --w-form:720px; --w-page:1280px;
}
```

**Checked contrast pairs:**

| Pair | Ratio |
|---|---|
| n-900 on white | 16.0 |
| n-900 on n-50 | 14.9 |
| n-600 on white / on n-50 | 5.76 / 5.37 (secondary text) |
| n-500 | 4.61 (placeholder; white surfaces only) |
| n-450 | 3.6 (input, checkbox and radio borders; meets 1.4.11) |
| blue-700 / white on blue-700 | 6.53 |
| blue-600 | 4.9 (focus ring, small link text) |
| success-700 / warning-700 / danger-700 / ai-700 text | 5.39 / 6.33 / 6.57 / 7.11 |
| Status text on their 50 tints | ≥4.85 |
| Canvas strokes on `#FAFBFC` (success-600 / warning-600 / danger-600 / ai-500) | 4.45 / 4.13 / 4.66 / 4.12, all ≥3 |
| Flow chips: ink numerals on flow-1/2 | 7.27 / 5.52 |
| Flow chips: white numerals on flow-3..6 | 4.75 / 6.27 / 8.55 / 12.4 |
| Chart series 3–5 | Below 3:1 on white, so the relief rule applies: direct labels plus a table view |

**Type scale:**

| Size / line height | Use |
|---|---|
| 12/16 | Meta, chips, axis text, captions |
| 13/20 | Dense body, tables, field rows, form labels (600) |
| 14/20 | Default body, buttons, nav, inputs |
| 16/24 | Card titles, question text, system name |
| 18/28 | H2, modal titles |
| 20/28 | Stage-page H1 |
| 24/32 | Portfolio and wizard H1 |
| 28/36 | KPI values |
| 32/40 | Sign-in headline |
| 48/56 | One hero figure per monitoring view |

- Weights: 400, 500 and 600 only.
- Headings of 20px and above: `letter-spacing:-.01em`.
- No uppercase eyebrows (they break Japanese).
- Japanese, Hindi and Tamil text: `:lang(ja|hi|ta){line-height:1.6}`. Japanese headings: `word-break:auto-phrase`.
- Filenames: `overflow-wrap:anywhere`.
- `tabular-nums` only in tables and axis ticks.
- Optional web font: `fonts-optional.css` with `@font-face{font-family:"Inter";src:local("Inter"),url(../fonts/InterVariable.woff2)}`, prepended to the stack only if the file is bundled. The default needs no network.

**Motion patterns:**
- Drawer enter: `translateX(16px)` + opacity, 280ms with `--ease-enter`. Exit: 200ms with `--ease-exit`.
- Modal: scale .98→1 + opacity, 200ms.
- Toast: `translateY(8px)`, 200ms.
- Tab indicator: slides 200ms.
- Skeleton shimmer: 1.6s linear.
- Context-panel update flash: ai-50 fading to transparent over 1200ms.
- No bounce, no pulsing dots, no hover lift on buttons.
- `prefers-reduced-motion`: all durations 0.01ms; shimmer and the AI typing dots become static.

## 2. Layout grid and shell

```
┌ App bar 48 (z30) ─────────────────────────────────────────────────────────────┐
├ Sidebar 248/56 ─┬ System header 56 (sticky top:48, z30) ─────────┬ Right drawer┤
│ ← All systems   ├ Page tabs 44 (sticky top:104, z10) ────────────┤ Ask AIAE 400│
│ System mini-card│ Page header (scrolls away)                      │ or Inspector│
│ Overall 38% ▬▬  │ Content (max width by page type)                │ 380 (only   │
│ Lifecycle rail  │                                                 │ one at a    │
│ 10 × 36px rows  ├ Decision bar 64 (sticky bottom, gate views, z20)┤ time)       │
└─────────────────┴─────────────────────────────────────────────────┴─────────────┘
Explorer drawer 300 opens between the sidebar and the content (left; collapsed by default).
```

**App bar (48px, white, 1px bottom border n-200), left to right:**
- Sidebar toggle (32px icon button).
- MetLife logo, 20px tall. Placeholder SVG of the two-leaf mark plus wordmark, to be swapped for the official asset.
- 1px divider, then "AIAE Lead Nurturing" 14/600.
- Workspace switcher: a 32px button with a region monogram tile (20px, "JP"/"IN" 12/600) and "Japan · Digital Sales".
- Search: 360px wide at ≥1440, 280 at 1280, 200 at 1024, icon only at 768. Shows a `Ctrl K` hint.
- "Demo environment" badge: n-100 background, flask icon, 12/500. This is the only disclaimer in the app.
- Approvals bell with a count, Help menu (Take the tour / Glossary / Shortcuts), 28px avatar.

**System header (56px):**
- System name 16/600. Single line, truncated, full name in the tooltip.
- Tags:
  - market chip ("● JP Japan · POC")
  - up to 3 channel or product chips plus a "+n" popover
  - a flow chip, "6-step flow", whose popover shows the full flow with ordinal dots
- Right side: stage status "Design · 62%" with a 24px ring, "Files (7)" (explorer toggle), "Ask AIAE" toggle, and an overflow menu (System settings, Repository).

**Lifecycle rail: vertical, inside the sidebar. Reasons for choosing vertical:**
- **Ten labels do not fit across.** At 13px they need about 1,120px horizontally with % and status. At 1280, minus sidebar and drawer, there are about 630–1,030px. A horizontal rail would truncate or scroll, which is exactly the old clipped-tab failure.
- **Vertical fits easily.** 10 × 36px is 360px, plus 28px sub-step rows for the current stage.
- **The sub-steps fit.** Merged old screens stay individually reachable as sub-steps (for example Design › Architecture), and % complete, the "Needs you" count and the lock reason fit on each row.
- **Content starts higher.** There is only one horizontal nav band (the page tabs), so content starts at 148px instead of about 240px in the old build.
- **It degrades cleanly.**
  - 56px icon rail with progress rings at ≤1279.
  - "Stage: Design ▾" menu in the system header at 768.

**Rail anatomy:**
- Header: "Overall progress" 12/500 n-600, "38%" 13/600 tabular, 4px bar.
- Row (36px):
  - 24px ring icon:
    - done: success-600 ring with a check
    - current: blue-700 arc showing %
    - AI running: ai-600 spinning arc
    - locked: lock icon n-400
    - not started: n-300 ring
  - label 14/500
  - right side: % (12px tabular) or "Needs you" pill (blue-50 / blue-700, 12/600)
- Current stage expands its sub-steps: 28px rows, 13px, 36px indent, 6px state dots.
- Selected row: blue-50 background, blue-700 text, `aria-current="step"`.
- Locked rows stay clickable. They open a locked state ("Unlocks when Requirements are approved by the Business Owner") and carry `aria-disabled` and `aria-describedby`.
- Sidebar footer: Files, Settings. It reserves 56px bottom padding for the Demo tour pill.

**Content widths:**

| Page type | Width |
|---|---|
| Reading (chat column, documents, evidence report) | 760 |
| Forms (wizard) | 720 + 320 summary aside |
| Portfolio, dashboards, card grids | 1280 max |
| Canvases | Full bleed |

- Page padding: 32px (≥1280), 24 (1024), 16 (768).
- Card gutter 16. Section gap 32.
- Bottom padding is `calc(var(--decision-h) + 32px)` when a decision bar is present.

**Drawers and overlays:**

| Surface | Width | ≥1440 | 1280 | 1024 | 768 |
|---|---|---|---|---|---|
| Ask AIAE (chat) | 400 | push | push if content stays ≥760, else overlay | overlay 360 | full-screen sheet |
| Explorer (Sources / AI documents / Code, Code only from Build) | 300 | push | push | overlay | sheet |
| Inspector (canvases) | 380 | overlay on canvas (push at ≥1600) | overlay | overlay 360 | bottom sheet 70vh |
| Context-so-far panel | 340 | inline | 320 | 280 | button → right sheet 360 |
| Side sheet, modal (add source, request changes) | 480 / 640 | same at all widths ≥1024 | | | 100% |
| Modal | 480 / 640 / 880 | max-height `calc(100vh - 96px)` | | | |

- Non-modal drawers start below the app bar (`top:48px`) and have no scrim.
- Sheets and modals use the scrim `rgba(10,34,64,.40)`, `inert` on the background, and a focus trap.
- Opening the inspector closes the chat drawer (only one right panel).

**Sticky decision bar** (gate views only; non-gate views get an inline "Next step" link instead):
- 64px tall, padding 12px 32px, white, top border n-200, `--sh-up`.
- `position:sticky; bottom:0` inside the content column, so it respects the drawers.
- Left: 32px progress ring + "3 of 4 checks passed" 14/600 + "What's blocking?" link (popover checklist).
- Right: secondary "Request changes" + primary gate action ("Approve data design") with a user-check icon.
- A disabled primary keeps `aria-disabled`, stays focusable, and shows a tooltip listing the blockers.
- At 768 it becomes two rows: a 32px summary chip row and a 48px row of full-width buttons.

**Responsive breakpoints:**

| | ≥1440 | 1280 | 1024 | 768 |
|---|---|---|---|---|
| Sidebar | 248 | 248 (system mode). Canvas views auto-collapse to 56 below 1600; remembered per user | 56 rail; expands as overlay | Hidden; hamburger opens overlay 280; stages via "Stage ▾" |
| System header tags | Up to 4 + flow chip | 3 | Market chip + "+n" | Market chip only; actions in the overflow menu |
| Card grids | 3 col (min 360) | 3 (min 320) | 2 | 1 |
| Wizard | 720 + 320 aside | same | Aside becomes a top accordion | Single column, compact stepper |
| Page tabs | All visible | All | Overflow "More ▾" if needed | Overflow menu |

**Tab overflow rule (fixes the clipped architecture tabs):**
- Tabs never use `overflow-x:auto`.
- A ResizeObserver measures the tab widths. Trailing tabs that don't fit move into a "More ▾" menu button (44px tall, same style).
- The active tab is always swapped into the visible set.
- Labels: 14/500, padding 0 16px, active indicator 2px blue-700, active text n-900, inactive text n-600.

## 3. Component inventory with states

All components get a `:focus-visible` ring (`--ring`). Every disabled control explains itself in a tooltip.

| Component | Anatomy and sizes | Variants | States |
|---|---|---|---|
| Button | sm 28 (13px, pad 10); md 32 (14px, pad 12, default); lg 40 (14/600, pad 16; sign-in and wizard). Icon gap 6, icon 16. r-sm | primary (blue-700 → hover 800 → active 900); secondary (white, border n-300, hover n-50); ghost (text blue-700, hover blue-50); danger (danger-700); danger-ghost; AI-subtle (ai-50 bg, ai-700 text; only for "Ask AIAE" and "Start agents"); icon button 28/32 square | default, hover, active, focus, disabled (n-100 bg, n-400 text, `aria-disabled` + reason tooltip), loading (14px spinner replaces the icon, label "Approving…", width locked, `aria-busy`) |
| Text input, select, textarea | md 32 / lg 40; border 1px n-450; r-sm; pad 0 10. Label 13/600 above, gap 6. Helper 12 n-600. Error 12 danger-700 with icon. Optional fields marked "(optional)"; no asterisks | text, search (leading icon), select (custom chevron), combobox multi (chips inside), textarea (min 80, auto-grow) | default, hover (n-600 border), focus (blue-700 border + `0 0 0 3px rgba(0,144,218,.25)`), error, disabled (n-50 bg), read-only (no border, n-50) |
| Checkbox, radio, switch | 16px box (r-xs) / 16 radio / switch 32×18. Label 14; hit area ≥24 | — | unchecked, checked (blue-700), indeterminate, disabled, error |
| Segmented control | 32 tall; segments pad 0 12; 13/500; track n-100 r-sm; selected white + `--sh-xs` | 2–4 options (Canvas\|List, Desktop\|Mobile, Business\|Technical, 24h\|7d\|30d) | `role=radiogroup`, arrow keys |
| Underline tabs | 44 tall; spec in section 2; optional count badge (n-100, 12/600, 18px tall) | page tabs, panel tabs (36 tall, 13px) | default, hover (n-900 text), selected, disabled, overflow menu |
| Market chip | 22px; r-sm; n-50 bg, n-200 border; 8px dot in market colour + "JP" 12/600 + "Japan · POC" 12/400 | JP, IN | static, interactive (filters) |
| Product / journey chip | 22px neutral; optional 12px icon | sm, md (24) | static, removable (× hit area 24) |
| Channel chip | Icon + label ("Email · Adobe Campaign") | live; future-tier (dashed n-300 border, n-500 text, "Future" suffix, e.g. Japan LINE); added-by-change (blue-50) | — |
| Flow-stage chip | 16px circle in `--flow-n` with numeral (ink on 1–2, white on 3–6) + 12/500 label | 1–6; Monitor uses n-600 | — |
| REQ chip | Mono 12 "REQ-02", n-100 bg, n-200 border, r-xs; hover tooltip shows the title | static, link, with status dot (confirmed / needs review) | — |
| Citation chip | 12px file icon + "BRD v2.4 §2", blue-50 bg, blue-700 text, r-xs | file, answer ("From your answer", n-100), assumption (warning-50, "Assumption") | hover/focus opens an excerpt popover (max 320, quote 13/20) |
| Status pill | 22px, r-full, 6px dot + 12/600 label | neutral (Draft, Not started), ai ("AI drafting" with spinner, "AI draft"), info ("Needs your review"), warning ("Changes requested", "Proposed"), success ("Approved", "Live"), danger ("Blocked", "Failed"), locked (lock icon) | Always icon/dot + text, never colour alone |
| System card | Grid min 340 (3-up at 1440); pad 20; r-md (8); border n-200; gap 12. Rows: (1) market chip, status pill, overflow 28px. (2) Title 16/24 600, 2-line clamp, descriptive name. (3) One-line purpose 13/20 n-600, 2-line clamp. (4) Tags, single line + "+n". (5) Flow strip: 6 ordinal dots (8px) on a 1px line, captioned "Registration → … → Advisor handoff · 6 steps"; popover lists every step. (6) Progress: "Design · Stage 4 of 10" left, "38%" right; 10-segment bar, 6px, 2px gaps (done blue-700, current partial on blue-100, upcoming n-200). (7) Footer (n-100 top border, pad-top 12): "Next: Approve data design" 13/500, 20px assignee avatar or "You" chip, "Updated 2h ago" 12 n-600 | in-progress; live (health dot + "Live v2" + 80×24 sparkline of 7-day handoffs; progress row replaced by KPIs); AI working (ai spinner on the stage); needs-you (blue-200 border) | hover (border blue-300, `--sh-sm`; whole card is a link via a stretched anchor; inner buttons raised), focus, skeleton |
| Document card (AI documents) | min 300; 40px icon tile (n-100 bg; ai-50 when AI-made); title 14/600; "Drafted by AIAE · 2 min ago" (ai badge); "Based on 6 sources"; status pill; footer Open / Download | context summary, source register, requirements draft, data dictionary, journey map, assumptions log | drafting (skeleton lines + ai progress "Drafting… 40%"), ready, reviewed, approved, outdated ("Source changed: refresh") |
| Agent card | min 280, ~148 tall; 32px ai-50 tile with agent icon; name 14/600; task 13 n-600; 4px ai-600 progress; current step 12 (live region, milestones only); elapsed time | — | queued, running, waiting for you (blue-200 border + "Answer needed"), done (success check + output link), failed (danger + Retry) |
| KPI tile | min 220, 112 tall; pad 16/20; label 13/500 n-600; value 28/36 600 (proportional figures); delta chip (arrow icon + "4.2% vs prev. 7 days"; success or danger by whether up is good); sparkline 80×24 bottom-right | with target, with sparkline, hero (48px; one per view) | loading skeleton, no data ("—" + "No data in this range") |
| Wizard stepper | Horizontal; 24px circles (number/check), 13px label, 1px connectors | — | complete (blue-700 check), current (2px blue ring + 600 label), upcoming (n-300), error (danger icon). 768: "Step 3 of 6 · Lead sources & channels" + bar |
| Table | Header 36 (12/600 n-600, sticky, n-50 bg); rows 44 / compact 36; 13–14px; numerics right-aligned and tabular; no zebra | sortable, selectable, grouped (36px group rows), expandable | row hover n-25; selected blue-50 + 2px inset left bar; empty row message; loading skeleton rows |
| Toast | Bottom-right, 16px offset (+64 when a decision bar is present); width 360; white, border n-200, `--sh-md`, r-md; 20px semantic icon, title 14/600, body 13, action link (Undo / View), close | success, info, warning, error | auto-dismiss 5s (errors persist), pauses on hover/focus; max 3 stacked; `role=status` (errors `role=alert`) |
| Modal | r-lg; `--sh-xl`; header 56 (18/600 + close); body pad 24; footer 64 right-aligned | confirm 480, standard 640, large 880. Gate-confirm variant: "What happens next" + impact list ("Clears 2 later approvals: Plan, Build") + "Approving as Aiko Tanaka · Business Owner, Japan · recorded with v2" | open/close animation, focus trap, Esc, focus returns to the invoker |
| Side sheet | Right; 480 / 640; header 64 (title + 13px description); sticky footer 64 | form, preview | same accessibility as modal |
| Empty state | 160×120 illustration, title 16/600, body 14 (max 420), primary + secondary link | first-run, filtered-empty, not-live, locked (lock illustration + prerequisites list) | — |
| Skeleton | n-100 blocks, r-xs, shimmer; same geometry as the final layout (no layout shift) | text, card, table, canvas (ghost nodes), device frame | — |
| Error | Inline banner (danger-50/200, icon, message, Retry); page-level illustration | — | — |
| Coach mark | 320 popover, white, `--sh-lg`, 8px arrow; "2 of 4" 12/600; title 14/600; body 13; Back / Next / "Skip tour". Spotlight: highlight box (target + 4px padding, r-md) with `box-shadow:0 0 0 9999px rgba(10,34,64,.45)` | first visit per stage; welcome tour | focus moves into the popover; Esc skips; persisted (try/catch localStorage, `?coach=0` fallback) |
| Approval banner | Min 56; r-md; 20px icon + one sentence + action | Needs you (blue-50/200: "Kenji Sato asked you to approve requirements v2", "Review & approve"); Approved (success: "Approved by Aiko Tanaka · 3 Oct 2026 14:20 JST · v2", "View record"); Changes requested (warning); Waiting on someone (neutral: "Waiting for Data Owner") | — |
| Progress ring and bar | Ring 16/24/32/64 px, stroke 2/3/3/6, track n-200, fill blue-700 (success-600 at 100%, ai-600 when AI is running); label inside at ≥32 (12px tabular). Bars 4/6/8 px, r-full | segmented lifecycle bar (10 segments, 2px gaps) | `role=progressbar` + `aria-valuetext` |
| File upload row | 56 tall; 32px type tile (icon only); filename 14/500 with middle ellipsis (extension kept); meta "PDF · 2.4 MB · Business context" 12 n-600; status at right; remove / replace icon buttons | checklist row: item label 14/500 + Required (blue-50/700) / Recommended (n-100/700) / Optional (outline) badge + Upload / "Describe instead" / Skip | queued (clock), uploading (8px bar + %), reading (ai spinner "Reading pages 4–9"), analysed (success "14 facts found"), couldn't read (danger + "Upload a text version" / "Describe instead"), described (n-100 "Described in words"), skipped |
| Chat message | AIAE: no bubble; 28px avatar (ai-600 tile, white sparkle), "AIAE" 13/600, time 12 n-600; content 14/22, max 680, indented 40. User: right-aligned bubble, blue-50 bg, blue-100 border, radius 12/12/4/12, max 560. System event: centred 12px n-600 line with icon ("Consent_Rules_v3.pdf added") | text, structured card (analysis, question, completion) | sending, failed (Retry), streaming (3-dot) |

## 4. Detailed component specs

### (a) Chat-first context building (context.html: Analysis · Questions · AI documents)

**Geometry at 1440:**
- Sidebar 248 + main 1192.
- Context panel 340 (right, sticky at `top: var(--content-top)`, height `calc(100vh - var(--content-top))`, own scroll).
- Chat area 852 holding a centred 760 column.
- 1280: panel 320, column about 664. 1024: sidebar 56, panel 280, column about 640. 768: panel becomes a "Context 64%" button in the tab bar that opens a 360 sheet.
- The stage tab bar shows "Build context" on the left and a "Context 64% complete" 24px ring on the right.

**Inputs strip** (top of the column, sticky under the tabs, n-50 background with an 8px bottom fade):
- File chips: 32px tall, max 220 wide, r-md, white, n-200 border.
- Each chip: 16px type icon, middle-ellipsis name 13px, 16px status icon at the end (ai spinner / success check / danger alert).
- Clicking a chip opens the explorer on that file's preview, never code.
- Chips wrap to at most 2 lines; the rest collapse into a "+4 more" chip that opens the explorer.
- "+ Add file" sm ghost button.
- This is the only place files are listed on this screen.

**Analysis card** (first AI message; full column width, white, n-200 border, r-lg, pad 20, `--sh-xs`):
- *Running:*
  - "Analysing 7 files" 16/600, ~1 min left 12 n-600.
  - 4px ai-600 bar.
  - One 36px row per file: icon, name, step text ("Checking region and permission" → "Reading pages 4–9" → "Extracting fields" → "Done · 14 facts" / "Couldn't read · scanned image"), 16px spinner or check.
  - "Stop" ghost link.
  - Announces per finished file only.
- *Complete ("What I found"):*
  - Lead sentence, 16/24: "This is a newsletter-subscriber nurture system for Japan. It sends email through Adobe Campaign and hands consultation requests to advisors in Salesforce."
  - Fact groups in a 2-column grid when the column is ≥720 (else 1): Goal, Lead sources, Consent & contact, Journeys, Channels, Handoff.
  - Each group: 13/600 heading and up to 3 facts (14px), each with citation chips. "Show 6 more" disclosure.
  - Conflicts block: warning-50 card, "2 things don't agree", side-by-side quotes.
  - Gap line: "I need 6 answers to finish the context" + "Start questions" primary. It auto-starts for repeat users.

**Question card** (the only active card; white, 1px blue-200 border, `box-shadow:0 0 0 4px var(--blue-25)`, r-lg, pad 20):
- Header row:
  - "Question 2 of 6" pill (n-100, 12/600) and 6 dots (6px; done blue-700, current blue ring, upcoming n-300).
  - Topic chip ("Consent & contact rules").
  - "Why this matters" disclosure (info icon; 13px n-600, max 2 lines). Expanded by default for first-time users, collapsed for repeat users.
- Question 16/24 600, max 2 sentences.
- Answer area by type:
  - *Quick replies:* 32px chips, r-full, pad 0 14, white with n-300 border. Selected: blue-700 fill, white text, 14px check. Uses `role=radiogroup` or a checkbox group. "Other…" opens an inline input.
  - *Conflict:* two 50/50 quote blocks (n-50, r-md, pad 12, citation chip header, quote 13/20) with options "Use BRD", "Use meeting note", "Both apply…".
  - *Field picker:* combobox of uploaded-dictionary fields (mono names + synthetic sample values).
  - *Multi-select journeys.*
- Footer:
  - Left: "Skip for now" and "Upload a document instead" ghost buttons. The upload opens an inline 96px dashed dropzone; after a mini-analysis AIAE proposes the answer with a citation.
  - Right: primary "Confirm answer", disabled until a choice is made.
- Answered questions collapse to 40px rows: success check, short label 13/500 n-700 ("Max follow-ups per lead"), answer 13/600 ("3 attempts"), "Edit".
- Completion card: success-50 / success-200, "Context is 92% complete", assumption list with Assumption chips (for example "Quiet hours 21:00–08:00 JST is proposed, not confirmed"), primary "Review AI documents".

**Composer** (sticky bottom 16, column width, r-lg, n-300 border, `--sh-md`):
- Min height 56, auto-grows to 200.
- 32px attach icon button, textarea "Answer the question, or ask AIAE anything…", 32px primary send icon (disabled when empty).
- Hint 12 n-600 "Enter to send · Shift+Enter for a new line", hidden below 1024.
- Free text that changes a fact creates a "Proposed update" in the panel: old value struck through in n-500, new value in ai-700, with Accept / Keep current.

**Context-so-far panel:**
- Header 56: "Context so far" 14/600, 32px ring "64%", collapse button. Collapsed it is a 48px strip: 24px ring + icon + tooltip.
- 10 accordion groups (36px header, 13/600 + "3/4" 12 n-600): Market & language · Lead sources · Lead fields · Consent & contact · Journeys & segments · Channels · Products · Priority rules · Advisor handoff · Integrations.
- Item rows:
  - label 12/16 n-600
  - value 13/20 n-900
  - source chip (file / answer / assumption)
  - 8px confidence dot with an SR-only "High/Medium/Low confidence"
- Unknown items: "Not known yet" n-500 + "Answer now" link, which jumps to or queues the question.
- Updates: 1200ms ai-50 flash + "Updated" ai chip for 4s. Polite announcement: "Consent rules updated from your answer".

**Analysis view (A, "How AIAE is building your context"):**
- A pipeline grid. Rows are files (52px). Columns are the steps Received · Checked (region and permission) · Read · Understood · Cross-checked, each 112px. A "Found" column (96) shows facts and conflicts.
- Cells: done check / running ai arc / waiting dot / failed alert.
- Summary row above: "4 of 7 files analysed · 38 facts · 2 conflicts · about 1 min left".
- Checklist coverage card (340, per category bars with Required / Recommended badges and the covering files) sits beside the grid at ≥1440, otherwise as a strip above it.
- At 768 each file becomes a card with a 5-dot step indicator.
- Auto-advances to Questions when finished, with a toast plus a "Go to questions" link. It never jumps silently.

**AI documents view (C):**
- Document-card grid (3 / 2 / 1 columns).
- The reader is 3 columns: outline 220, document 760 measure, citation margin 260 with citations aligned to paragraphs. Below 1440 citations become inline chips.

### (b) Visual multi-source data mapping (data.html: Field mapping tab)

**Structure:**
- Toolbar (48, sticky):
  - Source multi-select, Status filter (Needs review · Conflicts · Confirmed · Unmapped), field search.
  - Secondary "Accept all high-confidence (12)" (≥90%).
  - Segmented "Canvas | List".
  - Zoom − / % / + / Fit.
- Canvas container (`--bg-canvas` with a 16px dot grid of 1px n-200 dots).
- Bottom unmapped tray.
- Decision bar: "18 of 21 fields mapped · 1 conflict · 2 sources awaiting schema", Save draft, Continue.
- Nodes are HTML (real text, focus, accessible names), absolutely positioned in a "world" div. Connectors are one SVG layer underneath with the same `transform: translate(x,y) scale(s)`.
- Lane titles are an HTML overlay synced horizontally only, so they stay visible while panning vertically.

**World geometry:**

| Lane | x range | Node width |
|---|---|---|
| Sources | 0–280 | 280 |
| Transform rules | 440–660 | 220 |
| Lead nurturing data model | 820–1100 | 280 |

- Gutters 160. Lane top padding 56. Node vertical gap 24.
- Source and target node:
  - header 44 (type icon, name 14/600, mono technical name 12 n-600, field count, collapse toggle)
  - field rows 28 (mono 13 name, 12px type chip, lock icon for personal data, port)
  - collapsed: header + "14 fields · 11 mapped".
- Transform node: 220×56 (title 13/600 + one-line rule 12px), in-port left, out-port right.
- Ports: 10px circle with 2px white ring, centred on the node edge at the row's centre. Invisible r=12 hit circle.
- At 1440 with the sidebar at 56 (canvas views auto-collapse below 1600) the world fits at 1.0. At 1280 Fit ≈ 0.95.

**Minimum-text guard:**
- Rendered size = font × scale must stay ≥12px.
- Below scale 0.92, nodes switch to summary mode: header only, title 16px, counts 14px, edges bundled per entity with a count badge ("4 fields").
- Scale floor 0.75 (16 × 0.75 = 12). Range 0.75–1.5.

**Layout algorithm** (deterministic, rerun on data, filter or collapse changes; nodes animate 200ms):
1. Targets in canonical order: Lead, Consent, Interaction, Nurture step, Advisor handoff, Campaign. Required fields first.
2. Sort source nodes by barycentre (mean y of the target ports they map to). Keep field order inside each node as in the schema, because people recognise it. Optional "Sort fields by target" toggle.
3. Each transform node goes to y = mean of its connected source and target port y. Resolve overlaps top-down with a 16px minimum gap. Then run the barycentre pass twice more.
4. Reserve corridors: after placing transforms, each gap between transform nodes is grown to `24 + 6·k` px, where k is the number of direct (no-transform) edges assigned to that corridor.

**Connector routing:**
- Source → transform and transform → target: `M x1 y1 C x1+c y1, x2−c y2, x2 y2` with `c = max(48, 0.45·|x2−x1|)`.
- Direct edges (1:1 copy):
  - Sample the bezier at 24 points. If none falls inside a transform rect inflated by 8px, draw it as is.
  - Otherwise route through the nearest corridor y*: bezier to (432, y*), straight line to (668, y*), bezier to the target.
  - Edges sharing a corridor are offset 6px apart.
- Every edge is drawn twice: a 6px `--bg-canvas` underlay (the surface ring), then the coloured line.
- Drawing order: dimmed edges, suggested, confirmed, needs-review, conflict, selected on top.

**Encoding** (never colour alone: dash pattern + badge + port fill):

| Status | Stroke | Dash | Midpoint badge | Target port |
|---|---|---|---|---|
| AI-suggested | ai-500, 2px | 6 4 | "92%" pill (20px, 12px text, ai-50/ai-700) | ai ring |
| Confirmed | success-600, 2px | solid | none (inspector says "Confirmed by you / by Aiko") | filled success |
| Needs review (<70% or ambiguous) | warning-600, 2px | 2 4 | "?" 16px circle | warning ring |
| Conflict (two sources → one target, type mismatch) | danger-600, 2.5px | solid | "!" 16px circle | danger ring + row chip "2 sources" |
| Selected / hover | 3px, its colour | — | — | others dim to 25%; connected rows highlighted |

- Badges sit at t=0.5 of the longest segment and are nudged ±0.08 along the curve if they collide.
- Legend fixed at bottom-left: 4 line samples with labels.
- Filtered-out items dim to 20% opacity rather than disappearing, so the user keeps their bearings. "Hide unrelated" collapses nodes.

**Interaction:**
- Drag from a source port to draw a ghost bezier that follows the cursor.
- Compatible target ports get a blue ring. Incompatible ones dim with a tooltip ("Type mismatch: text → date").
- Drop creates a confirmed mapping. Esc cancels.
- Click an edge or field to open the inspector. Space+drag or background drag pans. Ctrl+wheel zooms.
- The canvas auto-pans so the selected edge stays in the area not covered by the inspector.

**Inspector** (380, overlays the canvas, `--sh-lg`):
- Header: "Mapping" + status pill + close.
- Source → target block: system icons, mono fields, type chips, arrow.
- Transform: select + rule text, e.g. "Normalise phone to E.164 (+81)".
- Synthetic sample: 3-row before → after table.
- Checks: type ✓, required ✓, personal data → masked in reports, retention.
- Market rule card: Japan (APPI consent wording, times in JST) or India (DPDP).
- Citation chip: "JP System & Data Requirements · T_YEC_QUOTE_MST.OPT_IN".
- AI rationale: "Matched by name and sample format · 92%".
- Footer: "Remove" (danger ghost), "Change target", primary "Confirm mapping".
- Conflict variant: two sources compared + precedence radio (Form value wins / CRM value wins / Most recent wins).

**Unmapped tray:**
- Collapsed 40px bar: "Unmapped: 3 source fields · 1 required target".
- Expanded 168px with two groups of 28px chips: drag handle, mono name, system tag.
- Each chip has "Map…", which opens a 320 combobox popover of compatible counterparts ranked by AI confidence.
- Source fields also have "Not needed", which asks for a reason.
- Required targets with no source, e.g. `consent.recorded_at`:
  - shown as a warning chip
  - "Ask AIAE" opens the chat with "Where does consent.recorded_at come from?"
  - "Map…".

**Keyboard:**
- One tab stop into the canvas (`role=group`, `aria-label="Field mapping canvas"`) with a roving tabindex over field rows.
- ↑/↓ move within a lane. ←/→ jump to the connected field in the next lane.
- Enter opens the inspector, or "Map this field" if the field is unmapped.
- `M` starts keyboard-connect: focus jumps to compatible targets only; Enter confirms, Esc cancels.
- `+`/`−`/`0` zoom and fit. Shift+arrows pan 80px when the background has focus.
- Each field row's accessible name reads like "phone_number, text, personal data, mapped to Lead phone_e164 via Normalise phone, confirmed".
- Edges are `aria-hidden`. Changes are announced: "Mapping confirmed: OPT_IN to Consent email_opt_in".

**List view fallback** (default at 768 and for print):
- Table grouped by target entity. Group rows 36: entity name + "5 of 6 mapped".
- Columns: Source (system icon + mono field) 28% · Transform 20% · Target 22% · Status pill 14% · Confidence 8% · Actions 8%.
- Same filters, same inspector.
- `forced-colors`: strokes use CanvasText and keep their dash patterns.

**Sources tab:**
- Card grid, min 320, about 176 tall.
- Each card: 36px type tile, name 14/600 ("Newsletter / quote registration"), mono "Oracle · T_YEC_QUOTE_MST", direction chip (Inbound / Two-way / Handoff target), status pill ("Schema from data dictionary" success / "Described only" warning / "Awaiting sample" neutral), "14 fields · 11 mapped", owner avatar, citation.
- AI-suggested source card: dashed ai-200 border, ai-25 background, "Suggested by AIAE from BRD §1", Add / Dismiss.
- "+ Add data source" dashed card opens a 480 sheet with three choices: Upload schema or sample (CSV/JSON, sample data only) · Pick a known system · Describe it in words.
- Hero-system sources:
  - T_YEC_QUOTE_MST, T_CONSULT_REQ, T_SEMINAR_CONSULT_REQ
  - Adobe Campaign (email events)
  - Adobe Analytics (suggested; identity-link gap flagged)
  - Salesforce (handoff target)
- Use generic system icons with names, no third-party logos.

### (c) Lead-flow swimlane (data.html: Lead flow tab; reused compact in architecture)

**Model:**
- Stages (hero system): Sources · 1 Registration · 2 Consent check · 3 Journey routing · 4 Email nurture · 5 Engagement priority · 6 Advisor handoff · Monitor.
- Lanes: Customer · Lead nurturing system · Data · Connected systems.

**Orientation is automatic, with a toggle:**
- Horizontal (stages as columns) needs 152 + 8×168 + 7×40 ≈ 1,776px even when compact, which only fits at very wide screens.
- So the default is **vertical below 1600px of content width**: stages as rows; lanes as columns (Customer 1fr · System 1.4fr · Data 1fr · Connected 1fr) under a sticky 40px lane-header row; a 160px stage-label column on the left.
- The whole flow is visible with plain vertical scroll and no panning.
- The router works on abstract main and cross axes, so both orientations share one algorithm.

**Cells and cards:**
- Lane and stage cells: min 112, pad 16. Gaps of 48 are the routing channels.
- Stage header: 20px ordinal circle + name 13/600 + "3 rules · REQ-02, REQ-04" 12 n-600.
- Cards: 184 wide (fluid in vertical mode), min 56, r-md.

| Card type | Look |
|---|---|
| Step | White, n-300 border, title 13/600, detail 12/16 n-600 (2 lines), REQ chips |
| Decision | Branch-icon tile + outcome list ("Opted in → Journey routing" / "No opt-in → Hold, no contact") |
| Rule | n-50 background, shield icon, "Rule" label |
| Data entity | Database icon, mono name, verb "reads" / "writes" |
| Connected system | Plug icon. Dashed border plus "Sample data only" when not connected (always in the Japan POC) |
| Future-tier | Dashed n-300 border, n-500 text, "Future" chip (Japan LINE) |

- Rules strip: a 36px row of guard chips aligned to their stages:
  - "Consent required before every send (OPT_IN)"
  - "Quiet hours 21:00–08:00 JST · Proposed" (warning-outline "Proposed" chip)
  - "Max 3 follow-ups"
  - "Dormant after 180 days"
- Edges:

| Edge | Style |
|---|---|
| Control flow | 1.5px n-700, 6px arrowheads |
| Branch | Outcome label 12px on a white pill |
| Data read/write | 1px n-450, dash 3 3, no arrowhead, verb in tooltip |
| Personal-data | 16px lock badge |
| Hover path | blue-700 2px, everything else at 30% opacity |

**Orthogonal routing:**
- Same lane, adjacent stage: straight line.
- Otherwise: exit the card's side facing the flow → into the channel at `channelStart + 12 + track·6` → along to the target's row or column → into the target's facing side.
- Jumps of more than one stage run along the lane corridor (lane padding + 8), so they never cross cards.
- Corners: radius 8 via quadratic segments (line to P−d1·8, then `Q P, P+d2·8`).
- Track allocation: greedy interval colouring of segments per channel, max 4 tracks per 48px channel.
- Recompute on ResizeObserver and `document.fonts.ready`, debounced 50ms, applied in requestAnimationFrame.

**Interaction:**
- Click a stage header → "Show fields used in this stage" switches to Field mapping filtered by `usedIn=stage`.
- Click a card → inspector (what it does, rules, REQ links, data touched).
- India systems swap in their own lanes (WhatsApp / SMS, sales destination, MetIQ). Japan shows email only, with LINE as a future card.

### (d) Architecture viewer (design.html: Architecture)

**Sticky header**, pinned below the system header (z10, n-50 background):
- Title row 56: H1 "Architecture" 20/600, "AI draft · ready for review" ai pill, "v1" chip.
- Toolbar: Zoom − / % / +, Fit, Download ▾ (PNG / SVG of the active view), Fullscreen.
- Tabs row 44 (underline tabs, overflow rule from section 2): **Lead journey** (default) · **System map** · **Integrations** · **Data & privacy** · **Environments**.
  - About 600px total, so all five show at 1024 and above.
  - Comment-count badges on tabs.
  - URL hash per tab (`design.html#architecture/integrations`).

**Canvas:**
- Height `clamp(480px, calc(100vh - 360px), 820px)`, `--bg-canvas` + dot grid, r-lg, n-200 border.
- Region badge top-left: "Japan POC · Japan region · APPI".
- Minimap 160×100 bottom-right only when content exceeds the view.
- Legend bottom-left.
- Nodes: 168×64, white, n-300 border, r-md; 24px icon tile; title 14/600 (2-line clamp); subtitle 12 n-600 ("Adobe Campaign · email"); "2 REQ" badge 12px.
- Groups: n-50 fill, 1px dashed n-300, label 12/600 n-600 top-left.
- Edges: orthogonal with r=8 corners, 1.5px n-500, arrowheads. Async edges dashed 4 3. Personal-data edges carry a lock badge.
- Minimum-text guard: Fit never goes below 12/14 = 0.86. If the content doesn't fit, it stays at 0.86 and becomes pannable with the minimap.

**Per-tab layout:**

| Tab | Layout |
|---|---|
| Lead journey | Columns = the 6 flow stages at 200px pitch, 1–3 components stacked per column (≈1,248 wide → Fit ≈0.9 at 1280 with the sidebar collapsed) |
| System map | 4 horizontal bands, 120 tall each, with a 140px label column: Customer touchpoints / Lead nurturing application / Data / Connected MetLife systems. The AIAE platform is hidden behind a "Show delivery tooling" toggle |
| Integrations | Hub-and-spoke: centre node 220×80, spokes at radius 260 (≤8), edge labels 12px on white pills ("Batch read · nightly", "REST · handoff", "Events · email engagement") |
| Data & privacy | Region boundary (2px dashed blue-600, r-xl, label "Japan region · data stays in Japan") around data stores with classification badges (Personal data / Contact data / Consent record). Only "Aggregated, no personal data" flows cross the boundary |
| Environments | Sandbox (sample data) → User testing (sample data) → Production. Gates show person icon + role on the arrows. In the Japan POC, Production is shown disabled: "Not used in POC (no live customers)" |

**Inspector and review aids:**
- Click a node → inspector (380): what it does, requirements met, data touched, controls (consent, 3-attempt limit, quiet hours), open questions, "Add comment".
- Comment pins: 24px blue-700 circles with a white number, anchored to node ids.
- Below the canvas, 2 columns at ≥1280: "What to check" (4 review prompts) and "Key decisions (5)".
- States: not generated (empty state + "Start design agents"), generating (skeleton nodes with shimmer), ready, changes requested (warning banner listing them).

### (e) ERD (data.html: Data model & approval)

- Entity card 248 wide, r-md.
  - Header 52: entity icon 16, business name 14/600, technical name mono 12 n-600.
  - Field rows 28: 20px key column (PK key icon n-800, FK link icon blue-700); label in business view or mono column name in technical view; 12px mono type chip on the right; 14px lock for personal data.
  - Provenance chip on hover or in the inspector: "from T_YEC_QUOTE_MST.MAIL_ID".
  - "No source" warning chip, which links to the mapping canvas filtered to that field.
  - Up to 10 visible rows, then "+4 more fields".
- Layout:
  - Columns at x = 0 / 328 / 656 / 984 (248 card + 80 routing gap).
  - Breadth-first from Lead: parents and lookups at depth −1 (Campaign, Source system); Lead at depth 0; children at +1 (Consent per channel, Interaction, Nurture step, Advisor handoff); grandchildren at +2.
  - Barycentre ordering in each column, 32px vertical gap.
- Relationships: orthogonal, 1.5px n-600, anchored to the exact FK row on the child and PK row on the parent, routed through the 80px gap.
- Crow's-foot markers (12px):
  - one = single bar
  - zero-or-one = circle + bar
  - many = 3 prongs spreading 8px
  - one-or-many = bar + prongs
- Hover tooltip sentence: "One lead can have many consent records, one per channel". A "Show labels" toggle puts verbs on white pills.
- Segmented Business | Technical toggle. Export menu: Data dictionary CSV, SQL DDL, PNG.
- Right panel "Data protection" (320): a market card for the system's market only (Japan: APPI consent wording, data stays in the Japan region, retention), masking rules, who can see contact details. Each item is a checkbox the approver confirms.
- Field diff state (revisions):
  - added rows: success-50 + "+" icon
  - removed rows: danger-50 + strikethrough
  - changed rows: warning-50 + "Changed" chip with an old → new tooltip
- Gate: decision-bar readiness checklist (Requirements confirmed · Required fields mapped · Conflicts resolved · Protection reviewed).

### (f) Prototype player (design.html: Prototype)

**Toolbar (48, sticky):**
- Left: title + "AI draft v1" pill.
- Centre: segmented Desktop | Mobile, and the language switch for the system's market (Japan: 日本語 | English, with `lang` attributes).
- Right: "Guided walkthrough" toggle, "Comment" toggle with count badge, Fullscreen.

**Screens rail (240, left):**
- Grouped Customer / Advisor / Manager.
- Each item 56 tall: 64×40 SVG wireframe thumbnail, name 13px, visited check.
- Below 1280 it collapses into a "Screens ▾" menu.

**Stage:** n-100 background, 24px padding. No CSS scaling of prototype content, so text keeps its authored size.

| Frame | Spec |
|---|---|
| Desktop | Fluid width `clamp(768px, 100%, 1200px)`. Browser chrome 36px: three 10px n-300 dots at 12px spacing; URL pill 24px tall, r-sm, n-100, 12px n-600 "preview.aiae.local/newsletter" (never a real MetLife domain). Frame r-md, n-300 border, `--sh-lg`. Height = available space; screen scrolls inside |
| Mobile | 390 logical width. Bezel 10px n-900, outer radius 48, screen radius 38. Status bar 44 ("9:41" 14/600, 16px icons). Home indicator 120×4, r-full, 8px from the bottom. Height = min(844, available) with internal scroll (on a 768-tall laptop, available ≈ 544) |

**Walkthrough bar (40, above the frame):**
- Step pills "1 Registration › 2 Consent › 3 Routing › 4 Email › 5 Priority › 6 Handoff", current filled.
- Back / Next sm buttons.
- Callouts: 280px navy tooltip (`#0A2240`, white 13px, 8px arrow) anchored to `[data-hotspot]` elements inside the frame, e.g. "Consent is checked before any email is sent".

**Comment mode:**
- Crosshair cursor + top banner "Click anywhere to add a comment · Esc to exit".
- Pins: 24px blue-700 circles, white 12/600 number, 2px white ring, `--sh-sm`. Stored as % coordinates per screen.
- Selected pin grows to 28 and opens a 300 popover (author, time, text, Resolve).
- Pin drawer (320, right). Pins carry into the Design review gate as change-request items.

**Other details:**
- "Sample data" chip bottom-right inside the frame (12px n-600, white at 90% opacity). Realistic Japanese sample names.
- Footer link "Visited 6 of 9 screens", then "Continue to design review".

### (g) Monitoring charts (inline SVG, `charts.js`, no libraries)

**Helpers:**
- `scaleLinear(domain, range)`.
- `niceTicks(min, max, n=5)`: steps of 1/2/5×10^k.
- `fmt` via `Intl.NumberFormat` with compact notation.
- Times via `Intl.DateTimeFormat('en-GB', {timeZone:'Asia/Tokyo'|'Asia/Kolkata', hour:'2-digit', minute:'2-digit'})` + " JST" / " IST".

**Every chart:**
- `role="img"` with an `aria-label` summary.
- A "View as table" toggle.
- Keyboard focus (tabindex 0; ←/→ move the crosshair or selection; Esc hides).
- One shared tooltip div: `position:fixed`, z70, white, `--sh-md`, r-md, pad 8/12, 13px.
- Text uses text tokens, never the series colour.
- Hairline gridlines in n-200, solid.
- No dual axes.

**Funnel** (horizontal bars, not trapezoids, which distort values):
- 6 rows × 40.
- Label column 180: stage 13px + count 14/600 tabular.
- Track n-100, full width. Bar 20px tall in `--flow-n` for that stage, 4px rounded data end, square at the baseline.
- Between rows: conversion "77%" 12 n-600.
- Biggest drop: warning icon + text "Biggest drop: 45% of scored leads don't start nurture".
- Previous period: 2px n-500 tick at the old value.
- Tooltip: count, conversion, Δ vs previous period and vs previous live version.

**Sparkline:**
- 80×24 (tiles) or 120×32. 12–28 points.
- `x_i = 4 + i·(w−8)/(n−1)`, `y_i = h−4 − (v−min)/(max−min)·(h−8)`. Straight segments.
- History 2px n-400. Current period in series-1. End dot r=4 with a 2px white ring.
- Optional 10% area wash.
- `aria-hidden`; the tile carries the text ("Up 4.2% vs previous 7 days").

**p95 response time:**
- Full width × 240. Margins: top 16, right 64 (end label), bottom 28, left 48.
- Y ticks: 4–5 clean values (0 / 200 / 400 / 600 / 800 ms), 12px tabular n-600.
- X ticks every 6h, axis title "Time (JST)".
- Line 2px series-1.
- Threshold: 1.5px danger-700, dash 4 3, with right label "Limit 800 ms" 12px.
- Peak window: n-100 rect for 12:00–13:00 with top label "Lunch peak".
- Breach points: r=4 danger-600 with a 2px white ring.
- Crosshair: 1px n-400. Tooltip: time, p95, limit, Δ. Keyboard announces "12:00 JST, p95 920 ms, above the 800 ms limit".

**Other charts:**
- Failed deliveries and retries: 24 hourly columns, ≤12px wide, 2px gaps, single series, peak band shared with the p95 chart. A separate chart, never a second axis.
- Breakdowns (channel / product / source): horizontal bars ≤20px, value label at the tip, legend not needed for a single series. Channel identity uses `--series-n` in a fixed order (Email, SMS, WhatsApp, Web-to-call, LINE-future), never cycled. Markets: JP series-1, IN series-2.
- Uptime ring: 64px, 6px stroke, % in the centre.
- Each monitoring view leads with one 48px hero figure, e.g. "42 leads handed to advisors · last 7 days".

## 5. Iconography and illustration

**Icons:**
- `icons.js` builds one `<svg aria-hidden="true" style="position:absolute;width:0;height:0">` of `<symbol id="i-…" viewBox="0 0 24 24">` elements, inserted at `body` start before any render.
- Usage: `<svg class="icon"><use href="#i-check"/></svg>`.
- `.icon{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round;flex:none}`.
- Sizes: 16 (default), 20 (nav, lg buttons), 24 (empty-state headers). 12px only inside 12px chips, with stroke 2.
- About 70 icons:
  - Nav: grid, inbox, activity, search, bell, help, settings, chevrons, close, more.
  - Stages: layers (Context), list-check (Requirements), database-arrows (Data), pen-ruler (Design), calendar-list (Plan), hammer (Build), flask (Test), users-check (User testing), plug-power (Go live), pulse (Operate).
  - Channels: mail, sms, chat-phone for WhatsApp, chat for LINE; generic marks with text labels, no brand logos.
  - File types: doc, sheet, pdf, transcript, image, code.
  - Other: sparkle (AIAE), robot-outline (agents), lock, shield-check (consent), clock-moon (quiet hours), user-check (approve), pin, zoom-in/out/fit, fullscreen, download, upload, paperclip, link, branch, pull-request, repo, globe-region, key, plug.
- No emoji anywhere. QA greps for `[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]`.
- Icon-only buttons need an `aria-label` and a tooltip.
- AIAE avatar: 4-point sparkle, white on an ai-600 tile, r-md, so it never reads as the MetLife logo.

**Illustrations** (`AIAE.illustrations` SVG strings):
- 160×120 monoline spot art, flat and front-on.
- 1.5px n-400 strokes, n-50 and white fills, one accent shape in `--ml-blue`, and the small brand leaf in `--ml-green`. No faces.
- Set:
  - no systems yet (stacked cards + leaf)
  - no sources ("Where do your leads come from?": funnel + plug)
  - not live yet (dashboard with dashed line)
  - nothing to approve (inbox + check)
  - all systems normal (flat pulse + check)
  - no results (magnifier)
  - locked stage (padlock on a path)
  - error (broken link)
- Stage intro strip for first-time users: 96px tall, three 64px vignettes.

## 6. Accessibility rules

1. **Minimum text 12px**, including SVG. The diagram scale guard enforces rendered px ≥12. QA greps CSS for `font-size` below `.75rem` or 12px.
2. **Contrast.** Body text ≥4.5:1, large text ≥3:1, UI boundaries and focus ≥3:1 (values in section 1). Status always pairs icon + text. Connectors use dash patterns. Market chips carry the code text.
3. **Focus.**
   - `:focus-visible` gets `--ring` (2px white gap + 2px blue-600). Never `outline:none` without a replacement.
   - First focusable element: "Skip to main content".
   - Opening a drawer moves focus to its heading; closing returns focus to the invoker.
   - Esc closes the topmost layer.
4. **Landmarks.**
   - `header` (banner)
   - `nav aria-label="Main"` / `nav aria-label="System lifecycle"` (rail uses `aria-current="step"`, locked rows `aria-disabled` + reason)
   - `main`
   - `aside aria-label="Context so far"`
   - chat drawer: `role="complementary"` with `aria-labelledby`
5. **Tabs** follow the WAI-ARIA pattern: `tablist` / `tab` / `tabpanel`, `aria-selected`, `aria-controls`, roving tabindex, ←/→/Home/End. Heavy panels (canvases) use manual activation. The URL hash stays in sync.
6. **Drawer toggles** use `aria-expanded` and `aria-controls`. Modals and sheets use `role="dialog"`, `aria-modal="true"`, a focus trap and `inert` on the background.
7. **Progress** is exposed as text: `role="progressbar"` + `aria-valuetext` ("18 of 21 fields mapped"). Rings are `aria-hidden` with SR-only text.
8. **One polite live region per page** (`AIAE.announce()`) for AI milestones, toasts and panel updates. Assertive only for errors. Never announce progress ticks.
9. **Target size** ≥24×24 (WCAG 2.2). Icon buttons are 28–32px.
10. **Language.** `<html lang="en">`. Japanese, Hindi and Tamil strings are wrapped with `lang="ja|hi|ta"` for screen readers and font fallback.
11. **Truncated text** always exposes the full value through the accessible name or a tooltip. Tabs never clip (overflow menu instead).
12. **Reduced motion and forced colours.** Under `prefers-reduced-motion` and `forced-colors: active`: system colours, a Highlight focus ring, dash patterns kept, shimmer off.
13. **Charts and canvases** have keyboard models, text summaries and table or list alternatives (sections 4b and 4g).

## 7. Patterns in the old CSS not to repeat

| Old pattern | Rule now |
|---|---|
| 5 style blocks with redefined variables (three blues `#006eb9` / `#0066ff` / `#0069dc`; `--j-blue` defined twice) | One tokens.css; never redefine a token |
| 46+ declarations at 10px, 12 at 9px, 2 at 8px | 12px floor |
| z-index values from 1 to 99999 | The token scale |
| Magic offsets (`left:350px; right:410px`, `calc(100dvh - 78px)`) and sticky elements without top offsets sliding under the bar | Grid areas plus shell variables (`top: var(--shell-top)`) |
| `overflow-x:auto` tab strips with thin hidden scrollbars | Overflow menu |
| Mixed fonts (Avenir, Arial 20px "sample-explorer" overrides, `-apple-system`) | One stack |
| Emoji in headings and chat | Icon sprite |
| Four columns of chrome plus the presentation bar | Max 3 regions |
| Viewport-tied and inverted grids (1 column at 1000–1600px) | Container queries (`@container`) for component grids |
| Nested scroll containers (double scrollbars in the diff) | One scroll region per pane |
| Pulsing green dots, hover lift on buttons, dark coloured toasts | Restrained motion, light toasts |
| `:has()`-driven layout overrides | Explicit state classes and `data-*` variants (`data-status`, `is-open`) |

## 8. Build order for the visual-system track

1. `tokens.css`, `base.css`, `icons.js`, `a11y.js`, then `styleguide.html` with every component state checked at 1440, 1280, 1024 and 768.
2. `components.css`.
3. `shell.css` / `shell.js`: app bar, two-mode sidebar with rail, system header, drawers, decision bar, tour pill.
   - Tour pill: bottom-left 16px, 40px, navy `#0A2240`, z100.
   - Tour panel (360) lists all 30 screens by stage, plus "Reset demo data".
4. `diagram.js` / `diagram.css`: world transform, scale guard, ports, bezier and orthogonal routers, track allocation, ResizeObserver relayout. Then, in order: mapping canvas, swimlane, architecture tabs, ERD.
5. `charts.js` / `charts.css`.
6. Page compositions.
7. QA greps: font-size floor, emoji, `outline:none`, `overflow-x:auto` on tablists.
8. Keyboard pass, contrast spot checks, and re-run the palette validator if any hex changes.

### Critical Files for Implementation
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\css\tokens.css
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\css\components.css
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\shell.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\diagram.js
- D:\iCloudDrive\Desktop\For Addlly\Projects\addlly_Stage\projects\metlife\aiae_prototype_v2\assets\js\charts.js

Reference inputs (read-only):
- C:\Users\Admin\Downloads\METLIFE_AIAE_UI_PROTOTYPE (3).html (style blocks at lines 7–270, 2357–2417, 2418–3864)
- C:\Users\Admin\AppData\Local\Temp\claude\D--iCloudDrive-Desktop-For-Addlly-Projects-addlly-Stage-projects-metlife\0eb21dab-fd93-4501-94b7-33f9b1771608\tasks\w0hx0stpu.output